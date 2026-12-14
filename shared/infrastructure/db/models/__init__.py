"""ORM models registry: importing this package registers all tables on Base.metadata."""

from shared.infrastructure.db.models.admin import AdminTask, AdminUser
from shared.infrastructure.db.models.analytics import StudyTimeDaily
from shared.infrastructure.db.models.llm_usage import LLMUsage
from shared.infrastructure.db.models.practice import (
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
    PracticeSessionQuestion,
)
from shared.infrastructure.db.models.sales import Lead
from shared.infrastructure.db.models.teaching import ConversationMessage
from shared.infrastructure.db.models.video import VideoDanmaku, VideoPlayProgress

__all__ = [
    "AdminTask",
    "AdminUser",
    "ConversationMessage",
    "LLMUsage",
    "Lead",
    "PracticeAnswer",
    "PracticeQuestion",
    "PracticeSession",
    "PracticeSessionQuestion",
    "StudyTimeDaily",
    "VideoDanmaku",
    "VideoPlayProgress",
]
