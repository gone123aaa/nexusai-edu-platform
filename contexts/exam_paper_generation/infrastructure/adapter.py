"""出题生产者：实现 QuestionGenerationPort（无 REST API，仅 domain + infrastructure）。"""

from __future__ import annotations

import logging
from typing import Any

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, ValidationError

from contexts.exam_paper_generation.domain.counting_rules import (
    plan_chapter_exam_counts,
    validate_code_fill,
)
from contexts.exam_paper_generation.domain.counting_rules import (
    plan_counts as plan_counts_rule,
)
from contexts.exam_paper_generation.domain.exceptions import IncompleteExamError
from contexts.exam_paper_generation.infrastructure.prompts.question_prompt import build_messages
from contexts.self_practice.domain.ports import (
    Question,
    QuestionCounts,
    QuestionType,
    VideoContent,
)
from shared.common.constants.question_types import STORAGE_QUESTION_TYPE
from shared.common.exception.base import LLMUnavailableError
from shared.common.util.json_util import extract_json_block
from shared.infrastructure.llm.port import LLMPort

_logger = logging.getLogger(__name__)


class _RawQuestion(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    type: str
    stem: str
    options: list[str] = Field(default_factory=list)
    scenario: str | None = None
    code: str | None = None
    reference_answer: list[int] | list[str] | str = Field(
        validation_alias=AliasChoices("referenceAnswer", "reference_answer")
    )
    explanation: str = ""


class QuestionGenerationAdapter:
    """用 LLMPort 出题；按 D-13 题型映射，Pydantic 校验失败重试一次后丢弃。"""

    def __init__(self, llm: LLMPort) -> None:
        self._llm = llm

    def plan_counts(self, content_chars: int) -> QuestionCounts:
        return plan_counts_rule(content_chars)

    def generate_by_video(self, video: VideoContent, counts: QuestionCounts) -> list[Question]:
        document = "\n".join(part for part in (video.title, video.course_document) if part.strip())
        return self._generate(document, counts, video_id=video.video_id)

    def generate_from_document(self, document: str, counts: QuestionCounts) -> list[Question]:
        return self._generate(document, counts, video_id=None)

    def generate_chapter_exam(
        self, videos: list[VideoContent], history_stems: list[str] | None = None
    ) -> list[Question]:
        document = "\n".join(
            f"视频标题：{video.title}\n知识点摘要：{video.summary}" for video in videos
        )
        counts = plan_chapter_exam_counts()
        questions = self._generate(document, counts, video_id=None, history_stems=history_stems)
        # 满分恒 100 的前提是题量恰好 20+5+1+1=27。LLM 偶发少出题会让满分漂到
        # 98/96……契约不允许"部分试卷"，缺题即整场失败，由上层转成可重试提示。
        expected = counts.multi_choice + counts.short_answer + counts.scenario + counts.code_fill
        if len(questions) < expected:
            raise IncompleteExamError(
                f"章节考试出题不完整：应出 {expected} 题，实际 {len(questions)} 题"
            )
        return questions

    def _generate(
        self,
        document: str,
        counts: QuestionCounts,
        *,
        video_id: str | None,
        history_stems: list[str] | None = None,
    ) -> list[Question]:
        questions: list[Question] = []
        for qtype, count in (
            (QuestionType.MULTI_CHOICE, counts.multi_choice),
            (QuestionType.SHORT_ANSWER, counts.short_answer),
            (QuestionType.SCENARIO, counts.scenario),
            (QuestionType.CODE_FILL, counts.code_fill),
        ):
            if count <= 0:
                continue
            valid = self._generate_type(
                document, qtype, count, video_id=video_id, history_stems=history_stems
            )
            if not valid:
                _logger.warning("出题校验失败后仍无有效题目：type=%s", qtype.value)
            questions.extend(valid)
        return questions

    def _generate_type(
        self,
        document: str,
        qtype: QuestionType,
        count: int,
        *,
        video_id: str | None,
        history_stems: list[str] | None = None,
    ) -> list[Question]:
        messages = build_messages(
            document, _one_type_counts(qtype, count), history_stems=history_stems
        )
        collected: list[Question] = []
        for attempt in range(2):
            # 第二次只要求补足缺口，避免整批重出导致题干趋同；已收集题量满足即提前退出。
            need = count - len(collected)
            if need <= 0:
                break
            round_messages = (
                messages
                if attempt == 0
                else build_messages(
                    document, _one_type_counts(qtype, need), history_stems=history_stems
                )
                + [
                    {
                        "role": "user",
                        "content": (
                            f"上次仅得到 {len(collected)} 道合法题目，还缺 {need} 道，"
                            "请只补足缺少的题目，严格按要求只返回合法 JSON。"
                        ),
                    }
                ]
            )
            try:
                result = self._llm.chat(round_messages)
            except LLMUnavailableError:
                raise
            payload = extract_json_block(result.content)
            candidates = payload.get("questions") if isinstance(payload, dict) else None
            if not isinstance(candidates, list):
                candidates = payload if isinstance(payload, list) else []
            for item in candidates:
                question = self._validate_item(item, qtype, video_id=video_id)
                if question is not None:
                    collected.append(question)
                if len(collected) >= count:
                    break
            if len(collected) >= count:
                break
        # 补齐后仍不足时返回实际题量：章节考试由 generate_chapter_exam 校验题量后整场失败，
        # 自主练习按实际题量出题（题量随字数档位浮动，不强制满分）。
        return collected[:count]

    @staticmethod
    def _validate_item(item: Any, qtype: QuestionType, *, video_id: str | None) -> Question | None:
        if not isinstance(item, dict):
            return None
        try:
            raw = _RawQuestion.model_validate(item)
        except (ValidationError, ValueError):
            return None
        # 兼容 LLM 填存储名（multi_choice 等）或前端别名（indefinite 等）。
        # 归一后必须与该批题型一致，否则丢弃；prompt 已明确要求填存储名。
        reported = raw.type.strip()
        try:
            reported_type = QuestionType(reported)
        except ValueError:
            reported_type = STORAGE_QUESTION_TYPE.get(reported)
        if reported_type is not qtype:
            return None
        if not raw.stem.strip() or not raw.explanation.strip():
            return None
        if not _fields_valid(raw, qtype):
            return None
        return Question(
            # question_id 不预填：新题入库时由仓储统一生成并回填（D-09）。
            question_id=None,
            video_id=video_id,
            type=qtype,
            stem=raw.stem.strip(),
            options=list(raw.options),
            scenario=raw.scenario,
            code=raw.code,
            reference_answer=raw.reference_answer,
            explanation=raw.explanation.strip(),
        )


def _one_type_counts(qtype: QuestionType, count: int) -> QuestionCounts:
    return QuestionCounts(
        multi_choice=count if qtype is QuestionType.MULTI_CHOICE else 0,
        short_answer=count if qtype is QuestionType.SHORT_ANSWER else 0,
        scenario=count if qtype is QuestionType.SCENARIO else 0,
        code_fill=count if qtype is QuestionType.CODE_FILL else 0,
    )


def _fields_valid(raw: _RawQuestion, qtype: QuestionType) -> bool:
    if qtype is QuestionType.MULTI_CHOICE:
        options = raw.options
        if len(options) != 4 or len(set(options)) != 4 or any(not o.strip() for o in options):
            return False
        answer = raw.reference_answer
        return (
            isinstance(answer, list)
            and all(isinstance(i, int) and not isinstance(i, bool) for i in answer)
            and 1 <= len(answer) <= 4
            and len(set(answer)) == len(answer)
            and all(0 <= i < 4 for i in answer)
        )
    if qtype is QuestionType.SHORT_ANSWER:
        return (
            not raw.options
            and raw.scenario is None
            and raw.code is None
            and isinstance(raw.reference_answer, str)
            and bool(raw.reference_answer.strip())
        )
    if qtype is QuestionType.SCENARIO:
        return (
            not raw.options
            and isinstance(raw.scenario, str)
            and bool(raw.scenario.strip())
            and raw.code is None
            and isinstance(raw.reference_answer, str)
            and bool(raw.reference_answer.strip())
        )
    if qtype is QuestionType.CODE_FILL:
        # 用括号明确优先级：禁止选项/场景，且 code 为字符串、答案为字符串数组。
        invalid_shape = (
            bool(raw.options)
            or raw.scenario is not None
            or not isinstance(raw.code, str)
            or not isinstance(raw.reference_answer, list)
            or not all(isinstance(answer, str) for answer in raw.reference_answer)
        )
        if invalid_shape:
            return False
        return validate_code_fill(raw.code, list(raw.reference_answer))
    return False
