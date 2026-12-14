"""Application service tests: use-case orchestration with in-memory fakes."""

import pytest

from contexts.admin_console.application.services import (
    AdminAuthService,
    AdminConversationService,
    AdminQuestionService,
)
from contexts.admin_console.domain.models import (
    AdminCredential,
    AdminRole,
    ConversationDetail,
    MessageItem,
    Page,
    QuestionDetail,
)
from shared.common.exception.base import ForbiddenError, NotFoundError, UnauthorizedError


class FakeUsers:
    def __init__(self, cred: AdminCredential | None) -> None:
        self._cred = cred

    def find_by_username(self, username):
        return self._cred

    def find_by_user_id(self, user_id):
        return self._cred


class FakeHasher:
    def hash(self, raw):
        return f"hash:{raw}"

    def verify(self, raw, hashed):
        return hashed == f"hash:{raw}"


class FakeTokens:
    def issue(self, user_id, username, role):
        return "fake-token", 480 * 60

    def decode(self, token):
        return None


class FakeQuestions:
    def find_by_id(self, question_id):
        if question_id == "q-1001":
            return QuestionDetail(
                question_id="q-1001",
                video_id="v-1",
                course_id="c-1",
                question_type="multi_choice",
                content={"stem": "题干"},
                reference_answer=[0],
                explanation="解析",
                origin="practice",
                status="active",
                created_at="2026-12-10T08:30:00Z",
            )
        return None

    def list_questions(self, video_id, question_type, status, page, page_size):
        return Page(items=(), total=0, page=page, page_size=page_size)

    def update_status(self, question_id, status):
        detail = self.find_by_id(question_id)
        if detail is None:
            return None
        return QuestionDetail(**{**detail.__dict__, "status": status})


class FakeConversations:
    def list_conversations(self, sources, student_id, start_time, end_time, page, page_size):
        return Page(items=(), total=0, page=page, page_size=page_size)

    def find_detail(self, conversation_id):
        if conversation_id == "conv-sales-001":
            return ConversationDetail(
                conversation_id="conv-sales-001",
                source="sales",
                user_id="u-1",
                messages=(
                    MessageItem(
                        message_id="m-1",
                        role="user",
                        message="你好",
                        sources=None,
                        create_time="2026-12-10T09:00:00Z",
                    ),
                ),
            )
        return None


def test_login_success_and_bad_password() -> None:
    cred = AdminCredential(
        user_id="u-1", username="admin", password_hash="hash:Admin@123456", role=AdminRole.ADMIN
    )
    service = AdminAuthService(FakeUsers(cred), FakeHasher(), FakeTokens(), jwt_expire_minutes=480)
    result = service.login("admin", "Admin@123456")
    assert result["token"] == "fake-token"
    assert result["user"]["menus"] == [
        "courses",
        "questions",
        "leads",
        "conversations",
        "analytics",
        "settings",
        "monitor",
    ]

    with pytest.raises(UnauthorizedError):
        service.login("admin", "wrong")

    missing = AdminAuthService(FakeUsers(None), FakeHasher(), FakeTokens(), jwt_expire_minutes=480)
    with pytest.raises(UnauthorizedError):
        missing.login("nobody", "x")


def test_question_service_detail_and_status() -> None:
    service = AdminQuestionService(FakeQuestions())
    assert service.get_question("q-1001")["status"] == "active"
    with pytest.raises(NotFoundError):
        service.get_question("missing")
    assert service.update_status("q-1001", "deprecated") == {
        "questionId": "q-1001",
        "status": "deprecated",
    }


def test_conversation_service_role_guard() -> None:
    service = AdminConversationService(FakeConversations())
    assert service.get_conversation(AdminRole.SALES, "conv-sales-001")["source"] == "sales"
    with pytest.raises(ForbiddenError):
        service.get_conversation(AdminRole.TEACHER, "conv-sales-001")
    with pytest.raises(NotFoundError):
        service.get_conversation(AdminRole.ADMIN, "missing")
    with pytest.raises(ForbiddenError):
        service.list_conversations(AdminRole.TEACHER, "sales", None, None, None, 1, 20)
