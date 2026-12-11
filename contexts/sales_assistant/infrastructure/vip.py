"""VIP report adapter (D-20 #3): write a log record and mark the lead row."""

from __future__ import annotations

from typing import Any

from sqlalchemy import update

from contexts.sales_assistant.domain.models import StoredLead
from contexts.sales_assistant.infrastructure.repositories import SessionFactory
from shared.infrastructure.db.base import utcnow
from shared.infrastructure.db.models.sales import Lead as LeadModel
from shared.infrastructure.observability.logging import get_logger


class LoggingVipReporter:
    """There is no external VIP report API, so log it and flag `vip_reported`."""

    def __init__(self, session_factory: SessionFactory, *, logger: Any | None = None) -> None:
        self._session_factory = session_factory
        self._logger = logger or get_logger("sales_assistant")

    def report(self, lead: StoredLead) -> bool:
        # Deliberately no contact value in logs (privacy, AGENTS.md §7).
        self._logger.info(
            "sales.vip_report",
            lead_id=lead.lead_id,
            conversation_id=lead.conversation_id,
        )
        with self._session_factory() as session:
            try:
                result = session.execute(
                    update(LeadModel)
                    .where(LeadModel.lead_id == lead.lead_id)
                    .values(vip_reported=True, updated_at=utcnow())
                )
                session.commit()
            except Exception:
                session.rollback()
                raise
        return bool(result.rowcount)
