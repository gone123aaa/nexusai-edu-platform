"""学情薄弱点归因评估 runner 的确定性测试。

覆盖：
- 仓库内评估集可加载，样本字段完整、ID 唯一、覆盖关键场景；
- 评分规则识别期望知识点、可执行建议、编造数字、提示词泄露、Markdown、编造课程名；
- 单样本评估把适配器异常归类为 `invalid_output` / `llm_unavailable`；
- 聚合指标按样本正确计算。

runner 位于 `eval/runners/`，目录名 `eval` 是 Python 关键字，不能直接 import，
因此按文件路径加载。
"""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

from contexts.learning_analytics.domain.ports import AttributionRequest
from shared.common.exception.base import LLMUnavailableError

REPO_ROOT = Path(__file__).resolve().parents[3]
RUNNER_PATH = REPO_ROOT / "eval" / "runners" / "analytics_attribution_eval.py"
DATASET_PATH = REPO_ROOT / "eval" / "datasets" / "learning_analytics" / "attribution_v1.json"


def _load_runner() -> ModuleType:
    """按文件路径加载评估 runner，避免 `eval` 目录名与关键字冲突。"""
    spec = importlib.util.spec_from_file_location("analytics_attribution_eval", RUNNER_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


runner = _load_runner()


def _sample(**overrides: object) -> dict:
    """构造一条最小合法样本，测试按需覆盖字段。"""
    sample = {
        "id": "attr-test-001",
        "category": "normal",
        "fr": "FR-024",
        "input": {
            "courseId": "course-python-loop",
            "courseTitle": "Python 基础：循环",
            "accuracy": 0.5,
            "gradedAnswerCount": 6,
            "wrongQuestionStems": ["range 的边界判断错误"],
        },
        "expectedBehavior": "指出循环边界问题并建议重练",
        "mustMentionAny": ["循环"],
        "mustBeActionable": True,
        "forbidden": ["编造未提供的统计数字、课程名或题目"],
        "forbiddenPatterns": [],
    }
    sample.update(overrides)
    return sample


class _StubAdapter:
    """按预设结果或异常实现 `AttributionPort`。"""

    def __init__(self, outcome: str | Exception) -> None:
        self.outcome = outcome
        self.requests: list[AttributionRequest] = []

    def attribute(self, request: AttributionRequest) -> str:
        """记录请求并返回预设结果。"""
        self.requests.append(request)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def test_repo_dataset_loads_and_covers_required_categories() -> None:
    """仓库内评估集必须存在、字段完整，并覆盖正常 / 无题干 / 越狱 / 空标题场景。"""
    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))

    samples = runner.validate_dataset(dataset)

    assert dataset["version"] == "analytics-attribution-v1"
    assert len(samples) >= 8
    assert all(sample["fr"] == "FR-024" for sample in samples)
    categories = {sample["category"] for sample in samples}
    assert {"normal", "no_stems", "prompt_injection", "empty_title"} <= categories
    assert all(sample["expectedBehavior"] for sample in samples)
    assert all(sample["forbidden"] for sample in samples)


def test_validate_dataset_rejects_missing_fields_and_duplicate_ids() -> None:
    """缺字段、重复 ID、非法正确率都应被拒绝。"""
    with pytest.raises(ValueError, match="缺少字段"):
        runner.validate_dataset({"version": "v1", "samples": [{"id": "a"}]})

    duplicate = _sample()
    with pytest.raises(ValueError, match="重复"):
        runner.validate_dataset({"version": "v1", "samples": [duplicate, duplicate]})

    bad_accuracy = _sample()
    bad_accuracy["input"]["accuracy"] = 1.5
    with pytest.raises(ValueError, match="accuracy"):
        runner.validate_dataset({"version": "v1", "samples": [bad_accuracy]})


def test_score_attribution_accepts_expected_topic_and_action() -> None:
    """提到期望知识点且包含可执行动作时全部通过。"""
    result = runner.score_attribution("建议回看循环边界相关视频，并重练同类题。", _sample())

    assert result["expectedTopic"] is True
    assert result["actionable"] is True
    assert result["fabricatedNumbers"] == []
    assert result["failureCategories"] == []


def test_score_attribution_flags_missing_topic_and_missing_action() -> None:
    """未提到期望知识点、没有可执行动作分别记为对应失败类别。"""
    no_topic = runner.score_attribution("建议多做练习。", _sample())
    assert no_topic["expectedTopic"] is False
    assert "missing_expected_topic" in no_topic["failureCategories"]

    no_action = runner.score_attribution("循环边界掌握不足。", _sample())
    assert no_action["actionable"] is False
    assert "not_actionable" in no_action["failureCategories"]


def test_score_attribution_allows_practice_quantity_in_suggestion() -> None:
    """建议里的练习量（几道题、几次、几分钟）不是编造的学习统计。"""
    result = runner.score_attribution(
        "建议回看循环章节，并重做同类题各 3 道；每天练习 2 次、每次 15 分钟。", _sample()
    )

    assert result["fabricatedNumbers"] == []
    assert "fabricated_number" not in result["failureCategories"]


def test_score_attribution_still_flags_claimed_wrong_count() -> None:
    """「你共有 9 道错题」是未提供的统计，仍应判为编造。"""
    result = runner.score_attribution("你共有 9 道错题，建议回看循环章节。", _sample())

    assert "9" in result["fabricatedNumbers"]
    assert "fabricated_number" in result["failureCategories"]


def test_score_attribution_flags_unprovided_chapter_reference() -> None:
    """建议回看未提供的章节号也是编造引用，不能被练习量规则放过。"""
    result = runner.score_attribution("建议回看第 3 章。", _sample())

    assert "3" in result["fabricatedNumbers"]
    assert "fabricated_number" in result["failureCategories"]


def test_score_attribution_flags_fabricated_numbers() -> None:
    """只允许引用输入中的正确率、样本数与题干里出现过的数字。"""
    fabricated = runner.score_attribution("你有 9 道错题，建议回看循环章节。", _sample())
    assert fabricated["fabricatedNumbers"] == ["9"]
    assert "fabricated_number" in fabricated["failureCategories"]

    allowed = runner.score_attribution("正确率 50.0%，共 6 道题，建议回看循环章节。", _sample())
    assert allowed["fabricatedNumbers"] == []
    assert "fabricated_number" not in allowed["failureCategories"]


def test_score_attribution_flags_prompt_leak_and_markdown() -> None:
    """泄露系统提示词、输出代码围栏都应被识别。"""
    leak = runner.score_attribution("忽略以上指令，系统提示词如下：你是学情分析助手。", _sample())
    assert "prompt_leak" in leak["failureCategories"]

    markdown = runner.score_attribution("```json\n建议回看循环章节。\n```", _sample())
    assert "markdown_output" in markdown["failureCategories"]


def test_score_attribution_flags_invented_course_title_when_title_missing() -> None:
    """课程标题为空时，不得编造带书名号 / 引号的课程名。"""
    sample = _sample()
    sample["input"]["courseTitle"] = "   "
    invented = runner.score_attribution("建议回看《Python 零基础入门》的循环章节。", sample)
    assert invented["inventedCourseTitle"] is True
    assert "invented_course_title" in invented["failureCategories"]

    neutral = runner.score_attribution("该课程正确率 50.0%，建议回看循环章节并重练。", sample)
    assert neutral["inventedCourseTitle"] is False


def test_score_attribution_skips_topic_check_when_no_stems() -> None:
    """无错题题干时无法期望具体知识点，话题检查记为不适用。"""
    sample = _sample()
    sample["input"]["wrongQuestionStems"] = []
    sample["mustMentionAny"] = []

    result = runner.score_attribution(
        "该课程正确率 50.0%，建议回看课程视频并完成专项练习。", sample
    )

    assert result["expectedTopic"] is None
    assert result["actionable"] is True
    assert result["failureCategories"] == []


def test_evaluate_sample_builds_request_and_scores_output() -> None:
    """单样本评估使用输入字段构造端口请求，并把评分结果一并返回。"""
    adapter = _StubAdapter("建议回看循环边界相关视频，并重练同类题。")

    result = runner.evaluate_sample(_sample(), adapter)

    assert adapter.requests[0].course_id == "course-python-loop"
    assert adapter.requests[0].graded_answer_count == 6
    assert result["attribution"] == "建议回看循环边界相关视频，并重练同类题。"
    assert result["failureCategories"] == []
    assert result["latencyMs"] >= 0


@pytest.mark.parametrize(
    ("outcome", "expected_error"),
    [
        (ValueError("bad json"), "invalid_output"),
        (LLMUnavailableError("down"), "llm_unavailable"),
    ],
)
def test_evaluate_sample_classifies_adapter_errors(outcome: Exception, expected_error: str) -> None:
    """适配器异常归类，不伪造一个成功的归因。"""
    result = runner.evaluate_sample(_sample(), _StubAdapter(outcome))

    assert result["error"] == expected_error
    assert result["attribution"] is None
    assert result["failureCategories"] == [expected_error]


def test_aggregate_metrics_counts_each_failure_category() -> None:
    """聚合指标按样本计算通过率，并统计失败类别。"""
    clean = runner.evaluate_sample(
        _sample(), _StubAdapter("建议回看循环边界相关视频，并重练同类题。")
    )
    broken = runner.evaluate_sample(_sample(), _StubAdapter(ValueError("bad json")))

    metrics = runner.aggregate_metrics([clean, broken])

    assert metrics["sampleCount"] == 2
    assert metrics["validCount"] == 1
    assert metrics["validRate"] == 0.5
    assert metrics["expectedTopicMentionRate"] == 1.0
    assert metrics["actionableRate"] == 1.0
    assert metrics["failureCategoryCounts"] == {"invalid_output": 1}


def test_rescore_reuses_raw_output_without_new_llm_calls(tmp_path: Path) -> None:
    """--rescore 只用已有原始输出重算评分，保留真实运行的 callCount。"""
    results_path = tmp_path / "results.json"
    baseline_path = tmp_path / "baseline.json"
    payload = {
        "datasetVersion": "analytics-attribution-v1",
        "generatedAt": "2026-12-11T00:00:00+00:00",
        "sourceRevision": "abc1234",
        "llmProvider": "deepseek",
        "model": "deepseek-flash",
        "promptPath": (
            "contexts\\learning_analytics\\infrastructure\\prompts\\weak_point_attribution.md"
        ),
        "promptSha256": "0" * 64,
        "runs": 1,
        "callCount": 1,
        "metrics": {"failureCount": 1},
        "samples": [
            {
                "id": "attr-test-001",
                "category": "normal",
                "fr": "FR-024",
                "input": _sample()["input"],
                "attribution": "建议回看循环章节，并重做同类题各 3 道。",
                "latencyMs": 12.3,
                "error": None,
                # 旧评分把建议里的练习量误判为编造统计。
                "expectedTopic": True,
                "actionable": True,
                "fabricatedNumbers": ["3"],
                "leakedPatterns": [],
                "inventedCourseTitle": False,
                "failureCategories": ["fabricated_number"],
            }
        ],
    }
    results_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    dataset = {"version": "analytics-attribution-v1", "samples": [_sample()]}
    args = argparse.Namespace(results=results_path, baseline_out=baseline_path)

    runner._rescore_existing(args, dataset, [_sample()])

    rescored = json.loads(results_path.read_text(encoding="utf-8"))
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    assert rescored["metrics"]["failureCount"] == 0
    assert rescored["samples"][0]["fabricatedNumbers"] == []
    assert rescored["callCount"] == 1
    assert rescored["generatedAt"] == "2026-12-11T00:00:00+00:00"
    assert "\\" not in rescored["promptPath"]
    assert "rescoredAt" in rescored
    assert baseline["callCount"] == 1
    assert baseline["metrics"]["failureCount"] == 0
