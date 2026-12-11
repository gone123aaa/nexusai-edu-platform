"""Offline evaluation runner for marketing intent classification (AGENTS.md §9.2).

Usage:
    .venv\\Scripts\\python.exe eval/runners/sales_assistant_intent_eval.py --limit 5
    .venv\\Scripts\\python.exe eval/runners/sales_assistant_intent_eval.py --save-baseline

Real LLM calls require LLM_PROVIDER=deepseek + DEEPSEEK_API_KEY in the local .env;
report the expected call count to the developer before running a real evaluation.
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

from contexts.sales_assistant.domain.models import ConversationState, Intent  # noqa: E402
from contexts.sales_assistant.infrastructure.intent_classifier import (  # noqa: E402
    LlmIntentClassifier,
)
from shared.infrastructure.config import get_settings  # noqa: E402
from shared.infrastructure.llm.factory import get_llm  # noqa: E402

DEFAULT_DATASET = REPO_ROOT / "eval" / "datasets" / "sales_assistant" / "intent_v1.jsonl"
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
        "--save-baseline",
        action="store_true",
        help="写入 eval/baselines/sales_assistant/（fake LLM 时拒绝）",
    )
    args = parser.parse_args()

    settings = get_settings()
    provider = settings.llm_provider.strip().lower()
    dataset_path = Path(args.dataset).resolve()
    samples = load_samples(dataset_path)
    if args.limit > 0:
        samples = samples[: args.limit]

    llm = CountingLLM(get_llm(settings))
    classifier = LlmIntentClassifier(llm)

    results: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    intent_ok = 0
    strict_total = 0
    strict_ok = 0

    for sample in samples:
        state = sample.get("state") or {}
        decision = classifier.classify(
            sample["message"],
            ConversationState(
                conversation_id=f"eval-{sample['id']}",
                parent_id=state.get("parentId"),
                child_id=state.get("childId"),
            ),
        )
        expected = sample["expected"]
        expected_intent = Intent(expected["intent"])
        intent_matches = decision.intent is expected_intent
        if intent_matches:
            intent_ok += 1

        strict = bool(expected.get("strictHints"))
        hint_matches: bool | None = None
        if strict:
            strict_total += 1
            hint_matches = _norm(decision.parent_hint) == _norm(
                expected.get("parentHint")
            ) and _norm(decision.child_hint) == _norm(expected.get("childHint"))
            if hint_matches:
                strict_ok += 1

        record = {
            "id": sample["id"],
            "fr": sample["fr"],
            "acc": sample["acc"],
            "expectedIntent": expected_intent.value,
            "actualIntent": decision.intent.value,
            "parentHint": decision.parent_hint,
            "childHint": decision.child_hint,
            "intentOk": intent_matches,
            "strictHints": strict,
            "hintOk": hint_matches,
        }
        results.append(record)
        passed = intent_matches and (hint_matches is not False)
        if not passed:
            failures.append(record)
        print(
            f"{'PASS' if passed else 'FAIL'} {sample['id']}: "
            f"expected={expected_intent.value} actual={decision.intent.value}"
        )

    summary = {
        "dataset": dataset_path.name,
        "samples": len(samples),
        "intentCorrect": intent_ok,
        "intentAccuracy": round(intent_ok / len(samples), 4),
        "strictHintSamples": strict_total,
        "strictHintAccuracy": round(strict_ok / strict_total, 4) if strict_total else None,
        "llmCalls": llm.calls,
        "provider": provider,
        "model": settings.deepseek_model if provider == "deepseek" else "fake",
        "promptSha256": _sha256(INTENT_PROMPT),
        "datasetId": _sha256(dataset_path),
        "commit": _git_commit(),
        "failures": failures,
    }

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
        baseline_path = (
            REPO_ROOT / "eval" / "baselines" / "sales_assistant" / f"{dataset_path.stem}.json"
        )
        baseline_path.parent.mkdir(parents=True, exist_ok=True)
        baseline_path.write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"baseline -> {baseline_path}")
    return 0


def _norm(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None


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
