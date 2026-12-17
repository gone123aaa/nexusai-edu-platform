"""Teaching assistant adapter to fetch the currently watched video's text from mbz."""

from __future__ import annotations

from typing import Any

from contexts.teaching_assistant.domain.models import VideoContext
from shared.infrastructure.external.mbz_client import MbzClient
from shared.infrastructure.observability.logging import get_logger

_VIDEO_LIST_PATH = "/eduvod/video/getFrontVideoList/{course_id}/1/100"
logger = get_logger(__name__)


def _extract_items(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("items", "records", "list"):
            value = payload.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
    return []


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


class MbzVideoContextAdapter:
    """Fetches current video summary/courseDocument for video-scoped Q&A."""

    def __init__(self, client: MbzClient) -> None:
        self._client = client

    def get_video_context(
        self,
        token: str,
        course_id: str,
        video_id: str,
    ) -> VideoContext | None:
        if not token or not course_id or not video_id:
            return None
        try:
            payload = self._client.post(
                _VIDEO_LIST_PATH.format(course_id=course_id),
                {},
                token=token,
            )
        except Exception as exc:
            logger.warning(
                "teaching_video_context_fetch_failed",
                course_id=course_id,
                video_id=video_id,
                error_type=type(exc).__name__,
            )
            return None

        for item in _extract_items(payload):
            raw_id = _text(item.get("id") or item.get("videoId"))
            if raw_id == video_id:
                return VideoContext(
                    course_id=_text(item.get("courseId")) or course_id,
                    video_id=video_id,
                    title=_text(item.get("title")),
                    summary=_text(item.get("summary")),
                    course_document=_text(item.get("courseDocument")),
                )
        return None
