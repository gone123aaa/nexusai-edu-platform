from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import shared.infrastructure.db.models  # noqa: F401
from contexts.teaching_assistant.infrastructure.weakness_reader import (
    SqlAlchemyStudentWeaknessReader,
)
from shared.infrastructure.db.base import Base
from shared.infrastructure.db.models.practice import (
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
)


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


def _seed_question(
    session: Session,
    *,
    question_id: str,
    course_id: str,
    stem: str,
    video_id: str | None = "v1",
    question_type: str = "short_answer",
) -> None:
    session.add(
        PracticeQuestion(
            question_id=question_id,
            video_id=video_id,
            course_id=course_id,
            question_type=question_type,
            content={"stem": stem},
            reference_answer="参考答案",
            explanation="解析",
            origin="practice",
            first_practice_id="p-seed",
            status="active",
        )
    )


def test_weakness_reader_computes_weak_courses_and_recent_wrong_questions(
    db_session: Session,
) -> None:
    base_time = datetime(2026, 12, 17, 8, 0, tzinfo=UTC)

    # Course A (weak: 1/3 = 33.3% < 60%)
    db_session.add(
        PracticeSession(
            practice_id="p-a",
            student_id="stu-1",
            course_id="course-a",
            course_title="第五模块：Transformer 热身赛",
            session_type="practice",
            status="submitted",
            started_at=base_time,
            submitted_at=base_time,
        )
    )
    # Course B (not weak: 3/5 = 60.0%, strictly < 60% required)
    db_session.add(
        PracticeSession(
            practice_id="p-b",
            student_id="stu-1",
            course_id="course-b",
            course_title="Java 基础",
            session_type="chapter_exam",
            status="submitted",
            started_at=base_time,
            submitted_at=base_time,
        )
    )
    # Unsubmitted session -> must be ignored
    db_session.add(
        PracticeSession(
            practice_id="p-draft",
            student_id="stu-1",
            course_id="course-c",
            course_title="未提交课程",
            session_type="practice",
            status="in_progress",
            started_at=base_time,
        )
    )
    # Other student's session -> must be isolated
    db_session.add(
        PracticeSession(
            practice_id="p-other",
            student_id="stu-2",
            course_id="course-a",
            course_title="第五模块：Transformer 热身赛",
            session_type="practice",
            status="submitted",
            started_at=base_time,
            submitted_at=base_time,
        )
    )

    for idx in range(1, 10):
        _seed_question(
            db_session,
            question_id=f"q-{idx}",
            course_id="course-a" if idx <= 4 else ("course-b" if idx <= 8 else "course-c"),
            stem=f"知识点题目 {idx}",
        )

    # Course A: 1 right, 2 wrong, 1 pending_review (ignored) -> 1/3 = 33.3%
    db_session.add_all(
        [
            PracticeAnswer(
                answer_id="a1",
                practice_id="p-a",
                question_id="q-1",
                student_id="stu-1",
                answer_content="ok",
                grade_status="graded",
                is_correct=True,
                score=1.0,
                full_score=1.0,
                feedback="",
                answered_at=base_time + timedelta(minutes=1),
            ),
            PracticeAnswer(
                answer_id="a2",
                practice_id="p-a",
                question_id="q-2",
                student_id="stu-1",
                answer_content="bad",
                grade_status="graded",
                is_correct=False,
                score=0.0,
                full_score=1.0,
                feedback="混淆了 Q 和 K 的作用",
                answered_at=base_time + timedelta(minutes=2),
            ),
            PracticeAnswer(
                answer_id="a3",
                practice_id="p-a",
                question_id="q-3",
                student_id="stu-1",
                answer_content="bad",
                grade_status="graded",
                is_correct=False,
                score=0.0,
                full_score=1.0,
                feedback="漏了缩放因子 sqrt(d_k)",
                answered_at=base_time + timedelta(minutes=3),
            ),
            PracticeAnswer(
                answer_id="a4",
                practice_id="p-a",
                question_id="q-4",
                student_id="stu-1",
                answer_content="pending",
                grade_status="pending_review",
                is_correct=None,
                score=None,
                full_score=1.0,
                feedback="",
                answered_at=base_time + timedelta(minutes=4),
            ),
            # Course B: 3 right, 2 wrong -> exactly 60%, not weak
            *[
                PracticeAnswer(
                    answer_id=f"b{i}",
                    practice_id="p-b",
                    question_id=f"q-{4 + i}",
                    student_id="stu-1",
                    answer_content="ans",
                    grade_status="graded",
                    is_correct=i <= 3,
                    score=1.0 if i <= 3 else 0.0,
                    full_score=1.0,
                    feedback="" if i <= 3 else "边界条件遗漏",
                    answered_at=base_time + timedelta(minutes=10 + i),
                )
                for i in range(1, 5)
            ],
            PracticeAnswer(
                answer_id="b5",
                practice_id="p-b",
                question_id="q-5",
                student_id="stu-1",
                answer_content="ans",
                grade_status="graded",
                is_correct=False,
                score=0.0,
                full_score=1.0,
                feedback="类型转换错误",
                answered_at=base_time + timedelta(minutes=15),
            ),
            # Unsubmitted course C wrong answer -> ignored
            PracticeAnswer(
                answer_id="c1",
                practice_id="p-draft",
                question_id="q-9",
                student_id="stu-1",
                answer_content="bad",
                grade_status="graded",
                is_correct=False,
                score=0.0,
                full_score=1.0,
                feedback="不应出现",
                answered_at=base_time + timedelta(minutes=20),
            ),
            # Other student's wrong answer -> isolated
            PracticeAnswer(
                answer_id="o1",
                practice_id="p-other",
                question_id="q-1",
                student_id="stu-2",
                answer_content="bad",
                grade_status="graded",
                is_correct=False,
                score=0.0,
                full_score=1.0,
                feedback="他人错题不应泄漏",
                answered_at=base_time + timedelta(minutes=25),
            ),
        ]
    )
    db_session.commit()

    reader = SqlAlchemyStudentWeaknessReader(db_session)
    profile = reader.get_weakness_profile("stu-1", course_id="course-a")

    assert len(profile.weak_courses) == 1
    assert profile.total_graded_count == 8
    assert profile.weak_courses[0].course_id == "course-a"
    assert profile.weak_courses[0].graded_count == 3
    assert profile.weak_courses[0].wrong_count == 2
    assert profile.weak_courses[0].accuracy == pytest.approx(1 / 3)

    # Current course_id ('course-a') wrong questions are prioritized first, newest first
    stems = [q.stem for q in profile.recent_wrong_questions]
    assert stems[:2] == ["知识点题目 3", "知识点题目 2"]
    assert all(q.feedback != "不应出现" for q in profile.recent_wrong_questions)
    assert all(q.feedback != "他人错题不应泄漏" for q in profile.recent_wrong_questions)
