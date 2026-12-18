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
    ConflictError,
    LLMUnavailableError,
    RateLimitError,
)
from shared.common.exception.codes import ErrorCode
from shared.infrastructure.memory.in_memory import InMemoryStore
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
    local_progress=None,
    generation_lock=None,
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
        local_video_progress=local_progress,
        generation_lock=generation_lock,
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

    def test_returns_sorted_by_sort(self) -> None:
        # 展示顺序即勾选顺序，须与 start 连续性基准一致（FR-010）
        videos = [make_video("3", progress=90.0, sort=9), make_video("1", progress=90.0, sort=1)]
        result = make_service(videos=videos).available_videos(TOKEN, COURSE)
        assert [v.video_id for v in result.videos] == ["1", "3"]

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

    def test_no_reuse_generates_all_questions(self) -> None:
        """需求 9.1.3：每次发起练习均重新生成题目，不复用历史题。"""
        # repo 里有一道历史题 old（旧实现会被复用）；生成端口返回 fresh。
        repo = FakePracticeRepository(questions=[make_question("old")])
        gen = FakeQuestionGenerationPort([make_question("fresh")])
        make_service(videos=[make_video("1")], repo=repo, generation=gen).start(
            TOKEN, STUDENT, COURSE, ["1"]
        )
        assert gen.plan_counts_calls  # 触发了出题
        assert repo.created_questions  # 有题目落库
        # 落库题目全部来自重新生成，未混入历史题 old
        assert all(q.question_id == "fresh" for q in repo.created_questions)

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


class TestStartContiguity:
    """SRS FR-010：所选知识点按 sort 排序后下标必须连续，跳选返 40000。"""

    def test_skip_middle_rejected(self) -> None:
        # 课程有 3 个已学完视频，选第 1 和第 3 个跳过第 2 个 → 40000
        videos = [
            make_video("1", duration=1500.0, sort=1),
            make_video("2", duration=1500.0, sort=2),
            make_video("3", duration=1500.0, sort=3),
        ]
        with pytest.raises(BadRequestError) as exc:
            make_service(videos=videos).start(TOKEN, STUDENT, COURSE, ["1", "3"])
        assert exc.value.code == ErrorCode.BAD_REQUEST
        assert "连续" in exc.value.message

    def test_sort_gap_still_contiguous(self) -> None:
        # sort 1/5/9 外部跳号，三个都选 → 下标 0/1/2 连续 → 通过
        videos = [
            make_video("1", duration=1500.0, sort=1),
            make_video("2", duration=1500.0, sort=5),
            make_video("3", duration=1500.0, sort=9),
        ]
        result = make_service(videos=videos).start(TOKEN, STUDENT, COURSE, ["1", "2", "3"])
        assert result.session_type == "practice"

    def test_contiguous_subset_passed(self) -> None:
        # 只选相邻的第 2、3 个（时长 3000s 落在区间内）→ 通过
        videos = [
            make_video("1", duration=1000.0, sort=1),
            make_video("2", duration=1500.0, sort=2),
            make_video("3", duration=1500.0, sort=3),
        ]
        result = make_service(videos=videos).start(TOKEN, STUDENT, COURSE, ["2", "3"])
        assert result.session_type == "practice"

    def test_reverse_order_still_contiguous(self) -> None:
        # 前端勾选顺序可能乱序，按下标判定不受传入顺序影响
        videos = [
            make_video("1", duration=1500.0, sort=1),
            make_video("2", duration=1500.0, sort=2),
        ]
        result = make_service(videos=videos).start(TOKEN, STUDENT, COURSE, ["2", "1"])
        assert result.session_type == "practice"

    def test_unselected_video_outside_range_not_treated_as_skip(self) -> None:
        # 课程有 v1/v2/v3，只选 v2、v3（相邻尾部），不应因未选 v1 被判跳选
        videos = [
            make_video("1", duration=1000.0, sort=1),
            make_video("2", duration=1500.0, sort=2),
            make_video("3", duration=1500.0, sort=3),
        ]
        result = make_service(videos=videos).start(TOKEN, STUDENT, COURSE, ["2", "3"])
        assert result.session_type == "practice"

    def test_local_video_progress_unlocks_available_and_start(self) -> None:
        class FakeLocalProgress:
            def __init__(self, mapping: dict[str, float]) -> None:
                self._mapping = mapping

            def get_course_max_progress(self, student_id: str, course_id: str) -> dict[str, float]:
                assert student_id == STUDENT
                assert course_id == COURSE
                return dict(self._mapping)

        videos = [
            make_video("1", duration=1800.0, sort=1, progress=0.0),
            make_video("2", duration=1800.0, sort=2, progress=10.0),
            make_video("3", duration=1800.0, sort=3, progress=0.0),
        ]
        service = make_service(
            videos=videos,
            local_progress=FakeLocalProgress({"1": 85.0, "2": 100.0, "3": 40.0}),
        )
        avail = service.available_videos(TOKEN, COURSE, student_id=STUDENT)
        assert [v.video_id for v in avail.videos] == ["1", "2"]

        started = service.start(TOKEN, STUDENT, COURSE, ["1", "2"])
        assert started.session_type == "practice"
        assert started.total_duration_seconds == 3600.0


class TestChapterExam:
    def test_happy_path_no_reuse(self) -> None:
        gen = FakeQuestionGenerationPort([make_question("q1")])
        result = make_service(
            videos=[make_video("1", summary="知识点")], generation=gen
        ).chapter_exam(TOKEN, STUDENT, COURSE)
        assert result.session_type == "chapter_exam"
        assert result.total_duration_seconds == 0
        assert gen.generate_chapter_calls == 1

    def test_passes_history_stems_for_dedup(self) -> None:
        """去重复：按当前学员 + 课程取历史题干并传入出题端口作负向约束。"""
        repo = FakePracticeRepository()
        repo.course_stems = ["历史 seq2seq 题", "历史 Transformer 题"]
        gen = FakeQuestionGenerationPort([make_question("q1")])
        make_service(
            videos=[make_video("1", summary="知识点")], generation=gen, repo=repo
        ).chapter_exam(TOKEN, STUDENT, COURSE)
        assert gen.last_history_stems == ["历史 seq2seq 题", "历史 Transformer 题"]
        assert repo.last_stems_query == (STUDENT, COURSE, 50)

    def test_history_query_failure_degrades_without_error(self) -> None:
        """历史题干查询失败非致命：退回无约束出题，考试正常创建。"""
        repo = FakePracticeRepository()

        def boom(student_id, course_id, limit):
            raise RuntimeError("db down")

        repo.list_course_question_stems = boom  # type: ignore[method-assign]
        result = make_service(
            videos=[make_video("1", summary="知识点")],
            generation=FakeQuestionGenerationPort([make_question("q1")]),
            repo=repo,
        ).chapter_exam(TOKEN, STUDENT, COURSE)
        assert result.session_type == "chapter_exam"

    def test_incomplete_exam_becomes_bad_request_without_session(self) -> None:
        """出题不完整（缺题）转 BadRequestError，前端弹可重试提示，且不落空会话。"""
        from contexts.exam_paper_generation.domain.exceptions import IncompleteExamError

        class IncompleteGen(FakeQuestionGenerationPort):
            def generate_chapter_exam(self, videos, history_stems=None):
                raise IncompleteExamError("应出 27 题，实际 19 题")

        repo = FakePracticeRepository()
        gen = IncompleteGen()
        with pytest.raises(BadRequestError):
            make_service(
                videos=[make_video("1", summary="知识点")], generation=gen, repo=repo
            ).chapter_exam(TOKEN, STUDENT, COURSE)
        assert repo.sessions == {}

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


class TestGenerationLock:
    def test_start_rejects_concurrent_request_and_releases_lock(self) -> None:
        lock = InMemoryStore()
        videos = [make_video("1", duration=3600.0, sort=1, progress=95.0)]
        service = make_service(videos=videos, generation_lock=lock)

        # 模拟同一学员已有一次练习正在出题
        assert lock.acquire_lock(f"lock:practice_gen:practice:{STUDENT}", "other", 180) is True
        with pytest.raises(ConflictError, match="正在出题中"):
            service.start(TOKEN, STUDENT, COURSE, ["1"])

        # 不同学员不受影响，且完成后自动释放锁
        other_result = service.start(TOKEN, "s2", COURSE, ["1"])
        assert other_result.session_type == "practice"
        assert lock.acquire_lock("lock:practice_gen:practice:s2", "check", 60) is True

        # 释放后当前学员可正常出题
        lock.release_lock(f"lock:practice_gen:practice:{STUDENT}", "other")
        result = service.start(TOKEN, STUDENT, COURSE, ["1"])
        assert result.session_type == "practice"
        assert lock.acquire_lock(f"lock:practice_gen:practice:{STUDENT}", "after", 60) is True

    def test_chapter_exam_rejects_concurrent_request_and_releases_on_error(self) -> None:
        lock = InMemoryStore()

        class BoomGen(FakeQuestionGenerationPort):
            def generate_chapter_exam(self, videos, history_stems=None):
                raise LLMUnavailableError("down")

        videos = [make_video("1", summary="知识点")]
        service = make_service(videos=videos, generation=BoomGen(), generation_lock=lock)

        # 正在出题时拒绝重入
        assert lock.acquire_lock(f"lock:practice_gen:chapter_exam:{STUDENT}", "other", 180) is True
        with pytest.raises(ConflictError, match="正在出题中"):
            service.chapter_exam(TOKEN, STUDENT, COURSE)

        # 释放后即使出题异常，finally 也必须释放锁
        lock.release_lock(f"lock:practice_gen:chapter_exam:{STUDENT}", "other")
        with pytest.raises(LLMUnavailableError):
            service.chapter_exam(TOKEN, STUDENT, COURSE)
        assert lock.acquire_lock(f"lock:practice_gen:chapter_exam:{STUDENT}", "after", 60) is True
