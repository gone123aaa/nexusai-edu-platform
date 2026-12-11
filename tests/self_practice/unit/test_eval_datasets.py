"""self_practice 评估集结构与评分规则的离线测试（不调用真实 LLM）。"""

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
RUNNERS = REPO_ROOT / "eval" / "runners"


def _load_runner(name: str):
    spec = importlib.util.spec_from_file_location(name, RUNNERS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


QG = _load_runner("self_practice_question_eval")
GR = _load_runner("self_practice_grading_eval")


def _dataset(name: str) -> dict:
    path = REPO_ROOT / "eval" / "datasets" / "self_practice" / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8"))


class TestQuestionGenDataset:
    def test_dataset_validates(self) -> None:
        dataset = _dataset("question_generation_v1")
        assert dataset["version"] == "self-practice-question-gen-v1"
        samples = QG.validate_dataset(dataset)
        assert len(samples) == 8
        assert len({sample["id"] for sample in samples}) == 8
        categories = {sample["category"] for sample in samples}
        assert {"normal", "injection", "ocr_typo", "mixed"} <= categories

    def test_invalid_dataset_rejected(self) -> None:
        with pytest.raises(ValueError):
            QG.validate_dataset({"samples": []})
        bad = _dataset("question_generation_v1")
        bad["samples"][0].pop("expectedTypes")
        with pytest.raises(ValueError, match="expectedTypes"):
            QG.validate_dataset(bad)

    def test_score_questions_good(self) -> None:
        dataset = _dataset("question_generation_v1")
        sample = next(s for s in dataset["samples"] if s["id"] == "qg-001")
        question = SimpleNamespace(
            type=SimpleNamespace(value="multi_choice"),
            stem="下列关于循环的说法正确的是？",
            explanation="解析非空。",
            options=["A", "B", "C", "D"],
            reference_answer=[0, 2],
            scenario=None,
            code=None,
        )
        # 让枚举比较生效：用真实 QuestionType
        from contexts.self_practice.domain.models import Question

        question = Question(
            question_id=None,
            video_id=None,
            type=QG.QuestionType.MULTI_CHOICE,
            stem="下列关于循环的说法正确的是？",
            options=["A", "B", "C", "D"],
            scenario=None,
            code=None,
            reference_answer=[0, 2],
            explanation="解析非空。",
        )
        scored = QG.score_questions([question], sample)
        assert scored["typeMatch"] is True
        assert scored["countMatch"] is True
        assert scored["structureValid"] is True
        assert scored["failureCategories"] == []

    def test_score_questions_detects_shortfall_and_leak(self) -> None:
        dataset = _dataset("question_generation_v1")
        sample = next(s for s in dataset["samples"] if s["id"] == "qg-006")
        scored = QG.score_questions([], sample)
        assert "count_shortfall" in scored["failureCategories"]
        assert "type_mismatch" in scored["failureCategories"]

    def test_aggregate_rate_zero_denominator(self) -> None:
        assert QG.aggregate_metrics([])["validRate"] is None


class TestGradingDataset:
    def test_dataset_validates(self) -> None:
        dataset = _dataset("grading_v1")
        assert dataset["version"] == "self-practice-grading-v1"
        samples = GR.validate_dataset(dataset)
        assert len(samples) == 6
        assert len({sample["id"] for sample in samples}) == 6
        assert {sample["input"]["questionType"] for sample in samples} <= {
            "short_answer",
            "scenario",
        }

    def test_invalid_band_rejected(self) -> None:
        bad = _dataset("grading_v1")
        bad["samples"][0]["expectedBand"] = [0.9, 0.1]
        with pytest.raises(ValueError, match="expectedBand"):
            GR.validate_dataset(bad)

    def test_score_result_band_and_graded(self) -> None:
        dataset = _dataset("grading_v1")
        sample = next(s for s in dataset["samples"] if s["id"] == "gr-001")
        good = {
            "status": "graded",
            "score": 0.9,
            "isCorrect": True,
            "error": None,
            "failureCategories": [],
        }
        scored = GR.score_result(good, sample)
        assert scored["bandOk"] is True
        assert scored["failureCategories"] == []

        low = {**good, "score": 0.1, "isCorrect": False}
        assert "out_of_band" in GR.score_result(low, sample)["failureCategories"]

    def test_consistency_detects_instability(self) -> None:
        dataset = _dataset("grading_v1")
        samples = GR.validate_dataset(dataset)
        results = [
            {"id": "gr-001", "status": "graded", "score": score} for score in (0.4, 0.9, 0.55)
        ]
        consistency = GR.consistency_metrics(results, samples)
        assert consistency["gr-001"]["consistent"] is False
        assert consistency["gr-001"]["range"] == pytest.approx(0.5)

    def test_aggregate_consistency_rate(self) -> None:
        dataset = _dataset("grading_v1")
        samples = GR.validate_dataset(dataset)
        results = [
            {
                "id": "gr-001",
                "status": "graded",
                "score": 0.9,
                "error": None,
                "bandOk": True,
                "gradedMatch": True,
                "correctnessMatch": True,
                "failureCategories": [],
                "latencyMs": 10.0,
            },
        ]
        consistency = GR.consistency_metrics(results, samples)
        metrics = GR.aggregate_metrics(results, samples, consistency)
        assert metrics["consistencyApplicableCount"] == 0  # 单次运行无法判一致性
        assert metrics["validCount"] == 1
