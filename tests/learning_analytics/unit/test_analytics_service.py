"""学情应用服务（`AnalyticsService`）的编排测试。

用 Fake 端口代替 mbz、数据库和 LLM，覆盖：
- 总览各字段的组装与课程去重；
- 学员身份不一致返回 40300；
- mbz 失败整体抛出，不读取本地记录；
- 薄弱点归因逐项兜底，不影响其他项；
- 归因输入的错题题干去重、截断与数量上限；
- 视频完成阈值来自构造参数，不硬编码。
"""

from datetime import UTC, datetime

import pytest

from contexts.learning_analytics.application.analytics_service import (
    ATTRIBUTION_STEM_LIMIT,
    ATTRIBUTION_STEM_MAX_CHARS,
    AnalyticsService,
)
from contexts.learning_analytics.domain.models import (
    GradedAnswer,
    GradeStatus,
    PurchasedCourse,
    VideoProgress,
)
from contexts.learning_analytics.domain.ports import AttributionRequest
from contexts.learning_analytics.domain.rules import fallback_attribution
from shared.common.constants.question_types import QuestionType
from shared.common.exception.base import (
    ForbiddenError,
    LLMUnavailableError,
    MbzUnavailableError,
)


def make_answer(
    *,
    answer_id: str = "a1",
    course_id: str = "c1",
    course_title: str = "课程一",
    question_type: QuestionType = QuestionType.MULTI_CHOICE,
    grade_status: str = GradeStatus.GRADED,
    is_correct: bool | None = True,
    score: float | None = None,
    full_score: float = 1.0,
    answered_at: datetime | None = None,
    question_stem: str = "",
) -> GradedAnswer:
    """构造一条作答记录，未指定字段用最普通的已判分正确作答填充。"""
    return GradedAnswer(
        answer_id=answer_id,
        course_id=course_id,
        course_title=course_title,
        question_type=question_type,
        grade_status=grade_status,
        is_correct=is_correct,
        score=score,
        full_score=full_score,
        answered_at=answered_at or datetime(2026, 12, 9, 2, 0, tzinfo=UTC),
        question_stem=question_stem,
    )


class FakeStudyProgress:
    """`StudyProgressPort` 的 Fake：按课程返回预设视频，可模拟外部系统故障。"""

    def __init__(
        self,
        courses: list[PurchasedCourse] | None = None,
        videos_by_course: dict[str, list[VideoProgress]] | None = None,
        error: Exception | None = None,
    ) -> None:
        self.courses = courses or []
        self.videos_by_course = videos_by_course or {}
        self.error = error
        self.course_tokens: list[str] = []
        self.video_calls: list[tuple[str, str]] = []

    def list_purchased_courses(self, token: str) -> list[PurchasedCourse]:
        """记录 token 并返回预设课程；设置 error 时直接抛出。"""
        self.course_tokens.append(token)
        if self.error is not None:
            raise self.error
        return list(self.courses)

    def list_videos(self, token: str, course_id: str) -> list[VideoProgress]:
        """记录调用并返回该课程预设视频；设置 error 时直接抛出。"""
        self.video_calls.append((token, course_id))
        if self.error is not None:
            raise self.error
        return list(self.videos_by_course.get(course_id, []))


class FakeRecordReader:
    """`PracticeRecordReader` 的 Fake。"""

    def __init__(self, answers: list[GradedAnswer] | None = None) -> None:
        self.answers = answers or []
        self.calls: list[tuple[str, tuple[str, ...]]] = []

    def list_submitted_answers(
        self, student_id: str, session_types: tuple[str, ...]
    ) -> list[GradedAnswer]:
        """记录调用参数并返回预设作答。"""
        self.calls.append((student_id, tuple(session_types)))
        return list(self.answers)


class FakeAttribution:
    """`AttributionPort` 的 Fake：按课程返回预设话术，可对指定课程抛错。"""

    def __init__(
        self,
        responses: dict[str, str] | None = None,
        errors: dict[str, Exception] | None = None,
    ) -> None:
        self.responses = responses or {}
        self.errors = errors or {}
        self.requests: list[AttributionRequest] = []

    def attribute(self, request: AttributionRequest) -> str:
        """记录请求；该课程配置了错误时抛出，否则返回预设话术。"""
        self.requests.append(request)
        error = self.errors.get(request.course_id)
        if error is not None:
            raise error
        return self.responses.get(request.course_id, f"{request.course_title}归因")


def make_service(
    *,
    courses: list[PurchasedCourse] | None = None,
    videos_by_course: dict[str, list[VideoProgress]] | None = None,
    answers: list[GradedAnswer] | None = None,
    responses: dict[str, str] | None = None,
    errors: dict[str, Exception] | None = None,
    study_error: Exception | None = None,
    progress_threshold: float = 80.0,
) -> tuple[AnalyticsService, FakeStudyProgress, FakeRecordReader, FakeAttribution]:
    """组装被测服务与三个 Fake，方便断言调用情况。"""
    study = FakeStudyProgress(courses, videos_by_course, study_error)
    reader = FakeRecordReader(answers)
    attribution = FakeAttribution(responses, errors)
    service = AnalyticsService(study, reader, attribution, progress_threshold)
    return service, study, reader, attribution


class TestOverviewAssembly:
    def test_assembles_profile_trend_and_weak_points(self):
        courses = [
            PurchasedCourse(course_id="c1", title="课程一"),
            PurchasedCourse(course_id="c2", title="课程二"),
            # 外部列表重复返回同一门课程时只算一次。
            PurchasedCourse(course_id="c1", title="课程一"),
        ]
        videos = {
            "c1": [
                VideoProgress(video_id="v1", course_id="c1", title="一", progress=80.0),
                VideoProgress(video_id="v2", course_id="c1", title="二", progress=79.0),
            ],
            "c2": [VideoProgress(video_id="v3", course_id="c2", title="三", progress=100.0)],
        }
        answers = [
            make_answer(answer_id="a1", course_id="c1", is_correct=True),
            make_answer(answer_id="a2", course_id="c1", is_correct=False),
            make_answer(answer_id="a3", course_id="c1", is_correct=False),
            make_answer(answer_id="a4", course_id="c2", course_title="课程二", is_correct=True),
            make_answer(
                answer_id="a5",
                course_id="c2",
                course_title="课程二",
                is_correct=True,
                answered_at=datetime(2026, 12, 9, 3, 0, tzinfo=UTC),
            ),
            make_answer(
                answer_id="a6",
                course_id="c1",
                question_type=QuestionType.SHORT_ANSWER,
                is_correct=False,
                score=0.5,
                full_score=1.0,
            ),
        ]
        service, study, reader, attribution = make_service(
            courses=courses, videos_by_course=videos, answers=answers
        )

        overview = service.get_student_overview("s1", "s1", "tk")

        assert overview.profile.purchased_course_count == 2
        assert overview.profile.completed_video_count == 2
        assert overview.profile.total_video_count == 3
        assert overview.profile.overall_accuracy == 0.5
        assert overview.profile.subjective_average_score == 0.5
        assert overview.profile.last_active_at == datetime(2026, 12, 9, 3, 0, tzinfo=UTC)
        assert [
            (p.course_id, p.accuracy, p.graded_answer_count) for p in overview.mastery_trend
        ] == [
            ("c1", 0.25, 4),
            ("c2", 1.0, 2),
        ]
        assert [(w.course_id, w.accuracy, w.attribution) for w in overview.weak_points] == [
            ("c1", 0.25, "课程一归因")
        ]
        # token 只透传给外部系统；本地记录按当前学员和固定会话类型读取。
        assert study.course_tokens == ["tk"]
        assert study.video_calls == [("tk", "c1"), ("tk", "c2")]
        assert reader.calls == [("s1", ("practice", "chapter_exam"))]
        assert len(attribution.requests) == 1

    def test_empty_data_returns_none_and_empty_lists(self):
        service, _, _, attribution = make_service()

        overview = service.get_student_overview("s1", "s1", "tk")

        assert overview.profile.purchased_course_count == 0
        assert overview.profile.completed_video_count == 0
        assert overview.profile.total_video_count == 0
        assert overview.profile.overall_accuracy is None

    def test_local_video_progress_merges_into_completed_count(self):
        class FakeLocalProgress:
            def get_student_max_progress(self, student_id: str) -> dict[str, float]:
                assert student_id == "s1"
                return {"v2": 92.0}

        courses = [PurchasedCourse(course_id="c1", title="课程一")]
        videos = {
            "c1": [
                VideoProgress(video_id="v1", course_id="c1", title="一", progress=85.0),
                VideoProgress(video_id="v2", course_id="c1", title="二", progress=0.0),
                VideoProgress(video_id="v3", course_id="c1", title="三", progress=20.0),
            ],
        }
        study = FakeStudyProgress(courses, videos)
        reader = FakeRecordReader()
        attribution = FakeAttribution()
        service = AnalyticsService(
            study, reader, attribution, 80.0, local_video_progress=FakeLocalProgress()
        )

        overview = service.get_student_overview("s1", "s1", "tk")
        assert overview.profile.completed_video_count == 2
        assert overview.profile.total_video_count == 3
        assert overview.profile.subjective_average_score is None
        assert overview.profile.last_active_at is None
        assert overview.mastery_trend == []
        assert overview.weak_points == []
        assert attribution.requests == []

    def test_video_threshold_comes_from_constructor(self):
        courses = [PurchasedCourse(course_id="c1", title="课程一")]
        videos = {"c1": [VideoProgress(video_id="v1", course_id="c1", title="一", progress=60.0)]}
        service, _, _, _ = make_service(
            courses=courses, videos_by_course=videos, progress_threshold=50.0
        )

        overview = service.get_student_overview("s1", "s1", "tk")

        assert overview.profile.completed_video_count == 1


class TestIdentityAndFailures:
    def test_mismatched_student_id_is_forbidden(self):
        service, study, reader, attribution = make_service()

        with pytest.raises(ForbiddenError):
            service.get_student_overview("s2", "s1", "tk")

        assert study.course_tokens == []
        assert reader.calls == []
        assert attribution.requests == []

    def test_mbz_failure_propagates_without_reading_records(self):
        service, _, reader, _ = make_service(study_error=MbzUnavailableError())

        with pytest.raises(MbzUnavailableError):
            service.get_student_overview("s1", "s1", "tk")

        assert reader.calls == []

    @pytest.mark.parametrize(
        "error",
        [LLMUnavailableError(), ValueError("归因输出不合法")],
    )
    def test_attribution_failure_falls_back_per_item(self, error: Exception):
        courses = [
            PurchasedCourse(course_id="c1", title="课程一"),
            PurchasedCourse(course_id="c2", title="课程二"),
        ]
        answers = [
            make_answer(answer_id="a1", course_id="c1", is_correct=False),
            make_answer(answer_id="a2", course_id="c1", is_correct=False),
            make_answer(answer_id="a3", course_id="c1", is_correct=True),
            make_answer(answer_id="a4", course_id="c2", course_title="课程二", is_correct=False),
            make_answer(answer_id="a5", course_id="c2", course_title="课程二", is_correct=False),
            make_answer(answer_id="a6", course_id="c2", course_title="课程二", is_correct=True),
        ]
        service, _, _, _ = make_service(
            courses=courses,
            answers=answers,
            responses={"c2": "课程二来自 LLM 的归因"},
            errors={"c1": error},
        )

        overview = service.get_student_overview("s1", "s1", "tk")

        weak_by_course = {point.course_id: point for point in overview.weak_points}
        assert weak_by_course["c1"].attribution == fallback_attribution("课程一", 1 / 3)
        assert weak_by_course["c2"].attribution == "课程二来自 LLM 的归因"


class TestAttributionInput:
    def test_collects_deduped_truncated_wrong_stems_only(self):
        long_stem = "长" * 200
        answers = [
            make_answer(answer_id="a1", course_id="c1", is_correct=False, question_stem="题干1"),
            make_answer(answer_id="a2", course_id="c1", is_correct=False, question_stem="题干1"),
            make_answer(answer_id="a3", course_id="c1", is_correct=False, question_stem=""),
            make_answer(answer_id="a4", course_id="c1", is_correct=False, question_stem=long_stem),
            make_answer(answer_id="a5", course_id="c1", is_correct=False, question_stem="题干3"),
            make_answer(answer_id="a6", course_id="c1", is_correct=False, question_stem="题干4"),
            make_answer(answer_id="a7", course_id="c1", is_correct=False, question_stem="题干5"),
            make_answer(answer_id="a8", course_id="c1", is_correct=False, question_stem="题干6"),
            make_answer(answer_id="a9", course_id="c1", is_correct=True, question_stem="正确题干"),
            make_answer(
                answer_id="a10",
                course_id="c1",
                grade_status=GradeStatus.PENDING_REVIEW,
                is_correct=None,
                question_stem="待复核题干",
            ),
            make_answer(
                answer_id="a11",
                course_id="c2",
                course_title="课程二",
                is_correct=False,
                question_stem="其他课程题干",
            ),
        ]
        service, _, _, attribution = make_service(
            courses=[
                PurchasedCourse(course_id="c1", title="课程一"),
                PurchasedCourse(course_id="c2", title="课程二"),
            ],
            answers=answers,
        )

        service.get_student_overview("s1", "s1", "tk")

        request = next(item for item in attribution.requests if item.course_id == "c1")
        assert request.wrong_question_stems == [
            "题干1",
            long_stem[:ATTRIBUTION_STEM_MAX_CHARS],
            "题干3",
            "题干4",
            "题干5",
        ]
        assert len(request.wrong_question_stems) == ATTRIBUTION_STEM_LIMIT
        assert request.graded_answer_count == 9
