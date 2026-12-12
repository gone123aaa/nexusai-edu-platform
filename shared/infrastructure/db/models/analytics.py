from datetime import date, datetime

from sqlalchemy import Date, DateTime, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from shared.infrastructure.db.base import Base, utcnow


class StudyTimeDaily(Base):
    """按中国时区自然日累计的站内视频学习秒数；练习/考试时长读取时实时汇总，不落此表（D-36）。"""

    __tablename__ = "study_time_daily"
    __table_args__ = (
        UniqueConstraint("student_id", "stat_date", name="uq_study_time_daily_student_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    student_id: Mapped[str] = mapped_column(String(64), index=True)
    stat_date: Mapped[date] = mapped_column(Date, index=True)
    video_seconds: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
