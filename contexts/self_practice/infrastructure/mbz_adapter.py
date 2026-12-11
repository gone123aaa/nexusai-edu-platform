"""self_practice 外部课程系统适配器（D-07 / D-19 / D-26 / D-30）。"""

from __future__ import annotations

from typing import Any

from contexts.self_practice.domain.models import PurchasedCourse, VideoContent
from shared.common.exception.base import MbzUnavailableError
from shared.infrastructure.external.mbz_client import MbzClient

_VIDEO_PATH = "/eduvod/video/getFrontVideoList/{course_id}/1/100"
_COURSES_PATH = "/eduservice/coursefront/getUsersCourseList/1/100"


def _items(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("items", "records", "list"):
            value = payload.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
    raise MbzUnavailableError("外部课程服务返回列表格式异常")


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _number(value: Any, *, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


class MbzVideoContentAdapter:
    """把 mbz 视频接口数据转换为领域 VideoContent；token 只用于外部调用。"""

    def __init__(self, client: MbzClient) -> None:
        self._client = client

    def list_videos(self, token: str, course_id: str) -> list[VideoContent]:
        payload = self._client.post(
            _VIDEO_PATH.format(course_id=course_id),
            {},
            token=token,
        )
        return [
            VideoContent(
                video_id=_text(item.get("id") or item.get("videoId")),
                course_id=_text(item.get("courseId") or course_id),
                chapter_id=_text(item.get("chapterId")),
                title=_text(item.get("title")),
                sort=int(_number(item.get("sort"))),
                duration_seconds=_number(item.get("duration")),
                course_document=_text(item.get("courseDocument")),
                summary=_text(item.get("summary")),
                progress=_number(item.get("progress")),
            )
            for item in _items(payload)
        ]


class MbzPurchasedCourseAdapter:
    """从已购课程列表中校验课程并返回标题；未购返回 None。"""

    def __init__(self, client: MbzClient) -> None:
        self._client = client

    def get_purchased_course(self, token: str, course_id: str) -> PurchasedCourse | None:
        payload = self._client.post(_COURSES_PATH, {}, token=token)
        for item in _items(payload):
            raw_id = _text(item.get("id") or item.get("courseId"))
            if raw_id == course_id:
                return PurchasedCourse(course_id=course_id, title=_text(item.get("title")))
        return None
