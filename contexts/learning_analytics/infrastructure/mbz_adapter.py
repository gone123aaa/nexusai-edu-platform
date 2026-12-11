"""mbz 学习进度适配器。

用途：通过共享的 `MbzClient` 调用 mbz-edu.cn 的已购课程与视频列表接口，
映射为 domain 的 `PurchasedCourse` / `VideoProgress`（D-30 外部调用统一走 `MbzClient`）。

约定：
- 外部 id 一律转字符串（D-26）；
- `progress` 是 0–100 的百分制（T1 实测，契约 §5.8），这里原样保留刻度；
- token 只透传给 `MbzClient`，不入库、不写日志；
- 外部异常（`MbzUnavailableError` / `MbzTokenExpiredError`）原样上抛，由应用层决定降级或失败。
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from contexts.learning_analytics.domain.models import PurchasedCourse, VideoProgress
from shared.infrastructure.external.mbz_client import MbzClient

_DEFAULT_PAGE_SIZE = 50
# 防止外部接口分页字段异常时无限翻页；50 × 100 = 5000 条，远超实际课程 / 视频规模。
_MAX_PAGES = 100


class MbzStudyProgressAdapter:
    """`StudyProgressPort` 的 mbz 实现。"""

    _COURSES_PATH = "/eduservice/coursefront/getUsersCourseList/{page}/{page_size}"
    _VIDEOS_PATH = "/eduvod/video/getFrontVideoList/{course_id}/{page}/{page_size}"

    def __init__(self, client: MbzClient, *, page_size: int = _DEFAULT_PAGE_SIZE) -> None:
        """保存 HTTP 客户端与分页大小。

        Args:
            client: 共享的 `MbzClient`，负责鉴权头、错误映射与 id 字符串化。
            page_size: 每页条数，仅影响调用次数，不影响返回结果。
        """
        self._client = client
        self._page_size = page_size

    def list_purchased_courses(self, token: str) -> list[PurchasedCourse]:
        """查询学员已购课程。

        Args:
            token: 学员登录凭证，只透传给外部系统。

        Returns:
            已购课程列表；外部返回空页时为空列表。缺 `id` 的脏数据会被跳过。

        Raises:
            MbzUnavailableError: 外部系统不可用、超时或响应异常。
            MbzTokenExpiredError: 凭证缺失或失效。
        """
        raw_items = self._fetch_pages(
            lambda page: self._COURSES_PATH.format(page=page, page_size=self._page_size),
            token,
        )
        courses: list[PurchasedCourse] = []
        for raw in raw_items:
            course_id = _to_str(raw.get("id") or raw.get("courseId"))
            if not course_id:
                continue
            courses.append(PurchasedCourse(course_id=course_id, title=_to_str(raw.get("title"))))
        return courses

    def list_videos(self, token: str, course_id: str) -> list[VideoProgress]:
        """查询某课程下的全部视频进度。

        Args:
            token: 学员登录凭证，只透传给外部系统。
            course_id: 课程 id（字符串）。

        Returns:
            视频进度列表；缺 `id` 的脏数据会被跳过。`progress` 缺失或非法时按 0 处理。

        Raises:
            MbzUnavailableError: 外部系统不可用、超时或响应异常。
            MbzTokenExpiredError: 凭证缺失或失效。
        """
        raw_items = self._fetch_pages(
            lambda page: self._VIDEOS_PATH.format(
                course_id=course_id, page=page, page_size=self._page_size
            ),
            token,
        )
        videos: list[VideoProgress] = []
        for raw in raw_items:
            video_id = _to_str(raw.get("id") or raw.get("videoId"))
            if not video_id:
                continue
            videos.append(
                VideoProgress(
                    video_id=video_id,
                    course_id=_to_str(raw.get("courseId")) or course_id,
                    title=_to_str(raw.get("title")),
                    progress=_to_float(raw.get("progress"), 0.0),
                )
            )
        return videos

    def _fetch_pages(self, build_path: Callable[[int], str], token: str) -> list[dict[str, Any]]:
        """从第 1 页开始翻页，收集所有 `items` / `records`。

        Args:
            build_path: 根据页码生成接口路径的函数。
            token: 学员登录凭证。

        Returns:
            所有页的有效条目（只保留 dict）。响应不是 dict 时立即终止。
        """
        items: list[dict[str, Any]] = []
        for page in range(1, _MAX_PAGES + 1):
            payload = self._client.post(build_path(page), {}, token=token)
            if not isinstance(payload, dict):
                break
            raw_items = payload.get("items") or payload.get("records") or []
            if not isinstance(raw_items, list):
                raw_items = []
            page_items = [item for item in raw_items if isinstance(item, dict)]
            items.extend(page_items)
            if not self._has_next_page(payload, len(page_items)):
                break
        return items

    def _has_next_page(self, payload: dict[str, Any], item_count: int) -> bool:
        """判断是否还有下一页。

        优先使用 `hasNext`；缺失时用 `pages` / `total` 推算；
        两者都没有时以「本页是否满 page_size」判断。空页一律终止。
        """
        if item_count == 0:
            return False
        has_next = _to_optional_bool(payload.get("hasNext"))
        if has_next is not None:
            return has_next
        pages = _to_int(payload.get("pages"))
        current = _to_int(payload.get("current"))
        if pages > 0:
            return current < pages
        total = _to_int(payload.get("total"))
        if total > 0:
            return current * self._page_size < total
        return item_count >= self._page_size


def _to_str(value: Any) -> str:
    """把外部字段转成字符串；`None` 返回空串。"""
    if value is None:
        return ""
    return str(value)


def _to_int(value: Any) -> int:
    """容错转 int；非法值返回 0。"""
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _to_float(value: Any, default: float) -> float:
    """容错转 float；`None` 或非法值返回 default。"""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _to_optional_bool(value: Any) -> bool | None:
    """解析 `hasNext`；无法判断时返回 None（交给其他分页字段兜底）。"""
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("true", "1", "yes"):
            return True
        if text in ("false", "0", "no"):
            return False
    return None
