"""Multi-turn follow-up evaluation runner for the sales assistant (D-33/D-34).

Each scenario replays a sequence of user turns against the real classifier while
keeping short-term memory in a local ConversationState. Course cards used in the
simulated turns come from the dataset (they stand in for a previous real catalog
response); no external course API is called here.

Usage:
    .venv\\Scripts\\python.exe eval/runners/sales_assistant_multi_turn_eval.py --limit 1
    .venv\\Scripts\\python.exe eval/runners/sales_assistant_multi_turn_eval.py --save-baseline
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
    CourseCard,
    DirectionStep,
    Intent,
    IntentDecision,
)
from contexts.sales_assistant.domain.rules import (  # noqa: E402
    apply_hints,
    detect_contacts,
    next_step,
    remember_assistant_message,
    remember_courses,
    remember_user_message,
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

DEFAULT_DATASET = REPO_ROOT / "eval" / "datasets" / "sales_assistant" / "multi_turn_v1.jsonl"
INTENT_PROMPT = (
    REPO_ROOT / "contexts" / "sales_assistant" / "infrastructure" / "prompts" / "intent.md"
)


class CountingLLM:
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


def load_scenarios(path: Path) -> list[dict[str, Any]]:
    scenarios = [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    if not scenarios:
        raise ValueError(f"{path} 没有样本")
    for scenario in scenarios:
        if not scenario.get("turns"):
            raise ValueError(f"scenario {scenario.get('id')} 缺少 turns")
    return scenarios


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate multi-turn follow-up behaviour.")
    parser.add_argument("--dataset", default=str(DEFAULT_DATASET))
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--out", default="")
    parser.add_argument("--save-baseline", action="store_true")
    args = parser.parse_args()

    settings = get_settings()
    provider = settings.llm_provider.strip().lower()
    dataset_path = Path(args.dataset).resolve()
    scenarios = load_scenarios(dataset_path)
    if args.limit > 0:
        scenarios = scenarios[: args.limit]
    tree_port = JsonSubjectTreeLoader()
    tree = tree_port.load()
    llm = CountingLLM(get_llm(settings))
    classifier = LlmIntentClassifier(llm, tree_port=tree_port)

    results: list[dict[str, Any]] = []
    for scenario in scenarios:
        state = ConversationState(conversation_id=f"eval-{scenario['id']}")
        for turn_index, turn in enumerate(scenario["turns"], start=1):
            decision = classifier.classify(turn["message"], state)
            record = _evaluate_turn(scenario, turn, turn_index, decision, state, tree)
            results.append(record)
            _print_record(record)
            state = _advance_state(state, turn, decision, tree)

    summary = _summary(dataset_path, results, provider, settings.deepseek_model, llm.calls)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if provider == "fake":
        print("WARNING: LLM_PROVIDER=fake，结果只验证 runner 机制，不代表多轮质量。")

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
        baseline = (
            REPO_ROOT / "eval" / "baselines" / "sales_assistant" / f"{dataset_path.stem}.json"
        )
        baseline.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"baseline -> {baseline}")
    return 0


def _evaluate_turn(
    scenario: dict[str, Any],
    turn: dict[str, Any],
    turn_index: int,
    decision: IntentDecision,
    state: ConversationState,
    tree,
) -> dict[str, Any]:
    expected_intent = Intent(turn["expectedIntent"])
    expected_action = turn.get("expectedAction")
    actual_action = _derive_action(decision, state, turn["message"], tree)
    intent_ok = decision.intent is expected_intent
    action_ok = actual_action == expected_action
    expected_query_part = turn.get("expectedQueryContains")
    query_ok = (
        bool(decision.rewritten_query and expected_query_part in decision.rewritten_query)
        if expected_query_part
        else None
    )
    passed = intent_ok and action_ok and (query_ok is not False)
    return {
        "scenario": scenario["id"],
        "turn": turn_index,
        "message": turn["message"],
        "expectedIntent": expected_intent.value,
        "actualIntent": decision.intent.value,
        "expectedAction": expected_action,
        "actualAction": actual_action,
        "expectedQueryContains": expected_query_part,
        "rewrittenQuery": decision.rewritten_query,
        "intentOk": intent_ok,
        "actionOk": action_ok,
        "queryOk": query_ok,
        "passed": passed,
    }


def _advance_state(state: ConversationState, turn: dict[str, Any], decision: IntentDecision, tree):
    state = remember_user_message(state, turn["message"])
    state = apply_hints(tree, state, decision.parent_hint, decision.child_hint)
    if turn.get("assistantText"):
        state = remember_assistant_message(state, turn["assistantText"])
    courses = tuple(
        CourseCard(
            course_id=str(item["courseId"]),
            title=str(item["title"]),
            duration_minutes=int(item.get("durationMinutes") or 0),
            description=str(item.get("description") or ""),
        )
        for item in turn.get("courses") or []
    )
    if courses:
        state = remember_courses(state, courses)
    return state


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
    dataset_path: Path,
    results: list[dict[str, Any]],
    provider: str,
    model: str,
    llm_calls: int,
) -> dict[str, Any]:
    intent_ok = sum(1 for record in results if record["intentOk"])
    action_ok = sum(1 for record in results if record["actionOk"])
    query_records = [record for record in results if record["queryOk"] is not None]
    query_ok = sum(1 for record in query_records if record["queryOk"])
    return {
        "mode": "live",
        "dataset": dataset_path.name,
        "scenarios": len({record["scenario"] for record in results}),
        "turns": len(results),
        "intentCorrect": intent_ok,
        "intentAccuracy": round(intent_ok / len(results), 4) if results else 0.0,
        "actionCorrect": action_ok,
        "actionAccuracy": round(action_ok / len(results), 4) if results else 0.0,
        "queryChecked": len(query_records),
        "queryCorrect": query_ok,
        "queryAccuracy": round(query_ok / len(query_records), 4) if query_records else None,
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
        f"{'PASS' if record['passed'] else 'FAIL'} {record['scenario']}#{record['turn']}: "
        f"intent={record['actualIntent']} action={record['actualAction']} "
        f"query={record['rewrittenQuery']!r}"
    )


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


def _default_out_path(dataset_path: Path) -> Path:
    stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    return REPO_ROOT / "eval" / "results" / "sales_assistant" / f"{dataset_path.stem}_{stamp}.json"


if __name__ == "__main__":
    raise SystemExit(main())
