import json
from pathlib import Path


def test_followup_eval_dataset_has_grounded_multi_turn_cases() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    dataset_path = repo_root / "eval" / "datasets" / "teaching_assistant" / "followups_v1.json"
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    samples = dataset["samples"]

    assert dataset["version"] == "teaching-followups-v1"
    assert len(samples) >= 5
    assert len({item["id"] for item in samples}) == len(samples)
    assert all(item["fr"] == "FR-008" for item in samples)
    assert all(item["input"] and item["expectedRewrittenQuestion"] for item in samples)
    assert all(item["expectedTitles"] for item in samples)
    assert all(2 <= len(item["history"]) <= 12 for item in samples)
    assert all(
        message["role"] in {"user", "assistant"} and message["message"]
        for item in samples
        for message in item["history"]
    )
