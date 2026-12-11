"""P4 infrastructure 单测：外部课程适配器与 SQL 仓储。"""

from datetime import UTC, datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from contexts.self_practice.domain.models import (
    GradedAnswer,
    GradeResult,
    GradeStatus,
    PracticeSession,
    Question,
    QuestionType,
)
from contexts.self_practice.infrastructure.mbz_adapter import (
    MbzPurchasedCourseAdapter,
    MbzVideoContentAdapter,
)
from contexts.self_practice.infrastructure.repository import SqlPracticeRepository
from shared.infrastructure.db.base import Base
from shared.infrastructure.db.models import (  # noqa: F401 -- register tables
    PracticeAnswer,
    PracticeQuestion,
    PracticeSessionQuestion,
)


class StubMbzClient:
    def __init__(self, payload: object) -> None:
        self.payload = payload
        self.calls: list[tuple[str, dict, str | None]] = []

    def post(self, path: str, body=None, *, token: str | None = None):
        self.calls.append((path, dict(body or {}), token))
        return self.payload


def test_video_adapter_maps_external_fields() -> None:
    client = StubMbzClient(
        {
            "items": [
                {
                    "id": 1949536597392482306,
                    "courseId": 1947866074820304898,
                    "chapterId": 1949536597392482305,
                    "title": "seq2seq模型架构",
                    "sort": 1,
                    "duration": 431.019,
                    "courseDocument": "讲解内容",
                    "summary": "知识点摘要",
                    "progress": 89.0,
                }
            ]
        }
    )

    videos = MbzVideoContentAdapter(client).list_videos("tok", "1947866074820304898")

    assert len(videos) == 1
    video = videos[0]
    assert video.video_id == "1949536597392482306"
    assert video.course_id == "1947866074820304898"
    assert video.chapter_id == "1949536597392482305"
    assert video.duration_seconds == 431.019
    assert video.course_document == "讲解内容"
    assert video.progress == 89.0
    assert client.calls[0][0].endswith("/1947866074820304898/1/100")
    assert client.calls[0][2] == "tok"


def test_purchased_course_adapter_finds_course_and_missing() -> None:
    found = StubMbzClient(
        {
            "records": [
                {"id": 1947866074820304898, "title": "第五模块：Transformer 热身赛"},
                {"id": 2, "title": "其他课程"},
            ]
        }
    )
    adapter = MbzPurchasedCourseAdapter(found)

    course = adapter.get_purchased_course("tok", "1947866074820304898")
    assert course is not None
    assert course.course_id == "1947866074820304898"
    assert course.title == "第五模块：Transformer 热身赛"
    assert adapter.get_purchased_course("tok", "999") is None


def _session(session_id: str = "p1") -> PracticeSession:
    return PracticeSession(
        practice_id=session_id,
        student_id="s1",
        course_id="c1",
        course_title="课程一",
        chapter_id=None,
        video_ids=["v1"],
        session_type="practice",
        status="in_progress",
        started_at=datetime.now(UTC),
        submitted_at=None,
        total_score=None,
        full_score=None,
        pending_review_count=0,
    )


def test_sql_repository_round_trip() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        repo = SqlPracticeRepository(db)
        session = _session()
        question = Question(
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

        created = repo.create_session(session, [question])
        assert created.practice_id == "p1"
        assert question.question_id is not None

        stored = repo.get_session("p1")
        assert stored is not None
        assert stored.course_title == "课程一"
        assert repo.count_sessions_since("s1", "practice", datetime(2020, 1, 1, tzinfo=UTC)) == 1

        questions = repo.get_questions("p1")
        assert len(questions) == 1
        assert questions[0].question_id == question.question_id
        assert questions[0].type is QuestionType.MULTI_CHOICE

        reusable = repo.find_reusable_questions(["v1"], QuestionType.MULTI_CHOICE, 5)
        assert [q.question_id for q in reusable] == [question.question_id]

        result = GradeResult(
            question_id=question.question_id or "",
            status=GradeStatus.GRADED,
            is_correct=True,
            score=1.0,
            full_score=1.0,
            feedback="正确",
        )
        answer = GradedAnswer(question_id=question.question_id or "", answer=[0], result=result)
        repo.save_submission("p1", [answer], 1.0, 1.0)

        submitted = repo.get_session("p1")
        assert submitted is not None
        assert submitted.status == "submitted"
        assert submitted.submitted_at is not None
        assert repo.get_answers("p1")[0].result.score == 1.0
        history = repo.list_history("s1", None)
        assert len(history) == 1
        assert history[0].status == "submitted"
    engine.dispose()


def test_reused_question_not_reinserted_and_exam_origin_isolated() -> None:
    # P0 反馈：复用题（已有 question_id）只建关联不重复入库；考试题 origin 不污染复用池。
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        repo = SqlPracticeRepository(db)
        existing = Question(
            question_id="reused-q",
            video_id="v1",
            type=QuestionType.MULTI_CHOICE,
            stem="旧题",
            options=["a", "b", "c", "d"],
            scenario=None,
            code=None,
            reference_answer=[0],
            explanation="解析",
        )
        practice_session = _session("p-reuse")
        repo.create_session(practice_session, [existing])
        assert len(repo.get_questions("p-reuse")) == 1

        # 第二次会话复用同一道题：不应主键冲突、题库仍只有 1 题。
        second = _session("p-reuse2")
        repo.create_session(second, [existing])
        assert len(repo.get_questions("p-reuse2")) == 1

        from sqlalchemy import select

        from shared.infrastructure.db.models import PracticeQuestion as PQ

        all_questions = list(db.scalars(select(PQ)).all())
        assert len(all_questions) == 1

        # 考试题 origin 用 session_type，不写 practice，find_reusable 查不到。
        base_session = _session("e1")
        exam_session = PracticeSession(**{**base_session.__dict__, "session_type": "chapter_exam"})
        fresh = Question(
            question_id=None,
            video_id=None,
            type=QuestionType.MULTI_CHOICE,
            stem="考试新题",
            options=["a", "b", "c", "d"],
            scenario=None,
            code=None,
            reference_answer=[0],
            explanation="解析",
        )
        repo.create_session(exam_session, [fresh])
        exam_rows = list(db.scalars(select(PQ).where(PQ.question_id == fresh.question_id)).all())
        assert exam_rows[0].origin == "chapter_exam"
        # 复用池只认 origin=practice，考试题不会被 find_reusable 捞出。
        reusable_ids = {
            q.question_id
            for q in repo.find_reusable_questions(["v1", "ignored"], QuestionType.MULTI_CHOICE, 10)
        }
        assert fresh.question_id not in reusable_ids
    engine.dispose()
