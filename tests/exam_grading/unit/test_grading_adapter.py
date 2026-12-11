"""批改生产者适配器单测：确定性判分 + Fake LLM 主观题。"""

import json

from contexts.exam_grading.infrastructure.adapter import GradingAdapter
from contexts.self_practice.domain.models import GradeStatus, Question, QuestionType
from shared.infrastructure.llm.fake import FakeLLMAdapter


def _question(qtype: QuestionType, reference: list[int] | list[str] | str, code: str | None = None):
    return Question(
        question_id="q1",
        video_id="v1",
        type=qtype,
        stem="题干",
        options=["a", "b", "c", "d"] if qtype is QuestionType.MULTI_CHOICE else [],
        scenario=None,
        code=code,
        reference_answer=reference,
        explanation="解析",
    )


def test_grade_multi_choice_deterministic() -> None:
    adapter = GradingAdapter(FakeLLMAdapter())

    result = adapter.grade(_question(QuestionType.MULTI_CHOICE, [0, 2]), [2, 0])

    assert result.status is GradeStatus.GRADED
    assert result.is_correct is True
    assert result.score == 1.0


def test_grade_code_fill_partial_score_and_is_correct_false() -> None:
    adapter = GradingAdapter(FakeLLMAdapter())
    question = _question(
        QuestionType.CODE_FILL,
        ["num_heads", "x.reshape()"],
        "def f(___(1)___):\n    return ___(2)___",
    )

    result = adapter.grade(question, ["num_heads", "wrong"])

    assert result.score == 0.5
    assert result.is_correct is False


def test_grade_subjective_uses_llm_and_threshold() -> None:
    llm = FakeLLMAdapter(
        [json.dumps({"score": 0.75, "feedback": "要点较完整"}, ensure_ascii=False)]
    )
    adapter = GradingAdapter(llm)

    result = adapter.grade(_question(QuestionType.SHORT_ANSWER, "1. 要点"), "我的回答")

    assert result.status is GradeStatus.GRADED
    assert result.is_correct is True
    assert result.score == 0.75
    assert any("要点" in message["content"] for message in llm.calls[0])


def test_grade_exception_degrades_to_pending_review() -> None:
    adapter = GradingAdapter(FakeLLMAdapter(["not json"]))

    result = adapter.grade(_question(QuestionType.SCENARIO, "参考思路"), "我的回答")

    assert result.status is GradeStatus.PENDING_REVIEW
    assert result.is_correct is None
    assert result.score is None
    assert result.feedback == "待人工复核"


def test_empty_subjective_answer_is_zero_without_llm_call() -> None:
    """gr-006：空白答卷确定性判 0，不调用 LLM（避免千问误判满分）。"""
    # Fake 无预置响应：若实现误调 LLM 会 IndexError，从而验证「兜底未触网」。
    llm = FakeLLMAdapter([])
    adapter = GradingAdapter(llm)

    result = adapter.grade(_question(QuestionType.SHORT_ANSWER, "封装、继承、多态。"), "")

    assert result.status is GradeStatus.GRADED
    assert result.score == 0.0
    assert result.is_correct is False
    assert llm.calls == []


def test_whitespace_only_answer_is_zero_without_llm_call() -> None:
    """纯空白同样视为空答案。"""
    llm = FakeLLMAdapter([])
    adapter = GradingAdapter(llm)

    result = adapter.grade(_question(QuestionType.SCENARIO, "参考思路"), "   \n\t  ")

    assert result.score == 0.0
    assert result.is_correct is False
    assert llm.calls == []
