"""Ports (interfaces) consumed by the admin console application layer."""

from typing import Any, Protocol

from contexts.admin_console.domain.analytics_models import (
    AnswerDetail,
    PracticeSessionItem,
    StudentSummary,
)
from contexts.admin_console.domain.config_models import ConfigAuditRecord
from contexts.admin_console.domain.models import (
    AdminCredential,
    ConversationDetail,
    ConversationItem,
    CourseItem,
    LeadItem,
    Page,
    QuestionDetail,
    QuestionItem,
)


class AdminUserRepository(Protocol):
    def find_by_username(self, username: str) -> AdminCredential | None: ...

    def find_by_user_id(self, user_id: str) -> AdminCredential | None: ...


class PasswordHasher(Protocol):
    def hash(self, raw_password: str) -> str: ...

    def verify(self, raw_password: str, password_hash: str) -> bool: ...


class TokenIssuer(Protocol):
    def issue(self, user_id: str, username: str, role: str) -> tuple[str, int]: ...

    def decode(self, token: str) -> dict[str, Any] | None: ...


class CourseCatalog(Protocol):
    def list_courses(self, keyword: str, page: int, page_size: int) -> Page[CourseItem]: ...


class QuestionRepository(Protocol):
    def list_questions(
        self,
        video_id: str | None,
        question_type: str | None,
        status: str | None,
        page: int,
        page_size: int,
    ) -> Page[QuestionItem]: ...

    def find_by_id(self, question_id: str) -> QuestionDetail | None: ...

    def update_status(self, question_id: str, status: str) -> QuestionDetail | None: ...


class LeadRepository(Protocol):
    def list_leads(
        self,
        direction: str | None,
        vip_reported: bool | None,
        follow_status: str | None,
        page: int,
        page_size: int,
    ) -> Page[LeadItem]: ...

    def find_by_id(self, lead_id: str) -> LeadItem | None: ...

    def update_follow(
        self, lead_id: str, follow_status: str, follow_note: str
    ) -> LeadItem | None: ...


class ConversationRepository(Protocol):
    def list_conversations(
        self,
        sources: frozenset[str],
        student_id: str | None,
        start_time: str | None,
        end_time: str | None,
        page: int,
        page_size: int,
    ) -> Page[ConversationItem]: ...

    def find_detail(self, conversation_id: str) -> ConversationDetail | None: ...


class AnalyticsReadRepository(Protocol):
    """FR-033 后台学情看板的本地练习表只读端口。"""

    def list_students(self) -> list[StudentSummary]: ...

    def find_student(self, student_id: str) -> StudentSummary | None: ...

    def list_sessions(
        self,
        student_id: str | None,
        session_type: str | None,
        page: int,
        page_size: int,
    ) -> Page[PracticeSessionItem]: ...

    def list_answers(self, practice_id: str) -> list[AnswerDetail]: ...


class ConfigStore(Protocol):
    """FR-034 配置存储端口（覆写文件 + os.environ 生效 + 审计，D-38）。"""

    def read_all(self) -> dict[str, str]: ...

    def write_values(self, updates: dict[str, str], operator: str) -> dict[str, str | None]: ...

    def list_audit(self, limit: int = 50) -> list[ConfigAuditRecord]: ...
