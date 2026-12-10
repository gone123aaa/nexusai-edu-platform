from typing import Any

from shared.common.exception.codes import ErrorCode


class AppException(Exception):
    """Base domain/application exception converted to unified API JSON by api/handlers.py."""

    default_code: ErrorCode = ErrorCode.INTERNAL
    default_http_status: int = 500
    default_message: str = "服务内部错误"

    def __init__(
        self,
        message: str | None = None,
        *,
        code: ErrorCode | None = None,
        http_status: int | None = None,
        data: Any = None,
    ) -> None:
        self.code = code if code is not None else self.default_code
        self.http_status = http_status if http_status is not None else self.default_http_status
        self.message = message if message is not None else self.default_message
        self.data = data
        super().__init__(self.message)


class BadRequestError(AppException):
    default_code = ErrorCode.BAD_REQUEST
    default_http_status = 400
    default_message = "请求参数不合法"


class UnauthorizedError(AppException):
    default_code = ErrorCode.UNAUTHORIZED
    default_http_status = 401
    default_message = "未登录或登录已失效"


class MbzTokenExpiredError(AppException):
    default_code = ErrorCode.MBZ_TOKEN_INVALID
    default_http_status = 401
    default_message = "登录凭证无效或已过期，请重新登录"


class ForbiddenError(AppException):
    default_code = ErrorCode.FORBIDDEN
    default_http_status = 403
    default_message = "无权限执行该操作"


class NotFoundError(AppException):
    default_code = ErrorCode.NOT_FOUND
    default_http_status = 404
    default_message = "请求的资源不存在"


class ConflictError(AppException):
    default_code = ErrorCode.PRACTICE_ALREADY_SUBMITTED
    default_http_status = 409
    default_message = "资源状态冲突"


class RateLimitError(AppException):
    default_code = ErrorCode.DAILY_QUOTA_EXCEEDED
    default_http_status = 429
    default_message = "已达到每日次数限制"


class InternalError(AppException):
    default_code = ErrorCode.INTERNAL
    default_http_status = 500
    default_message = "服务内部错误"


class LLMUnavailableError(AppException):
    default_code = ErrorCode.LLM_UNAVAILABLE
    default_http_status = 503
    default_message = "大模型服务暂时不可用，请稍后重试"


class MbzUnavailableError(AppException):
    default_code = ErrorCode.MBZ_UNAVAILABLE
    default_http_status = 502
    default_message = "外部课程服务暂时不可用，请稍后重试"
