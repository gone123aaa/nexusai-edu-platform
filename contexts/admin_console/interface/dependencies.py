"""Composition root: wire concrete adapters into application services.

FastAPI dependencies and role guards live here (D-23); the application layer
never imports infrastructure.
"""

import os
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Header

from contexts.admin_console.application.danmaku_service import AdminDanmakuService
from contexts.admin_console.application.document_import_service import AdminDocumentImportService
from contexts.admin_console.application.monitor_service import AdminMonitorService
from contexts.admin_console.application.services import (
    AdminAnalyticsService,
    AdminAuthService,
    AdminConfigService,
    AdminConversationService,
    AdminCourseService,
    AdminLeadService,
    AdminQuestionService,
)
from contexts.admin_console.domain.models import AdminRole
from contexts.admin_console.infrastructure.analytics_repository import SqlAnalyticsReadRepository
from contexts.admin_console.infrastructure.auth_adapter import (
    BcryptPasswordHasher,
    JwtTokenIssuer,
)
from contexts.admin_console.infrastructure.config_repository import EnvConfigStore
from contexts.admin_console.infrastructure.course_adapter import MbzCourseCatalogAdapter
from contexts.admin_console.infrastructure.danmaku_repository import SqlDanmakuRepository
from contexts.admin_console.infrastructure.repositories import (
    SqlAdminUserRepository,
    SqlConversationRepository,
    SqlLeadRepository,
    SqlQuestionRepository,
)
from shared.common.exception.base import ForbiddenError, UnauthorizedError
from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.db.session import Session, get_session
from shared.infrastructure.embeddings import get_embeddings
from shared.infrastructure.external.mbz_client import MbzClient
from shared.infrastructure.knowledge import KnowledgeIndexPublisher

# Development-only fallback so local/end-to-end runs work before the team leader
# provisions ADMIN_JWT_SECRET. Production MUST set ADMIN_JWT_SECRET explicitly.
_DEV_JWT_SECRET = "dev-only-admin-jwt-secret-change-me"

SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_jwt_secret(settings: SettingsDep) -> str:
    return settings.admin_jwt_secret or _DEV_JWT_SECRET


SecretDep = Annotated[str, Depends(get_jwt_secret)]


def get_password_hasher() -> BcryptPasswordHasher:
    return BcryptPasswordHasher()


def get_token_issuer(secret: SecretDep, settings: SettingsDep) -> JwtTokenIssuer:
    return JwtTokenIssuer(secret, settings.admin_jwt_expire_minutes)


def get_auth_service(
    session: SessionDep,
    hasher: Annotated[BcryptPasswordHasher, Depends(get_password_hasher)],
    tokens: Annotated[JwtTokenIssuer, Depends(get_token_issuer)],
    settings: SettingsDep,
) -> AdminAuthService:
    return AdminAuthService(
        SqlAdminUserRepository(session),
        hasher,
        tokens,
        jwt_expire_minutes=settings.admin_jwt_expire_minutes,
    )


def get_course_service(settings: SettingsDep) -> AdminCourseService:
    client = MbzClient.from_settings(settings)
    return AdminCourseService(MbzCourseCatalogAdapter(client))


def get_question_service(session: SessionDep) -> AdminQuestionService:
    return AdminQuestionService(SqlQuestionRepository(session))


def get_lead_service(session: SessionDep) -> AdminLeadService:
    return AdminLeadService(SqlLeadRepository(session))


def get_conversation_service(session: SessionDep) -> AdminConversationService:
    return AdminConversationService(SqlConversationRepository(session))


def get_danmaku_service(session: SessionDep) -> AdminDanmakuService:
    return AdminDanmakuService(SqlDanmakuRepository(session))


def get_analytics_service(session: SessionDep) -> AdminAnalyticsService:
    return AdminAnalyticsService(SqlAnalyticsReadRepository(session))


def get_runtime_config_path() -> str:
    """Path to the persistent runtime-config override file (D-38).

    Defaults to ``storage/runtime_config.env`` (persisted via mounted volume in
    production). Set ``RUNTIME_CONFIG_PATH`` to point elsewhere, e.g.
    ``/opt/mbz/storage/runtime_config.env``. Overridable in tests.
    """
    return os.getenv("RUNTIME_CONFIG_PATH", "storage/runtime_config.env")


RuntimeConfigPathDep = Annotated[str, Depends(get_runtime_config_path)]


def get_config_service(
    session: SessionDep, config_path: RuntimeConfigPathDep
) -> AdminConfigService:
    return AdminConfigService(EnvConfigStore(env_path=config_path, session=session))


@lru_cache(maxsize=4)
def _cached_document_import_service(
    knowledge_dir: str,
    teaching_index: str,
    sales_index: str,
    embedding_provider: str,
    bge_path: str,
    marker_command: str,
    pdf_chunk_size: int,
    pdf_chunk_overlap: int,
    sales_faq_chunk_size: int,
) -> AdminDocumentImportService:
    del (
        knowledge_dir,
        teaching_index,
        sales_index,
        embedding_provider,
        bge_path,
        marker_command,
        pdf_chunk_size,
        pdf_chunk_overlap,
        sales_faq_chunk_size,
    )
    settings = get_settings()
    publisher = KnowledgeIndexPublisher(
        embeddings=get_embeddings(settings),
        settings=settings,
    )
    return AdminDocumentImportService(settings=settings, publisher=publisher)


def get_document_import_service(settings: SettingsDep) -> AdminDocumentImportService:
    return _cached_document_import_service(
        settings.knowledge_storage_dir,
        settings.teaching_index_path,
        settings.sales_faq_index_path,
        settings.embedding_provider,
        settings.bge_m3_model_path,
        settings.marker_command,
        settings.pdf_chunk_size,
        settings.pdf_chunk_overlap,
        settings.sales_faq_chunk_size,
    )


def get_monitor_service(
    session: SessionDep,
    settings: SettingsDep,
    documents: Annotated[AdminDocumentImportService, Depends(get_document_import_service)],
) -> AdminMonitorService:
    return AdminMonitorService(session, settings, documents)


def get_current_claims(
    tokens: Annotated[JwtTokenIssuer, Depends(get_token_issuer)],
    authorization: Annotated[str | None, Header()] = None,
) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise UnauthorizedError("缺少管理员登录凭证")
    claims = tokens.decode(authorization.split(" ", 1)[1].strip())
    if claims is None:
        raise UnauthorizedError("登录凭证无效或已过期")
    return claims


ClaimsDep = Annotated[dict, Depends(get_current_claims)]


def require_roles(*roles: AdminRole):
    """Build a dependency that allows only the given roles (40300 otherwise)."""

    def _guard(claims: ClaimsDep) -> dict:
        try:
            role = AdminRole(claims.get("role"))
        except ValueError as exc:
            raise ForbiddenError("登录凭证角色无效") from exc
        if role not in roles:
            raise ForbiddenError("当前角色无权访问该接口")
        return claims

    return _guard


AdminAll = Annotated[
    dict, Depends(require_roles(AdminRole.ADMIN, AdminRole.TEACHER, AdminRole.SALES))
]
CourseReader = Annotated[dict, Depends(require_roles(AdminRole.ADMIN, AdminRole.TEACHER))]
LeadReader = Annotated[dict, Depends(require_roles(AdminRole.ADMIN, AdminRole.SALES))]
AnalyticsReader = Annotated[dict, Depends(require_roles(AdminRole.ADMIN, AdminRole.TEACHER))]
ConfigAdmin = Annotated[dict, Depends(require_roles(AdminRole.ADMIN))]
