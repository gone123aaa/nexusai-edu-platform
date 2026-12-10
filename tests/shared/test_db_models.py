from pathlib import Path

from sqlalchemy import inspect
from sqlalchemy.orm import Session

from shared.infrastructure.db.models import (
    AdminTask,
    AdminUser,
    ConversationMessage,
    Lead,
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
    PracticeSessionQuestion,
)
from shared.infrastructure.db.session import create_db_engine, init_db, reset_db_state

EXPECTED_TABLES = {
    "practice_session",
    "practice_question",
    "practice_session_question",
    "practice_answer",
    "conversation_message",
    "lead",
    "admin_user",
    "admin_task",
}


def test_init_db_creates_all_eight_tables_and_supports_roundtrip(tmp_path: Path) -> None:
    db_file = tmp_path / "mbz_test.db"
    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    try:
        init_db(engine)
        table_names = set(inspect(engine).get_table_names())
        assert EXPECTED_TABLES.issubset(table_names)

        with Session(engine) as session:
            session.add(
                PracticeSession(
                    practice_id="pr-1",
                    student_id="2130590656793587714",
                    course_id="1947866074820304898",
                    course_title="第五模块: Transformer热身赛",
                    video_ids=["2038618646899777537"],
                    session_type="practice",
                )
            )
            session.add(
                PracticeQuestion(
                    question_id="q-1",
                    video_id="2038618646899777537",
                    course_id="1947866074820304898",
                    question_type="multi_choice",
                    content={"stem": "test", "options": ["A", "B", "C", "D"]},
                    reference_answer=[0],
                    first_practice_id="pr-1",
                )
            )
            session.flush()
            session.add(
                PracticeSessionQuestion(
                    practice_id="pr-1",
                    question_id="q-1",
                    sort_order=1,
                    video_id="2038618646899777537",
                )
            )
            session.add(
                PracticeAnswer(
                    answer_id="ans-1",
                    practice_id="pr-1",
                    question_id="q-1",
                    student_id="2130590656793587714",
                    answer_content=[0],
                    is_correct=True,
                    score=1.0,
                )
            )
            session.add(
                ConversationMessage(
                    message_id="msg-1",
                    conversation_id="conv-1",
                    user_id="2130590656793587714",
                    role="user",
                    message="什么是自注意力？",
                    source="teaching",
                )
            )
            session.add(
                Lead(
                    lead_id="lead-1",
                    conversation_id="conv-sales-1",
                    contact_type="phone",
                    contact_value="13800138000",
                    intent_direction="人工智能",
                )
            )
            session.add(
                AdminUser(
                    user_id="u-1",
                    username="admin",
                    password_hash="hashed",
                    role="admin",
                )
            )
            session.add(
                AdminTask(
                    task_id="t-1",
                    task_type="rebuild_teaching_index",
                    status="pending",
                )
            )
            session.commit()

            assert session.get(PracticeSession, "pr-1") is not None
            assert session.get(ConversationMessage, "msg-1") is not None
            assert session.get(Lead, "lead-1") is not None
            assert session.get(AdminUser, "u-1") is not None
    finally:
        engine.dispose()
        reset_db_state()
