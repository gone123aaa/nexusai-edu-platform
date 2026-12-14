"""add max_progress column to video_play_progress for local completion tracking

Revision ID: d8f2a4c6e1b0
Revises: c4e8a9f21b3d
Create Date: 2026-12-14 15:50:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d8f2a4c6e1b0"
down_revision: str | Sequence[str] | None = "c4e8a9f21b3d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "video_play_progress",
        sa.Column("max_progress", sa.Float(), nullable=False, server_default="0"),
    )
    op.execute(
        sa.text(
            """
            UPDATE video_play_progress
            SET max_progress = CASE
                WHEN duration_seconds <= 0 OR position_seconds <= 0 THEN 0.0
                WHEN position_seconds >= duration_seconds THEN 100.0
                ELSE ROUND((position_seconds * 100.0) / duration_seconds, 2)
            END
            """
        )
    )


def downgrade() -> None:
    op.drop_column("video_play_progress", "max_progress")
