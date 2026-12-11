"""SQLAlchemy repositories for the sales assistant context."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from contexts.sales_assistant.domain.models import (
    ContactType,
    FollowStatus,
    LeadDraft,
    StoredLead,
)
from shared.infrastructure.db.base import utcnow
from shared.infrastructure.db.models.sales import Lead as LeadModel
from shared.infrastructure.db.models.teaching import ConversationMessage as MessageModel

SALES_SOURCE = "sales"

SessionFactory = Callable[[], Session]


class SqlLeadRepository:
    """LeadRepository implementation over the shared `lead` table (D-20)."""

    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def upsert(self, draft: LeadDraft, *, conversation_id: str) -> StoredLead:
        with self._session_factory() as session:
            try:
                row = session.scalars(
                    select(LeadModel).where(
                        LeadModel.conversation_id == conversation_id,
                        LeadModel.contact_type == draft.contact_type.value,
                        LeadModel.contact_value == draft.contact_value,
                    )
                ).first()
                if row is None:
                    row = LeadModel(
                        lead_id=str(uuid4()),
                        conversation_id=conversation_id,
                        contact_type=draft.contact_type.value,
                        contact_value=draft.contact_value,
                        intent_direction=draft.intent_direction,
                        remark=draft.remark,
                        follow_status=FollowStatus.NEW.value,
                        vip_reported=False,
                    )
                    session.add(row)
                else:
                    if draft.intent_direction:
                        row.intent_direction = draft.intent_direction
                    if draft.remark:
                        row.remark = draft.remark
                    row.updated_at = utcnow()
                session.commit()
                session.refresh(row)
                return _to_stored_lead(row)
            except Exception:
                session.rollback()
                raise

    def find_by_conversation(self, conversation_id: str) -> list[StoredLead]:
        with self._session_factory() as session:
            rows = session.scalars(
                select(LeadModel)
                .where(LeadModel.conversation_id == conversation_id)
                .order_by(LeadModel.created_at.asc())
            ).all()
            return [_to_stored_lead(row) for row in rows]


class SqlConversationLogRepository:
    """ConversationLogRepository writing both rows in one transaction (D-29)."""

    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def append_turn(
        self,
        *,
        conversation_id: str,
        user_message: str,
        assistant_message: str,
        sources: list[dict[str, object]],
        meta: dict[str, object] | None,
    ) -> str:
        user_id = str(uuid4())
        assistant_id = str(uuid4())
        now = utcnow()
        with self._session_factory() as session:
            try:
                session.add_all(
                    [
                        MessageModel(
                            message_id=user_id,
                            conversation_id=conversation_id,
                            user_id=None,
                            role="user",
                            message=user_message,
                            source=SALES_SOURCE,
                            sources=[],
                            meta=None,
                            create_time=now,
                        ),
                        MessageModel(
                            message_id=assistant_id,
                            conversation_id=conversation_id,
                            user_id=None,
                            role="assistant",
                            message=assistant_message,
                            source=SALES_SOURCE,
                            sources=sources or [],
                            meta=meta,
                            create_time=now + timedelta(microseconds=1),
                        ),
                    ]
                )
                session.commit()
            except Exception:
                session.rollback()
                raise
        return assistant_id


def _to_stored_lead(row: LeadModel) -> StoredLead:
    return StoredLead(
        lead_id=row.lead_id,
        conversation_id=row.conversation_id,
        contact_type=ContactType(row.contact_type),
        contact_value=row.contact_value,
        intent_direction=row.intent_direction,
        follow_status=FollowStatus(row.follow_status),
        vip_reported=bool(row.vip_reported),
    )
