from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path, Query
from fastapi.responses import StreamingResponse

from contexts.teaching_assistant.application.services import (
    TeachingDelta,
    TeachingDone,
    TeachingService,
    TeachingStreamEvent,
)
from contexts.teaching_assistant.domain.errors import ConversationNotFoundError
from contexts.teaching_assistant.domain.models import (
    ConversationMessagesPage,
    ConversationSummaryPage,
)
from contexts.teaching_assistant.interface.dependencies import get_teaching_service
from contexts.teaching_assistant.interface.schemas import (
    CONVERSATION_ID_PATTERN,
    AskRequest,
)
from shared.common.exception.base import AppException, NotFoundError
from shared.infrastructure.external.mbz_identity import StudentIdentity, current_student
from shared.infrastructure.observability.logging import get_logger
from shared.infrastructure.observability.tracing import get_trace_id
from shared.infrastructure.web.response import ok
from shared.infrastructure.web.sse import sse_event

router = APIRouter(prefix="/api/v1/teaching", tags=["teaching"])
logger = get_logger(__name__)

_ConversationId = Annotated[
    str,
    Path(
        min_length=1,
        max_length=64,
        pattern=CONVERSATION_ID_PATTERN,
    ),
]
_Page = Annotated[int, Query(ge=1)]
_PageSize = Annotated[int, Query(alias="pageSize", ge=1, le=100)]


@router.post("/ask")
def ask(
    request: AskRequest,
    mbz_token: Annotated[str, Header(alias="X-Mbz-Token")] = "",
    student: StudentIdentity = Depends(current_student),
    service: TeachingService = Depends(get_teaching_service),
) -> StreamingResponse:
    try:
        events = service.ask_stream(
            student_id=student.student_id,
            conversation_id=request.conversation_id,
            question=request.question,
            scope=request.scope,
            course_id=request.course_id,
            video_id=request.video_id,
            video_title=request.video_title,
            student_token=mbz_token or None,
        )
    except ConversationNotFoundError as exc:
        raise NotFoundError("会话不存在") from exc

    return StreamingResponse(
        _encode_events(events),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/conversations")
def list_conversations(
    page: _Page = 1,
    page_size: _PageSize = 20,
    student: StudentIdentity = Depends(current_student),
    service: TeachingService = Depends(get_teaching_service),
) -> dict:
    result = service.list_conversations(student.student_id, page, page_size)
    return ok(_conversation_page_data(result))


@router.get("/conversations/{conversation_id}/messages")
def list_messages(
    conversation_id: _ConversationId,
    page: _Page = 1,
    page_size: _PageSize = 50,
    student: StudentIdentity = Depends(current_student),
    service: TeachingService = Depends(get_teaching_service),
) -> dict:
    try:
        result = service.list_messages(student.student_id, conversation_id, page, page_size)
    except ConversationNotFoundError as exc:
        raise NotFoundError("会话不存在") from exc
    return ok(_message_page_data(result))


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: _ConversationId,
    student: StudentIdentity = Depends(current_student),
    service: TeachingService = Depends(get_teaching_service),
) -> dict:
    try:
        deleted_count = service.delete_conversation(student.student_id, conversation_id)
    except ConversationNotFoundError as exc:
        raise NotFoundError("会话不存在") from exc
    return ok(
        {
            "conversationId": conversation_id,
            "deletedMessageCount": deleted_count,
        }
    )


def _encode_events(events: Iterator[TeachingStreamEvent]) -> Iterator[str]:
    try:
        for event in events:
            if isinstance(event, TeachingDelta):
                yield sse_event("delta", {"text": event.text})
            elif isinstance(event, TeachingDone):
                yield sse_event(
                    "done",
                    {
                        "messageId": event.message_id,
                        "sources": [source.to_mapping() for source in event.sources],
                    },
                )
    except AppException as exc:
        yield sse_event(
            "error",
            {
                "code": int(exc.code),
                "message": exc.message,
                "traceId": get_trace_id(),
            },
        )
    except Exception:
        logger.exception("teaching_stream_failed")
        yield sse_event(
            "error",
            {
                "code": 50000,
                "message": "服务内部错误",
                "traceId": get_trace_id(),
            },
        )


def _conversation_page_data(page: ConversationSummaryPage) -> dict:
    return {
        "items": [
            {
                "conversationId": item.conversation_id,
                "title": item.title,
                "lastMessage": item.last_message,
                "messageCount": item.message_count,
                "createdAt": item.created_at.isoformat(),
                "updatedAt": item.updated_at.isoformat(),
            }
            for item in page.items
        ],
        "page": page.page,
        "pageSize": page.page_size,
        "total": page.total,
    }


def _message_page_data(page: ConversationMessagesPage) -> dict:
    return {
        "conversationId": page.conversation_id,
        "items": [
            {
                "messageId": item.message_id,
                "role": item.role.value,
                "message": item.message,
                "sources": [source.to_mapping() for source in item.sources],
                "createdAt": item.created_at.isoformat(),
            }
            for item in page.items
        ],
        "page": page.page,
        "pageSize": page.page_size,
        "total": page.total,
    }
