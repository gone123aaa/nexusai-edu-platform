"""`SqlAlchemyPracticeRecordReader` 的集成测试（临时 SQLite）。

覆盖契约 §5.1 的读取口径：
- 只读当前学员已提交、会话类型在白名单内的作答；
- 课程信息取自 `practice_session`，题干取自 `practice_question.content["stem"]`；
- `pending_review` 如实返回（由 domain 决定是否计入统计）；
- 按 `answered_at` 升序、同时间按 `answer_id` 升序；
- 未知题型跳过并记录 warning，不让脏数据拖垮整个学情接口。
"""

from datetime import datetime
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from contexts.learning_analytics.domain.models import GradeStatus
from contexts.learning_analytics.infrastructure.repositories import (
    SqlAlchemyPracticeRecordReader,
)
from shared.common.constants.question_types import QuestionType
from shared.infrastructure.db.base import Base
from shared.infrastructure.db.models import (  # noqa: F401  -- 注册全部表
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
    PracticeSessionQuestion,
)
from shared.infrastructure.db.session import create_db_engine

INCLUDED_TYPES = ("practice", "chapter_exam")


@pytest.fixture
def session(tmp_path: Path):
    """创建一份临时 SQLite 数据库并返回会话。"""
    engine = create_db_engine(f"sqlite:///{tmp_path / 'analytics_test.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db_session:
        yield db_session
    engine.dispose()


def add_answer(
    session: Session,
    *,
    answer_id: str,
    practice_id: str = "p1",
    question_id: str = "q1",
    student_id: str = "s1",
    course_id: str = "c1",
    course_title: str = "课程一",
    session_type: str = "practice",
    session_status: str = "submitted",
    question_type: str = "multi_choice",
    content: dict | None = None,
    grade_status: str = GradeStatus.GRADED.value,
    is_correct: bool | None = True,
    score: float | None = None,
    full_score: float = 1.0,
    answered_at: datetime | None = None,
) -> None:
    """插入一条会话 / 题目 / 作答；会话和题目按主键只插入一次。"""
    if session.get(PracticeSession, practice_id) is None:
        session.add(
            PracticeSession(
                practice_id=practice_id,
                student_id=student_id,
                course_id=course_id,
                course_title=course_title,
                session_type=session_type,
                status=session_status,
            )
        )
    if session.get(PracticeQuestion, question_id) is None:
        session.add(
            PracticeQuestion(
                question_id=question_id,
                course_id=course_id,
                question_type=question_type,
                content=content if content is not None else {},
                reference_answer={},
                first_practice_id=practice_id,
            )
        )
    session.add(
        PracticeAnswer(
            answer_id=answer_id,
            practice_id=practice_id,
            question_id=question_id,
            student_id=student_id,
            answer_content={},
            grade_status=grade_status,
            is_correct=is_correct,
            score=score,
            full_score=full_score,
            answered_at=answered_at or datetime(2026, 12, 9, 2, 0),
        )
    )
    session.commit()


class TestFilters:
    def test_reads_only_submitted_included_types_of_target_student(self, session: Session):
        add_answer(session, answer_id="a1", practice_id="p1")
        add_answer(
            session,
            answer_id="a2",
            practice_id="p2",
            question_id="q2",
            session_type="chapter_exam",
        )
        add_answer(
            session,
            answer_id="a3",
            practice_id="p3",
            question_id="q3",
            session_status="in_progress",
        )
        add_answer(
            session,
            answer_id="a4",
            practice_id="p4",
            question_id="q4",
            session_type="quiz",
        )
        add_answer(
            session,
            answer_id="a5",
            practice_id="p5",
            question_id="q5",
            student_id="s2",
        )

        reader = SqlAlchemyPracticeRecordReader(session)
        answers = reader.list_submitted_answers("s1", INCLUDED_TYPES)

        assert [answer.answer_id for answer in answers] == ["a1", "a2"]

    def test_empty_session_types_returns_empty_without_error(self, session: Session):
        add_answer(session, answer_id="a1")

        reader = SqlAlchemyPracticeRecordReader(session)

        assert reader.list_submitted_answers("s1", []) == []

    def test_no_records_returns_empty_list(self, session: Session):
        reader = SqlAlchemyPracticeRecordReader(session)

        assert reader.list_submitted_answers("s1", INCLUDED_TYPES) == []


class TestMapping:
    def test_maps_session_question_and_answer_fields(self, session: Session):
        answered_at = datetime(2026, 12, 9, 2, 0)
        add_answer(
            session,
            answer_id="a1",
            course_id="c1",
            course_title="课程一",
            question_type="short_answer",
            grade_status=GradeStatus.PENDING_REVIEW.value,
            is_correct=None,
            score=None,
            full_score=5.0,
            content={"stem": "请解释注意力机制？"},
            answered_at=answered_at,
        )

        [answer] = SqlAlchemyPracticeRecordReader(session).list_submitted_answers(
            "s1", INCLUDED_TYPES
        )

        assert answer.answer_id == "a1"
        assert answer.course_id == "c1"
        assert answer.course_title == "课程一"
        assert answer.question_type is QuestionType.SHORT_ANSWER
        assert answer.grade_status == GradeStatus.PENDING_REVIEW.value
        assert answer.is_correct is None
        assert answer.score is None
        assert answer.full_score == 5.0
        assert answer.answered_at == answered_at
        assert answer.question_stem == "请解释注意力机制？"

    def test_missing_stem_or_content_maps_to_empty_string(self, session: Session):
        add_answer(session, answer_id="a1", practice_id="p1", question_id="q1", content={})
        add_answer(
            session,
            answer_id="a2",
            practice_id="p2",
            question_id="q2",
            content={"options": ["A"]},
        )

        answers = SqlAlchemyPracticeRecordReader(session).list_submitted_answers(
            "s1", INCLUDED_TYPES
        )

        assert [answer.question_stem for answer in answers] == ["", ""]

    def test_keeps_graded_false_and_zero_score(self, session: Session):
        add_answer(
            session,
            answer_id="a1",
            question_type="scenario",
            is_correct=False,
            score=0.0,
            full_score=8.0,
            content={"stem": "场景题题干"},
        )

        [answer] = SqlAlchemyPracticeRecordReader(session).list_submitted_answers(
            "s1", INCLUDED_TYPES
        )

        assert answer.is_correct is False
        assert answer.score == 0.0
        assert answer.full_score == 8.0


class TestOrdering:
    def test_orders_by_answered_at_then_answer_id(self, session: Session):
        add_answer(
            session,
            answer_id="a3",
            practice_id="p3",
            question_id="q3",
            answered_at=datetime(2026, 12, 9, 3, 0),
        )
        add_answer(
            session,
            answer_id="a2",
            practice_id="p2",
            question_id="q2",
            answered_at=datetime(2026, 12, 9, 1, 0),
        )
        add_answer(
            session,
            answer_id="a1",
            practice_id="p1",
            question_id="q1",
            answered_at=datetime(2026, 12, 9, 1, 0),
        )

        answers = SqlAlchemyPracticeRecordReader(session).list_submitted_answers(
            "s1", INCLUDED_TYPES
        )

        assert [answer.answer_id for answer in answers] == ["a1", "a2", "a3"]


class TestDirtyData:
    def test_unknown_question_type_is_skipped_and_logged(self, session: Session, caplog):
        add_answer(session, answer_id="a1", practice_id="p1", question_id="q1")
        add_answer(
            session,
            answer_id="a2",
            practice_id="p2",
            question_id="q2",
            question_type="essay",
        )

        with caplog.at_level(
            "WARNING", logger="contexts.learning_analytics.infrastructure.repositories"
        ):
            answers = SqlAlchemyPracticeRecordReader(session).list_submitted_answers(
                "s1", INCLUDED_TYPES
            )

        assert [answer.answer_id for answer in answers] == ["a1"]
        assert "a2" in caplog.text
