"""self_practice domain 纯函数单测。

覆盖确定性兜底逻辑（AGENTS.md §7 / D-08 / D-09 / D-10 / D-19 / §4.3）：
- count_chars：去空白后字符数（D-10）；
- check_duration：45–120 分钟边界（D-08）；
- select_completed：按配置阈值过滤已学完视频（D-19 T1）；
- sort_videos_by_sort / is_contiguous_selection：知识点区间连续选择（FR-010）；
- split_shortfall：复用不足时的缺口补齐（D-09）；
- remaining_quota：每日限额（D-24）；
- summarize_score：仅 GRADED 计入 total/full，ROUND_HALF_UP 2 位（§4.3）；
- to_frontend_question：题型映射（D-13）。
"""

from contexts.self_practice.domain.models import (
    GradeResult,
    GradeStatus,
    Question,
    QuestionType,
    VideoContent,
)
from contexts.self_practice.domain.rules import (
    check_duration,
    count_chars,
    exam_score_weights,
    is_contiguous_selection,
    merge_document,
    remaining_quota,
    score_weights_for_questions,
    select_completed,
    sort_videos_by_sort,
    split_shortfall,
    summarize_score,
    to_frontend_question,
)


def make_video(
    video_id: str,
    progress: float = 0.0,
    doc: str = "内容",
    summary: str = "摘要",
    sort: int | None = None,
) -> VideoContent:
    return VideoContent(
        video_id=video_id,
        course_id="c1",
        chapter_id="ch1",
        title=f"视频{video_id}",
        sort=int(video_id) if sort is None else sort,
        duration_seconds=600.0,
        course_document=doc,
        summary=summary,
        progress=progress,
    )


def make_grade_result(score: float | None, status: GradeStatus = GradeStatus.GRADED) -> GradeResult:
    is_correct = (
        None if status is GradeStatus.PENDING_REVIEW else score is not None and score >= 0.6
    )
    return GradeResult(
        question_id="q1",
        status=status,
        is_correct=is_correct,
        score=score,
        full_score=1.0,
        feedback="",
    )


class TestCountChars:
    def test_strips_whitespace(self) -> None:
        assert count_chars("a b\nc\td") == 4

    def test_chinese_chars(self) -> None:
        assert count_chars("自 主 练 习") == 4

    def test_empty(self) -> None:
        assert count_chars("   \n\t ") == 0


class TestCheckDuration:
    def test_within_range(self) -> None:
        result = check_duration(3600.0, min_minutes=45, max_minutes=120)
        assert result.ok is True
        assert result.lower_bound_seconds == 2700.0
        assert result.upper_bound_seconds == 7200.0

    def test_lower_bound_inclusive(self) -> None:
        assert check_duration(2700.0, 45, 120).ok is True

    def test_upper_bound_inclusive(self) -> None:
        assert check_duration(7200.0, 45, 120).ok is True

    def test_too_short_message_has_diff(self) -> None:
        result = check_duration(2699.0, 45, 120)
        assert result.ok is False
        assert "还差" in result.message and "秒" in result.message and "1" in result.message

    def test_too_long_message_has_diff(self) -> None:
        result = check_duration(7201.0, 45, 120)
        assert result.ok is False
        assert "超出" in result.message and "秒" in result.message and "1" in result.message


class TestSelectCompleted:
    def test_filters_by_threshold(self) -> None:
        videos = [make_video("1", 90), make_video("2", 80), make_video("3", 79)]
        completed = select_completed(videos, threshold=80.0)
        assert [v.video_id for v in completed] == ["1", "2"]

    def test_empty(self) -> None:
        assert select_completed([], 80.0) == []


class TestContiguousSelection:
    """SRS FR-010：知识点按 sort 排序后的下标必须连续，不硬假设 sort 差值 1。"""

    def test_sorted_by_sort_with_gaps(self) -> None:
        videos = [make_video("3", sort=9), make_video("1", sort=1), make_video("2", sort=5)]
        assert [v.video_id for v in sort_videos_by_sort(videos)] == ["1", "2", "3"]

    def test_sort_gap_indices_are_contiguous(self) -> None:
        # sort 1、5、9 外部跳号，但三个都选 → 下标 0/1/2 连续
        assert is_contiguous_selection(["1", "2", "3"], ["1", "2", "3"]) is True

    def test_skip_middle_is_not_contiguous(self) -> None:
        # 选「1 + 3」跳过 2 → 下标 0/2 不连续
        assert is_contiguous_selection(["1", "2", "3"], ["1", "3"]) is False

    def test_selected_order_irrelevant(self) -> None:
        assert is_contiguous_selection(["1", "2", "3"], ["3", "2"]) is True

    def test_duplicate_selected_ignored(self) -> None:
        assert is_contiguous_selection(["1", "2", "3"], ["2", "2", "2"]) is True

    def test_unknown_id_ignored(self) -> None:
        # 不存在/未学完的 id 由上层过滤，不参与连续性判定
        assert is_contiguous_selection(["1", "2", "3"], ["2", "x"]) is True

    def test_empty_and_single_are_contiguous(self) -> None:
        assert is_contiguous_selection(["1", "2"], []) is True
        assert is_contiguous_selection(["1", "2"], ["2"]) is True


class TestSplitShortfall:
    def test_shortfall_positive(self) -> None:
        assert split_shortfall(reusable=7, target=12) == 5

    def test_no_shortfall(self) -> None:
        assert split_shortfall(reusable=12, target=12) == 0

    def test_reusable_exceeds_target(self) -> None:
        assert split_shortfall(reusable=15, target=12) == 0


class TestRemainingQuota:
    def test_available(self) -> None:
        assert remaining_quota(used=1, limit=2) == 1

    def test_exhausted(self) -> None:
        assert remaining_quota(used=2, limit=2) == 0

    def test_never_negative(self) -> None:
        assert remaining_quota(used=5, limit=2) == 0


class TestSummarizeScore:
    def test_only_graded_counted(self) -> None:
        results = [
            make_grade_result(1.0),
            make_grade_result(0.5),
            make_grade_result(None, GradeStatus.PENDING_REVIEW),
        ]
        total, full, pending = summarize_score(results)
        assert total == 1.5
        assert full == 2.0
        assert pending == 1

    def test_round_half_up(self) -> None:
        # 0.1 + 0.2 = 0.30000000000000004 → ROUND_HALF_UP 2 位 = 0.3
        results = [make_grade_result(0.1), make_grade_result(0.2)]
        total, full, pending = summarize_score(results)
        assert total == 0.3
        assert full == 2.0
        assert pending == 0

    def test_all_pending(self) -> None:
        results = [make_grade_result(None, GradeStatus.PENDING_REVIEW)]
        total, full, pending = summarize_score(results)
        assert total == 0.0
        assert full == 0.0
        assert pending == 1


class TestScoreWeights:
    @staticmethod
    def _questions(n_essay: int) -> list[Question]:
        return [
            Question(
                question_id=f"e{i}",
                video_id="v1",
                type=QuestionType.SHORT_ANSWER,
                stem="s",
                options=[],
                scenario=None,
                code=None,
                reference_answer="答案",
                explanation="",
            )
            for i in range(n_essay)
        ]

    def test_band1_by_3_essays(self) -> None:
        weights = score_weights_for_questions(self._questions(3))
        assert weights is not None
        assert weights[QuestionType.MULTI_CHOICE] == 4.0
        assert weights[QuestionType.CODE_FILL] == 4.0
        assert weights[QuestionType.SHORT_ANSWER] == 10.0
        assert weights[QuestionType.SCENARIO] == 30.0

    def test_band2_by_4_essays(self) -> None:
        weights = score_weights_for_questions(self._questions(4))
        assert weights is not None
        assert weights[QuestionType.SHORT_ANSWER] == 8.0
        assert weights[QuestionType.SCENARIO] == 20.0

    def test_band3_by_5_essays(self) -> None:
        weights = score_weights_for_questions(self._questions(5))
        assert weights is not None
        assert weights[QuestionType.MULTI_CHOICE] == 3.0
        assert weights[QuestionType.SHORT_ANSWER] == 6.0
        assert weights[QuestionType.SCENARIO] == 25.0

    def test_unknown_count_returns_none(self) -> None:
        assert score_weights_for_questions(self._questions(0)) is None
        assert score_weights_for_questions(self._questions(2)) is None

    def test_each_band_full_score_is_100(self) -> None:
        # 各档按 D-10 题量分布加权后满分恰好 100（代码填空归入选择题分值）。
        band_counts = {
            3: {
                QuestionType.MULTI_CHOICE: 6,
                QuestionType.CODE_FILL: 4,
                QuestionType.SHORT_ANSWER: 3,
                QuestionType.SCENARIO: 1,
            },
            4: {
                QuestionType.MULTI_CHOICE: 7,
                QuestionType.CODE_FILL: 5,
                QuestionType.SHORT_ANSWER: 4,
                QuestionType.SCENARIO: 1,
            },
            5: {
                QuestionType.MULTI_CHOICE: 9,
                QuestionType.CODE_FILL: 6,
                QuestionType.SHORT_ANSWER: 5,
                QuestionType.SCENARIO: 1,
            },
        }
        for essay_count, counts in band_counts.items():
            weights = score_weights_for_questions(self._questions(essay_count))
            assert weights is not None
            full = sum(counts[qtype] * weights[qtype] for qtype in counts)
            assert full == 100.0

    def test_summarize_uses_full_score_field(self) -> None:
        weighted = [
            GradeResult("q1", GradeStatus.GRADED, True, 4.0, 4.0, ""),
            GradeResult("q2", GradeStatus.GRADED, True, 10.0, 10.0, ""),
        ]
        total, full, pending = summarize_score(weighted)
        assert total == 14.0
        assert full == 14.0
        assert pending == 0

    def test_exam_weights_fixed_values(self) -> None:
        weights = exam_score_weights()
        assert weights[QuestionType.MULTI_CHOICE] == 2.0
        assert weights[QuestionType.SHORT_ANSWER] == 4.0
        assert weights[QuestionType.CODE_FILL] == 20.0
        assert weights[QuestionType.SCENARIO] == 20.0

    def test_exam_weights_full_score_is_100(self) -> None:
        # 固定题量 20/5/1/1 加权后满分恰好 100。
        counts = {
            QuestionType.MULTI_CHOICE: 20,
            QuestionType.SHORT_ANSWER: 5,
            QuestionType.CODE_FILL: 1,
            QuestionType.SCENARIO: 1,
        }
        weights = exam_score_weights()
        assert sum(counts[t] * weights[t] for t in counts) == 100.0

    def test_exam_weights_returns_copy(self) -> None:
        first = exam_score_weights()
        first[QuestionType.MULTI_CHOICE] = 999.0
        assert exam_score_weights()[QuestionType.MULTI_CHOICE] == 2.0


class TestMergeDocument:
    def test_joins_with_newline(self) -> None:
        docs = merge_document([make_video("1", doc="第一段"), make_video("2", doc="第二段")])
        assert docs == "第一段\n第二段"

    def test_skips_empty(self) -> None:
        docs = merge_document([make_video("1", doc=""), make_video("2", doc="第二段")])
        assert docs == "第二段"


class TestToFrontendQuestion:
    def test_all_types(self) -> None:
        def q(qtype: QuestionType) -> Question:
            return Question(
                question_id="q1",
                video_id="v1",
                type=qtype,
                stem="题干",
                options=[],
                scenario=None,
                code=None,
                reference_answer="答案",
                explanation="解析",
            )

        assert to_frontend_question(q(QuestionType.MULTI_CHOICE))["type"] == "indefinite"
        assert to_frontend_question(q(QuestionType.SHORT_ANSWER))["type"] == "essay"
        assert to_frontend_question(q(QuestionType.SCENARIO))["type"] == "scenario"
        assert to_frontend_question(q(QuestionType.CODE_FILL))["type"] == "code"
