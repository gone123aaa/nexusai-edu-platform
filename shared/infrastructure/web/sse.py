import json
from typing import Any


def sse_event(event: str, data: dict[str, Any]) -> str:
    """Format a single Server-Sent Events frame (event + single-line UTF-8 JSON data)."""
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event}\ndata: {payload}\n\n"
