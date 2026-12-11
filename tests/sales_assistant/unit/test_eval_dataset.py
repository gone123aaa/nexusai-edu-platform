import json
from pathlib import Path

from contexts.sales_assistant.domain.models import Intent

DATASET = (
    Path(__file__).resolve().parents[3]
    / "eval"
    / "datasets"
    / "sales_assistant"
    / "intent_v1.jsonl"
)


def _load() -> list[dict]:
    return [
        json.loads(line)
        for line in DATASET.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def test_dataset_covers_all_intents_with_unique_ids() -> None:
    samples = _load()

    assert len(samples) >= 15
    ids = [sample["id"] for sample in samples]
    assert len(set(ids)) == len(ids)
    assert {sample["expected"]["intent"] for sample in samples} == {
        intent.value for intent in Intent
    }


def test_dataset_samples_are_well_formed() -> None:
    for sample in _load():
        assert sample["message"].strip()
        assert sample["fr"].startswith("FR-")
        assert sample["acc"].startswith("ACC-")
        assert sample["expected"]["intent"] in {intent.value for intent in Intent}
        assert isinstance(sample.get("forbidden", []), list)
        assert isinstance(sample.get("state", {}), dict)
