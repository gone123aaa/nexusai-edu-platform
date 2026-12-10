from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from shared.infrastructure.db.base import Base, utcnow


class PracticeSession(Base):
    """Autonomous practice or chapter exam session."""

    __tablename__ = "practice_session"

    practice_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    student_id: Mapped[str] = mapped_column(String(32), index=True)
    course_id: Mapped[str] = mapped_column(String(32), index=True)
    course_title: Mapped[str] = mapped_column(String(255), default="")
    chapter_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    video_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    session_type: Mapped[str] = mapped_column(String(32), index=True)
    status: Mapped[str] = mapped_column(String(32), default="in_progress", index=True)
    total_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    full_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    pending_review_count: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PracticeQuestion(Base):
    """Generated question persisted for grading, review, and reuse (D-09)."""

    __tablename__ = "practice_question"

    question_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    video_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    course_id: Mapped[str] = mapped_column(String(32), index=True)
    question_type: Mapped[str] = mapped_column(String(32), index=True)
    content: Mapped[dict[str, Any]] = mapped_column(JSON)
    reference_answer: Mapped[Any] = mapped_column(JSON)
    explanation: Mapped[str] = mapped_column(Text, default="")
    origin: Mapped[str] = mapped_column(String(32), default="practice", index=True)
    first_practice_id: Mapped[str] = mapped_column(String(36), index=True)
    status: Mapped[str] = mapped_column(String(32), default="active", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PracticeSessionQuestion(Base):
    """Join table linking a practice session to its questions (supports question reuse)."""

    __tablename__ = "practice_session_question"

    practice_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("practice_session.practice_id"), primary_key=True
    )
    question_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("practice_question.question_id"), primary_key=True
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    video_id: Mapped[str | None] = mapped_column(String(32), nullable=True)


class PracticeAnswer(Base):
    """Student answer and grading result for one question in a session."""

    __tablename__ = "practice_answer"

    answer_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    practice_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("practice_session.practice_id"), index=True
    )
    question_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("practice_question.question_id"), index=True
    )
    student_id: Mapped[str] = mapped_column(String(32), index=True)
    answer_content: Mapped[Any] = mapped_column(JSON)
    grade_status: Mapped[str] = mapped_column(String(32), default="graded")
    is_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    full_score: Mapped[float] = mapped_column(Float, default=1.0)
    feedback: Mapped[str] = mapped_column(Text, default="")
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
