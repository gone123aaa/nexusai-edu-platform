"""学情 domain 纯函数单测。

覆盖 FR-022 / FR-023 / FR-024 的统计口径与边界：
- 只统计已判分（graded）且 is_correct 非空的作答；
- 趋势按中国时区自然日聚合；
- 薄弱点严格小于 60%、升序、最多 3 条。
"""

from datetime import UTC, datetime

import pytest

from contexts.learning_analytics.domain.models import (
    GradedAnswer,
    GradeStatus,
    PurchasedCourse,
    VideoProgress,
)
from contexts.learning_analytics.domain.rules import (
    build_mastery_trend,
    calculate_accuracy,
    calculate_overall_accuracy,
    calculate_subjective_average,
    count_completed_videos,
    fallback_attribution,
    find_last_active_at,
    find_weak_points,
    is_counted_answer,
    resolve_course_titles,
)
from shared.common.constants.question_types import (
    QuestionType,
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
    """构造一条作答记录，未指定的字段用最普通的已判分正确作答填充。"""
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


class TestIsCountedAnswer:
    def test_graded_with_boolean_is_counted(self):
        assert is_counted_answer(make_answer(is_correct=True)) is True
        assert is_counted_answer(make_answer(is_correct=False)) is True

    def test_pending_review_is_excluded(self):
        answer = make_answer(grade_status=GradeStatus.PENDING_REVIEW, is_correct=None)
        assert is_counted_answer(answer) is False

    def test_graded_but_null_is_correct_is_excluded(self):
        assert is_counted_answer(make_answer(is_correct=None)) is False


class TestCalculateAccuracy:
    def test_returns_raw_ratio_without_rounding(self):
        answers = [
            make_answer(answer_id="a1", is_correct=True),
            make_answer(answer_id="a2", is_correct=False),
            make_answer(answer_id="a3", is_correct=False),
        ]
        assert calculate_accuracy(answers) == 1 / 3

    def test_empty_list_raises_value_error(self):
        with pytest.raises(ValueError):
            calculate_accuracy([])


class TestOverallAccuracy:
    def test_no_answers_returns_none(self):
        assert calculate_overall_accuracy([]) is None

    def test_only_pending_review_returns_none(self):
        answers = [make_answer(grade_status=GradeStatus.PENDING_REVIEW, is_correct=None)]
        assert calculate_overall_accuracy(answers) is None

    def test_counts_graded_answers_and_rounds_to_four_decimals(self):
        answers = [
            make_answer(answer_id="a1", is_correct=True),
            make_answer(answer_id="a2", is_correct=True),
            make_answer(answer_id="a3", is_correct=False),
        ]
        assert calculate_overall_accuracy(answers) == 0.6667

    def test_all_correct_is_one(self):
        assert calculate_overall_accuracy([make_answer()]) == 1.0

    def test_pending_review_not_in_denominator(self):
        answers = [
            make_answer(answer_id="a1", is_correct=True),
            make_answer(answer_id="a2", grade_status=GradeStatus.PENDING_REVIEW, is_correct=None),
        ]
        assert calculate_overall_accuracy(answers) == 1.0


class TestSubjectiveAverage:
    def test_no_answers_returns_none(self):
        assert calculate_subjective_average([]) is None

    def test_ignores_objective_question_types(self):
        answers = [make_answer(question_type=QuestionType.MULTI_CHOICE, score=0.0, full_score=1.0)]
        assert calculate_subjective_average(answers) is None

    def test_averages_score_over_full_score(self):
        answers = [
            make_answer(answer_id="a1", question_type=QuestionType.SHORT_ANSWER, score=1.0),
            make_answer(answer_id="a2", question_type=QuestionType.SCENARIO, score=0.5),
        ]
        assert calculate_subjective_average(answers) == 0.75

    def test_excludes_pending_review_and_missing_score(self):
        answers = [
            make_answer(answer_id="a1", question_type=QuestionType.SHORT_ANSWER, score=0.8),
            make_answer(
                answer_id="a2",
                question_type=QuestionType.SCENARIO,
                grade_status=GradeStatus.PENDING_REVIEW,
                is_correct=None,
                score=None,
            ),
            make_answer(
                answer_id="a3",
                question_type=QuestionType.SCENARIO,
                is_correct=None,
                score=None,
            ),
        ]
        assert calculate_subjective_average(answers) == 0.8

    def test_excludes_zero_full_score(self):
        answers = [make_answer(question_type=QuestionType.SHORT_ANSWER, score=0.5, full_score=0.0)]
        assert calculate_subjective_average(answers) is None

    def test_custom_full_score_is_normalized(self):
        answers = [make_answer(question_type=QuestionType.SHORT_ANSWER, score=6.0, full_score=8.0)]
        assert calculate_subjective_average(answers) == 0.75


class TestCompletedVideos:
    def test_empty_list_is_zero(self):
        assert count_completed_videos([], 80.0) == 0

    def test_threshold_is_inclusive(self):
        # 外部进度为 0–100 刻度，正好 80 算已完成，79 不算。
        videos = [
            VideoProgress(video_id="v1", course_id="c1", title="一", progress=80.0),
            VideoProgress(video_id="v2", course_id="c1", title="二", progress=79.0),
            VideoProgress(video_id="v3", course_id="c2", title="三", progress=100.0),
        ]
        assert count_completed_videos(videos, 80.0) == 2


class TestLastActiveAt:
    def test_no_answers_returns_none(self):
        assert find_last_active_at([]) is None

    def test_returns_max_answered_at(self):
        answers = [
            make_answer(answer_id="a1", answered_at=datetime(2026, 12, 8, 1, 0, tzinfo=UTC)),
            make_answer(answer_id="a2", answered_at=datetime(2026, 12, 9, 3, 0, tzinfo=UTC)),
        ]
        assert find_last_active_at(answers) == datetime(2026, 12, 9, 3, 0, tzinfo=UTC)

    def test_pending_review_still_counts_as_activity(self):
        answers = [
            make_answer(answer_id="a1", answered_at=datetime(2026, 12, 8, 1, 0, tzinfo=UTC)),
            make_answer(
                answer_id="a2",
                grade_status=GradeStatus.PENDING_REVIEW,
                is_correct=None,
                answered_at=datetime(2026, 12, 9, 3, 0, tzinfo=UTC),
            ),
        ]
        assert find_last_active_at(answers) == datetime(2026, 12, 9, 3, 0, tzinfo=UTC)

    def test_naive_datetime_is_treated_as_utc(self):
        answers = [
            make_answer(answer_id="a1", answered_at=datetime(2026, 12, 8, 1, 0)),
            make_answer(answer_id="a2", answered_at=datetime(2026, 12, 9, 3, 0, tzinfo=UTC)),
        ]
        assert find_last_active_at(answers) == datetime(2026, 12, 9, 3, 0, tzinfo=UTC)


class TestResolveCourseTitles:
    def test_session_title_prefers_latest_non_empty(self):
        answers = [
            make_answer(
                course_id="c1",
                course_title="旧标题",
                answered_at=datetime(2026, 12, 8, 1, 0, tzinfo=UTC),
            ),
            make_answer(
                answer_id="a2",
                course_id="c1",
                course_title="新标题",
                answered_at=datetime(2026, 12, 9, 1, 0, tzinfo=UTC),
            ),
        ]
        assert resolve_course_titles(answers, []) == {"c1": "新标题"}

    def test_falls_back_to_purchased_course_title(self):
        answers = [make_answer(course_id="c1", course_title="")]
        courses = [PurchasedCourse(course_id="c1", title="已购课程")]
        assert resolve_course_titles(answers, courses) == {"c1": "已购课程"}

    def test_returns_empty_string_when_nothing_known(self):
        answers = [make_answer(course_id="c1", course_title="")]
        assert resolve_course_titles(answers, []) == {"c1": ""}


class TestMasteryTrend:
    def test_no_answers_returns_empty_list(self):
        assert build_mastery_trend([], {}) == []

    def test_groups_by_china_natural_day(self):
        # 2026-12-09 16:30 UTC == 2026-12-10 00:30 中国时间，应落到 12-10。
        answers = [
            make_answer(
                answer_id="a1",
                is_correct=True,
                answered_at=datetime(2026, 12, 9, 15, 30, tzinfo=UTC),
            ),
            make_answer(
                answer_id="a2",
                is_correct=False,
                answered_at=datetime(2026, 12, 9, 16, 30, tzinfo=UTC),
            ),
        ]
        points = build_mastery_trend(answers, {"c1": "课程一"})
        assert [(p.date, p.graded_answer_count, p.accuracy) for p in points] == [
            ("2026-12-09", 1, 1.0),
            ("2026-12-10", 1, 0.0),
        ]

    def test_sorts_by_date_then_course_id(self):
        answers = [
            make_answer(
                answer_id="a1",
                course_id="c2",
                answered_at=datetime(2026, 12, 9, 1, 0, tzinfo=UTC),
            ),
            make_answer(
                answer_id="a2",
                course_id="c1",
                answered_at=datetime(2026, 12, 9, 2, 0, tzinfo=UTC),
            ),
            make_answer(
                answer_id="a3",
                course_id="c1",
                answered_at=datetime(2026, 12, 10, 1, 0, tzinfo=UTC),
            ),
        ]
        points = build_mastery_trend(answers, {})
        assert [(p.date, p.course_id) for p in points] == [
            ("2026-12-09", "c1"),
            ("2026-12-09", "c2"),
            ("2026-12-10", "c1"),
        ]

    def test_excludes_pending_review_answers(self):
        answers = [
            make_answer(answer_id="a1", is_correct=True),
            make_answer(answer_id="a2", grade_status=GradeStatus.PENDING_REVIEW, is_correct=None),
        ]
        points = build_mastery_trend(answers, {})
        assert [(p.graded_answer_count, p.accuracy) for p in points] == [(1, 1.0)]

    def test_uses_resolved_title(self):
        points = build_mastery_trend([make_answer()], {"c1": "课程一"})
        assert points[0].course_title == "课程一"

    def test_missing_title_falls_back_to_empty_string(self):
        assert build_mastery_trend([make_answer()], {})[0].course_title == ""

    def test_skips_answers_without_course_id(self):
        answers = [
            make_answer(answer_id="a1", course_id="c1", is_correct=True),
            make_answer(answer_id="a2", course_id="", is_correct=False),
        ]
        points = build_mastery_trend(answers, {})
        assert [(p.course_id, p.graded_answer_count) for p in points] == [("c1", 1)]


class TestWeakPoints:
    def test_no_answers_returns_empty_list(self):
        assert find_weak_points([]) == []

    def test_threshold_is_strictly_less_than_sixty_percent(self):
        answers = [
            make_answer(answer_id="a1", course_id="c1", is_correct=True),
            make_answer(answer_id="a2", course_id="c1", is_correct=False),
            make_answer(answer_id="a3", course_id="c1", is_correct=False),
            make_answer(answer_id="a4", course_id="c2", is_correct=False),
            make_answer(answer_id="a5", course_id="c2", is_correct=True),
            make_answer(answer_id="a6", course_id="c2", is_correct=True),
            make_answer(answer_id="a7", course_id="c2", is_correct=False),
            make_answer(answer_id="a8", course_id="c2", is_correct=True),
        ]
        # c1 = 1/3、c2 = 3/5 = 0.6 → 0.6 不计入
        assert [(w.course_id, w.accuracy) for w in find_weak_points(answers)] == [("c1", 0.3333)]

    def test_sorts_ascending_then_by_course_id_and_limits_three(self):
        answers = []
        # c1 / c3 / c4 正确率 0.4，c2 正确率 0.2；并列按 courseId 升序，最多 3 条
        for course_id, correct in [
            ("c1", [False, False, False, True, True]),
            ("c2", [False, False, False, False, True]),
            ("c3", [False, False, False, True, True]),
            ("c4", [False, False, False, True, True]),
        ]:
            for index, flag in enumerate(correct):
                answers.append(
                    make_answer(
                        answer_id=f"{course_id}-{index}",
                        course_id=course_id,
                        is_correct=flag,
                    )
                )
        assert [w.course_id for w in find_weak_points(answers)] == ["c2", "c1", "c3"]

    def test_pending_review_not_in_denominator(self):
        answers = [
            make_answer(answer_id="a1", course_id="c1", is_correct=False),
            make_answer(
                answer_id="a2",
                course_id="c1",
                grade_status=GradeStatus.PENDING_REVIEW,
                is_correct=None,
            ),
        ]
        assert [(w.course_id, w.accuracy) for w in find_weak_points(answers)] == [("c1", 0.0)]

    def test_threshold_uses_raw_ratio_before_rounding(self):
        # 23999/40000 = 0.599975：原始值严格小于 0.6，应计入；舍入后展示 0.6。
        answers = [
            make_answer(answer_id=f"a{i}", course_id="c1", is_correct=i < 23999)
            for i in range(40000)
        ]
        assert [(w.course_id, w.accuracy) for w in find_weak_points(answers)] == [("c1", 0.6)]

    def test_skips_answers_without_course_id(self):
        answers = [
            make_answer(answer_id="a1", course_id="c1", is_correct=True),
            make_answer(answer_id="a2", course_id="", is_correct=False),
        ]
        assert find_weak_points(answers) == []


class TestFallbackAttribution:
    def test_formats_title_and_percentage(self):
        text = fallback_attribution("课程一", 0.4286)
        assert "课程一" in text
        assert "42.9%" in text
        assert "回看" in text
