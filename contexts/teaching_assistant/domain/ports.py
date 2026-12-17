from typing import Protocol

from contexts.teaching_assistant.domain.models import (
    ConversationMessage,
    ConversationMessagesPage,
    ConversationSummaryPage,
    RetrievedChunk,
    StudentWeaknessProfile,
    VideoContext,
)


class KnowledgeRetrieverPort(Protocol):
    def search(self, query: str, top_k: int) -> list[RetrievedChunk]: ...


class VideoContentPort(Protocol):
    def get_video_context(
        self,
        token: str,
        course_id: str,
        video_id: str,
    ) -> VideoContext | None: ...


class StudentWeaknessPort(Protocol):
    def get_weakness_profile(
        self,
        student_id: str,
        *,
        course_id: str | None = None,
    ) -> StudentWeaknessProfile: ...


class ConversationLogRepository(Protocol):
    def is_owned_by_other_student(self, conversation_id: str, student_id: str) -> bool: ...

    def save_exchange(
        self,
        user_message: ConversationMessage,
        assistant_message: ConversationMessage,
    ) -> None: ...

    def list_conversations(
        self,
        student_id: str,
        page: int,
        page_size: int,
    ) -> ConversationSummaryPage: ...

    def list_messages(
        self,
        student_id: str,
        conversation_id: str,
        page: int,
        page_size: int,
    ) -> ConversationMessagesPage | None: ...

    def delete_conversation(self, student_id: str, conversation_id: str) -> int: ...
