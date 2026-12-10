"""学情领域模型单测：确认模型不可变、默认值符合契约。"""

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime

import pytest

from contexts.learning_analytics.domain.models import (
    AnalyticsOverview,
    GradedAnswer,
    LearningProfile,
    MasteryPoint,
    WeakPoint,
)
from shared.common.constants.question_types import QuestionType


def test_graded_answer_is_immutable():
    answer = GradedAnswer(
        answer_id="a1",
        course_id="c1",
        course_title="课程一",
        question_type=QuestionType.MULTI_CHOICE,
        grade_status="graded",
        is_correct=True,
        score=None,
        full_score=1.0,
        answered_at=datetime(2026, 12, 9, tzinfo=UTC),
        question_stem="题干",
    )
    with pytest.raises(FrozenInstanceError):
        answer.is_correct = False


def test_graded_answer_stem_defaults_to_empty_string():
    answer = GradedAnswer(
        answer_id="a1",
        course_id="c1",
        course_title="",
        question_type=QuestionType.MULTI_CHOICE,
        grade_status="graded",
        is_correct=True,
        score=None,
        full_score=1.0,
        answered_at=datetime(2026, 12, 9, tzinfo=UTC),
    )
    assert answer.question_stem == ""


def test_profile_allows_none_ratios_when_no_data():
    profile = LearningProfile(
        purchased_course_count=0,
        completed_video_count=0,
        total_video_count=0,
        overall_accuracy=None,
        subjective_average_score=None,
        last_active_at=None,
    )
    assert profile.overall_accuracy is None
    assert profile.last_active_at is None


def test_overview_keeps_empty_collections():
    overview = AnalyticsOverview(
        profile=LearningProfile(
            purchased_course_count=0,
            completed_video_count=0,
            total_video_count=0,
            overall_accuracy=None,
            subjective_average_score=None,
            last_active_at=None,
        ),
        mastery_trend=[],
        weak_points=[],
    )
    assert overview.mastery_trend == []
    assert overview.weak_points == []


def test_mastery_point_and_weak_point_fields():
    point = MasteryPoint(
        course_id="c1",
        course_title="课程一",
        date="2026-12-09",
        accuracy=0.5,
        graded_answer_count=4,
    )
    weak = WeakPoint(
        course_id="c1",
        course_title="课程一",
        accuracy=0.4,
        attribution="兜底话术",
    )
    assert point.graded_answer_count == 4
    assert weak.attribution == "兜底话术"
