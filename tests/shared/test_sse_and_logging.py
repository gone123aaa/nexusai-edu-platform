import json

from shared.infrastructure.observability.logging import redact_sensitive_fields
from shared.infrastructure.web.sse import sse_event


def test_sse_event_utf8_single_line() -> None:
    frame = sse_event("delta", {"text": "Transformer 由编码器和解码器组成"})
    assert frame.startswith("event: delta\ndata: ")
    assert frame.endswith("\n\n")
    data_line = frame.splitlines()[1].removeprefix("data: ")
    assert "Transformer 由编码器和解码器组成" in data_line
    assert json.loads(data_line) == {"text": "Transformer 由编码器和解码器组成"}


def test_log_redacts_sensitive_fields() -> None:
    event = {
        "event": "login",
        "token": "secret-jwt",
        "X-Mbz-Token": "secret-mbz",
        "password": "1346",
        "openid": "wx-123",
        "student_id": "2130590656793587714",
    }
    redacted = redact_sensitive_fields(None, "info", dict(event))
    assert redacted["token"] == "***"
    assert redacted["X-Mbz-Token"] == "***"
    assert redacted["password"] == "***"
    assert redacted["openid"] == "***"
    assert redacted["student_id"] == "2130590656793587714"
