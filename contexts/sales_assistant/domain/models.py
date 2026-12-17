"""Domain models for the sales assistant context.

Pure dataclasses only: no framework, database or SDK imports (AGENTS.md §6).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class Intent(StrEnum):
    """Five marketing intents classified by the LLM (planning §3, D-29)."""

    DIRECTION_GUIDE = "direction_guide"
    COURSE_INTRO = "course_intro"
    ENROLLMENT_FAQ = "enrollment_faq"
    STUDY_FAQ = "study_faq"
    LEAD_CAPTURE = "lead_capture"


class ContactType(StrEnum):
    PHONE = "phone"
    WECHAT = "wechat"


class FollowStatus(StrEnum):
    """`lead.follow_status` values shared with admin_console (architecture §6)."""

    NEW = "new"
    CONTACTED = "contacted"
    CONVERTED = "converted"
    INVALID = "invalid"


class DirectionStep(StrEnum):
    ASK_PARENT = "ask_parent"
    ASK_CHILD = "ask_child"
    READY = "ready"


class OptionLevel(StrEnum):
    PARENT = "parent"
    CHILD = "child"


class FallbackReason(StrEnum):
    NO_MATCH_COURSES = "no_match_courses"
    FAQ_NO_CONFIDENCE = "faq_no_confidence"
    NEED_CONTACT = "need_contact"
    UNCLEAR_INTENT = "unclear_intent"


@dataclass(frozen=True)
class SubjectNode:
    id: str
    title: str
    description: str = ""
    icon: str = ""
    children: tuple[SubjectNode, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class SubjectTree:
    roots: tuple[SubjectNode, ...]
    version: int = 0
    updated_at: str = ""


@dataclass(frozen=True)
class SubjectSelection:
    parent_id: str
    parent_title: str
    child_id: str
    child_title: str


@dataclass(frozen=True)
class SubjectOption:
    id: str
    title: str
    level: OptionLevel


@dataclass(frozen=True)
class CourseCard:
    """Course facts allowed in LLM context: no price, no lesson count (D-20)."""

    course_id: str
    title: str
    duration_minutes: int
    description: str = ""
    cover: str | None = None


@dataclass(frozen=True)
class FaqHit:
    faq_id: str
    title: str
    snippet: str
    score: float


@dataclass(frozen=True)
class FaqChunk:
    """One FAQ question chunk produced by the offline indexing script (D-28)."""

    faq_id: str
    title: str
    heading_path: tuple[str, ...]
    text: str


@dataclass(frozen=True)
class ContactCandidate:
    contact_type: ContactType
    contact_value: str


@dataclass(frozen=True)
class LeadDraft:
    contact_type: ContactType
    contact_value: str
    intent_direction: str = ""
    remark: str = ""


@dataclass(frozen=True)
class StoredLead:
    lead_id: str
    conversation_id: str
    contact_type: ContactType
    contact_value: str
    intent_direction: str
    follow_status: FollowStatus
    vip_reported: bool


@dataclass(frozen=True)
class ChatTurn:
    """One short-term memory turn: user or assistant (D-33)."""

    role: str
    text: str


@dataclass(frozen=True)
class ConversationState:
    conversation_id: str
    parent_id: str | None = None
    child_id: str | None = None
    last_intent: Intent | None = None
    recent_user_messages: tuple[str, ...] = field(default_factory=tuple)
    recent_turns: tuple[ChatTurn, ...] = field(default_factory=tuple)
    last_courses: tuple[CourseCard, ...] = field(default_factory=tuple)
    lead_captured: bool = False


@dataclass(frozen=True)
class IntentDecision:
    """Structured output of the intent classifier: intent plus optional slot hints."""

    intent: Intent
    parent_hint: str | None = None
    child_hint: str | None = None
    rewritten_query: str | None = None


@dataclass(frozen=True)
class ChatFacts:
    """Curated facts handed to the reply generator (never raw external payloads)."""

    intent: Intent
    message: str
    state: ConversationState
    selection: SubjectSelection | None = None
    options: tuple[SubjectOption, ...] = field(default_factory=tuple)
    courses: tuple[CourseCard, ...] = field(default_factory=tuple)
    faq_hits: tuple[FaqHit, ...] = field(default_factory=tuple)
