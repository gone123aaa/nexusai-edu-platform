"""Repository tests: lead contact visibility (D-32), source isolation, and id/ISO mapping."""

from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from contexts.admin_console.infrastructure.repositories import (
    SqlConversationRepository,
    SqlLeadRepository,
    SqlQuestionRepository,
)
from shared.infrastructure.db.models import ConversationMessage, Lead, PracticeQuestion


def _seed_questions(session: Session) -> None:
    session.add(
        PracticeQuestion(
            question_id="q-1001",
            video_id="1949536597392482306",
            course_id="1947866074820304898",
            question_type="multi_choice",
            content={"stem": "关于 Transformer 的说法？", "options": ["A", "B"]},
            reference_answer=[0],
            first_practice_id="pr-1",
            status="active",
        )
    )
    session.add(
        PracticeQuestion(
            question_id="q-1002",
            video_id="1949536597392482306",
            course_id="1947866074820304898",
            question_type="scenario",
            content={"stem": "场景题？"},
            reference_answer="略",
            first_practice_id="pr-1",
            status="deprecated",
        )
    )
    session.commit()


def _seed_leads(session: Session) -> None:
    session.add(
        Lead(
            lead_id="lead-001",
            conversation_id="conv-sales-001",
            contact_type="phone",
            contact_value="13800138000",
            intent_direction="大模型应用开发岗",
            follow_status="new",
        )
    )
    session.commit()


def _seed_messages(session: Session) -> None:
    now = datetime.now(UTC)
    session.add(
        ConversationMessage(
            message_id="msg-001",
            conversation_id="conv-teaching-001",
            user_id="1947866000000000001",
            role="user",
            message="什么是多头注意力？",
            source="teaching",
            create_time=now - timedelta(minutes=1),
        )
    )
    session.add(
        ConversationMessage(
            message_id="msg-002",
            conversation_id="conv-teaching-001",
            user_id="1947866000000000001",
            role="assistant",
            message="通过多个并行的注意力头……",
            source="teaching",
            sources=[{"title": "Transformer原理", "snippet": "多头注意力", "score": 0.91}],
            create_time=now,
        )
    )
    session.add(
        ConversationMessage(
            message_id="msg-003",
            conversation_id="conv-sales-001",
            user_id="1947866000000000002",
            role="user",
            message="想了解进阶班",
            source="sales",
            create_time=now,
        )
    )
    session.commit()


def test_question_list_filter_and_status_update(admin_engine) -> None:
    with Session(admin_engine) as session:
        _seed_questions(session)
        repo = SqlQuestionRepository(session)
        page = repo.list_questions(None, None, "active", 1, 10)
        assert page.total == 1
        assert page.items[0].question_id == "q-1001"
        assert page.items[0].video_id == "1949536597392482306"

        filtered = repo.list_questions(None, "scenario", None, 1, 10)
        assert filtered.total == 1
        assert filtered.items[0].status == "deprecated"

        updated = repo.update_status("q-1001", "deprecated")
        assert updated is not None and updated.status == "deprecated"
        assert repo.find_by_id("q-missing") is None


def test_lead_returns_full_contact_and_follow_updates(admin_engine) -> None:
    with Session(admin_engine) as session:
        _seed_leads(session)
        repo = SqlLeadRepository(session)
        page = repo.list_leads(None, None, None, 1, 20)
        assert page.total == 1
        assert page.items[0].contact_value == "13800138000"

        updated = repo.update_follow("lead-001", "contacted", "已电话沟通")
        assert updated is not None
        assert updated.follow_status == "contacted"
        assert updated.follow_note == "已电话沟通"
        assert updated.contact_value == "13800138000"


def test_conversation_source_isolation_and_sources_passthrough(admin_engine) -> None:
    with Session(admin_engine) as session:
        _seed_messages(session)
        repo = SqlConversationRepository(session)

        teacher_page = repo.list_conversations(frozenset({"teaching"}), None, None, None, 1, 20)
        assert teacher_page.total == 1
        assert teacher_page.items[0].conversation_id == "conv-teaching-001"
        assert teacher_page.items[0].message_count == 2

        sales_page = repo.list_conversations(frozenset({"sales"}), None, None, None, 1, 20)
        assert sales_page.total == 1
        assert sales_page.items[0].conversation_id == "conv-sales-001"

        detail = repo.find_detail("conv-teaching-001")
        assert detail is not None
        assert detail.source == "teaching"
        assert len(detail.messages) == 2
        assert detail.messages[1].sources == [
            {"title": "Transformer原理", "snippet": "多头注意力", "score": 0.91}
        ]
        assert repo.find_detail("conv-missing") is None


def test_conversation_detail_orders_user_before_assistant_when_same_second(admin_engine) -> None:
    same_second = datetime(2026, 12, 12, 3, 21, 35, tzinfo=UTC)
    with Session(admin_engine) as session:
        # Insert assistant first with a smaller message_id to reproduce MySQL DATETIME truncation
        session.add_all(
            [
                ConversationMessage(
                    message_id="000-assistant",
                    conversation_id="conv-same-sec",
                    user_id=None,
                    role="assistant",
                    message="你好！我可以帮你了解课程方向。",
                    source="sales",
                    create_time=same_second,
                ),
                ConversationMessage(
                    message_id="zzz-user",
                    conversation_id="conv-same-sec",
                    user_id=None,
                    role="user",
                    message="你好",
                    source="sales",
                    create_time=same_second,
                ),
            ]
        )
        session.commit()

        repo = SqlConversationRepository(session)
        detail = repo.find_detail("conv-same-sec")
        assert detail is not None
        assert [m.role for m in detail.messages] == ["user", "assistant"]
        assert [m.message for m in detail.messages] == ["你好", "你好！我可以帮你了解课程方向。"]


def test_empty_sources_returns_empty_page(admin_engine) -> None:
    with Session(admin_engine) as session:
        repo = SqlConversationRepository(session)
        page = repo.list_conversations(frozenset(), None, None, None, 1, 20)
        assert page.total == 0
        assert page.items == ()


def test_lead_follow_persists_after_request_session_closed(
    admin_engine, admin_client, auth_headers
) -> None:
    """PATCH 跟进状态/备注后，请求 Session 关闭；新 Session 必须读到已落库的值（模拟刷新网页）。"""
    with Session(admin_engine) as seed:
        seed.add(
            Lead(
                lead_id="lead-commit-001",
                conversation_id="conv-sales-commit",
                contact_type="phone",
                contact_value="13900139000",
                intent_direction="大模型应用开发岗",
                follow_status="new",
                follow_note="",
            )
        )
        seed.commit()

    resp = admin_client.patch(
        "/api/v1/admin/leads/lead-commit-001/follow",
        json={"followStatus": "contacted", "followNote": "已电话确认意向"},
        headers=auth_headers,
    )
    assert resp.status_code == 200, resp.text

    # 模拟刷新网页后的新请求：全新 Session 读取，未 commit 的 flush 会在旧 Session close 时回滚
    with Session(admin_engine) as fresh:
        row = fresh.get(Lead, "lead-commit-001")
        assert row is not None
        assert row.follow_status == "contacted"
        assert row.follow_note == "已电话确认意向"


def test_question_status_persists_after_request_session_closed(
    admin_engine, admin_client, auth_headers
) -> None:
    """PATCH 上下架后，请求 Session 关闭；新 Session 必须读到已落库的状态（同源 Bug）。"""
    with Session(admin_engine) as seed:
        seed.add(
            PracticeQuestion(
                question_id="q-commit-001",
                video_id="1949536597392482306",
                course_id="1947866074820304898",
                question_type="multi_choice",
                content={"stem": "持久化测试题？", "options": ["A", "B"]},
                reference_answer=[0],
                first_practice_id="pr-commit-001",
                status="active",
            )
        )
        seed.commit()

    resp = admin_client.patch(
        "/api/v1/admin/questions/q-commit-001/status",
        json={"status": "deprecated"},
        headers=auth_headers,
    )
    assert resp.status_code == 200, resp.text

    with Session(admin_engine) as fresh:
        row = fresh.get(PracticeQuestion, "q-commit-001")
        assert row is not None
        assert row.status == "deprecated"
