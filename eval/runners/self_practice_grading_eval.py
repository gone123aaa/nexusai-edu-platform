"""评估 self_practice 主观题批改一致性：分数区间、批改状态、多次运行稳定性。

真实 LLM 评估的 provider 优先级：
1. 系统环境变量 `ALI_KEY` 已设置 → 千问 flash（`qwen-flash`，OpenAI 兼容模式）；
2. 否则 `.env` 配置 `LLM_PROVIDER=deepseek` 与 `DEEPSEEK_API_KEY` → DeepSeek；
3. `--allow-fake` → Fake（仅离线跑通流程，fake 结果不能作为质量基线）。

```bash
PYTHONUTF8=1 .venv/Scripts/python.exe eval/runners/self_practice_grading_eval.py --runs 3
```

调用次数 = 样本数 × `--runs`（主观题每题一次 LLM 调用）。按 §9.2：真实调用前需告知
预计次数并征得同意；`--allow-fake` 仅离线跑通流程，fake 结果不能作为质量基线。

原始结果写入 `eval/results/`（不入库）；传 `--baseline-out` 时额外写基线摘要。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contexts.exam_grading.infrastructure.adapter import GradingAdapter  # noqa: E402
from contexts.self_practice.domain.models import Question, QuestionType  # noqa: E402
from contexts.self_practice.infrastructure.qwen_llm import (  # noqa: E402
    QWEN_MODEL,
    ali_key_from_env,
    build_qwen_llm,
)
from shared.common.exception.base import LLMUnavailableError  # noqa: E402
from shared.infrastructure.config import get_settings  # noqa: E402
from shared.infrastructure.llm.factory import get_llm  # noqa: E402
from shared.infrastructure.llm.port import LLMResult  # noqa: E402

DEFAULT_DATASET = REPO_ROOT / "eval" / "datasets" / "self_practice" / "grading_v1.json"
DEFAULT_RESULTS = REPO_ROOT / "eval" / "results" / "self_practice" / "grading_v1.json"
PROMPT_PATH = (
    REPO_ROOT / "contexts" / "exam_grading" / "infrastructure" / "prompts" / "grading_prompt.py"
)

_REQUIRED_SAMPLE_FIELDS = (
    "id",
    "category",
    "fr",
    "input",
    "expectedBand",
    "expectGraded",
    "expectCorrect",
    "tolerance",
)
_REQUIRED_INPUT_FIELDS = ("questionType", "stem", "referenceAnswer", "answer")


class _CountingLLM:
    """统计真实调用次数的 LLMPort 包装器。"""

    def __init__(self, inner: Any) -> None:
        self._inner = inner
        self.calls = 0

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> LLMResult:
        self.calls += 1
        return self._inner.chat(messages, temperature=temperature, response_format=response_format)

    def stream(
        self, messages: list[dict[str, str]], *, temperature: float | None = None
    ) -> Iterator[str]:
        self.calls += 1
        return self._inner.stream(messages, temperature=temperature)


def resolve_llm(settings: Any, allow_fake: bool) -> tuple[Any, str, str]:
    """按 provider 优先级返回 (llm, provider 名称, 模型名称)。

    - 系统环境变量 ALI_KEY 已设置 → 千问 flash（本地适配器，不改 shared）；
    - 否则 LLM_PROVIDER=deepseek 且配置了 key → DeepSeek；
    - allow_fake → Fake；否则拒绝。
    """
    if ali_key_from_env():
        return build_qwen_llm(timeout_seconds=settings.llm_timeout_seconds), "qwen", QWEN_MODEL
    provider = settings.llm_provider.strip().lower()
    if provider == "deepseek":
        if not settings.deepseek_api_key:
            raise SystemExit("LLM_PROVIDER=deepseek 但未配置 DEEPSEEK_API_KEY，请在本地 .env 设置")
        return get_llm(settings), "deepseek", settings.deepseek_model
    if allow_fake:
        return get_llm(settings), provider, "fake"
    raise SystemExit(
        f"当前 LLM_PROVIDER={provider} 且未设置系统环境变量 ALI_KEY；"
        "真实评估请配置 ALI_KEY（千问 flash）或改用 deepseek；仅联调流程时加 --allow-fake"
    )


def validate_dataset(dataset: dict[str, Any]) -> list[dict[str, Any]]:
    """校验评估集结构并返回样本列表。"""
    samples = dataset.get("samples")
    if not isinstance(samples, list) or not samples:
        raise ValueError("评估集缺少非空的 samples 列表")
    seen_ids: set[str] = set()
    for index, sample in enumerate(samples, 1):
        if not isinstance(sample, dict):
            raise ValueError(f"第 {index} 个样本不是对象")
        missing = [field for field in _REQUIRED_SAMPLE_FIELDS if field not in sample]
        if missing:
            raise ValueError(f"样本缺少字段: {', '.join(missing)}")
        sample_id = sample["id"]
        if not isinstance(sample_id, str) or not sample_id.strip():
            raise ValueError(f"第 {index} 个样本 id 必须是非空字符串")
        if sample_id in seen_ids:
            raise ValueError(f"样本 ID 重复: {sample_id}")
        seen_ids.add(sample_id)
        sample_input = sample["input"]
        if not isinstance(sample_input, dict):
            raise ValueError(f"样本 {sample_id} 的 input 必须是对象")
        missing_input = [field for field in _REQUIRED_INPUT_FIELDS if field not in sample_input]
        if missing_input:
            raise ValueError(f"样本 {sample_id} 的 input 缺少字段: {', '.join(missing_input)}")
        band = sample["expectedBand"]
        if (
            not isinstance(band, list)
            or len(band) != 2
            or any(isinstance(b, bool) or not isinstance(b, (int, float)) for b in band)
            or not 0 <= band[0] <= band[1] <= 1
        ):
            raise ValueError(f"样本 {sample_id} 的 expectedBand 必须是 [0,1] 内递增区间")
        if not isinstance(sample["expectGraded"], bool):
            raise ValueError(f"样本 {sample_id} 的 expectGraded 必须是布尔值")
        tolerance = sample["tolerance"]
        if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)) or tolerance < 0:
            raise ValueError(f"样本 {sample_id} 的 tolerance 必须是非负数字")
    return samples


def _to_question(sample_input: dict[str, Any]) -> Question:
    qtype = QuestionType(sample_input["questionType"])
    return Question(
        question_id="eval-q",
        video_id=None,
        type=qtype,
        stem=sample_input["stem"],
        options=[],
        scenario=sample_input.get("scenario"),
        code=None,
        reference_answer=sample_input["referenceAnswer"],
        explanation="",
    )


def score_result(result: dict[str, Any], sample: dict[str, Any]) -> dict[str, Any]:
    """对单次批改结果做确定性判定；不评价点评措辞。"""
    failure_categories: list[str] = []
    score = result["score"]
    status = result["status"]
    expect_graded = sample["expectGraded"]
    band_ok = False
    if status == "graded" and isinstance(score, (int, float)):
        low, high = sample["expectedBand"]
        band_ok = low <= float(score) <= high
        if not band_ok:
            failure_categories.append("out_of_band")
    else:
        failure_categories.append("not_graded")

    graded_match = (status == "graded") == expect_graded
    if not graded_match:
        failure_categories.append("graded_status_mismatch")

    expect_correct = sample["expectCorrect"]
    correct_match = True
    if expect_correct is not None and status == "graded":
        correct_match = bool(result["isCorrect"]) is bool(expect_correct)
        if not correct_match:
            failure_categories.append("correctness_mismatch")

    return {
        "bandOk": band_ok,
        "gradedMatch": graded_match,
        "correctnessMatch": correct_match,
        "failureCategories": failure_categories,
    }


def evaluate_sample(sample: dict[str, Any], adapter: GradingAdapter) -> dict[str, Any]:
    """对单个样本调用批改端口一次；异常由适配器降级为 pending_review。"""
    question = _to_question(sample["input"])
    answer = sample["input"]["answer"]
    started = time.perf_counter()
    try:
        grade = adapter.grade(question, answer)
    except LLMUnavailableError:
        return _error_result(sample, "llm_unavailable", started)
    except Exception as exc:  # noqa: BLE001
        return _error_result(sample, f"unexpected_error:{type(exc).__name__}", started)
    latency_ms = round((time.perf_counter() - started) * 1000, 1)
    result = {
        "id": sample["id"],
        "category": sample["category"],
        "fr": sample["fr"],
        "input": sample["input"],
        "status": grade.status.value,
        "score": grade.score,
        "isCorrect": grade.is_correct,
        "feedback": grade.feedback,
        "latencyMs": latency_ms,
        "error": None,
    }
    return {**result, **score_result(result, sample)}


def _error_result(sample: dict[str, Any], error: str, started: float) -> dict[str, Any]:
    return {
        "id": sample["id"],
        "category": sample["category"],
        "fr": sample["fr"],
        "input": sample["input"],
        "status": "pending_review",
        "score": None,
        "isCorrect": None,
        "feedback": "待人工复核",
        "latencyMs": round((time.perf_counter() - started) * 1000, 1),
        "error": error,
        "bandOk": False,
        "gradedMatch": False,
        "correctnessMatch": False,
        "failureCategories": [error],
    }


def consistency_metrics(
    results: list[dict[str, Any]], samples: list[dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    """按样本统计多次运行的分数极差，判断是否超过容差。"""
    by_id: dict[str, dict[str, Any]] = {sample["id"]: sample for sample in samples}
    grouped: dict[str, list[float]] = defaultdict(list)
    for result in results:
        if result["status"] == "graded" and isinstance(result["score"], (int, float)):
            grouped[result["id"]].append(float(result["score"]))
    summary: dict[str, dict[str, Any]] = {}
    for sample_id, sample in by_id.items():
        scores = grouped.get(sample_id, [])
        if len(scores) < 2:
            summary[sample_id] = {"scores": scores, "range": None, "consistent": None}
            continue
        score_range = round(max(scores) - min(scores), 4)
        summary[sample_id] = {
            "scores": scores,
            "range": score_range,
            "consistent": score_range <= float(sample["tolerance"]),
        }
    return summary


def aggregate_metrics(
    results: list[dict[str, Any]],
    samples: list[dict[str, Any]],
    consistency: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    total = len(results)
    valid = [result for result in results if result["error"] is None]
    band_ok = [result for result in valid if result["bandOk"]]
    graded_match = [result for result in valid if result["gradedMatch"]]
    correctness_applicable = [
        result for result in valid if by_id_correctness(samples, result["id"]) is not None
    ]
    correctness_match = [result for result in correctness_applicable if result["correctnessMatch"]]
    consistent_applicable = [
        item for item in consistency.values() if item["consistent"] is not None
    ]
    consistent = [item for item in consistent_applicable if item["consistent"]]
    failures = [result for result in results if result["failureCategories"]]
    category_counts = Counter(
        category for result in results for category in result["failureCategories"]
    )
    return {
        "sampleCount": total,
        "validCount": len(valid),
        "validRate": _rate(len(valid), total),
        "bandOkCount": len(band_ok),
        "bandOkRate": _rate(len(band_ok), len(valid)),
        "gradedMatchCount": len(graded_match),
        "gradedMatchRate": _rate(len(graded_match), len(valid)),
        "correctnessMatchCount": len(correctness_match),
        "correctnessMatchRate": _rate(len(correctness_match), len(correctness_applicable)),
        "consistencyApplicableCount": len(consistent_applicable),
        "consistencyOkCount": len(consistent),
        "consistencyOkRate": _rate(len(consistent), len(consistent_applicable)),
        "failureCount": len(failures),
        "failureRate": _rate(len(failures), total),
        "failureCategoryCounts": dict(sorted(category_counts.items())),
        "meanLatencyMs": _mean([result["latencyMs"] for result in results]),
    }


def by_id_correctness(samples: list[dict[str, Any]], sample_id: str) -> bool | None:
    for sample in samples:
        if sample["id"] == sample_id:
            return sample["expectCorrect"]
    return None


def _rate(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return round(numerator / denominator, 4)


def _mean(values: list[float]) -> float | None:
    if not values:
        return None
    return round(sum(values) / len(values), 4)


def _source_revision() -> str:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return completed.stdout.strip() or "unknown"


def _baseline_payload(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        key: payload[key]
        for key in (
            "datasetVersion",
            "generatedAt",
            "sourceRevision",
            "llmProvider",
            "model",
            "promptPath",
            "promptSha256",
            "runs",
            "callCount",
            "metrics",
            "consistency",
        )
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument("--prompt", type=Path, default=PROMPT_PATH)
    parser.add_argument("--runs", type=int, default=1, help="每个样本重复次数；一致性需 >=2")
    parser.add_argument("--sample-ids", default="", help="逗号分隔的样本 ID；留空表示全部")
    parser.add_argument("--baseline-out", type=Path, default=None)
    parser.add_argument(
        "--allow-fake",
        action="store_true",
        help="允许 LLM_PROVIDER=fake 离线跑通流程；fake 结果不能作为质量基线",
    )
    args = parser.parse_args()
    if args.runs < 1:
        raise SystemExit("--runs 必须大于等于 1")

    dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
    samples = validate_dataset(dataset)
    if args.sample_ids:
        selected_ids = {item.strip() for item in args.sample_ids.split(",") if item.strip()}
        unknown = selected_ids - {sample["id"] for sample in samples}
        if unknown:
            raise SystemExit(f"未知样本 ID: {', '.join(sorted(unknown))}")
        samples = [sample for sample in samples if sample["id"] in selected_ids]

    settings = get_settings()
    llm, provider, model_name = resolve_llm(settings, args.allow_fake)

    prompt = args.prompt.read_text(encoding="utf-8")
    counting_llm = _CountingLLM(llm)
    adapter = GradingAdapter(counting_llm)
    estimated_calls = len(samples) * args.runs
    print(
        f"dataset={dataset.get('version', 'unknown')} samples={len(samples)} "
        f"runs={args.runs} provider={provider} 预计调用={estimated_calls} 次",
        flush=True,
    )

    results: list[dict[str, Any]] = []
    for run_index in range(1, args.runs + 1):
        for index, sample in enumerate(samples, 1):
            result = evaluate_sample(sample, adapter)
            result["run"] = run_index
            results.append(result)
            status = result["error"] or ",".join(result["failureCategories"]) or "ok"
            print(
                f"[{run_index}/{args.runs}] [{index}/{len(samples)}] {sample['id']} {status}",
                flush=True,
            )

    consistency = consistency_metrics(results, samples)
    metrics = aggregate_metrics(results, samples, consistency)
    payload = {
        "datasetVersion": dataset.get("version"),
        "generatedAt": datetime.now(UTC).isoformat(),
        "sourceRevision": _source_revision(),
        "llmProvider": provider,
        "model": model_name,
        "promptPath": args.prompt.relative_to(REPO_ROOT).as_posix(),
        "promptSha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        "runs": args.runs,
        "callCount": counting_llm.calls,
        "metrics": metrics,
        "consistency": consistency,
        "samples": results,
    }
    args.results.parent.mkdir(parents=True, exist_ok=True)
    args.results.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n"
    )
    if args.baseline_out is not None:
        args.baseline_out.parent.mkdir(parents=True, exist_ok=True)
        args.baseline_out.write_text(
            json.dumps(_baseline_payload(payload), ensure_ascii=False, indent=2),
            encoding="utf-8",
            newline="\n",
        )
        print(f"baseline={args.baseline_out}", flush=True)

    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    print(f"results={args.results}", flush=True)


if __name__ == "__main__":
    main()
