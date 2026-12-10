from typing import Any

import httpx

from shared.common.exception.base import MbzTokenExpiredError, MbzUnavailableError
from shared.common.util.json_util import stringify_large_ints
from shared.infrastructure.config import Settings, get_settings

_MBZ_SUCCESS_CODE = 20000
_MBZ_TOKEN_EXPIRED_CODE = 20081


class MbzClient:
    """Pure technical HTTP client for mbz-edu.cn (D-30).

    Never logs tokens or raw response payloads; converts large integer IDs to strings (D-26).
    """

    def __init__(
        self,
        *,
        base_url: str,
        timeout_seconds: int = 10,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._http_client = http_client

    @classmethod
    def from_settings(cls, settings: Settings | None = None) -> "MbzClient":
        cfg = settings if settings is not None else get_settings()
        return cls(base_url=cfg.mbz_base_url, timeout_seconds=cfg.mbz_timeout_seconds)

    def get(self, path: str, *, token: str | None = None) -> Any:
        return self._request("GET", path, token=token)

    def post(
        self,
        path: str,
        body: dict[str, Any] | None = None,
        *,
        token: str | None = None,
    ) -> Any:
        return self._request("POST", path, body=body if body is not None else {}, token=token)

    def _request(
        self,
        method: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        token: str | None = None,
    ) -> Any:
        url = f"{self._base_url}/{path.lstrip('/')}"
        headers: dict[str, str] = {"Content-Type": "application/json;charset=UTF-8"}
        if token:
            headers["token"] = token

        try:
            if self._http_client is not None:
                response = self._http_client.request(
                    method, url, json=body, headers=headers, timeout=self._timeout_seconds
                )
            else:
                with httpx.Client(timeout=self._timeout_seconds) as client:
                    response = client.request(method, url, json=body, headers=headers)
        except httpx.HTTPError as exc:
            raise MbzUnavailableError("外部课程服务连接失败，请稍后重试") from exc

        if response.status_code >= 400:
            raise MbzUnavailableError(f"外部课程服务异常（HTTP {response.status_code}）")

        try:
            payload = response.json()
        except ValueError as exc:
            raise MbzUnavailableError("外部课程服务返回非 JSON 响应") from exc

        if not isinstance(payload, dict):
            raise MbzUnavailableError("外部课程服务响应格式异常")

        code = payload.get("code")
        if code == _MBZ_TOKEN_EXPIRED_CODE:
            raise MbzTokenExpiredError("登录凭证已过期，请重新登录")

        if payload.get("success") is not True and code != _MBZ_SUCCESS_CODE:
            raise MbzUnavailableError(str(payload.get("message") or "外部课程服务调用失败"))

        return stringify_large_ints(payload.get("data"))
