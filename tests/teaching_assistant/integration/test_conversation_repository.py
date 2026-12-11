from datetime import UTC, datetime

from sqlalchemy.orm import Session, sessionmaker

from contexts.teaching_assistant.domain.models import (
    ConversationMessage,
    MessageRole,
    SourceItem,
)
from contexts.teaching_assistant.infrastructure.repositories import (
    SqlAlchemyConversationRepository,
)
from shared.infrastructure.db.models.teaching import ConversationMessage as MessageModel
from shared.infrastructure.db.session import create_db_engine, init_db


def _session_factory(tmp_path) -> sessionmaker[Session]:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'teaching.db'}")
    init_db(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)


def _source() -> SourceItem:
    return SourceItem(
        title="为什么需要多头注意力",
        snippet="多头注意力从不同表示子空间关注输入。",
        score=0.91,
        doc_name="transformer.md",
        heading_path=("课程", "6.1 为什么需要多头注意力"),
        chunk_id="chunk-1",
        video_id="video-1",
    )


def _message(
    message_id: str,
    *,
    student_id: str = "student-1",
    conversation_id: str = "conversation-1",
    role: MessageRole = MessageRole.USER,
    message: str = "问题",
    minute: int = 0,
    sources: tuple[SourceItem, ...] = (),
) -> ConversationMessage:
    return ConversationMessage(
        message_id=message_id,
        conversation_id=conversation_id,
        student_id=student_id,
        role=role,
        message=message,
        sources=sources,
        created_at=datetime(2026, 12, 10, 12, minute, tzinfo=UTC),
    )


def test_repository_saves_and_lists_only_current_students_teaching_history(tmp_path) -> None:
    session_factory = _session_factory(tmp_path)
    with session_factory() as session:
        repository = SqlAlchemyConversationRepository(session)
        repository.save_exchange(
            _message("user-1"),
            _message(
                "assistant-1",
                role=MessageRole.ASSISTANT,
                message="基于课件的完整回答",
                minute=1,
                sources=(_source(),),
            ),
        )
        repository.save_exchange(
            _message(
                "other-user",
                student_id="student-2",
                conversation_id="conversation-2",
                minute=2,
            ),
            _message(
                "other-assistant",
                student_id="student-2",
                conversation_id="conversation-2",
                role=MessageRole.ASSISTANT,
                minute=3,
            ),
        )
        session.add(
            MessageModel(
                message_id="sales-1",
                conversation_id="conversation-1",
                user_id=None,
                role="user",
                message="营销问题",
                source="sales",
                sources=None,
                meta={"intent": "course_intro"},
                create_time=datetime(2026, 12, 10, 12, 4, tzinfo=UTC),
            )
        )
        session.commit()

        page = repository.list_conversations("student-1", 1, 20)

        assert page.total == 1
        assert len(page.items) == 1
        summary = page.items[0]
        assert summary.conversation_id == "conversation-1"
        assert summary.title == "问题"
        assert summary.last_message == "基于课件的完整回答"
        assert summary.message_count == 2
        assert repository.is_owned_by_other_student("conversation-2", "student-1")
        assert not repository.is_owned_by_other_student("conversation-1", "student-1")


def test_repository_orders_messages_and_normalizes_null_sources(tmp_path) -> None:
    session_factory = _session_factory(tmp_path)
    with session_factory() as session:
        session.add_all(
            [
                MessageModel(
                    message_id="assistant-2",
                    conversation_id="conversation-1",
                    user_id="student-1",
                    role="assistant",
                    message="回答",
                    source="teaching",
                    sources=[_source().to_mapping()],
                    meta=None,
                    create_time=datetime(2026, 12, 10, 12, 0, 0, 2, tzinfo=UTC),
                ),
                MessageModel(
                    message_id="user-1",
                    conversation_id="conversation-1",
                    user_id="student-1",
                    role="user",
                    message="问题",
                    source="teaching",
                    sources=None,
                    meta=None,
                    create_time=datetime(2026, 12, 10, 12, 0, 0, 1, tzinfo=UTC),
                ),
            ]
        )
        session.commit()
        repository = SqlAlchemyConversationRepository(session)

        page = repository.list_messages("student-1", "conversation-1", 1, 50)

        assert page is not None
        assert [item.message_id for item in page.items] == ["user-1", "assistant-2"]
        assert page.items[0].sources == ()
        assert page.items[1].sources[0].chunk_id == "chunk-1"
        assert repository.list_messages("student-2", "conversation-1", 1, 50) is None


def test_repository_delete_only_removes_current_students_teaching_rows(tmp_path) -> None:
    session_factory = _session_factory(tmp_path)
    with session_factory() as session:
        repository = SqlAlchemyConversationRepository(session)
        repository.save_exchange(
            _message("user-1"),
            _message("assistant-1", role=MessageRole.ASSISTANT, minute=1),
        )
        session.add(
            MessageModel(
                message_id="sales-1",
                conversation_id="conversation-1",
                user_id=None,
                role="user",
                message="营销问题",
                source="sales",
                sources=[],
                meta=None,
                create_time=datetime(2026, 12, 10, 12, 2, tzinfo=UTC),
            )
        )
        session.commit()

        deleted = repository.delete_conversation("student-1", "conversation-1")

        assert deleted == 2
        assert session.query(MessageModel).filter_by(message_id="sales-1").count() == 1
        assert repository.delete_conversation("student-1", "conversation-1") == 0
