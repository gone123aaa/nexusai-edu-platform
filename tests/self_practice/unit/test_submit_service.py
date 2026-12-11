"""提交/回顾类用例编排单测：submit / history / detail。

覆盖：答案覆盖校验（40000）、会话归属与重复提交（40300/40900）、判分汇总
（§4.3）、LLM 不可用降级 pending_review（ACC-013 / 不返回 50001）、
历史仅已提交倒序、详情仅本人已提交（40400）。
"""

from datetime import UTC, datetime

import pytest

from contexts.self_practice.application.service import PracticeService
from contexts.self_practice.domain.ports import (
    GradeResult,
    GradeStatus,
    PracticeSession,
    PracticeSummary,
    QuestionType,
)
from shared.common.exception.base import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    LLMUnavailableError,
    NotFoundError,
)
from shared.common.exception.codes import ErrorCode
from tests.self_practice.fakes import (
    FakeGradingPort,
    FakePracticeRepository,
    FakeQuestionGenerationPort,
    FakeVideoContentPort,
    make_question,
)

TOKEN = "test-token"
COURSE = "c1"
STUDENT = "s1"


def make_session(practice_id="p1", student_id=STUDENT, status="in_progress"):
    return PracticeSession(
        practice_id=practice_id,
        student_id=student_id,
        course_id=COURSE,
        course_title="课程一",
        chapter_id=None,
        video_ids=["v1"],
        session_type="practice",
        status=status,
        started_at=datetime.now(UTC),
        submitted_at=None,
        total_score=None,
        full_score=None,
        pending_review_count=0,
    )


def make_service(*, questions=None, session=None, grading=None, repo=None):
    return PracticeService(
        video_content=FakeVideoContentPort([]),
        purchased_course=None,
        generation=FakeQuestionGenerationPort(),
        grading=grading or FakeGradingPort(),
        repository=repo
        or FakePracticeRepository(
            sessions=[session] if session else [],
            questions=questions or [],
        ),
        min_minutes=45,
        max_minutes=120,
        practice_daily_limit=2,
        exam_daily_limit=1,
        progress_threshold=80.0,
    )


class TestSubmit:
    def test_happy_path_grades_all(self) -> None:
        questions = [make_question("q1"), make_question("q2")]
        grading = FakeGradingPort()
        repo = FakePracticeRepository(sessions=[make_session()], questions=questions)
        service = make_service(questions=questions, grading=grading, repo=repo)
        answers = [{"questionId": "q1", "answer": [0]}, {"questionId": "q2", "answer": [0]}]
        result = service.submit(TOKEN, STUDENT, "p1", answers)
        assert result.total_score == 2.0
        assert result.full_score == 2.0
        assert result.pending_review_count == 0
        assert repo.saved_submission is not None

    def test_pending_review_not_counted(self) -> None:
        questions = [make_question("q1"), make_question("q2")]
        grading = FakeGradingPort()
        grading.grade_impl = lambda q, a: GradeResult(
            question_id=q.question_id or "",
            status=GradeStatus.PENDING_REVIEW,
            is_correct=None,
            score=None,
            full_score=1.0,
            feedback="待人工复核",
        )
        repo = FakePracticeRepository(sessions=[make_session()], questions=questions)
        answers = [{"questionId": "q1", "answer": [0]}, {"questionId": "q2", "answer": [0]}]
        result = make_service(questions=questions, grading=grading, repo=repo).submit(
            TOKEN, STUDENT, "p1", answers
        )
        assert result.total_score == 0.0
        assert result.full_score == 0.0
        assert result.pending_review_count == 2

    def test_llm_unavailable_degrades_not_50001(self) -> None:
        """LLM 不可用 → 主观题 pending_review，不抛 50001（ACC-013）。"""
        questions = [make_question("q1", QuestionType.SHORT_ANSWER)]
        grading = FakeGradingPort()
        grading.grade_impl = lambda q, a: (_ for _ in ()).throw(LLMUnavailableError())
        repo = FakePracticeRepository(sessions=[make_session()], questions=questions)
        result = make_service(questions=questions, grading=grading, repo=repo).submit(
            TOKEN, STUDENT, "p1", [{"questionId": "q1", "answer": "作答"}]
        )
        assert result.pending_review_count == 1
        assert result.results[0].is_correct is None
        assert result.results[0].score is None
        assert result.results[0].status is GradeStatus.PENDING_REVIEW

    def test_missing_answer_rejected(self) -> None:
        questions = [make_question("q1"), make_question("q2")]
        repo = FakePracticeRepository(sessions=[make_session()], questions=questions)
        with pytest.raises(BadRequestError) as exc:
            make_service(questions=questions, repo=repo).submit(
                TOKEN, STUDENT, "p1", [{"questionId": "q1", "answer": [0]}]
            )
        assert exc.value.code == ErrorCode.BAD_REQUEST

    def test_duplicate_answer_rejected(self) -> None:
        questions = [make_question("q1")]
        repo = FakePracticeRepository(sessions=[make_session()], questions=questions)
        with pytest.raises(BadRequestError):
            make_service(questions=questions, repo=repo).submit(
                TOKEN,
                STUDENT,
                "p1",
                [
                    {"questionId": "q1", "answer": [0]},
                    {"questionId": "q1", "answer": [1]},
                ],
            )

    def test_already_submitted_conflict(self) -> None:
        questions = [make_question("q1")]
        repo = FakePracticeRepository(
            sessions=[make_session(status="submitted")], questions=questions
        )
        with pytest.raises(ConflictError) as exc:
            make_service(questions=questions, repo=repo).submit(
                TOKEN, STUDENT, "p1", [{"questionId": "q1", "answer": [0]}]
            )
        assert exc.value.code == ErrorCode.PRACTICE_ALREADY_SUBMITTED

    def test_other_student_forbidden(self) -> None:
        questions = [make_question("q1")]
        repo = FakePracticeRepository(
            sessions=[make_session(student_id="other")], questions=questions
        )
        with pytest.raises(ForbiddenError):
            make_service(questions=questions, repo=repo).submit(
                TOKEN, STUDENT, "p1", [{"questionId": "q1", "answer": [0]}]
            )

    def test_not_found(self) -> None:
        with pytest.raises(NotFoundError):
            make_service().submit(TOKEN, STUDENT, "missing", [])


class TestHistory:
    def test_filters_by_session_type(self) -> None:
        summaries = [
            PracticeSummary(
                "p1",
                "practice",
                "课程一",
                "submitted",
                datetime.now(UTC),
                datetime.now(UTC),
                1.0,
                1.0,
                0,
            ),
            PracticeSummary(
                "p2",
                "chapter_exam",
                "课程一",
                "submitted",
                datetime.now(UTC),
                datetime.now(UTC),
                2.0,
                3.0,
                0,
            ),
        ]
        repo = FakePracticeRepository(summaries=summaries)
        result = make_service(repo=repo).history(STUDENT, "chapter_exam")
        assert [s.practice_id for s in result.sessions] == ["p2"]

    def test_invalid_session_type(self) -> None:
        with pytest.raises(BadRequestError) as exc:
            make_service().history(STUDENT, "invalid")
        assert exc.value.code == ErrorCode.BAD_REQUEST


class TestDetail:
    def test_returns_detail(self) -> None:
        session = make_session(status="submitted")
        questions = [make_question("q1")]
        grading = FakeGradingPort()
        result = make_service(questions=questions, session=session, grading=grading).detail(
            TOKEN, STUDENT, "p1"
        )
        assert result.practice_id == "p1"
        assert result.status == "submitted"

    def test_in_progress_not_found(self) -> None:
        with pytest.raises(NotFoundError):
            make_service(session=make_session(status="in_progress")).detail(TOKEN, STUDENT, "p1")
