from functools import lru_cache
from pathlib import Path

from fastapi import Depends
from sqlalchemy.orm import Session

from contexts.teaching_assistant.application.services import TeachingService
from contexts.teaching_assistant.infrastructure.json_index import JsonKnowledgeRetriever
from contexts.teaching_assistant.infrastructure.repositories import (
    SqlAlchemyConversationRepository,
)
from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.db.session import get_session
from shared.infrastructure.embeddings import get_embeddings
from shared.infrastructure.llm.factory import get_llm
from shared.infrastructure.memory.port import MemoryPort
from shared.infrastructure.memory.redis_store import create_memory_store

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_PROMPT_PATH = (
    Path(__file__).resolve().parent.parent / "infrastructure" / "prompts" / "teaching_answer.md"
)
_DEFAULT_INDEX_PATH = _PROJECT_ROOT / "storage" / "teaching" / "vector_index.json"


@lru_cache(maxsize=1)
def _load_system_prompt() -> str:
    return _PROMPT_PATH.read_text(encoding="utf-8").strip()


@lru_cache(maxsize=1)
def _get_memory_store() -> MemoryPort:
    return create_memory_store()


def get_teaching_service(
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> TeachingService:
    return TeachingService(
        retriever=JsonKnowledgeRetriever(_DEFAULT_INDEX_PATH, get_embeddings(settings)),
        conversation_repository=SqlAlchemyConversationRepository(session),
        llm=get_llm(settings),
        memory=_get_memory_store(),
        system_prompt=_load_system_prompt(),
        top_k=settings.teaching_top_k,
        score_threshold=settings.teaching_score_threshold,
    )
