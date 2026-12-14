import json
from collections import Counter
from pathlib import Path


def test_multi_doc_eval_dataset_has_complete_questions_and_chains() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    dataset_path = repo_root / "eval" / "datasets" / "teaching_assistant" / "multi_doc_qa_v1.json"
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    samples = dataset["samples"]

    assert dataset["version"] == "teaching-multi-doc-qa-v1"
    assert dataset["baseline"]["total"] == 35
    assert len(samples) == 35
    assert len({sample["id"] for sample in samples}) == 35
    assert Counter(sample["type"] for sample in samples) == {
        "单轮": 10,
        "追问": 15,
        "连问": 6,
        "跨文档": 4,
    }
    assert len(dataset["chains"]) == 5
    assert all(3 <= len(chain["steps"]) <= 4 for chain in dataset["chains"])
    assert all(sample["question"].strip() for sample in samples)
    assert all(sample["referenceAnswer"].strip() for sample in samples)
    assert all(sample["keywords"] for sample in samples)
    assert {step for chain in dataset["chains"] for step in chain["steps"]} <= {
        sample["id"] for sample in samples
    }
