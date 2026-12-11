import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import shared.infrastructure.db.models  # noqa: F401  (register ORM models)
from contexts.sales_assistant.domain.models import ContactType, LeadDraft
from contexts.sales_assistant.infrastructure.repositories import (
    SqlConversationLogRepository,
    SqlLeadRepository,
)
from contexts.sales_assistant.infrastructure.vip import LoggingVipReporter
from shared.infrastructure.db.base import Base
from shared.infrastructure.db.models.sales import Lead
from shared.infrastructure.db.models.teaching import ConversationMessage


@pytest.fixture
def session_factory():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    yield factory
    engine.dispose()


def test_lead_upsert_creates_then_updates_same_contact(session_factory) -> None:
    repository = SqlLeadRepository(session_factory)

    first = repository.upsert(
        LeadDraft(ContactType.PHONE, "17612345678", "人工智能", "第一次"),
        conversation_id="c1",
    )
    second = repository.upsert(
        LeadDraft(ContactType.PHONE, "17612345678", "后端开发", "第二次"),
        conversation_id="c1",
    )

    assert first.lead_id == second.lead_id
    with session_factory() as session:
        rows = list(session.scalars(select(Lead)))
    assert len(rows) == 1
    assert rows[0].intent_direction == "后端开发"
    assert rows[0].remark == "第二次"
    assert rows[0].follow_status == "new"
    assert rows[0].conversation_id == "c1"


def test_find_by_conversation_returns_stored_leads(session_factory) -> None:
    repository = SqlLeadRepository(session_factory)
    repository.upsert(
        LeadDraft(ContactType.WECHAT, "coder_2026", "前端开发"),
        conversation_id="c1",
    )

    leads = repository.find_by_conversation("c1")

    assert len(leads) == 1
    assert leads[0].contact_type is ContactType.WECHAT
    assert leads[0].contact_value == "coder_2026"


def test_append_turn_writes_user_and_assistant_pair(session_factory) -> None:
    repository = SqlConversationLogRepository(session_factory)
    sources = [{"faqId": "faq-1", "title": "怎么报名？", "snippet": "三步。", "score": 0.9}]
    meta = {"intent": "direction_guide", "subject": None}

    assistant_id = repository.append_turn(
        conversation_id="c1",
        user_message="你好",
        assistant_message="你好呀",
        sources=sources,
        meta=meta,
    )

    with session_factory() as session:
        rows = list(
            session.scalars(
                select(ConversationMessage).order_by(ConversationMessage.create_time.asc())
            )
        )
    assert len(rows) == 2
    assert [row.role for row in rows] == ["user", "assistant"]
    assert all(row.source == "sales" for row in rows)
    assert all(row.user_id is None for row in rows)
    assert rows[0].sources == []
    assert rows[0].meta is None
    assert rows[1].sources == sources
    assert rows[1].meta == meta
    assert assistant_id == rows[1].message_id


def test_vip_report_marks_lead_reported(session_factory) -> None:
    leads = SqlLeadRepository(session_factory)
    stored = leads.upsert(
        LeadDraft(ContactType.WECHAT, "coder_2026"),
        conversation_id="c1",
    )
    reporter = LoggingVipReporter(session_factory)

    assert reporter.report(stored) is True

    with session_factory() as session:
        row = session.scalar(select(Lead).where(Lead.lead_id == stored.lead_id))
    assert row is not None
    assert row.vip_reported is True
