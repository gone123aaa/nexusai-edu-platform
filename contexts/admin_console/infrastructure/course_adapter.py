"""Read-only adapter for mbz-edu.cn course catalog (FR-026, no student token)."""

from typing import Any

from contexts.admin_console.domain.models import CourseItem, Page
from shared.infrastructure.external.mbz_client import MbzClient


class MbzCourseCatalogAdapter:
    """Maps the external getFrontCourseList payload to CourseItem objects."""

    _PATH = "/eduservice/coursefront/getFrontCourseList/{page}/{page_size}/undefined"

    def __init__(self, client: MbzClient) -> None:
        self._client = client

    def list_courses(self, keyword: str, page: int, page_size: int) -> Page[CourseItem]:
        path = self._PATH.format(page=page, page_size=page_size)
        body: dict[str, Any] = {"title": keyword} if keyword else {}
        payload = self._client.post(path, body)
        if not isinstance(payload, dict):
            payload = {}
        raw_items = payload.get("items") or payload.get("records") or []
        items = tuple(_to_course_item(item) for item in raw_items)
        total = _to_int(payload.get("total"), default=len(items))
        return Page(items=items, total=total, page=page, page_size=page_size)


def _to_course_item(raw: dict[str, Any]) -> CourseItem:
    return CourseItem(
        course_id=str(raw.get("id") or raw.get("courseId") or ""),
        title=str(raw.get("title") or ""),
        subject_parent_id=str(raw.get("subjectParentId") or ""),
        subject_id=str(raw.get("subjectId") or ""),
        lesson_num=_to_int(raw.get("lessonNum")),
        duration_seconds=_to_float(raw.get("duration")),
        price=_to_float(raw.get("price")),
        cover=str(raw.get("cover") or ""),
    )


def _to_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default
