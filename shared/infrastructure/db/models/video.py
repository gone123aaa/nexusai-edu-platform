from datetime import datetime

from sqlalchemy import DateTime, Float, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from shared.infrastructure.db.base import Base, utcnow


class VideoPlayProgress(Base):
    """Per-student video playback checkpoint for resume-on-return."""

    __tablename__ = "video_play_progress"
    __table_args__ = (
        UniqueConstraint("student_id", "video_id", name="uq_video_progress_student_video"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    student_id: Mapped[str] = mapped_column(String(64), index=True)
    course_id: Mapped[str] = mapped_column(String(64), index=True)
    video_id: Mapped[str] = mapped_column(String(64), index=True)
    position_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    max_progress: Mapped[float] = mapped_column(Float, default=0.0, server_default="0")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, index=True
    )


class VideoDanmaku(Base):
    """Bilibili-style timed bullet comment attached to a course video."""

    __tablename__ = "video_danmaku"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    course_id: Mapped[str] = mapped_column(String(64), index=True)
    video_id: Mapped[str] = mapped_column(String(64), index=True)
    student_id: Mapped[str] = mapped_column(String(64), index=True)
    sender_nickname: Mapped[str] = mapped_column(String(64), default="")
    content: Mapped[str] = mapped_column(String(200))
    time_seconds: Mapped[float] = mapped_column(Float, default=0.0, index=True)
    color: Mapped[str] = mapped_column(String(16), default="#FFFFFF")
    mode: Mapped[str] = mapped_column(String(16), default="scroll")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )
