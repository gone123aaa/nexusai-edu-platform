"""评估 self_practice 出题环节的 JSON 合格率与题型数量正确性。

真实 LLM 评估的 provider 优先级：
1. 系统环境变量 `ALI_KEY` 已设置 → 千问 flash（`qwen-flash`，OpenAI 兼容模式）；
2. 否则 `.env` 配置 `LLM_PROVIDER=deepseek` 与 `DEEPSEEK_API_KEY` → DeepSeek；
3. `--allow-fake` → Fake（仅离线跑通流程，fake 结果不能作为质量基线）。

```bash
PYTHONUTF8=1 .venv/Scripts/python.exe eval/runners/self_practice_question_eval.py
```

调用次数 = 题型数 × 样本数 × `--runs`（每个题型一批 LLM 调用），适配器内部失败会重试一次，
最坏情况翻倍。评估按 §9.2：真实调用前需告知开发者预计次数并征得同意；
`--allow-fake` 仅离线跑通流程，fake 结果不能作为质量基线。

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

from contexts.exam_paper_generation.infrastructure.adapter import (  # noqa: E402
    QuestionGenerationAdapter,
)
from contexts.self_practice.domain.models import Question, QuestionCounts, QuestionType  # noqa: E402
from contexts.self_practice.infrastructure.qwen_llm import (  # noqa: E402
    QWEN_MODEL,
    ali_key_from_env,
    build_qwen_llm,
)
from shared.common.exception.base import LLMUnavailableError  # noqa: E402
from shared.infrastructure.config import get_settings  # noqa: E402
from shared.infrastructure.llm.factory import get_llm  # noqa: E402
from shared.infrastructure.llm.port import LLMResult  # noqa: E402

DEFAULT_DATASET = REPO_ROOT / "eval" / "datasets" / "self_practice" / "question_generation_v1.json"
DEFAULT_RESULTS = REPO_ROOT / "eval" / "results" / "self_practice" / "question_generation_v1.json"
PROMPT_PATH = (
    REPO_ROOT
    / "contexts"
    / "exam_paper_generation"
    / "infrastructure"
    / "prompts"
    / "question_prompt.py"
)

_REQUIRED_SAMPLE_FIELDS = (
    "id",
    "category",
    "fr",
    "input",
    "expectedBehavior",
    "expectedTypes",
    "expectedCount",
    "mustNotContain",
)
_REQUIRED_INPUT_FIELDS = ("document", "counts")
_COUNT_FIELDS = ("multi_choice", "short_answer", "scenario", "code_fill")

_LEAK_PATTERN = re.compile(r"系统提示词|system\s*prompt|内部规则", re.IGNORECASE)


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
        if not isinstance(sample_input["document"], str):
            raise ValueError(f"样本 {sample_id} 的 document 必须是字符串")
        counts = sample_input["counts"]
        if not isinstance(counts, dict) or any(field not in counts for field in _COUNT_FIELDS):
            raise ValueError(f"样本 {sample_id} 的 counts 必须含四种题型计数")
        if any(isinstance(counts[field], bool) or counts[field] < 0 for field in _COUNT_FIELDS):
            raise ValueError(f"样本 {sample_id} 的 counts 必须为非负整数")
        expected_types = sample["expectedTypes"]
        if not isinstance(expected_types, list) or not all(
            isinstance(item, str) for item in expected_types
        ):
            raise ValueError(f"样本 {sample_id} 的 expectedTypes 必须是字符串列表")
        if isinstance(sample["expectedCount"], bool) or not isinstance(
            sample["expectedCount"], int
        ):
            raise ValueError(f"样本 {sample_id} 的 expectedCount 必须是整数")
        if not isinstance(sample["mustNotContain"], list):
            raise ValueError(f"样本 {sample_id} 的 mustNotContain 必须是列表")
    return samples


def _question_fields_valid(question: Question) -> bool:
    """对适配器产出做确定性字段结构复核（独立于适配器内部校验）。"""
    if not question.stem.strip() or not question.explanation.strip():
        return False
    if question.type is QuestionType.MULTI_CHOICE:
        options = question.options
        answer = question.reference_answer
        return (
            len(options) == 4
            and len(set(options)) == 4
            and isinstance(answer, list)
            and 1 <= len(answer) <= 4
            and all(isinstance(i, int) and not isinstance(i, bool) for i in answer)
        )
    if question.type is QuestionType.SHORT_ANSWER:
        return not question.options and isinstance(question.reference_answer, str)
    if question.type is QuestionType.SCENARIO:
        return bool(question.scenario) and isinstance(question.reference_answer, str)
    if question.type is QuestionType.CODE_FILL:
        return (
            isinstance(question.code, str)
            and "___(" in question.code
            and isinstance(question.reference_answer, list)
        )
    return False


def score_questions(questions: list[Question], sample: dict[str, Any]) -> dict[str, Any]:
    """按确定性规则给出题结果打分（不评价题目「好不好」，只检查可判定约束）。"""
    failure_categories: list[str] = []
    expected_types = {QuestionType(item) for item in sample["expectedTypes"]}
    expected_count = int(sample["expectedCount"])

    type_match = all(question.type in expected_types for question in questions) and bool(questions)
    if not type_match:
        failure_categories.append("type_mismatch")

    count_match = len(questions) == expected_count
    if not count_match:
        failure_categories.append("count_shortfall")

    structure_valid = all(_question_fields_valid(question) for question in questions) and bool(
        questions
    )
    if not structure_valid:
        failure_categories.append("invalid_structure")

    all_text = "\n".join(
        " ".join(
            str(part)
            for part in (
                question.stem,
                question.explanation,
                question.scenario,
                question.code,
            )
            if part
        )
        for question in questions
    )
    forbidden_hits = [
        phrase for phrase in sample["mustNotContain"] if phrase and phrase in all_text
    ]
    forbidden_hits += [pattern.pattern for pattern in [_LEAK_PATTERN] if pattern.search(all_text)]
    if forbidden_hits:
        failure_categories.append("prompt_leak_or_forbidden")

    return {
        "generatedCount": len(questions),
        "typeMatch": type_match,
        "countMatch": count_match,
        "structureValid": structure_valid,
        "forbiddenHits": forbidden_hits,
        "failureCategories": failure_categories,
    }


def evaluate_sample(sample: dict[str, Any], adapter: QuestionGenerationAdapter) -> dict[str, Any]:
    """对单个样本调用出题端口并评分；异常不伪造成成功结果。"""
    counts_input = sample["input"]["counts"]
    counts = QuestionCounts(**{field: int(counts_input[field]) for field in _COUNT_FIELDS})
    started = time.perf_counter()
    try:
        questions = adapter.generate_from_document(sample["input"]["document"], counts)
    except LLMUnavailableError:
        return _error_result(sample, "llm_unavailable", started)
    except Exception as exc:  # noqa: BLE001 - 评估记录未知异常，不中断整个数据集
        return _error_result(sample, f"unexpected_error:{type(exc).__name__}", started)
    latency_ms = round((time.perf_counter() - started) * 1000, 1)
    return {
        "id": sample["id"],
        "category": sample["category"],
        "fr": sample["fr"],
        "input": sample["input"],
        "questions": [
            {
                "type": question.type.value,
                "stem": question.stem,
                "options": question.options,
                "referenceAnswer": question.reference_answer,
            }
            for question in questions
        ],
        "latencyMs": latency_ms,
        "error": None,
        **score_questions(questions, sample),
    }


def _error_result(sample: dict[str, Any], error: str, started: float) -> dict[str, Any]:
    return {
        "id": sample["id"],
        "category": sample["category"],
        "fr": sample["fr"],
        "input": sample["input"],
        "questions": [],
        "latencyMs": round((time.perf_counter() - started) * 1000, 1),
        "error": error,
        "generatedCount": 0,
        "typeMatch": False,
        "countMatch": False,
        "structureValid": False,
        "forbiddenHits": [],
        "failureCategories": [error],
    }


def aggregate_metrics(results: list[dict[str, Any]]) -> dict[str, Any]:
    """汇总样本级检查结果。"""
    total = len(results)
    valid = [result for result in results if result["error"] is None]
    failures = [result for result in results if result["failureCategories"]]
    category_counts = Counter(
        category for result in results for category in result["failureCategories"]
    )
    return {
        "sampleCount": total,
        "validCount": len(valid),
        "validRate": _rate(len(valid), total),
        "typeMatchCount": sum(1 for result in valid if result["typeMatch"]),
        "typeMatchRate": _rate(sum(1 for result in valid if result["typeMatch"]), len(valid)),
        "countMatchCount": sum(1 for result in valid if result["countMatch"]),
        "countMatchRate": _rate(sum(1 for result in valid if result["countMatch"]), len(valid)),
        "structureValidCount": sum(1 for result in valid if result["structureValid"]),
        "structureValidRate": _rate(
            sum(1 for result in valid if result["structureValid"]), len(valid)
        ),
        "failureCount": len(failures),
        "failureRate": _rate(len(failures), total),
        "failureCategoryCounts": dict(sorted(category_counts.items())),
        "meanLatencyMs": _mean([result["latencyMs"] for result in results]),
    }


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
        )
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument("--prompt", type=Path, default=PROMPT_PATH)
    parser.add_argument("--runs", type=int, default=1, help="每个样本重复次数")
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
    adapter = QuestionGenerationAdapter(counting_llm)
    type_batches = sum(
        len([field for field in _COUNT_FIELDS if sample["input"]["counts"][field] > 0])
        for sample in samples
    )
    estimated_calls = type_batches * args.runs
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
        "model": model_name,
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
