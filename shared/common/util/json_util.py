import json
import re
from typing import Any

_FENCED_JSON_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)
# JavaScript Number.MAX_SAFE_INTEGER is 2^53 - 1 (16 digits); convert >=16-digit ints to str.
_LARGE_INT_THRESHOLD = 10**15


def safe_json_loads(raw: str) -> Any | None:
    """Parse JSON safely, returning None on invalid input."""
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return None


def extract_json_block(text: str) -> Any | None:
    """Extract and parse JSON from raw text or a markdown ```json ... ``` block."""
    if not text:
        return None
    stripped = text.strip()
    direct = safe_json_loads(stripped)
    if direct is not None:
        return direct
    match = _FENCED_JSON_RE.search(stripped)
    if match:
        return safe_json_loads(match.group(1).strip())
    return None


def stringify_large_ints(obj: Any, *, threshold: int = _LARGE_INT_THRESHOLD) -> Any:
    """Recursively convert large integers (such as 19-digit external IDs) to strings."""
    if isinstance(obj, bool):
        return obj
    if isinstance(obj, int):
        return str(obj) if abs(obj) >= threshold else obj
    if isinstance(obj, list):
        return [stringify_large_ints(item, threshold=threshold) for item in obj]
    if isinstance(obj, dict):
        return {k: stringify_large_ints(v, threshold=threshold) for k, v in obj.items()}
    return obj
