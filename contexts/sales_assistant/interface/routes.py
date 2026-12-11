"""REST routes for the sales assistant context."""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from contexts.sales_assistant.application.services import (
    ChatDelta,
    ChatDone,
    PreparedChat,
    SalesChatService,
    SubjectTreeService,
)
from contexts.sales_assistant.interface.dependencies import (
    get_sales_chat_service,
    get_subject_tree_service,
)
from contexts.sales_assistant.interface.schemas import ChatRequest, SubjectNodeOut
from shared.common.exception.base import AppException
from shared.common.exception.codes import ErrorCode
from shared.infrastructure.observability.logging import get_logger
from shared.infrastructure.observability.tracing import get_trace_id
from shared.infrastructure.web.response import ok
from shared.infrastructure.web.sse import sse_event

router = APIRouter(prefix="/api/v1/sales", tags=["sales"])


@router.get("/subjects")
def list_subjects(
    service: SubjectTreeService = Depends(get_subject_tree_service),
) -> dict[str, object]:
    """Public read-only classification tree (D-20); `data` is the root array."""
    tree = service.get_tree()
    return ok([SubjectNodeOut.from_domain(node).model_dump() for node in tree.roots])


@router.post("/chat")
def chat(
    request: ChatRequest,
    service: SalesChatService = Depends(get_sales_chat_service),
) -> StreamingResponse:
    """SSE marketing chat (D-29). Pre-stream errors are plain JSON via handlers."""
    prepared = service.prepare(request.conversation_id, request.message)
    return StreamingResponse(
        _stream_events(prepared),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _stream_events(prepared: PreparedChat) -> Iterator[str]:
    try:
        for event in prepared.events():
            if isinstance(event, ChatDelta):
                yield sse_event("delta", {"text": event.text})
            elif isinstance(event, ChatDone):
                yield sse_event("done", _done_payload(event))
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
        get_logger("sales_assistant.api").exception("sales.chat_stream_failed")
        yield sse_event(
            "error",
            {
                "code": int(ErrorCode.INTERNAL),
                "message": "服务内部错误",
                "traceId": get_trace_id(),
            },
        )


def _done_payload(done: ChatDone) -> dict[str, object]:
    return {
        "messageId": done.message_id,
        "intent": done.intent.value,
        "subject": _subject_payload(done),
        "subjectOptions": [
            {"id": option.id, "title": option.title, "level": option.level.value}
            for option in done.options
        ],
        "courses": [
            {
                "courseId": course.course_id,
                "title": course.title,
                "durationMinutes": course.duration_minutes,
                "description": course.description,
                "cover": course.cover,
            }
            for course in done.courses
        ],
        "sources": [
            {
                "faqId": hit.faq_id,
                "title": hit.title,
                "snippet": hit.snippet,
                "score": hit.score,
            }
            for hit in done.sources
        ],
        "leadCaptured": done.lead_captured,
    }


def _subject_payload(done: ChatDone) -> dict[str, str] | None:
    if done.subject is None:
        return None
    return {
        "parentId": done.subject.parent_id,
        "parentTitle": done.subject.parent_title,
        "childId": done.subject.child_id,
        "childTitle": done.subject.child_title,
    }
