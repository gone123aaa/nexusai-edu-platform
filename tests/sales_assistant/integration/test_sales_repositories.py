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


def test_sales_chat_service_persists_leads_to_db_for_direct_and_mixed_turns(
    session_factory,
) -> None:
    from contexts.sales_assistant.application.services import SalesChatService
    from contexts.sales_assistant.domain import rules
    from contexts.sales_assistant.domain.models import FaqHit, Intent, IntentDecision
    from contexts.sales_assistant.infrastructure.state import MemoryConversationStateStore
    from shared.infrastructure.memory.in_memory import InMemoryStore

    tree = rules.parse_subject_tree(
        {
            "subjects": [
                {
                    "id": "1",
                    "title": "人工智能",
                    "children": [{"id": "11", "title": "大模型应用开发岗"}],
                }
            ]
        }
    )

    class _TreePort:
        def load(self):
            return tree

    class _CatalogPort:
        def list_courses(self, selection):
            return []

    class _FaqPort:
        def search(self, query: str, *, top_k: int = 3):
            return [FaqHit("faq-enroll-01", "报名流程", "先交费再报到。", 0.9)]

    class _Replier:
        def __init__(self) -> None:
            self.seen_lead_captured: list[bool] = []

        def stream_reply(self, facts):
            self.seen_lead_captured.append(facts.state.lead_captured)
            yield "报名流程说明"

    class _Classifier:
        def __init__(self) -> None:
            self.decision = IntentDecision(Intent.ENROLLMENT_FAQ)

        def classify(self, message: str, state):
            return self.decision

    classifier = _Classifier()
    replier = _Replier()
    lead_repo = SqlLeadRepository(session_factory)
    service = SalesChatService(
        tree_port=_TreePort(),
        classifier=classifier,
        catalog=_CatalogPort(),
        faq_retriever=_FaqPort(),
        reply_generator=replier,
        lead_repository=lead_repo,
        vip_reporter=LoggingVipReporter(session_factory),
        conversation_log=SqlConversationLogRepository(session_factory),
        state_store=MemoryConversationStateStore(InMemoryStore()),
    )

    conv_id = "conv-lead-db-e2e"

    # Turn 1: enrollment FAQ without contact -> no DB lead row yet
    done1 = list(service.prepare(conv_id, "怎么报名").events())[-1]
    assert done1.lead_captured is False
    assert replier.seen_lead_captured == [False]
    assert lead_repo.find_by_conversation(conv_id) == []

    # Turn 2: quick-form phone message -> persisted into DB with vip_reported=True
    classifier.decision = IntentDecision(Intent.LEAD_CAPTURE)
    done2 = list(service.prepare(conv_id, "我的手机号是 17612345678，请安排老师联系我").events())[
        -1
    ]
    assert done2.lead_captured is True

    # Turn 3: quick-form WeChat message -> also persisted into DB
    done3 = list(service.prepare(conv_id, "我的微信号是 coder_2026，请安排老师联系我").events())[-1]
    assert done3.lead_captured is True

    # Turn 4: mixed FAQ + phone message -> answers FAQ AND persists phone into DB
    classifier.decision = IntentDecision(Intent.ENROLLMENT_FAQ)
    done4 = list(service.prepare(conv_id, "入学流程呢，手机 17687654321").events())[-1]
    assert done4.intent is Intent.ENROLLMENT_FAQ
    assert done4.lead_captured is True
    assert replier.seen_lead_captured[-1] is True

    with session_factory() as session:
        rows = list(
            session.scalars(
                select(Lead).where(Lead.conversation_id == conv_id).order_by(Lead.created_at.asc())
            )
        )
    assert [
        (row.contact_type, row.contact_value, row.vip_reported, row.follow_status) for row in rows
    ] == [
        ("phone", "17612345678", True, "new"),
        ("wechat", "coder_2026", True, "new"),
        ("phone", "17687654321", True, "new"),
    ]
