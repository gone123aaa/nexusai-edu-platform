"""P3 编排测试用的 Fake 端口。

全部为内存实现，不依赖网络 / 数据库 / LLM（联调全程 Fake 的约定）。
"""

from __future__ import annotations

from datetime import datetime

from contexts.self_practice.domain.ports import (
    GradedAnswer,
    GradeResult,
    GradeStatus,
    PracticeSession,
    PracticeSummary,
    PurchasedCourse,
    Question,
    QuestionCounts,
    QuestionType,
    VideoContent,
)
from shared.common.exception.base import LLMUnavailableError


class FakeVideoContentPort:
    def __init__(self, videos: list[VideoContent]) -> None:
        self.videos = videos
        self.calls: list[tuple[str, str]] = []

    def list_videos(self, token: str, course_id: str) -> list[VideoContent]:
        self.calls.append((token, course_id))
        return list(self.videos)


class FakePurchasedCoursePort:
    def __init__(self, course: PurchasedCourse | None) -> None:
        self.course = course

    def get_purchased_course(self, token: str, course_id: str) -> PurchasedCourse | None:
        return self.course


class FakeQuestionGenerationPort:
    def __init__(self, questions: list[Question] | None = None) -> None:
        self.questions = questions or []
        self.plan_counts_calls: list[int] = []
        self.generate_chapter_calls = 0
        self.fail_generation = False

    def plan_counts(self, content_chars: int) -> QuestionCounts:
        self.plan_counts_calls.append(content_chars)
        return QuestionCounts(multi_choice=1, short_answer=1, scenario=1, code_fill=1)

    def generate_by_video(self, video: VideoContent, counts: QuestionCounts) -> list[Question]:
        if self.fail_generation:
            raise LLMUnavailableError("generation failed")
        return list(self.questions)

    def generate_from_document(self, document: str, counts: QuestionCounts) -> list[Question]:
        return list(self.questions)

    def generate_chapter_exam(
        self, videos: list[VideoContent], history_stems: list[str] | None = None
    ) -> list[Question]:
        self.generate_chapter_calls += 1
        self.last_history_stems = list(history_stems or [])
        return list(self.questions)


class FakeGradingPort:
    def __init__(self) -> None:
        self.calls: list[tuple[Question, object]] = []
        self.grade_impl = None

    def grade(self, question: Question, answer: list[int] | list[str] | str) -> GradeResult:
        self.calls.append((question, answer))
        if self.grade_impl:
            return self.grade_impl(question, answer)
        return GradeResult(
            question_id=question.question_id or "",
            status=GradeStatus.GRADED,
            is_correct=True,
            score=1.0,
            full_score=1.0,
            feedback="正确",
        )


class FakePracticeRepository:
    def __init__(
        self,
        sessions: list[PracticeSession] | None = None,
        questions: list[Question] | None = None,
        summaries: list[PracticeSummary] | None = None,
    ) -> None:
        self.sessions = {s.practice_id: s for s in (sessions or [])}
        self.questions = questions or []
        self.summaries = summaries or []
        self.session_count = 0
        self.saved_submission: tuple[str, list[GradedAnswer], float, float] | None = None

    def count_sessions_since(self, student_id: str, session_type: str, since_utc: datetime) -> int:
        return self.session_count

    def find_reusable_questions(
        self, video_ids: list[str], qtype: QuestionType, limit: int
    ) -> list[Question]:
        return [q for q in self.questions if q.type is qtype][:limit]

    def list_course_question_stems(self, student_id: str, course_id: str, limit: int) -> list[str]:
        self.last_stems_query = (student_id, course_id, limit)
        return list(getattr(self, "course_stems", []))[:limit]

    def create_session(
        self, session: PracticeSession, questions: list[Question]
    ) -> PracticeSession:
        self.created_questions = list(questions)
        return session

    def get_session(self, practice_id: str) -> PracticeSession | None:
        return self.sessions.get(practice_id)

    def get_questions(self, practice_id: str) -> list[Question]:
        return list(self.questions)

    def get_answers(self, practice_id: str) -> list[GradedAnswer]:
        return []

    def save_submission(
        self, practice_id: str, results: list[GradedAnswer], total: float, full: float
    ) -> None:
        self.saved_submission = (practice_id, results, total, full)

    def list_history(self, student_id: str, session_type: str | None) -> list[PracticeSummary]:
        return [s for s in self.summaries if session_type is None or s.session_type == session_type]


def make_video(
    video_id: str,
    *,
    duration: float = 3000.0,
    progress: float = 100.0,  # T1 实测 0–100 百分制，阈值 80.0
    doc: str = "课程文档内容" * 500,
    summary: str = "知识点摘要",
    chapter_id: str = "ch1",
    sort: int = 1,
) -> VideoContent:
    return VideoContent(
        video_id=video_id,
        course_id="c1",
        chapter_id=chapter_id,
        title=f"视频{video_id}",
        sort=sort,
        duration_seconds=duration,
        course_document=doc,
        summary=summary,
        progress=progress,
    )


def make_question(qid: str, qtype: QuestionType = QuestionType.MULTI_CHOICE) -> Question:
    return Question(
        question_id=qid,
        video_id="v1",
        type=qtype,
        stem=f"题干{qid}",
        options=["a", "b", "c", "d"] if qtype is QuestionType.MULTI_CHOICE else [],
        scenario=None,
        code=None,
        reference_answer=[0] if qtype is QuestionType.MULTI_CHOICE else "答案",
        explanation="解析",
    )
