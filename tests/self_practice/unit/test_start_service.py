"""发起类用例编排单测：available-videos / start / chapter-exam。

覆盖校验顺序（限额→已购→已学完→时长→内容→出题）、错误码、warnings（ACC-011/012）、
每日限额（ACC-017）、考试不复用（D-09）、配置不硬编码（D-08 / D-19 T1）。
"""

from types import SimpleNamespace

import pytest

from contexts.self_practice.application.dtos import StartResult
from contexts.self_practice.application.service import PracticeService
from shared.common.exception.base import (
    BadRequestError,
    LLMUnavailableError,
    RateLimitError,
)
from shared.common.exception.codes import ErrorCode
from tests.self_practice.fakes import (
    FakePracticeRepository,
    FakePurchasedCoursePort,
    FakeQuestionGenerationPort,
    FakeVideoContentPort,
    make_question,
    make_video,
)

TOKEN = "test-token"
COURSE = "c1"
STUDENT = "s1"


def make_service(
    *,
    videos=None,
    course=None,
    generation=None,
    repo=None,
    min_minutes=45,
    max_minutes=120,
    practice_limit=2,
    exam_limit=1,
    threshold=80.0,
):
    return PracticeService(
        video_content=FakeVideoContentPort(videos or []),
        purchased_course=FakePurchasedCoursePort(
            course if course is not None else SimpleNamespace(course_id=COURSE, title="课程一")
        ),
        generation=generation or FakeQuestionGenerationPort([make_question("q1")]),
        grading=None,
        repository=repo or FakePracticeRepository(),
        min_minutes=min_minutes,
        max_minutes=max_minutes,
        practice_daily_limit=practice_limit,
        exam_daily_limit=exam_limit,
        progress_threshold=threshold,
    )


class TestAvailableVideos:
    def test_filters_completed_and_sets_title(self) -> None:
        videos = [make_video("1", progress=90.0), make_video("2", progress=50.0)]
        result = make_service(videos=videos).available_videos(TOKEN, COURSE)
        assert result.course_title == "课程一"
        assert [v.video_id for v in result.videos] == ["1"]
        assert result.videos[0].completed is True

    def test_unpurchased_forbidden(self) -> None:
        from shared.common.exception.base import ForbiddenError as FE

        service = PracticeService(
            video_content=FakeVideoContentPort([]),
            purchased_course=FakePurchasedCoursePort(None),
            generation=FakeQuestionGenerationPort(),
            grading=None,
            repository=FakePracticeRepository(),
            min_minutes=45,
            max_minutes=120,
            practice_daily_limit=2,
            exam_daily_limit=1,
            progress_threshold=80.0,
        )
        with pytest.raises(FE):
            service.available_videos(TOKEN, COURSE)


class TestStart:
    def test_happy_path(self) -> None:
        videos = [make_video("1", duration=3000.0)]
        result = make_service(videos=videos).start(TOKEN, STUDENT, COURSE, ["1"])
        assert isinstance(result, StartResult)
        assert result.session_type == "practice"
        assert result.total_duration_seconds == 3000.0
        assert result.questions[0].type == "indefinite"

    def test_daily_quota_checked_first(self) -> None:
        repo = FakePracticeRepository()
        repo.session_count = 2
        gen = FakeQuestionGenerationPort()
        with pytest.raises(RateLimitError) as exc:
            make_service(videos=[make_video("1")], repo=repo, generation=gen).start(
                TOKEN, STUDENT, COURSE, ["1"]
            )
        assert exc.value.code == ErrorCode.DAILY_QUOTA_EXCEEDED
        assert gen.plan_counts_calls == []  # 限额拒绝不调 LLM

    def test_duration_out_of_range(self) -> None:
        with pytest.raises(BadRequestError) as exc:
            make_service(videos=[make_video("1", duration=1000.0)]).start(
                TOKEN, STUDENT, COURSE, ["1"]
            )
        assert exc.value.code == ErrorCode.PRACTICE_DURATION_OUT_OF_RANGE

    def test_all_content_missing(self) -> None:
        videos = [make_video("1", duration=3000.0, doc="")]
        with pytest.raises(BadRequestError) as exc:
            make_service(videos=videos).start(TOKEN, STUDENT, COURSE, ["1"])
        assert exc.value.code == ErrorCode.VIDEO_CONTENT_MISSING

    def test_not_completed_video_excluded(self) -> None:
        # 未学完视频不纳入；剩下已学完视频时长不足 → 40010
        videos = [make_video("1", duration=3000.0, progress=50.0)]
        with pytest.raises(BadRequestError) as exc:
            make_service(videos=videos).start(TOKEN, STUDENT, COURSE, ["1"])
        assert exc.value.code == ErrorCode.PRACTICE_DURATION_OUT_OF_RANGE

    def test_threshold_from_config(self) -> None:
        videos = [make_video("1", duration=3000.0, progress=70.0)]
        # 阈值 60 时 70 算已学完 → 通过
        result = make_service(videos=videos, threshold=60.0).start(TOKEN, STUDENT, COURSE, ["1"])
        assert result.session_type == "practice"

    def test_llm_unavailable_propagates_for_start(self) -> None:
        gen = FakeQuestionGenerationPort()
        gen.fail_generation = True
        with pytest.raises(LLMUnavailableError):
            make_service(videos=[make_video("1")], generation=gen).start(
                TOKEN, STUDENT, COURSE, ["1"]
            )

    def test_empty_video_ids(self) -> None:
        with pytest.raises(BadRequestError) as exc:
            make_service().start(TOKEN, STUDENT, COURSE, [])
        assert exc.value.code == ErrorCode.BAD_REQUEST


class TestChapterExam:
    def test_happy_path_no_reuse(self) -> None:
        gen = FakeQuestionGenerationPort([make_question("q1")])
        result = make_service(
            videos=[make_video("1", summary="知识点")], generation=gen
        ).chapter_exam(TOKEN, STUDENT, COURSE)
        assert result.session_type == "chapter_exam"
        assert result.total_duration_seconds == 0
        assert gen.generate_chapter_calls == 1

    def test_quota_checked_first(self) -> None:
        repo = FakePracticeRepository()
        repo.session_count = 1
        gen = FakeQuestionGenerationPort()
        with pytest.raises(RateLimitError):
            make_service(repo=repo, generation=gen).chapter_exam(TOKEN, STUDENT, COURSE)
        assert gen.generate_chapter_calls == 0

    def test_all_summaries_empty(self) -> None:
        videos = [make_video("1", summary="")]
        with pytest.raises(BadRequestError) as exc:
            make_service(videos=videos).chapter_exam(TOKEN, STUDENT, COURSE)
        assert exc.value.code == ErrorCode.EXAM_NO_CONTENT
