"""Admin danmaku moderation service."""

from __future__ import annotations

from typing import Protocol

from shared.common.exception.base import NotFoundError


class DanmakuRepositoryPort(Protocol):
    def list_danmaku(
        self,
        *,
        course_id: str | None,
        video_id: str | None,
        keyword: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[dict], int]: ...

    def delete_danmaku(self, danmaku_id: str) -> bool: ...


class AdminDanmakuService:
    def __init__(self, repo: DanmakuRepositoryPort) -> None:
        self._repo = repo

    def list_danmaku(
        self,
        *,
        course_id: str | None,
        video_id: str | None,
        keyword: str | None,
        page: int,
        page_size: int,
    ) -> dict:
        items, total = self._repo.list_danmaku(
            course_id=course_id.strip() if course_id else None,
            video_id=video_id.strip() if video_id else None,
            keyword=keyword.strip() if keyword else None,
            page=page,
            page_size=page_size,
        )
        return {
            "items": items,
            "total": total,
            "page": page,
            "pageSize": page_size,
        }

    def delete_danmaku(self, danmaku_id: str) -> dict:
        deleted = self._repo.delete_danmaku(danmaku_id.strip())
        if not deleted:
            raise NotFoundError("弹幕不存在或已被删除")
        return {"deletedId": danmaku_id.strip()}
