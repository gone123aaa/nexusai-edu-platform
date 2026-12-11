"""Admin console domain objects (pure dataclasses, no framework dependency)."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Generic, TypeVar

T = TypeVar("T")


class AdminRole(StrEnum):
    ADMIN = "admin"
    TEACHER = "teacher"
    SALES = "sales"


class ConversationSource(StrEnum):
    SALES = "sales"
    TEACHING = "teaching"


class FollowStatus(StrEnum):
    NEW = "new"
    CONTACTED = "contacted"
    CONVERTED = "converted"
    INVALID = "invalid"


class QuestionStatus(StrEnum):
    ACTIVE = "active"
    DEPRECATED = "deprecated"


@dataclass(frozen=True)
class AdminIdentity:
    user_id: str
    username: str
    role: AdminRole
    menus: tuple[str, ...]


@dataclass(frozen=True)
class AdminCredential:
    user_id: str
    username: str
    password_hash: str
    role: AdminRole


@dataclass(frozen=True)
class CourseItem:
    course_id: str
    title: str
    subject_parent_id: str
    subject_id: str
    lesson_num: int
    duration_seconds: float
    price: float
    cover: str


@dataclass(frozen=True)
class QuestionItem:
    question_id: str
    video_id: str
    course_id: str
    question_type: str
    stem: str
    origin: str
    status: str
    created_at: str


@dataclass(frozen=True)
class QuestionDetail:
    question_id: str
    video_id: str
    course_id: str
    question_type: str
    content: dict[str, Any]
    reference_answer: Any
    explanation: str
    origin: str
    status: str
    created_at: str


@dataclass(frozen=True)
class LeadItem:
    lead_id: str
    conversation_id: str
    contact_type: str
    contact_value: str
    intent_direction: str
    remark: str
    vip_reported: bool
    follow_status: str
    follow_note: str
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class ConversationItem:
    conversation_id: str
    source: str
    user_id: str
    message_count: int
    last_message_at: str


@dataclass(frozen=True)
class MessageItem:
    message_id: str
    role: str
    message: str
    sources: list[dict[str, Any]] | None
    create_time: str


@dataclass(frozen=True)
class ConversationDetail:
    conversation_id: str
    source: str
    user_id: str
    messages: tuple[MessageItem, ...]


@dataclass(frozen=True)
class Page(Generic[T]):
    items: tuple[T, ...]
    total: int
    page: int
    page_size: int
