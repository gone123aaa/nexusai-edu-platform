"""脚本级端到端验收：真 token + 真 SQLite 覆盖浏览器验收等价路径。

与 pytest 自动化测试（一律 Fake、禁止触网）严格分离：本脚本只在开发者明确授权
（§9.2）后手动运行，发起真实网络调用（mbz-edu.cn 外部接口 + 大模型）。

LLM 统一走 `get_llm(settings)`，由本地 `.env` 的 `LLM_PROVIDER` 唯一决定，无环境变量
静默劫持。想用千问 flash：在 `.env` 配 `LLM_PROVIDER=deepseek`、
`DEEPSEEK_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1`、
`DEEPSEEK_API_KEY=<dashscope key>`、`DEEPSEEK_MODEL=qwen-flash`（shared 的
DeepSeekAdapter 本身即 OpenAI 兼容适配器）。

前置（凭据只从环境变量读取，不写入脚本/仓库/日志）：
- MBZ_TOKEN：测试账号登录 token（单次登录获取，全程复用，避免高频登录风控）。
  可在 shell 里单次登录注入：
      RESP=$(curl -sS -X POST 'https://www.mbz-edu.cn/educenter/member/login' \\
        -H 'Content-Type: application/json' -d '{"mobile":"...","password":"..."}')
      export MBZ_TOKEN=$(echo "$RESP" | python -c \\
        "import sys,json;print((json.load(sys.stdin).get('data') or {}).get('token') or '')")

覆盖范围（完整闭环）：
    available-videos → start(练习) → submit(练习) → chapter-exam → submit(考试)
    → history → detail

用法：
    PYTHONUTF8=1 .venv/Scripts/python.exe eval/runners/self_practice_e2e_live.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from api.main import create_app  # noqa: E402
from contexts.exam_grading.infrastructure.adapter import GradingAdapter  # noqa: E402
from contexts.exam_paper_generation.infrastructure.adapter import (  # noqa: E402
    QuestionGenerationAdapter,
)
from contexts.self_practice.application.service import PracticeService  # noqa: E402
from contexts.self_practice.infrastructure.mbz_adapter import (  # noqa: E402
    MbzPurchasedCourseAdapter,
    MbzVideoContentAdapter,
)
from contexts.self_practice.infrastructure.repository import SqlPracticeRepository  # noqa: E402
from contexts.self_practice.interface.dependencies import (  # noqa: E402
    PracticeActor,
    current_practice_actor,
    get_practice_service,
)
from shared.infrastructure.config import Settings  # noqa: E402
from shared.infrastructure.db.base import Base  # noqa: E402
from shared.infrastructure.db.session import create_db_engine  # noqa: E402
from shared.infrastructure.external.mbz_client import MbzClient  # noqa: E402
from shared.infrastructure.llm.factory import get_llm  # noqa: E402

COURSE_ID = "1947866074820304898"  # 第五模块 Transformer 热身赛（D-19）
STUDENT_ID = "s-e2e-live"  # 脚本级验收固定身份（覆盖 actor，不走 getMemberInfo）
MIN_SECONDS = 45 * 60
MAX_SECONDS = 120 * 60
REPORT_PATH = Path("eval/results/self_practice/e2e_live_report.json")


class CountingLLM:
    """包装千问适配器，精确统计真实 chat 调用次数（LLMPort 结构化兼容）。"""

    def __init__(self, inner: object) -> None:
        self._inner = inner
        self.calls = 0

    def chat(self, messages: list[dict[str, str]], **kwargs: Any) -> Any:
        self.calls += 1
        return self._inner.chat(messages, **kwargs)  # type: ignore[attr-defined]

    def stream(self, messages: list[dict[str, str]], **kwargs: Any) -> Any:
        self.calls += 1
        return self._inner.stream(messages, **kwargs)  # type: ignore[attr-defined]


def _env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def _select_contiguous(videos: list[dict[str, Any]]) -> tuple[list[str], float]:
    """按 available-videos 返回顺序（已按 sort 排序）选连续区间，总时长落在 [45,120] 分钟。"""
    best: tuple[list[str], float] | None = None
    for start in range(len(videos)):
        total = 0.0
        picked: list[str] = []
        for i in range(start, len(videos)):
            total += float(videos[i].get("durationSeconds") or 0)
            picked.append(str(videos[i]["videoId"]))
            if MIN_SECONDS <= total <= MAX_SECONDS:
                # 取最短满足区间，留出题量/批改成本
                if best is None or len(picked) < len(best[0]):
                    best = (list(picked), total)
                break
            if total > MAX_SECONDS:
                break
    if best is None:
        raise RuntimeError(
            f"无法从已学完视频中选出总时长落在 45–120 分钟的连续区间，实际可用视频 {len(videos)} 个"
        )
    return best


def _answer_for(qtype: str) -> list[int] | list[str] | str:
    """按前端题型 D-13 枚举构造合法答案，覆盖客观/主观两种提交格式。"""
    if qtype == "indefinite":  # 不定项选择 → list[int]（选首个选项）
        return [0]
    if qtype == "code":  # 代码填空 → list[str]（客观题确定性判分）
        return ["验收答案"]
    # 论述 / 场景 → 主观题，传 string（P0 修复口径）
    return "这是一段用于端到端验收的主观题作答，表达了完整观点并给出依据。"


def _answers(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {"questionId": item["questionId"], "answer": _answer_for(item["type"])}
        for item in questions
    ]


def _check(resp: Any, label: str) -> dict[str, Any]:
    if resp.status_code != 200:
        raise RuntimeError(f"{label} HTTP {resp.status_code}: {resp.text[:300]}")
    body = resp.json()
    # 统一信封为 {code, message, data, traceId}，成功 code=0（无 success 布尔字段）。
    if body.get("code") != 0:
        raise RuntimeError(f"{label} 业务失败: code={body.get('code')} {body.get('message')}")
    return body["data"]


def main() -> None:
    token = _env("MBZ_TOKEN")
    if not token:
        raise SystemExit("未设置环境变量 MBZ_TOKEN（请先单次登录，token 只存内存）")

    settings = Settings(_env_file=None)
    provider = settings.llm_provider.strip().lower()
    if provider == "fake":
        raise SystemExit(
            "当前 .env 的 LLM_PROVIDER=fake，端到端验收需真实 LLM；"
            "请配 LLM_PROVIDER=deepseek + DEEPSEEK_API_KEY（千问 flash 亦走此路径）"
        )

    print(f"provider={provider} model={settings.deepseek_model}; MBZ_TOKEN: SET (len={len(token)})")
    print("LLM 由 .env 的 LLM_PROVIDER 唯一决定；全程单次登录 token 复用，不回显 token")

    # ignore_cleanup_errors：Windows 上 SQLite 句柄偶发延迟释放，避免掩盖真实验收结果。
    with tempfile.TemporaryDirectory(prefix="sp_e2e_live_", ignore_cleanup_errors=True) as tmp:
        engine = create_db_engine(f"sqlite:///{Path(tmp) / 'e2e.db'}")
        Base.metadata.create_all(engine)
        session = Session(engine)

        llm = CountingLLM(get_llm(settings))
        client = MbzClient.from_settings(settings)
        service = PracticeService(
            video_content=MbzVideoContentAdapter(client),
            purchased_course=MbzPurchasedCourseAdapter(client),
            generation=QuestionGenerationAdapter(llm),  # type: ignore[arg-type]
            grading=GradingAdapter(llm),  # type: ignore[arg-type]
            repository=SqlPracticeRepository(session),
            min_minutes=45,
            max_minutes=120,
            practice_daily_limit=2,
            exam_daily_limit=1,
            progress_threshold=80.0,
        )

        app = create_app(settings=settings)
        app.dependency_overrides[current_practice_actor] = lambda: PracticeActor(
            token=token, student_id=STUDENT_ID
        )
        app.dependency_overrides[get_practice_service] = lambda: service

        report: dict[str, Any] = {
            "provider": provider,
            "model": settings.deepseek_model,
            "courseId": COURSE_ID,
            "steps": [],
        }

        with TestClient(app) as api:
            # 1. available-videos
            data = _check(
                api.get("/api/v1/practice/available-videos", params={"courseId": COURSE_ID}),
                "available-videos",
            )
            videos = data["videos"]
            report["steps"].append(
                {
                    "step": "available-videos",
                    "courseTitle": data["courseTitle"],
                    "videoCount": len(videos),
                }
            )
            print(
                f"[1] available-videos: {len(videos)} 个已学完视频，课程《{data['courseTitle']}》"
            )

            video_ids, minutes = _select_contiguous(videos)
            print(f"    选连续区间 {len(video_ids)} 个视频，合计 {minutes / 60:.1f} 分钟")

            # 2. start 练习
            start = _check(
                api.post(
                    "/api/v1/practice/start",
                    json={"courseId": COURSE_ID, "videoIds": video_ids},
                ),
                "start(practice)",
            )
            practice_id = start["practiceId"]
            pq = start["questions"]
            report["steps"].append(
                {
                    "step": "start(practice)",
                    "practiceId": practice_id,
                    "sessionType": start["sessionType"],
                    "questionCount": len(pq),
                    "types": [q["type"] for q in pq],
                    "warnings": start["warnings"],
                    "llmCallsAfter": llm.calls,
                }
            )
            print(
                f"[2] start 练习: practiceId={practice_id} 题数={len(pq)} "
                f"题型={sorted({q['type'] for q in pq})} 累计LLM调用={llm.calls}"
            )

            # 3. submit 练习
            submit = _check(
                api.post(
                    "/api/v1/practice/submit",
                    json={"practiceId": practice_id, "answers": _answers(pq)},
                ),
                "submit(practice)",
            )
            report["steps"].append(
                {
                    "step": "submit(practice)",
                    "totalScore": submit["totalScore"],
                    "fullScore": submit["fullScore"],
                    "pendingReviewCount": submit["pendingReviewCount"],
                    "gradedCount": len(submit["results"]),
                    "llmCallsAfter": llm.calls,
                }
            )
            print(
                f"[3] submit 练习: {submit['totalScore']}/{submit['fullScore']} "
                f"待复核={submit['pendingReviewCount']} 已判={len(submit['results'])} "
                f"累计LLM调用={llm.calls}"
            )

            # 4. chapter-exam
            exam = _check(
                api.post(
                    "/api/v1/practice/chapter-exam",
                    json={"courseId": COURSE_ID},
                ),
                "chapter-exam",
            )
            exam_id = exam["practiceId"]
            eq = exam["questions"]
            report["steps"].append(
                {
                    "step": "chapter-exam",
                    "practiceId": exam_id,
                    "sessionType": exam["sessionType"],
                    "questionCount": len(eq),
                    "types": [q["type"] for q in eq],
                    "warnings": exam["warnings"],
                    "llmCallsAfter": llm.calls,
                }
            )
            print(f"[4] chapter-exam: practiceId={exam_id} 题数={len(eq)} 累计LLM调用={llm.calls}")

            # 5. submit 考试
            exam_submit = _check(
                api.post(
                    "/api/v1/practice/submit",
                    json={"practiceId": exam_id, "answers": _answers(eq)},
                ),
                "submit(exam)",
            )
            report["steps"].append(
                {
                    "step": "submit(exam)",
                    "totalScore": exam_submit["totalScore"],
                    "fullScore": exam_submit["fullScore"],
                    "pendingReviewCount": exam_submit["pendingReviewCount"],
                    "gradedCount": len(exam_submit["results"]),
                    "llmCallsAfter": llm.calls,
                }
            )
            print(
                f"[5] submit 考试: {exam_submit['totalScore']}/{exam_submit['fullScore']} "
                f"待复核={exam_submit['pendingReviewCount']} "
                f"累计LLM调用={llm.calls}"
            )

            # 6. history + detail（脚本级验收：等价浏览器回顾页）
            history = _check(api.get("/api/v1/practice/history"), "history")
            detail = _check(api.get(f"/api/v1/practice/{practice_id}"), "detail")
            ids = [s["practiceId"] for s in history["sessions"]]
            assert practice_id in ids and exam_id in ids, "history 缺失本次会话"
            assert detail["status"] == "submitted", "detail 状态非 submitted"
            report["steps"].append(
                {
                    "step": "history/detail",
                    "historyCount": len(ids),
                    "detailStatus": detail["status"],
                }
            )
            print(f"[6] history/detail: 历史 {len(ids)} 条，detail.status={detail['status']}")

        report["llmCallsTotal"] = llm.calls
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        session.close()
        engine.dispose()
        print(
            f"\n完整闭环通过。真实千问调用 {llm.calls} 次。报告写入 {REPORT_PATH}（脱敏，无 token）"
        )


if __name__ == "__main__":
    main()
