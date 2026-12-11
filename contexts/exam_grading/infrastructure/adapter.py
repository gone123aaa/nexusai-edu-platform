"""批改生产者：实现 GradingPort（客观题确定性，主观题走 LLMPort）。"""

from __future__ import annotations

import logging
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from pydantic import BaseModel, Field

from contexts.exam_grading.domain.grade_rules import (
    grade_code_fill,
    grade_multi_choice,
    subjective_is_correct,
)
from contexts.exam_grading.infrastructure.prompts.grading_prompt import build_messages
from contexts.self_practice.domain.ports import (
    GradeResult,
    GradeStatus,
    Question,
    QuestionType,
)
from shared.common.util.json_util import extract_json_block
from shared.infrastructure.llm.port import LLMPort

_logger = logging.getLogger(__name__)


class _GradeSchema(BaseModel):
    score: float = Field(ge=0.0, le=1.0)
    feedback: str = ""


class GradingAdapter:
    """批改端口实现；任何解析/LLM 异常均降级 pending_review，不抛异常。"""

    def __init__(self, llm: LLMPort) -> None:
        self._llm = llm

    def grade(self, question: Question, answer: list[int] | list[str] | str) -> GradeResult:
        question_id = question.question_id or ""
        try:
            if question.type is QuestionType.MULTI_CHOICE:
                if not isinstance(answer, list) or not isinstance(question.reference_answer, list):
                    raise ValueError("不定项答案格式错误")
                score, is_correct = grade_multi_choice(answer, question.reference_answer)
                feedback = "正确。" if is_correct else "所选答案与参考答案不一致。"
            elif question.type is QuestionType.CODE_FILL:
                if not isinstance(answer, list) or not isinstance(question.reference_answer, list):
                    raise ValueError("代码填空答案格式错误")
                score, is_correct = grade_code_fill(answer, question.reference_answer)
                feedback = "全部空位正确。" if is_correct else "部分空位不匹配。"
            else:
                score, feedback = self._grade_subjective(question, answer)
                is_correct = subjective_is_correct(score)
            return GradeResult(
                question_id=question_id,
                status=GradeStatus.GRADED,
                is_correct=is_correct,
                score=score,
                full_score=1.0,
                feedback=feedback or "已批改",
            )
        except Exception:
            _logger.warning("批改异常降级 pending_review：question_id=%s", question_id)
            return GradeResult(
                question_id=question_id,
                status=GradeStatus.PENDING_REVIEW,
                is_correct=None,
                score=None,
                full_score=1.0,
                feedback="待人工复核",
            )

    def _grade_subjective(self, question: Question, answer: object) -> tuple[float, str]:
        # 确定性兜底（AGENTS.md §7）：空白答卷不交给 LLM，避免千问把空答案判满分
        # （gr-006 真实评估发现）。非字符串或纯空白一律记 0 分、不调用 LLM。
        if not isinstance(answer, str) or not answer.strip():
            return 0.0, "答案为空，按 0 分计"
        payload: dict[str, Any] = {
            "stem": question.stem,
            "scenario": question.scenario,
            "reference_answer": question.reference_answer,
        }
        result = self._llm.chat(build_messages(payload, answer))
        parsed = extract_json_block(result.content)
        if not isinstance(parsed, dict):
            raise ValueError("主观题批改结果不是 JSON")
        schema = _GradeSchema.model_validate(parsed)
        score = float(Decimal(str(schema.score)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        return score, schema.feedback.strip()
