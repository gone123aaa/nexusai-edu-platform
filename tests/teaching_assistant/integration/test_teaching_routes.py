from collections.abc import Iterator
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from api.main import create_app
from contexts.teaching_assistant.application.services import TeachingDelta, TeachingDone
from contexts.teaching_assistant.domain.errors import ConversationNotFoundError
from contexts.teaching_assistant.domain.models import (
    ConversationMessage,
    ConversationMessagesPage,
    ConversationSummary,
    ConversationSummaryPage,
    MessageRole,
    SourceItem,
)
from contexts.teaching_assistant.interface.dependencies import get_teaching_service
from shared.common.exception.base import LLMUnavailableError
from shared.infrastructure.config import Settings
from shared.infrastructure.external.mbz_identity import StudentIdentity, current_student


class _StubTeachingService:
    def __init__(self) -> None:
        self.ask_factory = lambda: iter(())
        self.conversations = ConversationSummaryPage((), 1, 20, 0)
        self.messages: ConversationMessagesPage | None = None
        self.deleted_count = 0

    def ask_stream(self, **_kwargs) -> Iterator[TeachingDelta | TeachingDone]:
        return self.ask_factory()

    def list_conversations(self, student_id, page, page_size):
        del student_id, page, page_size
        return self.conversations

    def list_messages(self, student_id, conversation_id, page, page_size):
        del student_id, conversation_id, page, page_size
        if self.messages is None:
            raise ConversationNotFoundError("会话不存在")
        return self.messages

    def delete_conversation(self, student_id, conversation_id):
        del student_id, conversation_id
        if self.deleted_count == 0:
            raise ConversationNotFoundError("会话不存在")
        return self.deleted_count


def _client(service: _StubTeachingService, test_settings: Settings) -> TestClient:
    app = create_app(settings=test_settings)
    app.dependency_overrides[current_student] = lambda: StudentIdentity(
        student_id="student-1",
        nickname="学员",
        is_vip=False,
    )
    app.dependency_overrides[get_teaching_service] = lambda: service
    return TestClient(app)


def _source() -> SourceItem:
    return SourceItem(
        title="注意力机制",
        snippet="注意力机制用于计算位置之间的关联权重。",
        score=0.91,
        doc_name="transformer.md",
        heading_path=("课程", "5.1 注意力机制"),
        chunk_id="chunk-1",
        video_id="video-1",
    )


def test_ask_streams_delta_and_done_with_sources(test_settings: Settings) -> None:
    service = _StubTeachingService()
    service.ask_factory = lambda: iter(
        [
            TeachingDelta("注意力机制"),
            TeachingDone("assistant-1", (_source(),)),
        ]
    )
    client = _client(service, test_settings)

    response = client.post(
        "/api/v1/teaching/ask",
        headers={"X-Mbz-Token": "token"},
        json={"conversationId": "conversation-1", "question": "什么是注意力机制？"},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert 'event: delta\ndata: {"text":"注意力机制"}\n\n' in response.text
    assert '"messageId":"assistant-1"' in response.text
    assert '"title":"注意力机制"' in response.text
    assert '"score":0.91' in response.text
    assert '"videoId":"video-1"' in response.text


def test_ask_returns_json_404_when_stream_cannot_start(test_settings: Settings) -> None:
    service = _StubTeachingService()

    def _raise():
        raise ConversationNotFoundError("会话不存在")

    service.ask_factory = _raise
    client = _client(service, test_settings)

    response = client.post(
        "/api/v1/teaching/ask",
        headers={"X-Mbz-Token": "token"},
        json={"conversationId": "conversation-1", "question": "问题"},
    )

    assert response.status_code == 404
    assert response.json()["code"] == 40400


def test_ask_emits_error_event_after_stream_starts(test_settings: Settings) -> None:
    service = _StubTeachingService()

    def _events() -> Iterator[TeachingDelta | TeachingDone]:
        yield TeachingDelta("回答未完成")
        raise LLMUnavailableError("LLM down")

    service.ask_factory = _events
    client = _client(service, test_settings)

    response = client.post(
        "/api/v1/teaching/ask",
        headers={"X-Mbz-Token": "token", "X-Trace-Id": "trace-1"},
        json={"conversationId": "conversation-1", "question": "问题"},
    )

    assert response.status_code == 200
    assert "event: error" in response.text
    assert '"code":50001' in response.text
    assert '"traceId":"trace-1"' in response.text
    assert "event: done" not in response.text


def test_conversation_list_messages_and_delete(test_settings: Settings) -> None:
    now = datetime(2026, 12, 10, 12, 30, tzinfo=UTC)
    service = _StubTeachingService()
    service.conversations = ConversationSummaryPage(
        (
            ConversationSummary(
                conversation_id="conversation-1",
                title="问题",
                last_message="回答",
                message_count=2,
                created_at=now,
                updated_at=now,
            ),
        ),
        1,
        20,
        1,
    )
    service.messages = ConversationMessagesPage(
        conversation_id="conversation-1",
        items=(
            ConversationMessage(
                message_id="assistant-1",
                conversation_id="conversation-1",
                student_id="student-1",
                role=MessageRole.ASSISTANT,
                message="回答",
                sources=(_source(),),
                created_at=now,
            ),
        ),
        page=1,
        page_size=50,
        total=1,
    )
    service.deleted_count = 2
    client = _client(service, test_settings)

    conversations = client.get(
        "/api/v1/teaching/conversations?page=1&pageSize=20",
        headers={"X-Mbz-Token": "token"},
    )
    messages = client.get(
        "/api/v1/teaching/conversations/conversation-1/messages?pageSize=50",
        headers={"X-Mbz-Token": "token"},
    )
    deleted = client.delete(
        "/api/v1/teaching/conversations/conversation-1",
        headers={"X-Mbz-Token": "token"},
    )

    assert conversations.json()["data"]["items"][0]["createdAt"].endswith("+00:00")
    assert messages.json()["data"]["conversationId"] == "conversation-1"
    source = messages.json()["data"]["items"][0]["sources"][0]
    assert source["title"] == "注意力机制"
    assert source["snippet"] == "注意力机制用于计算位置之间的关联权重。"
    assert source["score"] == 0.91
    assert deleted.json()["data"]["deletedMessageCount"] == 2


def test_invalid_conversation_id_and_page_size_are_rejected(test_settings: Settings) -> None:
    client = _client(_StubTeachingService(), test_settings)

    bad_id = client.get(
        "/api/v1/teaching/conversations/bad$id/messages",
        headers={"X-Mbz-Token": "token"},
    )
    bad_page = client.get(
        "/api/v1/teaching/conversations?page=1&pageSize=101",
        headers={"X-Mbz-Token": "token"},
    )

    assert bad_id.status_code == 400
    assert bad_id.json()["code"] == 40000
    assert bad_page.status_code == 400
    assert bad_page.json()["code"] == 40000
