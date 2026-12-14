"""Admin console HTTP endpoints (FR-025 ~ FR-029)."""

from typing import Annotated, Literal
from urllib.parse import unquote

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, Response

from contexts.admin_console.application.danmaku_service import AdminDanmakuService
from contexts.admin_console.application.document_import_service import (
    MAX_PDF_BYTES,
    AdminDocumentImportService,
)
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
from contexts.admin_console.domain.rules import menus_for_role
from contexts.admin_console.interface.dependencies import (
    AdminAll,
    AnalyticsReader,
    ConfigAdmin,
    CourseReader,
    LeadReader,
    get_analytics_service,
    get_auth_service,
    get_config_service,
    get_conversation_service,
    get_course_service,
    get_danmaku_service,
    get_document_import_service,
    get_lead_service,
    get_monitor_service,
    get_question_service,
)
from contexts.admin_console.interface.schemas import (
    ConfigUpdateRequest,
    ConversationListQuery,
    CourseListQuery,
    DanmakuListQuery,
    DocumentDraftUpdateRequest,
    DocumentListQuery,
    DocumentPublishRequest,
    LeadFollowRequest,
    LeadListQuery,
    LoginRequest,
    MonitorTaskQuery,
    PracticeSessionListQuery,
    QuestionListQuery,
    QuestionStatusRequest,
    TokenUsageQuery,
)
from shared.common.exception.base import BadRequestError
from shared.infrastructure.web.response import ok

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


@router.post("/auth/login")
def login(
    body: LoginRequest,
    service: Annotated[AdminAuthService, Depends(get_auth_service)],
) -> dict:
    return ok(service.login(body.username, body.password))


@router.get("/auth/me")
def me(claims: AdminAll) -> dict:
    role = AdminRole(claims["role"])
    return ok(
        {
            "userId": str(claims["sub"]),
            "username": str(claims.get("username", "")),
            "role": role.value,
            "menus": list(menus_for_role(role)),
        }
    )


@router.get("/courses")
def list_courses(
    query: Annotated[CourseListQuery, Query()],
    _claims: CourseReader,
    service: Annotated[AdminCourseService, Depends(get_course_service)],
) -> dict:
    return ok(service.list_courses(query.keyword, query.page, query.page_size))


@router.get("/questions")
def list_questions(
    query: Annotated[QuestionListQuery, Query()],
    _claims: CourseReader,
    service: Annotated[AdminQuestionService, Depends(get_question_service)],
) -> dict:
    question_type = query.question_type.value if query.question_type else None
    status = query.status.value if query.status else None
    return ok(
        service.list_questions(query.video_id, question_type, status, query.page, query.page_size)
    )


@router.get("/questions/{question_id}")
def get_question(
    question_id: str,
    _claims: CourseReader,
    service: Annotated[AdminQuestionService, Depends(get_question_service)],
) -> dict:
    return ok(service.get_question(question_id))


@router.patch("/questions/{question_id}/status")
def update_question_status(
    question_id: str,
    body: QuestionStatusRequest,
    _claims: CourseReader,
    service: Annotated[AdminQuestionService, Depends(get_question_service)],
) -> dict:
    return ok(service.update_status(question_id, body.status.value))


@router.get("/leads")
def list_leads(
    query: Annotated[LeadListQuery, Query()],
    _claims: LeadReader,
    service: Annotated[AdminLeadService, Depends(get_lead_service)],
) -> dict:
    follow_status = query.follow_status.value if query.follow_status else None
    return ok(
        service.list_leads(
            query.direction, query.vip_reported, follow_status, query.page, query.page_size
        )
    )


@router.patch("/leads/{lead_id}/follow")
def update_lead_follow(
    lead_id: str,
    body: LeadFollowRequest,
    _claims: LeadReader,
    service: Annotated[AdminLeadService, Depends(get_lead_service)],
) -> dict:
    return ok(service.update_follow(lead_id, body.follow_status.value, body.follow_note))


@router.get("/conversations")
def list_conversations(
    query: Annotated[ConversationListQuery, Query()],
    claims: AdminAll,
    service: Annotated[AdminConversationService, Depends(get_conversation_service)],
) -> dict:
    role = AdminRole(claims["role"])
    return ok(
        service.list_conversations(
            role,
            query.source,
            query.student_id,
            query.start_time,
            query.end_time,
            query.page,
            query.page_size,
        )
    )


@router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: str,
    claims: AdminAll,
    service: Annotated[AdminConversationService, Depends(get_conversation_service)],
) -> dict:
    role = AdminRole(claims["role"])
    return ok(service.get_conversation(role, conversation_id))


@router.get("/documents")
def list_documents(
    query: Annotated[DocumentListQuery, Query()],
    claims: AdminAll,
    service: Annotated[AdminDocumentImportService, Depends(get_document_import_service)],
) -> dict:
    role = AdminRole(claims["role"])
    return ok({"items": service.list_jobs(role, query.target)})


@router.post("/documents")
async def upload_document(
    request: Request,
    background: BackgroundTasks,
    claims: AdminAll,
    service: Annotated[AdminDocumentImportService, Depends(get_document_import_service)],
    target: Literal["teaching", "sales"] = Query(default="teaching"),
) -> dict:
    role = AdminRole(claims["role"])
    filename = unquote(request.headers.get("x-document-name", ""))
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_PDF_BYTES:
            raise BadRequestError("上传文件不能超过 32 MiB")
        content.extend(chunk)
    job, needs_conversion = service.create_upload_job(
        role,
        target=target,
        filename=filename,
        content=bytes(content),
    )
    if needs_conversion:
        background.add_task(service.run_pdf_conversion, target, str(job["id"]))
    return ok(job)


@router.get("/documents/{job_id}")
def get_document(
    job_id: str,
    claims: AdminAll,
    service: Annotated[AdminDocumentImportService, Depends(get_document_import_service)],
) -> dict:
    role = AdminRole(claims["role"])
    return ok(service.get_job(role, job_id))


@router.delete("/documents/{job_id}")
def delete_document(
    job_id: str,
    claims: AdminAll,
    service: Annotated[AdminDocumentImportService, Depends(get_document_import_service)],
) -> dict:
    role = AdminRole(claims["role"])
    return ok(service.delete_job(role, job_id))


@router.get("/documents/{job_id}/pdf/pages/{page}")
def get_document_pdf_page(
    job_id: str,
    page: int,
    claims: AdminAll,
    service: Annotated[AdminDocumentImportService, Depends(get_document_import_service)],
) -> Response:
    role = AdminRole(claims["role"])
    image = service.get_pdf_page_image(role, job_id, page)
    return Response(
        content=image,
        media_type="image/png",
        headers={"Cache-Control": "private, no-store"},
    )


@router.put("/documents/{job_id}/draft")
def update_document_draft(
    job_id: str,
    body: DocumentDraftUpdateRequest,
    claims: AdminAll,
    service: Annotated[AdminDocumentImportService, Depends(get_document_import_service)],
) -> dict:
    role = AdminRole(claims["role"])
    return ok(
        service.update_draft(
            role,
            job_id,
            markdown=body.markdown,
            revision=body.revision,
        )
    )


@router.post("/documents/{job_id}/publish")
def publish_document(
    job_id: str,
    body: DocumentPublishRequest,
    claims: AdminAll,
    service: Annotated[AdminDocumentImportService, Depends(get_document_import_service)],
) -> dict:
    role = AdminRole(claims["role"])
    return ok(
        service.publish_job(
            role,
            job_id,
            revision=body.revision,
            confirmed=body.confirmed,
        )
    )


@router.get("/danmaku")
def list_danmaku(
    query: Annotated[DanmakuListQuery, Query()],
    _claims: CourseReader,
    service: Annotated[AdminDanmakuService, Depends(get_danmaku_service)],
) -> dict:
    return ok(
        service.list_danmaku(
            course_id=query.course_id,
            video_id=query.video_id,
            keyword=query.keyword,
            page=query.page,
            page_size=query.page_size,
        )
    )


@router.delete("/danmaku/{danmaku_id}")
def delete_danmaku(
    danmaku_id: str,
    _claims: CourseReader,
    service: Annotated[AdminDanmakuService, Depends(get_danmaku_service)],
) -> dict:
    return ok(service.delete_danmaku(danmaku_id))


# ---- FR-033 学情与练习看板（只读） ----


@router.get("/analytics/students")
def list_analytics_students(
    _claims: AnalyticsReader,
    service: Annotated[AdminAnalyticsService, Depends(get_analytics_service)],
) -> dict:
    return ok(service.list_students())


@router.get("/analytics/students/{student_id}")
def get_analytics_student(
    student_id: str,
    _claims: AnalyticsReader,
    service: Annotated[AdminAnalyticsService, Depends(get_analytics_service)],
) -> dict:
    return ok(service.get_student(student_id))


@router.get("/analytics/practice-sessions")
def list_practice_sessions(
    query: Annotated[PracticeSessionListQuery, Query()],
    _claims: AnalyticsReader,
    service: Annotated[AdminAnalyticsService, Depends(get_analytics_service)],
) -> dict:
    return ok(
        service.list_sessions(query.student_id, query.session_type, query.page, query.page_size)
    )


@router.get("/analytics/practice-sessions/{practice_id}/answers")
def list_practice_answers(
    practice_id: str,
    _claims: AnalyticsReader,
    service: Annotated[AdminAnalyticsService, Depends(get_analytics_service)],
) -> dict:
    return ok(service.list_answers(practice_id))


@router.get("/config")
def list_config(
    _claims: ConfigAdmin,
    service: Annotated[AdminConfigService, Depends(get_config_service)],
) -> dict:
    return ok(service.list_items())


@router.put("/config")
def update_config(
    payload: ConfigUpdateRequest,
    claims: ConfigAdmin,
    service: Annotated[AdminConfigService, Depends(get_config_service)],
) -> dict:
    return ok(service.update_many(payload.values, claims.get("username", "unknown")))


@router.get("/monitor/health")
def monitor_health(
    _claims: ConfigAdmin,
    service: Annotated[AdminMonitorService, Depends(get_monitor_service)],
) -> dict:
    return ok(service.health())


@router.get("/monitor/token-usage")
def monitor_token_usage(
    query: Annotated[TokenUsageQuery, Query()],
    _claims: ConfigAdmin,
    service: Annotated[AdminMonitorService, Depends(get_monitor_service)],
) -> dict:
    return ok(service.token_usage(query.days))


@router.get("/monitor/tasks")
def monitor_tasks(
    query: Annotated[MonitorTaskQuery, Query()],
    claims: ConfigAdmin,
    service: Annotated[AdminMonitorService, Depends(get_monitor_service)],
) -> dict:
    return ok(service.tasks(AdminRole(claims["role"]), query.task_type))


@router.get("/monitor/tasks/{task_id}/logs")
def monitor_task_logs(
    task_id: str,
    _claims: ConfigAdmin,
    service: Annotated[AdminMonitorService, Depends(get_monitor_service)],
) -> dict:
    return ok(service.task_logs(task_id))
