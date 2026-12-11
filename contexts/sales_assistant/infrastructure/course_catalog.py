"""mbz-edu.cn course catalog adapter (D-20).

Only course facts that are allowed in LLM context are mapped: no price, no
lesson count. `description` is cleaned with the shared `strip_html` helper.
"""

from __future__ import annotations

from contexts.sales_assistant.domain.models import CourseCard, SubjectSelection
from contexts.sales_assistant.domain.rules import to_course_card
from shared.common.util.string_util import strip_html
from shared.infrastructure.external.mbz_client import MbzClient

_COURSE_LIST_PATH = "/eduservice/coursefront/getFrontCourseList/{page}/{limit}/undefined"
_DEFAULT_PAGE_SIZE = 100
_DEFAULT_MAX_PAGES = 20


class MbzCourseCatalog:
    """CourseCatalogPort implementation backed by the shared MbzClient."""

    def __init__(
        self,
        client: MbzClient,
        *,
        page_size: int = _DEFAULT_PAGE_SIZE,
        max_pages: int = _DEFAULT_MAX_PAGES,
    ) -> None:
        self._client = client
        self._page_size = page_size
        self._max_pages = max_pages

    def list_courses(self, selection: SubjectSelection) -> list[CourseCard]:
        cards: list[CourseCard] = []
        for page in range(1, self._max_pages + 1):
            path = _COURSE_LIST_PATH.format(page=page, limit=self._page_size)
            data = self._client.post(
                path,
                {
                    "subjectParentId": selection.parent_id,
                    "subjectId": selection.child_id,
                },
            )
            if not isinstance(data, dict):
                break
            items = data.get("items")
            if not isinstance(items, list):
                break
            for item in items:
                card = _to_card(item)
                if card is not None:
                    cards.append(card)
            if not data.get("hasNext"):
                break
        return cards


def _to_card(item: object) -> CourseCard | None:
    if not isinstance(item, dict):
        return None

    raw_id = item.get("id")
    title = item.get("title")
    if raw_id in (None, "") or not isinstance(title, str) or not title.strip():
        return None

    try:
        duration = float(item.get("duration") or 0)
    except (TypeError, ValueError):
        duration = 0.0

    cover = item.get("cover")
    return to_course_card(
        course_id=str(raw_id),
        title=title.strip(),
        duration_seconds=duration,
        description=strip_html(item.get("description")),
        cover=cover if isinstance(cover, str) and cover else None,
    )
