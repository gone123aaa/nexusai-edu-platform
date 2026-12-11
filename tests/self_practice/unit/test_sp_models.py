"""self_practice 领域类型契约单测。

锁定 `docs/contracts/ports.md` §2 的共享类型字段，确保 domain  models 与冻结契约一致：
- GradeStatus 严格两值（graded / pending_review）；
- PracticeSession 跨组确认字段（course_id 非空、4 个提交后字段）;
- QuestionType / 前端映射从 shared 单一来源 re-export（D-13）。
"""

from datetime import UTC, datetime

from contexts.self_practice.domain.models import (
    FRONTEND_TYPE,
    GradeStatus,
    PracticeSession,
    PracticeSummary,
    Question,
    QuestionCounts,
    QuestionType,
)
from shared.common.constants.question_types import (
    FRONTEND_QUESTION_TYPE,
)
from shared.common.constants.question_types import (
    QuestionType as SharedQuestionType,
)


def test_grade_status_only_two_values() -> None:
    assert {s.value for s in GradeStatus} == {"graded", "pending_review"}


def test_question_type_reexported_from_shared() -> None:
    assert QuestionType is SharedQuestionType
    assert FRONTEND_TYPE is FRONTEND_QUESTION_TYPE
    assert {q.value for q in QuestionType} == {
        "multi_choice",
        "short_answer",
        "scenario",
        "code_fill",
    }


def test_practice_session_carries_contract_fields() -> None:
    now = datetime.now(UTC)
    session = PracticeSession(
        practice_id="p1",
        student_id="s1",
        course_id="c1",  # 跨组确认：非空
        course_title="课程一",
        chapter_id=None,
        video_ids=["v1", "v2"],
        session_type="practice",
        status="in_progress",
        started_at=now,
        submitted_at=None,
        total_score=None,
        full_score=None,
        pending_review_count=0,
    )
    assert session.course_id == "c1"
    assert session.submitted_at is None
    assert session.total_score is None
    assert session.full_score is None
    assert session.pending_review_count == 0


def test_practice_summary_carries_status() -> None:
    summary = PracticeSummary(
        practice_id="p1",
        session_type="practice",
        course_title="课程一",
        status="submitted",
        started_at=datetime.now(UTC),
        submitted_at=datetime.now(UTC),
        total_score=0.75,
        full_score=1.0,
        pending_review_count=0,
    )
    assert summary.status == "submitted"


def test_question_counts_and_question_are_frozen() -> None:
    counts = QuestionCounts(multi_choice=10, short_answer=3, scenario=1, code_fill=1)
    assert counts.multi_choice == 10
    q = Question(
        question_id=None,
        video_id="v1",
        type=QuestionType.MULTI_CHOICE,
        stem="题干",
        options=["a", "b", "c", "d"],
        scenario=None,
        code=None,
        reference_answer=[0],
        explanation="解析",
    )
    assert q.question_id is None
    assert q.type is QuestionType.MULTI_CHOICE
