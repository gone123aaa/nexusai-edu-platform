"""组长 P0 反馈回归测试：复用/题量、阈值刻度、考试异常不占额。"""

from types import SimpleNamespace

import pytest

from contexts.self_practice.application.service import PracticeService
from contexts.self_practice.domain.models import Question, QuestionType
from shared.common.exception.base import BadRequestError
from tests.self_practice.fakes import (
    FakePracticeRepository,
    FakePurchasedCoursePort,
    FakeQuestionGenerationPort,
    FakeVideoContentPort,
    make_question,
    make_video,
)

TOKEN = "tok"
STUDENT = "s1"
COURSE = "c1"


class RecordingRepo(FakePracticeRepository):
    """记录 find_reusable 调用与落库题目，验证复用与题量控制。"""

    def __init__(self, reusable=None) -> None:
        super().__init__()
        self.reusable = reusable or []
        self.reusable_calls: list[tuple[list[str], QuestionType, int]] = []
        self.stored_questions: list[Question] = []

    def find_reusable_questions(self, video_ids, qtype, limit):
        self.reusable_calls.append((list(video_ids), qtype, limit))
        return [q for q in self.reusable if q.type is qtype][:limit]

    def create_session(self, session, questions):
        self.stored_questions = list(questions)
        return session


class CountingGeneration(FakeQuestionGenerationPort):
    """记录每次生成请求的分视频题量。"""

    def __init__(self) -> None:
        super().__init__()
        self.per_call_counts: list[int] = []
        self.by_video_calls = 0

    @property
    def _counts_total(self) -> int:
        return 1 + 1 + 1 + 1  # Fake plan_counts 固定每类 1

    def generate_by_video(self, video, counts):
        self.by_video_calls += 1
        amount = max(counts.multi_choice, counts.short_answer, counts.scenario, counts.code_fill)
        self.per_call_counts.append(amount)
        return [make_question(f"gen-{self.by_video_calls}-{i}") for i in range(amount)]


def make_service(videos, *, repo, generation, threshold=80.0):
    return PracticeService(
        video_content=FakeVideoContentPort(videos),
        purchased_course=FakePurchasedCoursePort(SimpleNamespace(course_id=COURSE, title="课程一")),
        generation=generation,
        grading=None,
        repository=repo,
        min_minutes=45,
        max_minutes=120,
        practice_daily_limit=2,
        exam_daily_limit=1,
        progress_threshold=threshold,
    )


def test_start_generates_all_questions_and_caps_total() -> None:
    # 需求 9.1.3：不复用历史题，全部重新生成。两个视频、计划每类 1（共 4 题），
    # 题量必须仍是 4，且不包含题库里的历史题，也不因每视频传全量 counts 变成 8 题。
    videos = [make_video("v1", duration=1500.0), make_video("v2", duration=1500.0)]
    reusable = make_question("reused-1", QuestionType.MULTI_CHOICE)
    repo = RecordingRepo(reusable=[reusable])
    gen = CountingGeneration()

    result = make_service(videos, repo=repo, generation=gen).start(
        TOKEN, STUDENT, COURSE, ["v1", "v2"]
    )

    assert len(result.questions) == 4  # 全量生成，未超总题量
    assert len(repo.stored_questions) == 4
    assert not any(q.question_id == "reused-1" for q in repo.stored_questions)  # 历史题未被复用
    assert sum(gen.per_call_counts) == 4  # 生成请求题量之和 = 计划总数
    assert not repo.reusable_calls  # start 不再走复用查询


def test_threshold_is_100_scale() -> None:
    videos = [make_video("v1", duration=3000.0, progress=85.0)]
    result = make_service(videos, repo=RecordingRepo(), generation=CountingGeneration()).start(
        TOKEN, STUDENT, COURSE, ["v1"]
    )
    assert result.session_type == "practice"


def test_exam_failure_does_not_create_empty_session() -> None:
    class FailingGen(FakeQuestionGenerationPort):
        def generate_chapter_exam(self, videos, history_stems=None):
            raise RuntimeError("boom")

    repo = RecordingRepo()
    service = make_service([make_video("v1", summary="摘要")], repo=repo, generation=FailingGen())
    with pytest.raises(BadRequestError, match="出题失败"):
        service.chapter_exam(TOKEN, STUDENT, COURSE)
    assert repo.stored_questions == []  # 未落 0 题空会话
