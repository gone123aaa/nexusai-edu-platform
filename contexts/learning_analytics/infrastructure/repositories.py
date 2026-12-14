"""学情分析的 SQLAlchemy 只读仓储。

用途：从 `practice_session` / `practice_answer` / `practice_question` 读取
学员已提交会话中的作答，映射为 domain 的 `GradedAnswer`。

本模块只读，不写入、不修改任何练习数据。统计口径（哪些作答计入）在 domain 层，
这里只负责按契约 §5.1 过滤「已提交会话 + 指定会话类型」，并把数据库行转成领域对象。
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from contexts.learning_analytics.domain.models import GradedAnswer, SubmittedSession
from shared.common.constants.question_types import QuestionType
from shared.infrastructure.db.models.practice import (
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
)
from shared.infrastructure.db.models.video import VideoPlayProgress

_logger = logging.getLogger(__name__)

# 只有已提交会话参与学情统计（契约 §5.1）。
SUBMITTED_STATUS = "submitted"


class SqlAlchemyLocalVideoProgressReader:
    """`LocalVideoProgressReader` 的 SQLAlchemy 只读实现。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_student_max_progress(self, student_id: str) -> dict[str, float]:
        rows = self._session.execute(
            select(
                VideoPlayProgress.video_id,
                VideoPlayProgress.max_progress,
                VideoPlayProgress.position_seconds,
                VideoPlayProgress.duration_seconds,
            ).where(VideoPlayProgress.student_id == student_id)
        ).all()
        result: dict[str, float] = {}
        for video_id, max_progress, position_seconds, duration_seconds in rows:
            stored = float(max_progress or 0.0)
            dur = float(duration_seconds or 0.0)
            pos = float(position_seconds or 0.0)
            fallback = min(100.0, max(0.0, (pos / dur) * 100.0)) if dur > 0 else 0.0
            result[str(video_id)] = max(stored, fallback)
        return result


class SqlAlchemyPracticeRecordReader:
    """`PracticeRecordReader` 的 SQLAlchemy 只读实现。"""

    def __init__(self, session: Session) -> None:
        """保存数据库会话。

        Args:
            session: SQLAlchemy 会话，由调用方管理生命周期（不在此提交或关闭）。
        """
        self._session = session

    def list_submitted_answers(
        self, student_id: str, session_types: Sequence[str]
    ) -> list[GradedAnswer]:
        """读取学员已提交会话中的全部作答。

        Args:
            student_id: 学员 id（字符串）。
            session_types: 参与统计的会话类型，例如 `("practice", "chapter_exam")`。

        Returns:
            作答列表，按 `answered_at` 升序、同一时间按 `answer_id` 升序；
            没有记录时返回空列表。

        课程 id / 标题取自会话（学情按课程统计，D-12）；题干取自
        `practice_question.content["stem"]`。未知题型或缺少作答时间的脏数据
        会记录 warning 并跳过，避免一行异常数据让整个学情接口失败；
        `pending_review` 等状态照常返回，由 domain 决定是否计入统计。
        """
        # `in_([])` 在部分数据库方言下写法各异，直接短路更清晰。
        types = [str(item) for item in session_types]
        if not types:
            return []

        statement = (
            select(
                PracticeAnswer.answer_id,
                PracticeSession.course_id,
                PracticeSession.course_title,
                PracticeQuestion.question_type,
                PracticeAnswer.grade_status,
                PracticeAnswer.is_correct,
                PracticeAnswer.score,
                PracticeAnswer.full_score,
                PracticeAnswer.answered_at,
                PracticeQuestion.content,
            )
            .join(PracticeSession, PracticeAnswer.practice_id == PracticeSession.practice_id)
            .join(PracticeQuestion, PracticeAnswer.question_id == PracticeQuestion.question_id)
            .where(
                PracticeSession.student_id == student_id,
                PracticeSession.status == SUBMITTED_STATUS,
                PracticeSession.session_type.in_(types),
            )
            .order_by(PracticeAnswer.answered_at.asc(), PracticeAnswer.answer_id.asc())
        )
        rows = self._session.execute(statement).all()

        answers: list[GradedAnswer] = []
        for row in rows:
            question_type = _to_question_type(row.question_type)
            if question_type is None:
                _logger.warning(
                    "跳过未知题型的作答：answer_id=%s, question_type=%r",
                    row.answer_id,
                    row.question_type,
                )
                continue
            if row.answered_at is None:
                _logger.warning("跳过缺少作答时间的记录：answer_id=%s", row.answer_id)
                continue
            answers.append(
                GradedAnswer(
                    answer_id=str(row.answer_id),
                    course_id=str(row.course_id or ""),
                    course_title=str(row.course_title or ""),
                    question_type=question_type,
                    grade_status=str(row.grade_status or ""),
                    is_correct=None if row.is_correct is None else bool(row.is_correct),
                    score=_optional_float(row.score),
                    full_score=_to_float(row.full_score, 0.0),
                    answered_at=row.answered_at,
                    question_stem=_extract_stem(row.content),
                )
            )
        return answers

    def list_submitted_sessions(
        self,
        student_id: str,
        session_types: Sequence[str],
        submitted_from: datetime,
        submitted_to: datetime | None = None,
    ) -> list[SubmittedSession]:
        """读取学员在提交时间范围内的已提交会话。

        Args:
            student_id: 学员 id（字符串）。
            session_types: 参与统计的会话类型，例如 `("practice", "chapter_exam")`。
            submitted_from: 提交时间下界（含，UTC）。
            submitted_to: 提交时间上界（不含，UTC）；None 表示不限制。

        Returns:
            会话起止时间列表，按 `submitted_at` 升序、同一时间按 `practice_id` 升序；
            没有记录时返回空列表。

        数据库统一存 UTC（D-24）；SQLite 读出的 naive 时间按 UTC 处理，
        具体时长与归日由 domain 纯函数计算（D-36）。
        """
        types = [str(item) for item in session_types]
        if not types:
            return []

        statement = select(
            PracticeSession.practice_id,
            PracticeSession.started_at,
            PracticeSession.submitted_at,
        ).where(
            PracticeSession.student_id == student_id,
            PracticeSession.status == SUBMITTED_STATUS,
            PracticeSession.session_type.in_(types),
            PracticeSession.submitted_at.is_not(None),
            PracticeSession.submitted_at >= submitted_from,
        )
        if submitted_to is not None:
            statement = statement.where(PracticeSession.submitted_at < submitted_to)
        statement = statement.order_by(
            PracticeSession.submitted_at.asc(), PracticeSession.practice_id.asc()
        )
        rows = self._session.execute(statement).all()

        sessions: list[SubmittedSession] = []
        for row in rows:
            if row.submitted_at is None or row.started_at is None:
                _logger.warning("跳过缺少起止时间的会话：practice_id=%s", row.practice_id)
                continue
            sessions.append(
                SubmittedSession(
                    session_id=str(row.practice_id),
                    started_at=row.started_at,
                    submitted_at=row.submitted_at,
                )
            )
        return sessions


def _to_question_type(raw: Any) -> QuestionType | None:
    """把数据库中的题型字符串转成共享枚举；未知值返回 None。"""
    try:
        return QuestionType(str(raw))
    except ValueError:
        return None


def _to_float(value: Any, default: float) -> float:
    """容错转 float；`None` 或非法值返回 default。"""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _optional_float(value: Any) -> float | None:
    """`None` 保持 `None`（未评分），其余容错转 float。"""
    if value is None:
        return None
    return _to_float(value, 0.0)


def _extract_stem(content: Any) -> str:
    """从 `practice_question.content` JSON 中取题干；缺失或类型异常时返回空串。"""
    if not isinstance(content, dict):
        return ""
    stem = content.get("stem")
    return str(stem) if stem is not None else ""
