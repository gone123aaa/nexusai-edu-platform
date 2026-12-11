"""Offline evaluation runner for marketing intent classification (AGENTS.md §9.2).

Usage:
    .venv\\Scripts\\python.exe eval/runners/sales_assistant_intent_eval.py --limit 5
    .venv\\Scripts\\python.exe eval/runners/sales_assistant_intent_eval.py --save-baseline
    .venv\\Scripts\\python.exe eval/runners/sales_assistant_intent_eval.py \\
        --from-results eval/results/sales_assistant/intent_v1_xxx.json

`--from-results` re-scores a saved run (no LLM calls), useful when the metric
definition changes (e.g. adding the expected-next-action dimension).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contexts.sales_assistant.domain.models import (  # noqa: E402
    ConversationState,
    DirectionStep,
    Intent,
    IntentDecision,
)
from contexts.sales_assistant.domain.rules import (  # noqa: E402
    apply_hints,
    detect_contacts,
    next_step,
    selection_for,
    validate_contact,
)
from contexts.sales_assistant.infrastructure.intent_classifier import (  # noqa: E402
    LlmIntentClassifier,
)
from contexts.sales_assistant.infrastructure.subject_tree import (  # noqa: E402
    JsonSubjectTreeLoader,
)
from shared.infrastructure.config import get_settings  # noqa: E402
from shared.infrastructure.llm.factory import get_llm  # noqa: E402

DEFAULT_DATASET = REPO_ROOT / "eval" / "datasets" / "sales_assistant" / "intent_v2.jsonl"
INTENT_PROMPT = (
    REPO_ROOT / "contexts" / "sales_assistant" / "infrastructure" / "prompts" / "intent.md"
)


class CountingLLM:
    """Wrap LLMPort and count chat calls so the runner can report usage."""

    def __init__(self, inner: Any) -> None:
        self._inner = inner
        self.calls = 0

    def chat(self, messages, *, temperature=None, response_format=None):
        self.calls += 1
        return self._inner.chat(
            messages,
            temperature=temperature,
            response_format=response_format,
        )

    def stream(self, messages, *, temperature=None):
        self.calls += 1
        yield from self._inner.stream(messages, temperature=temperature)


def load_samples(path: Path) -> list[dict[str, Any]]:
    samples: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        sample = json.loads(line)
        for field in ("id", "fr", "acc", "message", "expected"):
            if field not in sample:
                raise ValueError(f"{path}:{line_number} 缺少字段 {field}")
        samples.append(sample)
    if not samples:
        raise ValueError(f"{path} 没有样本")
    return samples


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate marketing intent classification.")
    parser.add_argument("--dataset", default=str(DEFAULT_DATASET))
    parser.add_argument("--limit", type=int, default=0, help="只跑前 N 条（0 = 全部）")
    parser.add_argument("--out", default="", help="结果 JSON 路径（默认 eval/results/...）")
    parser.add_argument(
        "--from-results",
        default="",
        help="从已保存的结果 JSON 重新计算指标（不调用 LLM）",
    )
    parser.add_argument(
        "--save-baseline",
        action="store_true",
        help="写入 eval/baselines/sales_assistant/（fake / from-results 时拒绝）",
    )
    args = parser.parse_args()

    settings = get_settings()
    provider = settings.llm_provider.strip().lower()
    dataset_path = Path(args.dataset).resolve()
    samples = load_samples(dataset_path)
    if args.limit > 0:
        samples = samples[: args.limit]
    tree_port = JsonSubjectTreeLoader()
    tree = tree_port.load()

    if args.from_results:
        return _run_from_results(args, dataset_path, samples, tree)

    llm = CountingLLM(get_llm(settings))
    classifier = LlmIntentClassifier(llm, tree_port=tree_port)
    results: list[dict[str, Any]] = []

    for sample in samples:
        decision = classifier.classify(sample["message"], _sample_state(sample))
        record = _evaluate(sample, decision, tree)
        results.append(record)
        _print_record(record)

    summary = _summary(
        dataset_path=dataset_path,
        results=results,
        mode="live",
        provider=provider,
        model=settings.deepseek_model if provider == "deepseek" else "fake",
        llm_calls=llm.calls,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if provider == "fake":
        print("WARNING: LLM_PROVIDER=fake，结果只验证 runner 机制，不代表意图识别质量。")

    out_path = Path(args.out) if args.out else _default_out_path(dataset_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps({"summary": summary, "results": results}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"raw results -> {out_path}")

    if args.save_baseline:
        if provider == "fake":
            print("拒绝写 baseline：fake LLM 的结果不能作为质量基线。")
            return 2
        _save_baseline(dataset_path, summary)
    return 0


def _run_from_results(
    args: argparse.Namespace,
    dataset_path: Path,
    samples: list[dict[str, Any]],
    tree,
) -> int:
    if args.save_baseline:
        print("拒绝写 baseline：--from-results 不产生新的模型输出，不能覆盖基线。")
        return 2
    payload = json.loads(Path(args.from_results).read_text(encoding="utf-8"))
    saved_results = payload.get("results")
    if not isinstance(saved_results, list):
        raise ValueError("--from-results 文件缺少 results 数组")
    by_id = {str(item.get("id")): item for item in saved_results if isinstance(item, dict)}

    results: list[dict[str, Any]] = []
    for sample in samples:
        saved = by_id.get(sample["id"])
        if saved is None:
            raise ValueError(f"结果文件里没有样本 {sample['id']}")
        decision = IntentDecision(
            intent=Intent(saved["actualIntent"]),
            parent_hint=saved.get("parentHint"),
            child_hint=saved.get("childHint"),
        )
        record = _evaluate(sample, decision, tree)
        results.append(record)
        _print_record(record)

    saved_summary = payload.get("summary") or {}
    summary = _summary(
        dataset_path=dataset_path,
        results=results,
        mode="from-results",
        provider=str(saved_summary.get("provider") or "unknown"),
        model=str(saved_summary.get("model") or "unknown"),
        llm_calls=0,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    out_path = Path(args.out) if args.out else _default_out_path(dataset_path, suffix="action")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps({"summary": summary, "results": results}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"rescored results -> {out_path}")
    return 0


def _evaluate(sample: dict[str, Any], decision: IntentDecision, tree) -> dict[str, Any]:
    expected = sample["expected"]
    expected_intent = Intent(expected["intent"])
    expected_action = expected.get("action")
    actual_action = _derive_action(decision, _sample_state(sample), sample["message"], tree)

    intent_matches = decision.intent is expected_intent
    action_matches = actual_action == expected_action if expected_action else None

    strict = bool(expected.get("strictHints"))
    hint_matches: bool | None = None
    if strict:
        hint_matches = _norm(decision.parent_hint) == _norm(expected.get("parentHint")) and _norm(
            decision.child_hint
        ) == _norm(expected.get("childHint"))

    passed = intent_matches and (action_matches is not False) and (hint_matches is not False)
    return {
        "id": sample["id"],
        "fr": sample["fr"],
        "acc": sample["acc"],
        "expectedIntent": expected_intent.value,
        "actualIntent": decision.intent.value,
        "expectedAction": expected_action,
        "actualAction": actual_action,
        "parentHint": decision.parent_hint,
        "childHint": decision.child_hint,
        "intentOk": intent_matches,
        "actionOk": action_matches,
        "strictHints": strict,
        "hintOk": hint_matches,
        "passed": passed,
    }


def _derive_action(decision: IntentDecision, state: ConversationState, message: str, tree) -> str:
    if decision.intent in (Intent.ENROLLMENT_FAQ, Intent.STUDY_FAQ):
        return "faq_answer"
    if decision.intent is Intent.LEAD_CAPTURE:
        contacts = [
            contact
            for contact in detect_contacts(message)
            if validate_contact(contact.contact_type, contact.contact_value)
        ]
        return "lead_capture" if contacts else "lead_ask"

    routed_state = apply_hints(tree, state, decision.parent_hint, decision.child_hint)
    intent = decision.intent
    if intent is Intent.DIRECTION_GUIDE and next_step(routed_state) is DirectionStep.READY:
        intent = Intent.COURSE_INTRO
    if intent is Intent.COURSE_INTRO:
        return "courses" if selection_for(tree, routed_state) else _ask_step(routed_state)
    return _ask_step(routed_state)


def _ask_step(state: ConversationState) -> str:
    return "ask_parent" if next_step(state) is DirectionStep.ASK_PARENT else "ask_child"


def _summary(
    *,
    dataset_path: Path,
    results: list[dict[str, Any]],
    mode: str,
    provider: str,
    model: str,
    llm_calls: int,
) -> dict[str, Any]:
    samples = len(results)
    intent_ok = sum(1 for record in results if record["intentOk"])
    action_records = [record for record in results if record["actionOk"] is not None]
    action_ok = sum(1 for record in action_records if record["actionOk"])
    strict_records = [record for record in results if record["strictHints"]]
    strict_ok = sum(1 for record in strict_records if record["hintOk"])
    return {
        "mode": mode,
        "dataset": dataset_path.name,
        "samples": samples,
        "intentCorrect": intent_ok,
        "intentAccuracy": round(intent_ok / samples, 4) if samples else 0.0,
        "actionCorrect": action_ok,
        "actionAccuracy": round(action_ok / len(action_records), 4) if action_records else None,
        "strictHintSamples": len(strict_records),
        "strictHintAccuracy": round(strict_ok / len(strict_records), 4) if strict_records else None,
        "llmCalls": llm_calls,
        "provider": provider,
        "model": model,
        "promptSha256": _sha256(INTENT_PROMPT),
        "datasetId": _sha256(dataset_path),
        "commit": _git_commit(),
        "failures": [record for record in results if not record["passed"]],
    }


def _print_record(record: dict[str, Any]) -> None:
    print(
        f"{'PASS' if record['passed'] else 'FAIL'} {record['id']}: "
        f"intent={record['actualIntent']} action={record['actualAction']} "
        f"(expected {record['expectedIntent']} / {record['expectedAction']})"
    )


def _sample_state(sample: dict[str, Any]) -> ConversationState:
    state = sample.get("state") or {}
    return ConversationState(
        conversation_id=f"eval-{sample['id']}",
        parent_id=state.get("parentId"),
        child_id=state.get("childId"),
    )


def _norm(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None


def _save_baseline(dataset_path: Path, summary: dict[str, Any]) -> None:
    baseline_path = (
        REPO_ROOT / "eval" / "baselines" / "sales_assistant" / f"{dataset_path.stem}.json"
    )
    baseline_path.parent.mkdir(parents=True, exist_ok=True)
    baseline_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"baseline -> {baseline_path}")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def _git_commit() -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return result.stdout.strip()


def _default_out_path(dataset_path: Path, *, suffix: str = "") -> Path:
    stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    name = f"{dataset_path.stem}_{stamp}"
    if suffix:
        name = f"{name}_{suffix}"
    return REPO_ROOT / "eval" / "results" / "sales_assistant" / f"{name}.json"


if __name__ == "__main__":
    raise SystemExit(main())
