from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from shared.common.exception.codes import ErrorCode
from shared.infrastructure.observability.tracing import get_trace_id


class ApiResponse(BaseModel):
    """Unified JSON envelope: {code, message, data, traceId}."""

    model_config = ConfigDict(populate_by_name=True)

    code: int = ErrorCode.SUCCESS
    message: str = "success"
    data: Any = None
    trace_id: str = Field(default="", alias="traceId")


def ok(data: Any = None, message: str = "success") -> dict[str, Any]:
    """Build a standard success response dictionary."""
    return ApiResponse(
        code=ErrorCode.SUCCESS,
        message=message,
        data=data,
        trace_id=get_trace_id(),
    ).model_dump(by_alias=True)
