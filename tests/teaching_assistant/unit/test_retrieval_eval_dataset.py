import json
from pathlib import Path


def test_retrieval_eval_dataset_has_balanced_unique_cases() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    dataset_path = repo_root / "eval" / "datasets" / "teaching_assistant" / "retrieval_v1.json"
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    samples = dataset["samples"]

    assert dataset["version"] == "teaching-retrieval-v1"
    assert len(samples) == 18
    assert sum(item["kind"] == "positive" for item in samples) == 12
    assert sum(item["kind"] == "negative" for item in samples) == 6
    assert len({item["id"] for item in samples}) == 18
    assert all(item["fr"] in {"FR-008", "ACC-005"} for item in samples)
    assert all(item.get("expectedTitles") for item in samples if item["kind"] == "positive")
    assert all(item.get("expectedBehavior") for item in samples if item["kind"] == "negative")
