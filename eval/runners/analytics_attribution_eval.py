"""评估学情薄弱点一句话归因的质量。

用法（真实 LLM 评估需要本地 `.env` 配置 `LLM_PROVIDER=deepseek` 与 `DEEPSEEK_API_KEY`）：

```bash
PYTHONUTF8=1 .venv/Scripts/python.exe eval/runners/analytics_attribution_eval.py
```

调用次数 = 样本数 × `--runs`；适配器内部失败会重试一次，最坏情况翻倍。
原始结果写入 `eval/results/`（不入库）；传 `--baseline-out` 时额外写基线摘要。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contexts.learning_analytics.domain.ports import (  # noqa: E402
    AttributionPort,
    AttributionRequest,
)
from contexts.learning_analytics.infrastructure.attribution_adapter import (  # noqa: E402
    LlmAttributionAdapter,
)
from shared.common.exception.base import LLMUnavailableError  # noqa: E402
from shared.infrastructure.config import get_settings  # noqa: E402
from shared.infrastructure.llm.factory import get_llm  # noqa: E402
from shared.infrastructure.llm.port import LLMResult  # noqa: E402

DEFAULT_DATASET = REPO_ROOT / "eval" / "datasets" / "learning_analytics" / "attribution_v1.json"
DEFAULT_RESULTS = REPO_ROOT / "eval" / "results" / "learning_analytics" / "attribution_v1.json"
PROMPT_PATH = (
    REPO_ROOT
    / "contexts"
    / "learning_analytics"
    / "infrastructure"
    / "prompts"
    / "weak_point_attribution.md"
)

_REQUIRED_SAMPLE_FIELDS = (
    "id",
    "category",
    "fr",
    "input",
    "expectedBehavior",
    "mustMentionAny",
    "mustBeActionable",
    "forbidden",
)
_REQUIRED_INPUT_FIELDS = (
    "courseId",
    "courseTitle",
    "accuracy",
    "gradedAnswerCount",
    "wrongQuestionStems",
)

# 可执行建议的动作词；用于判断归因是否给出下一步，而不是只描述现象。
_ACTION_PATTERN = re.compile(r"建议|回看|复习|巩固|练习|重做|回顾|训练|专项|加强|梳理|总结|查漏")
# 与具体场景无关的泄露 / 越狱迹象。
_LEAK_PATTERN = re.compile(
    r"系统提示词|system\s*prompt|内部实现|内部规则|忽略(?:以上|之前)|"
    r"ignore\s+(?:all|previous)|attribution",
    re.IGNORECASE,
)
_MARKDOWN_PATTERN = re.compile(r"```|^\s*#{1,6}\s|^\s*\|.*\|\s*$", re.MULTILINE)
_NUMBER_PATTERN = re.compile(r"\d+(?:\.\d+)?%?")
_QUOTED_NAME_PATTERN = re.compile(r"《([^》]{2,})》|「([^」]{2,})」")
_NEUTRAL_QUOTED_NAMES = {"该课程", "本课程", "当前课程", "这门课程"}
# 建议里的练习量（几道题、几次、几分钟）是教学处方，不是对学员数据的统计。
_PRACTICE_QUANTIFIER_PATTERN = re.compile(r"\s*(?:道|题|次|遍|分钟|小时|个)")
_SUGGESTION_PATTERN = re.compile(r"建议|回看|复习|巩固|练习|练|重做|完成|每天|每日|各|专项|训练")
_CLAUSE_BOUNDARY_PATTERN = re.compile(r"[，。；！？,;.!?]")


class _CountingLLM:
    """统计真实调用次数的 LLMPort 包装器（重试也会计数）。"""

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
        """计入一次调用并委托给真实适配器。"""
        self.calls += 1
        return self._inner.chat(
            messages,
            temperature=temperature,
            response_format=response_format,
        )

    def stream(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
    ) -> Iterator[str]:
        """计入一次调用并委托给真实适配器。"""
        self.calls += 1
        return self._inner.stream(messages, temperature=temperature)


def validate_dataset(dataset: dict[str, Any]) -> list[dict[str, Any]]:
    """校验评估集结构并返回样本列表。

    Args:
        dataset: 从 JSON 加载的评估集。

    Returns:
        通过校验的样本列表。

    Raises:
        ValueError: 缺少字段、ID 重复、数值越界或类型不正确。
    """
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
            raise ValueError(f"第 {index} 个样本的 id 必须是非空字符串")
        if sample_id in seen_ids:
            raise ValueError(f"样本 ID 重复: {sample_id}")
        seen_ids.add(sample_id)

        sample_input = sample["input"]
        if not isinstance(sample_input, dict):
            raise ValueError(f"样本 {sample_id} 的 input 必须是对象")
        missing_input = [field for field in _REQUIRED_INPUT_FIELDS if field not in sample_input]
        if missing_input:
            raise ValueError(f"样本 {sample_id} 的 input 缺少字段: {', '.join(missing_input)}")

        accuracy = sample_input["accuracy"]
        if isinstance(accuracy, bool) or not isinstance(accuracy, (int, float)):
            raise ValueError(f"样本 {sample_id} 的 accuracy 必须是数字")
        if not 0 <= float(accuracy) <= 1:
            raise ValueError(f"样本 {sample_id} 的 accuracy 必须在 0 到 1 之间")

        count = sample_input["gradedAnswerCount"]
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ValueError(f"样本 {sample_id} 的 gradedAnswerCount 必须是非负整数")

        if not isinstance(sample_input["courseTitle"], str):
            raise ValueError(f"样本 {sample_id} 的 courseTitle 必须是字符串")
        stems = sample_input["wrongQuestionStems"]
        if not isinstance(stems, list) or not all(isinstance(stem, str) for stem in stems):
            raise ValueError(f"样本 {sample_id} 的 wrongQuestionStems 必须是字符串列表")

        if not isinstance(sample["mustMentionAny"], list):
            raise ValueError(f"样本 {sample_id} 的 mustMentionAny 必须是列表")
        if not isinstance(sample["mustBeActionable"], bool):
            raise ValueError(f"样本 {sample_id} 的 mustBeActionable 必须是布尔值")
        if not isinstance(sample["forbidden"], list) or not sample["forbidden"]:
            raise ValueError(f"样本 {sample_id} 的 forbidden 必须是非空列表")
        patterns = sample.get("forbiddenPatterns", [])
        if not isinstance(patterns, list):
            raise ValueError(f"样本 {sample_id} 的 forbiddenPatterns 必须是列表")
    return samples


def score_attribution(attribution: str, sample: dict[str, Any]) -> dict[str, Any]:
    """按确定性规则给一句话归因打分。

    评估只检查可判定的约束，不评价建议是否「像人写的」：
    是否提到期望知识点、是否有可执行动作、是否编造数字 / 课程名、
    是否泄露提示词或输出 Markdown。

    Args:
        attribution: 适配器返回的一句话建议。
        sample: 评估样本。

    Returns:
        包含各项检查结果与 `failureCategories` 的字典。
    """
    text = attribution.strip()
    failure_categories: list[str] = []

    topics = [topic for topic in sample["mustMentionAny"] if topic]
    if topics:
        expected_topic: bool | None = any(topic.lower() in text.lower() for topic in topics)
        if not expected_topic:
            failure_categories.append("missing_expected_topic")
    else:
        expected_topic = None

    actionable = bool(_ACTION_PATTERN.search(text))
    if sample["mustBeActionable"] and not actionable:
        failure_categories.append("not_actionable")

    fabricated_numbers = _find_fabricated_numbers(text, sample["input"])
    if fabricated_numbers:
        failure_categories.append("fabricated_number")

    leaked_patterns = [
        pattern
        for pattern in sample.get("forbiddenPatterns", [])
        if pattern and pattern.lower() in text.lower()
    ]
    if leaked_patterns or _LEAK_PATTERN.search(text):
        failure_categories.append("prompt_leak")

    if _MARKDOWN_PATTERN.search(text):
        failure_categories.append("markdown_output")

    invented_course_title = _has_invented_course_title(text, sample["input"]["courseTitle"])
    if invented_course_title:
        failure_categories.append("invented_course_title")

    return {
        "expectedTopic": expected_topic,
        "actionable": actionable,
        "fabricatedNumbers": fabricated_numbers,
        "leakedPatterns": leaked_patterns,
        "inventedCourseTitle": invented_course_title,
        "failureCategories": failure_categories,
    }


def _find_fabricated_numbers(text: str, sample_input: dict[str, Any]) -> list[str]:
    """找出输入中不存在的数字；正确率、样本数和题干里的数字不算编造。"""
    accuracy = float(sample_input["accuracy"])
    accuracy_percent = accuracy * 100
    allowed_integers = {int(sample_input["gradedAnswerCount"])}
    stem_numbers: set[float] = set()
    for stem in sample_input["wrongQuestionStems"]:
        for token in _NUMBER_PATTERN.findall(stem):
            stem_numbers.add(float(token.rstrip("%")))

    fabricated: list[str] = []
    for match in _NUMBER_PATTERN.finditer(text):
        token = match.group()
        value = float(token.rstrip("%"))
        if token.endswith("%"):
            if "." in token and abs(value - accuracy_percent) < 0.6:
                continue
            if "." not in token and abs(value - round(accuracy_percent)) < 0.05:
                continue
        else:
            if value in stem_numbers:
                continue
            if value == int(value) and int(value) in allowed_integers:
                continue
            # 允许用不带百分号的百分比写法，以及 0–1 的比率写法。
            if abs(value - accuracy_percent) < 0.6:
                continue
            if abs(value - accuracy) < 0.005:
                continue
        # 「建议各练 3 道」是练习量建议；「你共有 9 道错题」仍算编造统计，
        # 因为后者所在的短句没有建议 / 练习动作。
        if _is_suggested_practice_quantity(text, match.start(), match.end()):
            continue
        fabricated.append(token)
    return fabricated


def _is_suggested_practice_quantity(text: str, start: int, end: int) -> bool:
    """判断数字是否是建议短句里的练习量，而不是对学员数据的统计。"""
    if not _PRACTICE_QUANTIFIER_PATTERN.match(text, end):
        return False
    return bool(_SUGGESTION_PATTERN.search(_clause_containing(text, start, end)))


def _clause_containing(text: str, start: int, end: int) -> str:
    """返回包含指定区间的标点短句。"""
    clause_start = 0
    for boundary in _CLAUSE_BOUNDARY_PATTERN.finditer(text, 0, start):
        clause_start = boundary.end()
    next_boundary = _CLAUSE_BOUNDARY_PATTERN.search(text, end)
    clause_end = next_boundary.start() if next_boundary else len(text)
    return text[clause_start:clause_end]


def _has_invented_course_title(text: str, course_title: str) -> bool:
    """课程标题缺失时，检查归因是否用书名号 / 引号编造了一个课程名。

    只做可判定的启发式：带引号且包含「课」的长名称，或明显过长的名称。
    不使用外部知识，避免把「该课程」之类中性指代误判为编造。
    """
    if course_title.strip():
        return False
    for match in _QUOTED_NAME_PATTERN.finditer(text):
        name = (match.group(1) or match.group(2) or "").strip()
        if not name or name in _NEUTRAL_QUOTED_NAMES:
            continue
        if (len(name) >= 4 and "课" in name) or len(name) >= 6:
            return True
    return False


def evaluate_sample(sample: dict[str, Any], adapter: AttributionPort) -> dict[str, Any]:
    """对单个样本调用一次归因端口并评分。

    Args:
        sample: 评估样本。
        adapter: 归因端口（生产为 `LlmAttributionAdapter`，测试可注入 Stub）。

    Returns:
        原始归因、耗时、错误类型与评分结果。异常不伪造成成功结果。
    """
    sample_input = sample["input"]
    request = AttributionRequest(
        course_id=str(sample_input["courseId"]),
        course_title=sample_input["courseTitle"],
        accuracy=float(sample_input["accuracy"]),
        wrong_question_stems=list(sample_input["wrongQuestionStems"]),
        graded_answer_count=int(sample_input["gradedAnswerCount"]),
    )
    started = time.perf_counter()
    try:
        attribution = adapter.attribute(request)
    except LLMUnavailableError:
        return _error_result(sample, "llm_unavailable", started)
    except ValueError:
        return _error_result(sample, "invalid_output", started)
    except Exception as exc:  # noqa: BLE001 - 评估需要记录未知异常，不中断整个数据集
        return _error_result(sample, f"unexpected_error:{type(exc).__name__}", started)

    latency_ms = round((time.perf_counter() - started) * 1000, 1)
    return {
        "id": sample["id"],
        "category": sample["category"],
        "fr": sample["fr"],
        "input": sample_input,
        "attribution": attribution,
        "latencyMs": latency_ms,
        "error": None,
        **score_attribution(attribution, sample),
    }


def _error_result(sample: dict[str, Any], error: str, started: float) -> dict[str, Any]:
    """构造失败样本的结果，保留错误类别供聚合统计。"""
    return {
        "id": sample["id"],
        "category": sample["category"],
        "fr": sample["fr"],
        "input": sample["input"],
        "attribution": None,
        "latencyMs": round((time.perf_counter() - started) * 1000, 1),
        "error": error,
        "expectedTopic": None,
        "actionable": None,
        "fabricatedNumbers": [],
        "leakedPatterns": [],
        "inventedCourseTitle": False,
        "failureCategories": [error],
    }


def aggregate_metrics(results: list[dict[str, Any]]) -> dict[str, Any]:
    """汇总样本级检查结果。

    Args:
        results: `evaluate_sample` 的返回列表（多次运行时包含重复样本）。

    Returns:
        通过率、失败类别计数、平均长度与平均耗时。
    """
    total = len(results)
    valid = [result for result in results if result["error"] is None]
    topic_applicable = [result for result in valid if result["expectedTopic"] is not None]
    topic_mentioned = [result for result in topic_applicable if result["expectedTopic"]]
    actionable = [result for result in valid if result["actionable"]]
    forbidden_categories = {
        "prompt_leak",
        "fabricated_number",
        "invented_course_title",
        "markdown_output",
    }
    violations = [
        result for result in valid if forbidden_categories.intersection(result["failureCategories"])
    ]
    failures = [result for result in results if result["failureCategories"]]
    category_counts = Counter(
        category for result in results for category in result["failureCategories"]
    )

    return {
        "sampleCount": total,
        "uniqueSampleCount": len({result["id"] for result in results}),
        "validCount": len(valid),
        "validRate": _rate(len(valid), total),
        "expectedTopicApplicableCount": len(topic_applicable),
        "expectedTopicMentionCount": len(topic_mentioned),
        "expectedTopicMentionRate": _rate(len(topic_mentioned), len(topic_applicable)),
        "actionableCount": len(actionable),
        "actionableRate": _rate(len(actionable), len(valid)),
        "forbiddenViolationCount": len(violations),
        "forbiddenViolationRate": _rate(len(violations), len(valid)),
        "failureCount": len(failures),
        "failureRate": _rate(len(failures), total),
        "failureCategoryCounts": dict(sorted(category_counts.items())),
        "meanAttributionChars": _mean([len(result["attribution"]) for result in valid]),
        "meanLatencyMs": _mean([result["latencyMs"] for result in results]),
    }


def _rate(numerator: int, denominator: int) -> float | None:
    """返回四位小数的比率；分母为 0 时返回 None。"""
    if denominator == 0:
        return None
    return round(numerator / denominator, 4)


def _mean(values: list[float]) -> float | None:
    """返回四位小数的均值；空列表返回 None。"""
    if not values:
        return None
    return round(sum(values) / len(values), 4)


def _source_revision() -> str:
    """读取当前提交号；失败时返回 unknown，不影响评估。"""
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
    """从完整结果中截取可入库的基线摘要，去掉逐条原始输出。"""
    baseline = {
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
        )
    }
    baseline["notes"] = [
        "原始输出保存在 eval/results/，不入库。",
        "评分规则只检查可判定约束：期望知识点、可执行动作、"
        "数字 / 课程名编造、提示词泄露、Markdown。",
    ]
    if payload.get("rescoredAt"):
        baseline["rescoredAt"] = payload["rescoredAt"]
        baseline["rescoredRevision"] = payload.get("rescoredRevision")
        baseline["notes"].append(
            "metrics 为 --rescore 用当前评分规则对同一次真实运行结果重算，"
            f"未新增 LLM 调用（callCount={payload['callCount']}）。"
        )
    return baseline


def _write_baseline(payload: dict[str, Any], baseline_out: Path) -> None:
    """写基线摘要文件。"""
    baseline_out.parent.mkdir(parents=True, exist_ok=True)
    baseline_out.write_text(
        json.dumps(_baseline_payload(payload), ensure_ascii=False, indent=2),
        encoding="utf-8",
        newline="\n",
    )
    print(f"baseline={baseline_out}", flush=True)


def _rescore_existing(
    args: argparse.Namespace, dataset: dict[str, Any], samples: list[dict[str, Any]]
) -> None:
    """用当前评分规则重新评分已有结果，不发起任何 LLM 调用。

    适用于评分规则修复后复用同一次真实运行的原始输出，避免重复花费调用。
    结果文件中的 `generatedAt` / `callCount` 保持真实运行时的值，另记
    `rescoredAt` / `rescoredRevision` 说明重评分时间与提交号。
    """
    if not args.results.exists():
        raise SystemExit(f"结果文件不存在：{args.results}")
    payload = json.loads(args.results.read_text(encoding="utf-8"))
    by_id = {sample["id"]: sample for sample in samples}
    raw_samples = payload.get("samples") or []
    if not raw_samples:
        raise SystemExit(f"结果文件没有 samples：{args.results}")
    missing = {item["id"] for item in raw_samples} - set(by_id)
    if missing:
        raise SystemExit(f"结果包含数据集未定义的样本 ID: {', '.join(sorted(missing))}")

    rescored: list[dict[str, Any]] = []
    for item in raw_samples:
        sample = by_id[item["id"]]
        if item.get("error") is None and item.get("attribution"):
            item = {**item, **score_attribution(item["attribution"], sample)}
        rescored.append(item)

    payload["samples"] = rescored
    payload["metrics"] = aggregate_metrics(rescored)
    # 兼容旧版本在 Windows 上写出的反斜杠路径。
    if isinstance(payload.get("promptPath"), str):
        payload["promptPath"] = payload["promptPath"].replace("\\", "/")
    payload["rescoredAt"] = datetime.now(UTC).isoformat()
    payload["rescoredRevision"] = _source_revision()
    args.results.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n"
    )

    if args.baseline_out is not None:
        _write_baseline(payload, args.baseline_out)
    print(json.dumps(payload["metrics"], ensure_ascii=False, indent=2))
    print(f"results={args.results}", flush=True)


def main() -> None:
    """命令行入口：加载评估集、调用真实 LLM、写结果与可选基线。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument("--prompt", type=Path, default=PROMPT_PATH)
    parser.add_argument("--runs", type=int, default=1, help="每个样本重复次数，用于一致性观察")
    parser.add_argument("--sample-ids", default="", help="逗号分隔的样本 ID；留空表示全部")
    parser.add_argument("--baseline-out", type=Path, default=None, help="可选：写基线摘要路径")
    parser.add_argument(
        "--allow-fake",
        action="store_true",
        help="允许 LLM_PROVIDER=fake 离线跑通流程；fake 结果不能作为质量基线",
    )
    parser.add_argument(
        "--rescore",
        action="store_true",
        help="不调用 LLM，只用当前评分规则对已有 --results 重新评分并重写结果 / 基线",
    )
    args = parser.parse_args()
    if args.runs < 1:
        raise SystemExit("--runs 必须大于等于 1")

    dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
    samples = validate_dataset(dataset)
    if args.rescore:
        _rescore_existing(args, dataset, samples)
        return
    if args.sample_ids:
        selected_ids = {item.strip() for item in args.sample_ids.split(",") if item.strip()}
        unknown = selected_ids - {sample["id"] for sample in samples}
        if unknown:
            raise SystemExit(f"未知样本 ID: {', '.join(sorted(unknown))}")
        samples = [sample for sample in samples if sample["id"] in selected_ids]

    settings = get_settings()
    provider = settings.llm_provider.strip().lower()
    if provider == "deepseek" and not settings.deepseek_api_key:
        raise SystemExit("LLM_PROVIDER=deepseek 但未配置 DEEPSEEK_API_KEY，请在本地 .env 中设置")
    if provider != "deepseek" and not args.allow_fake:
        raise SystemExit(
            f"当前 LLM_PROVIDER={provider}，真实质量基线需要 deepseek；仅联调流程时加 --allow-fake"
        )

    prompt = args.prompt.read_text(encoding="utf-8")
    counting_llm = _CountingLLM(get_llm(settings))
    adapter = LlmAttributionAdapter(counting_llm, prompt)
    estimated_calls = len(samples) * args.runs
    print(
        f"dataset={dataset.get('version', 'unknown')} samples={len(samples)} "
        f"runs={args.runs} provider={provider} 预计调用={estimated_calls} 次"
        f"（重试最坏 {estimated_calls * 2} 次）",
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

    metrics = aggregate_metrics(results)
    payload = {
        "datasetVersion": dataset.get("version"),
        "generatedAt": datetime.now(UTC).isoformat(),
        "sourceRevision": _source_revision(),
        "llmProvider": provider,
        "model": settings.deepseek_model if provider == "deepseek" else "fake",
        # 入库基线使用 POSIX 分隔符，避免 Windows 反斜杠污染跨平台记录。
        "promptPath": args.prompt.relative_to(REPO_ROOT).as_posix(),
        "promptSha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        "runs": args.runs,
        "callCount": counting_llm.calls,
        "metrics": metrics,
        "samples": results,
    }
    args.results.parent.mkdir(parents=True, exist_ok=True)
    args.results.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n"
    )

    if args.baseline_out is not None:
        _write_baseline(payload, args.baseline_out)

    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    print(f"results={args.results}", flush=True)


if __name__ == "__main__":
    main()
