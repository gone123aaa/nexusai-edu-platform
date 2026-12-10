from contextvars import ContextVar
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

_trace_id_var: ContextVar[str] = ContextVar("trace_id", default="")

TRACE_ID_HEADER = "X-Trace-Id"


def get_trace_id() -> str:
    return _trace_id_var.get()


def set_trace_id(trace_id: str) -> None:
    _trace_id_var.set(trace_id)


class TraceIdMiddleware(BaseHTTPMiddleware):
    """Attach a per-request trace ID and echo it on X-Trace-Id."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        incoming = request.headers.get(TRACE_ID_HEADER, "").strip()
        trace_id = incoming if incoming else uuid4().hex
        request.state.trace_id = trace_id
        token = _trace_id_var.set(trace_id)
        try:
            response = await call_next(request)
        finally:
            _trace_id_var.reset(token)
        response.headers[TRACE_ID_HEADER] = trace_id
        return response
