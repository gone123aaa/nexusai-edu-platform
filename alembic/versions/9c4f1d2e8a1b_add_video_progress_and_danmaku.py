"""add video play progress and danmaku tables

Revision ID: 9c4f1d2e8a1b
Revises: 40b93d0084ed
Create Date: 2026-12-12 10:45:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "9c4f1d2e8a1b"
down_revision: str | Sequence[str] | None = "40b93d0084ed"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "video_play_progress",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("student_id", sa.String(length=64), nullable=False),
        sa.Column("course_id", sa.String(length=64), nullable=False),
        sa.Column("video_id", sa.String(length=64), nullable=False),
        sa.Column("position_seconds", sa.Float(), nullable=False),
        sa.Column("duration_seconds", sa.Float(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("student_id", "video_id", name="uq_video_progress_student_video"),
    )
    op.create_index(
        op.f("ix_video_play_progress_course_id"),
        "video_play_progress",
        ["course_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_video_play_progress_student_id"),
        "video_play_progress",
        ["student_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_video_play_progress_updated_at"),
        "video_play_progress",
        ["updated_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_video_play_progress_video_id"),
        "video_play_progress",
        ["video_id"],
        unique=False,
    )

    op.create_table(
        "video_danmaku",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("course_id", sa.String(length=64), nullable=False),
        sa.Column("video_id", sa.String(length=64), nullable=False),
        sa.Column("student_id", sa.String(length=64), nullable=False),
        sa.Column("sender_nickname", sa.String(length=64), nullable=False),
        sa.Column("content", sa.String(length=200), nullable=False),
        sa.Column("time_seconds", sa.Float(), nullable=False),
        sa.Column("color", sa.String(length=16), nullable=False),
        sa.Column("mode", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_video_danmaku_course_id"),
        "video_danmaku",
        ["course_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_video_danmaku_created_at"),
        "video_danmaku",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_video_danmaku_student_id"),
        "video_danmaku",
        ["student_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_video_danmaku_time_seconds"),
        "video_danmaku",
        ["time_seconds"],
        unique=False,
    )
    op.create_index(
        op.f("ix_video_danmaku_video_id"),
        "video_danmaku",
        ["video_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_video_danmaku_video_id"), table_name="video_danmaku")
    op.drop_index(op.f("ix_video_danmaku_time_seconds"), table_name="video_danmaku")
    op.drop_index(op.f("ix_video_danmaku_student_id"), table_name="video_danmaku")
    op.drop_index(op.f("ix_video_danmaku_created_at"), table_name="video_danmaku")
    op.drop_index(op.f("ix_video_danmaku_course_id"), table_name="video_danmaku")
    op.drop_table("video_danmaku")

    op.drop_index(op.f("ix_video_play_progress_video_id"), table_name="video_play_progress")
    op.drop_index(op.f("ix_video_play_progress_updated_at"), table_name="video_play_progress")
    op.drop_index(op.f("ix_video_play_progress_student_id"), table_name="video_play_progress")
    op.drop_index(op.f("ix_video_play_progress_course_id"), table_name="video_play_progress")
    op.drop_table("video_play_progress")
