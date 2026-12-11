import pytest
from fastapi.testclient import TestClient

from contexts.sales_assistant.application.services import ChatDelta, ChatDone
from contexts.sales_assistant.domain.models import (
    CourseCard,
    FaqHit,
    Intent,
    SubjectSelection,
)
from contexts.sales_assistant.interface.dependencies import get_sales_chat_service
from shared.common.exception.base import LLMUnavailableError


class _Prepared:
    def __init__(self, events) -> None:
        self._events = list(events)

    def events(self):
        yield from self._events


class _ErrorPrepared:
    def events(self):
        yield ChatDelta("部分")
        raise LLMUnavailableError("down")


class _Service:
    def __init__(self, prepared=None, error=None) -> None:
        self._prepared = prepared
        self._error = error
        self.calls: list[tuple[str, str]] = []

    def prepare(self, conversation_id: str, message: str):
        self.calls.append((conversation_id, message))
        if self._error is not None:
            raise self._error
        return self._prepared


@pytest.fixture
def chat_client(api_client: TestClient):
    def _override(service: _Service) -> TestClient:
        api_client.app.dependency_overrides[get_sales_chat_service] = lambda: service
        return api_client

    yield _override
    api_client.app.dependency_overrides.clear()


def test_chat_streams_delta_and_done_with_contract_fields(chat_client) -> None:
    done = ChatDone(
        message_id="m1",
        intent=Intent.COURSE_INTRO,
        subject=SubjectSelection("1", "人工智能", "11", "大模型应用开发岗"),
        options=(),
        courses=(CourseCard("c1", "示例课程", 88, "简介", "https://cover"),),
        sources=(FaqHit("faq-1", "怎么报名？", "三步。", 0.9),),
        lead_captured=False,
    )
    service = _Service(_Prepared([ChatDelta("推荐"), done]))
    client = chat_client(service)

    response = client.post(
        "/api/v1/sales/chat",
        json={"conversationId": "c1", "message": "有哪些课"},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    text = response.text
    assert 'event: delta\ndata: {"text":"推荐"}' in text
    assert "event: done" in text
    assert '"messageId":"m1"' in text
    assert '"durationMinutes":88' in text
    assert '"faqId":"faq-1"' in text
    assert '"leadCaptured":false' in text
    assert service.calls == [("c1", "有哪些课")]


@pytest.mark.parametrize(
    "payload",
    [
        {"message": "你好"},
        {"conversationId": "c1"},
        {"conversationId": "bad id", "message": "你好"},
        {"conversationId": "c1", "message": "   "},
        {"conversationId": "c1", "message": "x" * 2001},
    ],
)
def test_chat_validates_request(chat_client, payload: dict) -> None:
    client = chat_client(_Service(_Prepared([])))

    response = client.post("/api/v1/sales/chat", json=payload)

    assert response.status_code == 400
    assert response.json()["code"] == 40000


def test_chat_returns_json_when_prepare_fails(chat_client) -> None:
    client = chat_client(_Service(error=LLMUnavailableError("down")))

    response = client.post(
        "/api/v1/sales/chat",
        json={"conversationId": "c1", "message": "你好"},
    )

    assert response.status_code == 503
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["code"] == 50001


def test_chat_emits_error_event_when_stream_fails(chat_client) -> None:
    client = chat_client(_Service(_ErrorPrepared()))

    response = client.post(
        "/api/v1/sales/chat",
        json={"conversationId": "c1", "message": "你好"},
    )

    assert response.status_code == 200
    text = response.text
    assert "event: delta" in text
    assert "event: error" in text
    assert '"code":50001' in text
    assert "event: done" not in text


def test_chat_does_not_require_auth_header(chat_client) -> None:
    done = ChatDone(
        message_id="m1",
        intent=Intent.DIRECTION_GUIDE,
        subject=None,
        options=(),
        courses=(),
        sources=(),
        lead_captured=False,
    )
    client = chat_client(_Service(_Prepared([done])))

    response = client.post(
        "/api/v1/sales/chat",
        json={"conversationId": "c1", "message": "想学编程"},
    )

    assert response.status_code == 200
    assert "event: done" in response.text
