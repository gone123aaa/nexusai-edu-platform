"""Admin console HTTP endpoints (FR-025 ~ FR-029)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from contexts.admin_console.application.services import (
    AdminAuthService,
    AdminConversationService,
    AdminCourseService,
    AdminLeadService,
    AdminQuestionService,
)
from contexts.admin_console.domain.models import AdminRole
from contexts.admin_console.domain.rules import menus_for_role
from contexts.admin_console.interface.dependencies import (
    AdminAll,
    CourseReader,
    LeadReader,
    get_auth_service,
    get_conversation_service,
    get_course_service,
    get_lead_service,
    get_question_service,
)
from contexts.admin_console.interface.schemas import (
    ConversationListQuery,
    CourseListQuery,
    LeadFollowRequest,
    LeadListQuery,
    LoginRequest,
    QuestionListQuery,
    QuestionStatusRequest,
)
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
