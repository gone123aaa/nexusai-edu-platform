"""ORM models registry: importing this package registers all 8 tables on Base.metadata."""

from shared.infrastructure.db.models.admin import AdminTask, AdminUser
from shared.infrastructure.db.models.practice import (
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
    PracticeSessionQuestion,
)
from shared.infrastructure.db.models.sales import Lead
from shared.infrastructure.db.models.teaching import ConversationMessage

__all__ = [
    "AdminTask",
    "AdminUser",
    "ConversationMessage",
    "Lead",
    "PracticeAnswer",
    "PracticeQuestion",
    "PracticeSession",
    "PracticeSessionQuestion",
]
