from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import shared.infrastructure.db.models  # noqa: F401
from contexts.self_practice.domain.models import PracticeSession
from contexts.self_practice.domain.ports import Question
from contexts.self_practice.infrastructure.repository import SqlPracticeRepository
from shared.common.constants.question_types import QuestionType
from shared.infrastructure.db.base import Base


@pytest.fixture
def db_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _make_question(qid: str, stem: str) -> Question:
    return Question(
        question_id=qid,
        type=QuestionType.SHORT_ANSWER,
        stem=stem,
        options=[],
        scenario=None,
        code=None,
        reference_answer="参考答案",
        explanation="解析",
        video_id="v1",
    )


def _make_session(
    pid: str,
    student_id: str,
    course_id: str,
    started_at: datetime,
    session_type: str = "chapter_exam",
) -> PracticeSession:
    return PracticeSession(
        practice_id=pid,
        student_id=student_id,
        course_id=course_id,
        course_title="第五模块：Transformer 热身赛",
        chapter_id=None,
        video_ids=["v1"],
        session_type=session_type,
        status="submitted",
        started_at=started_at,
        submitted_at=started_at,
        total_score=60.0,
        full_score=100.0,
        pending_review_count=0,
    )


def test_list_course_question_stems_isolates_by_student_and_course(db_session: Session) -> None:
    repo = SqlPracticeRepository(db_session)
    base = datetime(2026, 12, 17, 8, 0, tzinfo=UTC)

    # stu-1 earlier exam on course-1
    repo.create_session(
        _make_session("p1", "stu-1", "course-1", base),
        [_make_question("q1", "stu-1 旧题 1"), _make_question("q2", "stu-1 旧题 2")],
    )
    # stu-1 newer exam on course-1 (reuses q1 to verify dedup)
    repo.create_session(
        _make_session("p2", "stu-1", "course-1", base + timedelta(hours=1)),
        [_make_question("q1", "stu-1 旧题 1"), _make_question("q3", "stu-1 新题 3")],
    )
    # stu-1 exam on a different course-2 -> must not leak into course-1
    repo.create_session(
        _make_session("p3", "stu-1", "course-2", base + timedelta(hours=2)),
        [_make_question("q4", "其他课程题")],
    )
    # stu-2 exam on course-1 -> must not leak into stu-1, and stu-3 must see empty
    repo.create_session(
        _make_session("p4", "stu-2", "course-1", base + timedelta(hours=3)),
        [_make_question("q5", "stu-2 的题")],
    )

    # New student (stu-3) has no history on course-1 even though stu-1 & stu-2 do
    assert repo.list_course_question_stems("stu-3", "course-1", 50) == []

    # stu-2 only sees their own stem
    assert repo.list_course_question_stems("stu-2", "course-1", 50) == ["stu-2 的题"]

    # stu-1 sees their own course-1 stems newest-session first, deduped
    stems = repo.list_course_question_stems("stu-1", "course-1", 50)
    assert stems == ["stu-1 新题 3", "stu-1 旧题 1", "stu-1 旧题 2"]
    assert repo.list_course_question_stems("stu-1", "course-1", 2) == [
        "stu-1 新题 3",
        "stu-1 旧题 1",
    ]
