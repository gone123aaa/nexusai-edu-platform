"""学情 REST schemas：domain 结果 → JSON camelCase（D-24）。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator
from pydantic.alias_generators import to_camel

from contexts.learning_analytics.domain.models import (
    AnalyticsOverview,
    LearningProfile,
    MasteryPoint,
    StudyHeartbeatResult,
    StudySummary,
    WeakPoint,
)
from shared.common.util.date_util import to_iso_utc


class CamelModel(BaseModel):
    """统一使用 camelCase 别名，同时允许用 Python 字段名构造。"""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class ProfileOut(CamelModel):
    """学习画像的对外视图（契约 §4）。"""

    purchased_course_count: int
    completed_video_count: int
    total_video_count: int
    overall_accuracy: float | None
    subjective_average_score: float | None
    last_active_at: str | None

    @classmethod
    def from_dto(cls, dto: LearningProfile) -> ProfileOut:
        """把 domain 画像转成对外视图，时间统一成 UTC ISO 8601。"""
        return cls(
            purchased_course_count=dto.purchased_course_count,
            completed_video_count=dto.completed_video_count,
            total_video_count=dto.total_video_count,
            overall_accuracy=dto.overall_accuracy,
            subjective_average_score=dto.subjective_average_score,
            last_active_at=to_iso_utc(dto.last_active_at)
            if dto.last_active_at is not None
            else None,
        )


class MasteryPointOut(CamelModel):
    """掌握度趋势点。"""

    course_id: str
    course_title: str
    date: str
    accuracy: float
    graded_answer_count: int

    @classmethod
    def from_dto(cls, dto: MasteryPoint) -> MasteryPointOut:
        """把 domain 趋势点转成对外视图。"""
        return cls(
            course_id=dto.course_id,
            course_title=dto.course_title,
            date=dto.date,
            accuracy=dto.accuracy,
            graded_answer_count=dto.graded_answer_count,
        )


class WeakPointOut(CamelModel):
    """薄弱点。"""

    course_id: str
    course_title: str
    accuracy: float
    attribution: str

    @classmethod
    def from_dto(cls, dto: WeakPoint) -> WeakPointOut:
        """把 domain 薄弱点转成对外视图。"""
        return cls(
            course_id=dto.course_id,
            course_title=dto.course_title,
            accuracy=dto.accuracy,
            attribution=dto.attribution,
        )


class AnalyticsOverviewOut(CamelModel):
    """学情总览响应体，对应契约 §2 / §3 的 `data`。"""

    profile: ProfileOut
    mastery_trend: list[MasteryPointOut]
    weak_points: list[WeakPointOut]

    @classmethod
    def from_dto(cls, dto: AnalyticsOverview) -> AnalyticsOverviewOut:
        """把 domain 总览转成对外视图。"""
        return cls(
            profile=ProfileOut.from_dto(dto.profile),
            mastery_trend=[MasteryPointOut.from_dto(point) for point in dto.mastery_trend],
            weak_points=[WeakPointOut.from_dto(point) for point in dto.weak_points],
        )


class StudyHeartbeatIn(CamelModel):
    """视频学习心跳请求体（契约 §11.1）。

    `courseId` / `videoId` 按契约要求校验并保留，但当前日聚合表不按课程拆分
    （D-36），因此不落库；`seconds` 用严格整数，避免字符串或小数被静默转换。
    """

    course_id: str = Field(min_length=1, max_length=64)
    video_id: str = Field(min_length=1, max_length=64)
    seconds: StrictInt = Field(ge=0, le=60)

    @field_validator("course_id", "video_id")
    @classmethod
    def _reject_blank_id(cls, value: str) -> str:
        """去掉首尾空白并拒绝空 id。"""
        value = value.strip()
        if not value:
            raise ValueError("不能为空")
        return value


class StudyHeartbeatOut(CamelModel):
    """视频学习心跳响应体（契约 §11.1）。"""

    accepted_seconds: int
    today_video_seconds: int

    @classmethod
    def from_dto(cls, dto: StudyHeartbeatResult) -> StudyHeartbeatOut:
        """把 domain 结果转成对外视图。"""
        return cls(
            accepted_seconds=dto.accepted_seconds,
            today_video_seconds=dto.today_video_seconds,
        )


class StudySummaryOut(CamelModel):
    """个人中心学习时长响应体（契约 §11.2）。"""

    today_seconds: int
    week_seconds: int
    month_seconds: int
    quarter_seconds: int

    @classmethod
    def from_dto(cls, dto: StudySummary) -> StudySummaryOut:
        """把 domain 汇总转成对外视图。"""
        return cls(
            today_seconds=dto.today_seconds,
            week_seconds=dto.week_seconds,
            month_seconds=dto.month_seconds,
            quarter_seconds=dto.quarter_seconds,
        )
