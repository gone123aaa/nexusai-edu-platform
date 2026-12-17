from functools import lru_cache
from pathlib import Path

from fastapi import Depends
from sqlalchemy.orm import Session

from contexts.teaching_assistant.application.services import TeachingService
from contexts.teaching_assistant.infrastructure.json_index import JsonKnowledgeRetriever
from contexts.teaching_assistant.infrastructure.mbz_video_adapter import MbzVideoContextAdapter
from contexts.teaching_assistant.infrastructure.repositories import (
    SqlAlchemyConversationRepository,
)
from contexts.teaching_assistant.infrastructure.weakness_reader import (
    SqlAlchemyStudentWeaknessReader,
)
from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.db.session import get_session
from shared.infrastructure.embeddings import get_embeddings
from shared.infrastructure.external.mbz_client import MbzClient
from shared.infrastructure.knowledge import resolve_index_path
from shared.infrastructure.llm.factory import get_llm
from shared.infrastructure.memory.port import MemoryPort
from shared.infrastructure.memory.redis_store import create_memory_store

_PROMPT_PATH = (
    Path(__file__).resolve().parent.parent / "infrastructure" / "prompts" / "teaching_answer.md"
)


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
    index_path = resolve_index_path("teaching", settings)
    return TeachingService(
        retriever=JsonKnowledgeRetriever(
            index_path,
            get_embeddings(settings),
            score_threshold=settings.teaching_score_threshold,
        ),
        conversation_repository=SqlAlchemyConversationRepository(session),
        llm=get_llm(settings),
        memory=_get_memory_store(),
        system_prompt=_load_system_prompt(),
        top_k=settings.teaching_top_k,
        score_threshold=settings.teaching_score_threshold,
        video_provider=MbzVideoContextAdapter(MbzClient.from_settings(settings)),
        weakness_provider=SqlAlchemyStudentWeaknessReader(session),
    )
