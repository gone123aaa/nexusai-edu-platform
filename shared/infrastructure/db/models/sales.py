from datetime import datetime

from sqlalchemy import Boolean, DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from shared.infrastructure.db.base import Base, utcnow


class Lead(Base):
    """Pre-sales lead captured by sales_assistant."""

    __tablename__ = "lead"

    lead_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(String(64), index=True)
    contact_type: Mapped[str] = mapped_column(String(32))
    contact_value: Mapped[str] = mapped_column(String(128))
    intent_direction: Mapped[str] = mapped_column(String(128), default="")
    remark: Mapped[str] = mapped_column(Text, default="")
    vip_reported: Mapped[bool] = mapped_column(Boolean, default=False)
    follow_status: Mapped[str] = mapped_column(String(32), default="new", index=True)
    follow_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
