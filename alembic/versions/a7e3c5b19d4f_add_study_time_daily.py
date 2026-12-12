"""add study_time_daily table for in-app study time tracking (D-36)

Revision ID: a7e3c5b19d4f
Revises: 9c4f1d2e8a1b
Create Date: 2026-12-12 15:25:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a7e3c5b19d4f"
down_revision: str | Sequence[str] | None = "9c4f1d2e8a1b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "study_time_daily",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("student_id", sa.String(length=64), nullable=False),
        sa.Column("stat_date", sa.Date(), nullable=False),
        sa.Column("video_seconds", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("student_id", "stat_date", name="uq_study_time_daily_student_date"),
    )
    op.create_index(
        op.f("ix_study_time_daily_stat_date"),
        "study_time_daily",
        ["stat_date"],
        unique=False,
    )
    op.create_index(
        op.f("ix_study_time_daily_student_id"),
        "study_time_daily",
        ["student_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_study_time_daily_student_id"), table_name="study_time_daily")
    op.drop_index(op.f("ix_study_time_daily_stat_date"), table_name="study_time_daily")
    op.drop_table("study_time_daily")
