"""Daily per-model LLM token usage persistence (FR-035, D-39)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone

from sqlalchemy.dialects import mysql as mysql_dialect
from sqlalchemy.dialects import sqlite as sqlite_dialect
from sqlalchemy.orm import Session, sessionmaker

from shared.infrastructure.config import Settings
from shared.infrastructure.db.base import utcnow
from shared.infrastructure.db.models.llm_usage import LLMUsage
from shared.infrastructure.db.session import get_session_factory

CHINA_TZ = timezone(timedelta(hours=8))
logger = logging.getLogger(__name__)

UsageRecorder = Callable[[str, int, int], None]


def china_today_date() -> date:
    """Return current calendar date in Asia/Shanghai (UTC+8)."""
    return datetime.now(CHINA_TZ).date()


def record_llm_usage(
    session_factory: sessionmaker[Session],
    *,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    usage_date: date | None = None,
) -> None:
    """Atomically upsert daily aggregated (model, date) token usage and call_count."""
    clean_model = (model or "unknown").strip()[:64] or "unknown"
    target_date = usage_date if usage_date is not None else china_today_date()
    pt = max(0, int(prompt_tokens or 0))
    ct = max(0, int(completion_tokens or 0))
    now = utcnow()

    values = {
        "model": clean_model,
        "date": target_date,
        "prompt_tokens": pt,
        "completion_tokens": ct,
        "call_count": 1,
        "created_at": now,
        "updated_at": now,
    }

    with session_factory() as session:
        dialect_name = session.get_bind().dialect.name
        if dialect_name == "mysql":
            stmt = mysql_dialect.insert(LLMUsage).values(**values)
            stmt = stmt.on_duplicate_key_update(
                prompt_tokens=LLMUsage.prompt_tokens + stmt.inserted.prompt_tokens,
                completion_tokens=LLMUsage.completion_tokens + stmt.inserted.completion_tokens,
                call_count=LLMUsage.call_count + 1,
                updated_at=now,
            )
        else:
            stmt = sqlite_dialect.insert(LLMUsage).values(**values)
            stmt = stmt.on_conflict_do_update(
                index_elements=["model", "date"],
                set_={
                    "prompt_tokens": LLMUsage.prompt_tokens + stmt.excluded.prompt_tokens,
                    "completion_tokens": (
                        LLMUsage.completion_tokens + stmt.excluded.completion_tokens
                    ),
                    "call_count": LLMUsage.call_count + 1,
                    "updated_at": now,
                },
            )
        session.execute(stmt)
        session.commit()


def build_usage_recorder(settings: Settings) -> UsageRecorder:
    """Build a lazy, non-blocking recorder bound to `settings` (never fails caller on DB error)."""

    def _record(model: str, prompt_tokens: int, completion_tokens: int) -> None:
        try:
            factory = get_session_factory(settings)
            record_llm_usage(
                factory,
                model=model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
            )
        except Exception as exc:  # pragma: no cover - defensive guard
            logger.warning(
                "Failed to persist llm_usage model=%s error=%s",
                model,
                type(exc).__name__,
            )

    return _record
