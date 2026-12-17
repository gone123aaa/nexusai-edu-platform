from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any


@dataclass(frozen=True, slots=True)
class MarkdownSection:
    """A heading-delimited Markdown section with source metadata."""

    heading_path: tuple[str, ...]
    text: str
    char_start: int
    video_id: str | None


@dataclass(frozen=True, slots=True)
class DocumentChunk:
    """A deterministic knowledge-base chunk ready for index construction."""

    chunk_id: str
    doc_name: str
    heading_path: tuple[str, ...]
    video_id: str | None
    text: str
    char_start: int
    doc_id: str | None = None
    page: int | None = None
    char_end: int | None = None


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    """A document chunk returned by the retriever with a relevance score."""

    chunk: DocumentChunk
    score: float


@dataclass(frozen=True, slots=True)
class VideoContext:
    """Authoritative metadata and transcript/summary of the video a student is watching."""

    course_id: str
    video_id: str
    title: str
    summary: str = ""
    course_document: str = ""


@dataclass(frozen=True, slots=True)
class SourceItem:
    """A source returned in the public teaching SSE contract."""

    title: str
    snippet: str
    score: float
    doc_name: str
    heading_path: tuple[str, ...]
    chunk_id: str
    video_id: str | None
    doc_id: str | None = None
    page: int | None = None

    def to_mapping(self) -> dict[str, Any]:
        mapping: dict[str, Any] = {
            "title": self.title,
            "snippet": self.snippet,
            "score": self.score,
            "docName": self.doc_name,
            "headingPath": list(self.heading_path),
            "chunkId": self.chunk_id,
            "videoId": self.video_id,
        }
        if self.doc_id is not None:
            mapping["docId"] = self.doc_id
        if self.page is not None:
            mapping["page"] = self.page
            mapping["pageLabel"] = f"第 {self.page} 页" if self.page > 0 else "未知页码"
        return mapping


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


@dataclass(frozen=True, slots=True)
class ConversationMessage:
    """A teaching conversation message ready for persistence."""

    message_id: str
    conversation_id: str
    student_id: str
    role: MessageRole
    message: str
    sources: tuple[SourceItem, ...]
    created_at: datetime
    source: str = "teaching"


@dataclass(frozen=True, slots=True)
class ConversationSummary:
    conversation_id: str
    title: str
    last_message: str
    message_count: int
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class ConversationSummaryPage:
    items: tuple[ConversationSummary, ...]
    page: int
    page_size: int
    total: int


@dataclass(frozen=True, slots=True)
class ConversationMessagesPage:
    conversation_id: str
    items: tuple[ConversationMessage, ...]
    page: int
    page_size: int
    total: int


@dataclass(frozen=True, slots=True)
class WeakCourseSummary:
    """A course whose graded accuracy is strictly below the weakness threshold."""

    course_id: str
    course_title: str
    accuracy: float
    graded_count: int
    wrong_count: int


@dataclass(frozen=True, slots=True)
class WrongQuestionSummary:
    """One recent wrong graded question used to personalize tutoring explanations."""

    course_id: str
    course_title: str
    video_id: str | None
    question_type: str
    stem: str
    feedback: str = ""


@dataclass(frozen=True, slots=True)
class StudentWeaknessProfile:
    """Read-only tutoring context built from persisted practice/exam history."""

    weak_courses: tuple[WeakCourseSummary, ...] = ()
    recent_wrong_questions: tuple[WrongQuestionSummary, ...] = ()
    total_graded_count: int = 0

    @property
    def has_data(self) -> bool:
        return bool(self.weak_courses or self.recent_wrong_questions)
