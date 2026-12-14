"""Request schemas for the admin console (camelCase wire format, D-24)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from contexts.admin_console.domain.models import AdminRole, FollowStatus, QuestionStatus
from shared.common.constants.question_types import QuestionType


class LoginRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class CourseListQuery(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    keyword: str = ""
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=10, ge=1, le=100, alias="pageSize")


class QuestionListQuery(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    video_id: str | None = Field(default=None, alias="videoId")
    question_type: QuestionType | None = Field(default=None, alias="questionType")
    status: QuestionStatus | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100, alias="pageSize")


class QuestionStatusRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    status: QuestionStatus


class LeadListQuery(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    direction: str | None = None
    vip_reported: bool | None = Field(default=None, alias="vipReported")
    follow_status: FollowStatus | None = Field(default=None, alias="followStatus")
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100, alias="pageSize")


class LeadFollowRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    follow_status: FollowStatus = Field(alias="followStatus")
    follow_note: str = Field(default="", alias="followNote")


class ConversationListQuery(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    source: str | None = None
    student_id: str | None = Field(default=None, alias="studentId")
    start_time: str | None = Field(default=None, alias="startTime")
    end_time: str | None = Field(default=None, alias="endTime")
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100, alias="pageSize")


class DocumentDraftUpdateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    markdown: str = Field(min_length=1, max_length=500_000)
    revision: str = Field(pattern=r"^[0-9a-f]{64}$")


class DocumentPublishRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    confirmed: bool


class DocumentListQuery(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    target: Literal["teaching", "sales"] | None = None


class DanmakuListQuery(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    course_id: str | None = Field(default=None, alias="courseId")
    video_id: str | None = Field(default=None, alias="videoId")
    keyword: str | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100, alias="pageSize")


class PracticeSessionListQuery(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    student_id: str | None = Field(default=None, alias="studentId")
    session_type: str | None = Field(default=None, alias="sessionType")
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100, alias="pageSize")


class ConfigUpdateRequest(BaseModel):
    """FR-034: batch update of whitelisted config keys (camelCase values map)."""

    model_config = ConfigDict(populate_by_name=True)

    values: dict[str, str]


class TokenUsageQuery(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    days: int = Field(default=7, ge=1, le=90)


class MonitorTaskQuery(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    task_type: str | None = Field(default=None, alias="taskType")


__all__ = [
    "AdminRole",
    "ConfigUpdateRequest",
    "ConversationListQuery",
    "CourseListQuery",
    "DanmakuListQuery",
    "DocumentDraftUpdateRequest",
    "DocumentListQuery",
    "DocumentPublishRequest",
    "LeadFollowRequest",
    "LeadListQuery",
    "LoginRequest",
    "PracticeSessionListQuery",
    "QuestionListQuery",
    "QuestionStatusRequest",
    "TokenUsageQuery",
    "MonitorTaskQuery",
]
