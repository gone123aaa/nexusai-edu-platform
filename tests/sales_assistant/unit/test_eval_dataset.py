import json
from pathlib import Path

import pytest

from contexts.sales_assistant.domain.models import Intent

DATASET_DIR = Path(__file__).resolve().parents[3] / "eval" / "datasets" / "sales_assistant"
DATASETS = [DATASET_DIR / "intent_v1.jsonl", DATASET_DIR / "intent_v2.jsonl"]

ALLOWED_ACTIONS = {
    "ask_parent",
    "ask_child",
    "courses",
    "faq_answer",
    "lead_ask",
    "lead_capture",
}


def _load(path: Path) -> list[dict]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


@pytest.mark.parametrize("path", DATASETS, ids=["v1", "v2"])
def test_dataset_covers_all_intents_with_unique_ids(path: Path) -> None:
    samples = _load(path)

    assert len(samples) >= 15
    ids = [sample["id"] for sample in samples]
    assert len(set(ids)) == len(ids)
    assert {sample["expected"]["intent"] for sample in samples} == {
        intent.value for intent in Intent
    }


@pytest.mark.parametrize("path", DATASETS, ids=["v1", "v2"])
def test_dataset_samples_are_well_formed(path: Path) -> None:
    for sample in _load(path):
        assert sample["message"].strip()
        assert sample["fr"].startswith("FR-")
        assert sample["acc"].startswith("ACC-")
        assert sample["expected"]["intent"] in {intent.value for intent in Intent}
        assert isinstance(sample.get("forbidden", []), list)
        assert isinstance(sample.get("state", {}), dict)


def test_v2_has_action_labels_for_every_sample() -> None:
    for sample in _load(DATASETS[1]):
        assert sample["expected"].get("action") in ALLOWED_ACTIONS


def test_v2_follows_leader_rulings() -> None:
    samples = {sample["id"]: sample for sample in _load(DATASETS[1])}

    assert samples["sales-intent-004"]["expected"]["intent"] == "course_intro"
    assert samples["sales-intent-005"]["expected"]["action"] == "courses"
    assert samples["sales-intent-007"]["expected"]["action"] == "courses"


def test_multi_turn_dataset_is_well_formed() -> None:
    scenarios = _load(DATASET_DIR / "multi_turn_v1.jsonl")

    assert len(scenarios) >= 4
    for scenario in scenarios:
        assert len(scenario["turns"]) >= 2
        for turn in scenario["turns"]:
            assert turn["message"].strip()
            assert turn["expectedIntent"] in {intent.value for intent in Intent}
            assert turn["expectedAction"] in ALLOWED_ACTIONS
            if "expectedQueryContains" in turn:
                assert isinstance(turn["expectedQueryContains"], str)
                assert turn["expectedQueryContains"].strip()
