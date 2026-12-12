"""SQLAlchemy repository for admin danmaku moderation."""

from __future__ import annotations

from sqlalchemy import desc, func, select

from shared.infrastructure.db.models.video import VideoDanmaku
from shared.infrastructure.db.session import Session


class SqlDanmakuRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_danmaku(
        self,
        *,
        course_id: str | None,
        video_id: str | None,
        keyword: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[dict], int]:
        stmt = select(VideoDanmaku)
        count_stmt = select(func.count()).select_from(VideoDanmaku)

        if course_id:
            stmt = stmt.where(VideoDanmaku.course_id == course_id)
            count_stmt = count_stmt.where(VideoDanmaku.course_id == course_id)
        if video_id:
            stmt = stmt.where(VideoDanmaku.video_id == video_id)
            count_stmt = count_stmt.where(VideoDanmaku.video_id == video_id)
        if keyword:
            pattern = f"%{keyword}%"
            stmt = stmt.where(VideoDanmaku.content.ilike(pattern))
            count_stmt = count_stmt.where(VideoDanmaku.content.ilike(pattern))

        total = int(self._session.execute(count_stmt).scalar_one() or 0)
        rows = (
            self._session.execute(
                stmt.order_by(desc(VideoDanmaku.created_at))
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        items = [
            {
                "id": row.id,
                "courseId": row.course_id,
                "videoId": row.video_id,
                "studentId": row.student_id,
                "senderNickname": row.sender_nickname,
                "content": row.content,
                "timeSeconds": round(float(row.time_seconds), 2),
                "color": row.color,
                "mode": row.mode,
                "createdAt": row.created_at.isoformat() if row.created_at else None,
            }
            for row in rows
        ]
        return items, total

    def delete_danmaku(self, danmaku_id: str) -> bool:
        row = self._session.get(VideoDanmaku, danmaku_id)
        if row is None:
            return False
        self._session.delete(row)
        self._session.commit()
        return True
