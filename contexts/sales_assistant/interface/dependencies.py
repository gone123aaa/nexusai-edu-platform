"""Composition root for the sales assistant context (D-23)."""

from __future__ import annotations

from functools import lru_cache

from contexts.sales_assistant.application.services import (
    SalesChatService,
    SubjectTreeService,
)
from contexts.sales_assistant.infrastructure.course_catalog import MbzCourseCatalog
from contexts.sales_assistant.infrastructure.faq_index import JsonFaqIndexRetriever
from contexts.sales_assistant.infrastructure.intent_classifier import LlmIntentClassifier
from contexts.sales_assistant.infrastructure.reply_generator import LlmReplyGenerator
from contexts.sales_assistant.infrastructure.repositories import (
    SqlConversationLogRepository,
    SqlLeadRepository,
)
from contexts.sales_assistant.infrastructure.state import MemoryConversationStateStore
from contexts.sales_assistant.infrastructure.subject_tree import JsonSubjectTreeLoader
from contexts.sales_assistant.infrastructure.vip import LoggingVipReporter
from shared.infrastructure.config import get_settings
from shared.infrastructure.db.session import get_session_factory
from shared.infrastructure.embeddings import get_embeddings
from shared.infrastructure.external.mbz_client import MbzClient
from shared.infrastructure.knowledge import resolve_index_path
from shared.infrastructure.llm.factory import get_llm
from shared.infrastructure.memory.port import MemoryPort
from shared.infrastructure.memory.redis_store import create_memory_store


@lru_cache(maxsize=1)
def get_subject_tree_port() -> JsonSubjectTreeLoader:
    """Process-wide loader so the seed file is read once, lazily (AGENTS.md §8)."""
    return JsonSubjectTreeLoader()


def get_subject_tree_service() -> SubjectTreeService:
    return SubjectTreeService(get_subject_tree_port())


@lru_cache(maxsize=1)
def get_memory_store() -> MemoryPort:
    """Shared state backend: in_memory for dev/tests, Redis in production (D-34)."""
    return create_memory_store(get_settings())


@lru_cache(maxsize=4)
def _get_faq_retriever(
    index_path: str,
    embedding_provider: str,
    bge_path: str,
) -> JsonFaqIndexRetriever:
    """Reuse FAQ index mtime cache while invalidating on embedding config change."""
    del embedding_provider, bge_path
    return JsonFaqIndexRetriever(index_path, get_embeddings(get_settings()))


def get_sales_chat_service() -> SalesChatService:
    """Build the chat use case from current settings so FR-034 updates apply immediately."""
    settings = get_settings()
    llm = get_llm(settings)
    session_factory = get_session_factory(settings)
    index_path = str(resolve_index_path("sales", settings))
    return SalesChatService(
        tree_port=get_subject_tree_port(),
        classifier=LlmIntentClassifier(llm, tree_port=get_subject_tree_port()),
        catalog=MbzCourseCatalog(MbzClient.from_settings(settings)),
        faq_retriever=_get_faq_retriever(
            index_path,
            settings.embedding_provider,
            settings.bge_m3_model_path,
        ),
        reply_generator=LlmReplyGenerator(llm),
        lead_repository=SqlLeadRepository(session_factory),
        vip_reporter=LoggingVipReporter(session_factory),
        conversation_log=SqlConversationLogRepository(session_factory),
        state_store=MemoryConversationStateStore(get_memory_store()),
        faq_score_threshold=settings.sales_faq_score_threshold,
    )
