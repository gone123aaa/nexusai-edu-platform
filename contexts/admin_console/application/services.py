"""Admin console use cases. Depends only on domain ports and shared exceptions."""

from contexts.admin_console.domain.config_rules import (
    get_whitelist,
    is_whitelisted,
    validate_cross_field,
    validate_value,
)
from contexts.admin_console.domain.models import (
    AdminRole,
    ConversationDetail,
    FollowStatus,
    QuestionStatus,
)
from contexts.admin_console.domain.ports import (
    AdminUserRepository,
    AnalyticsReadRepository,
    ConfigStore,
    ConversationRepository,
    CourseCatalog,
    LeadRepository,
    PasswordHasher,
    QuestionRepository,
    TokenIssuer,
)
from contexts.admin_console.domain.rules import (
    allowed_sources_for_role,
    can_access_source,
    menus_for_role,
    to_identity,
)
from shared.common.constants.question_types import QuestionType
from shared.common.exception.base import (
    BadRequestError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
)
from shared.infrastructure.config import get_settings


class AdminAuthService:
    def __init__(
        self,
        users: AdminUserRepository,
        hasher: PasswordHasher,
        tokens: TokenIssuer,
        *,
        jwt_expire_minutes: int,
    ) -> None:
        self._users = users
        self._hasher = hasher
        self._tokens = tokens
        self._expire_minutes = jwt_expire_minutes

    def login(self, username: str, password: str) -> dict:
        credential = self._users.find_by_username(username)
        if credential is None or not self._hasher.verify(password, credential.password_hash):
            raise UnauthorizedError("账号或密码错误")
        token, expires_in = self._tokens.issue(
            credential.user_id, credential.username, credential.role.value
        )
        identity = to_identity(credential.user_id, credential.username, credential.role)
        return {
            "token": token,
            "expiresIn": expires_in,
            "user": {
                "userId": identity.user_id,
                "username": identity.username,
                "role": identity.role.value,
                "menus": list(identity.menus),
            },
        }

    def describe_current_user(self, claims: dict) -> dict:
        role = AdminRole(claims["role"])
        user_id = str(claims["sub"])
        username = str(claims.get("username", ""))
        return {
            "userId": user_id,
            "username": username,
            "role": role.value,
            "menus": list(menus_for_role(role)),
        }

    def authenticate(self, claims: dict) -> dict:
        """Decode claims from a valid token, refreshing menus from the role."""
        return self.describe_current_user(claims)


class AdminCourseService:
    def __init__(self, catalog: CourseCatalog) -> None:
        self._catalog = catalog

    def list_courses(self, keyword: str, page: int, page_size: int) -> dict:
        result = self._catalog.list_courses(keyword, page, page_size)
        return {
            "items": [_course_to_dict(item) for item in result.items],
            "total": result.total,
            "page": result.page,
            "pageSize": result.page_size,
        }


class AdminQuestionService:
    def __init__(self, questions: QuestionRepository) -> None:
        self._questions = questions

    def list_questions(
        self,
        video_id: str | None,
        question_type: str | None,
        status: str | None,
        page: int,
        page_size: int,
    ) -> dict:
        normalized_type = _validate_question_type(question_type)
        normalized_status = _validate_question_status(status)
        result = self._questions.list_questions(
            video_id, normalized_type, normalized_status, page, page_size
        )
        return {
            "items": [_question_to_dict(item) for item in result.items],
            "total": result.total,
            "page": result.page,
            "pageSize": result.page_size,
        }

    def get_question(self, question_id: str) -> dict:
        detail = self._questions.find_by_id(question_id)
        if detail is None:
            raise NotFoundError("题目不存在")
        return _question_detail_to_dict(detail)

    def update_status(self, question_id: str, status: str) -> dict:
        normalized = _validate_question_status(status)
        if normalized is None:
            raise BadRequestError("status 不合法")
        updated = self._questions.update_status(question_id, normalized)
        if updated is None:
            raise NotFoundError("题目不存在")
        return {"questionId": updated.question_id, "status": updated.status}


class AdminLeadService:
    def __init__(self, leads: LeadRepository) -> None:
        self._leads = leads

    def list_leads(
        self,
        direction: str | None,
        vip_reported: bool | None,
        follow_status: str | None,
        page: int,
        page_size: int,
    ) -> dict:
        normalized = _validate_follow_status(follow_status)
        result = self._leads.list_leads(direction, vip_reported, normalized, page, page_size)
        return {
            "items": [_lead_to_dict(item) for item in result.items],
            "total": result.total,
            "page": result.page,
            "pageSize": result.page_size,
        }

    def update_follow(self, lead_id: str, follow_status: str, follow_note: str) -> dict:
        normalized = _validate_follow_status(follow_status)
        if normalized is None:
            raise BadRequestError("followStatus 不合法")
        updated = self._leads.update_follow(lead_id, normalized, follow_note)
        if updated is None:
            raise NotFoundError("线索不存在")
        return {
            "leadId": updated.lead_id,
            "followStatus": updated.follow_status,
            "followNote": updated.follow_note,
            "updatedAt": updated.updated_at,
        }


class AdminConversationService:
    def __init__(self, conversations: ConversationRepository) -> None:
        self._conversations = conversations

    def list_conversations(
        self,
        role: AdminRole,
        source: str | None,
        student_id: str | None,
        start_time: str | None,
        end_time: str | None,
        page: int,
        page_size: int,
    ) -> dict:
        allowed = allowed_sources_for_role(role)
        if source is not None and not can_access_source(role, source):
            raise ForbiddenError("无权查看该来源的会话")
        query_sources = allowed if source is None else frozenset({source})
        result = self._conversations.list_conversations(
            query_sources, student_id, start_time, end_time, page, page_size
        )
        return {
            "items": [_conversation_to_dict(item) for item in result.items],
            "total": result.total,
            "page": result.page,
            "pageSize": result.page_size,
        }

    def get_conversation(self, role: AdminRole, conversation_id: str) -> dict:
        detail = self._conversations.find_detail(conversation_id)
        if detail is None:
            raise NotFoundError("会话不存在")
        if not can_access_source(role, detail.source):
            raise ForbiddenError("无权查看该来源的会话")
        return _conversation_detail_to_dict(detail)


class AdminAnalyticsService:
    """FR-033 后台学情看板用例（只读）。"""

    def __init__(self, analytics: AnalyticsReadRepository) -> None:
        self._analytics = analytics

    def list_students(self) -> dict:
        items = self._analytics.list_students()
        return {"items": [_student_to_dict(item) for item in items]}

    def get_student(self, student_id: str) -> dict:
        summary = self._analytics.find_student(student_id)
        if summary is None:
            raise NotFoundError("该学员暂无学情数据")
        return _student_to_dict(summary)

    def list_sessions(
        self,
        student_id: str | None,
        session_type: str | None,
        page: int,
        page_size: int,
    ) -> dict:
        normalized = _validate_session_type(session_type)
        result = self._analytics.list_sessions(student_id, normalized, page, page_size)
        return {
            "items": [_session_to_dict(item) for item in result.items],
            "total": result.total,
            "page": result.page,
            "pageSize": result.page_size,
        }

    def list_answers(self, practice_id: str) -> dict:
        return {
            "items": [_answer_to_dict(item) for item in self._analytics.list_answers(practice_id)]
        }


def _validate_session_type(session_type: str | None) -> str | None:
    if session_type is None:
        return None
    if session_type not in {"practice", "chapter_exam"}:
        raise BadRequestError("sessionType 不合法")
    return session_type


def _validate_question_type(question_type: str | None) -> str | None:
    if question_type is None:
        return None
    try:
        return QuestionType(question_type).value
    except ValueError as exc:
        raise BadRequestError("questionType 不合法") from exc


def _validate_question_status(status: str | None) -> str | None:
    if status is None:
        return None
    try:
        return QuestionStatus(status).value
    except ValueError as exc:
        raise BadRequestError("status 不合法") from exc


def _validate_follow_status(status: str | None) -> str | None:
    if status is None:
        return None
    try:
        return FollowStatus(status).value
    except ValueError as exc:
        raise BadRequestError("followStatus 不合法") from exc


def _course_to_dict(item) -> dict:
    return {
        "courseId": item.course_id,
        "title": item.title,
        "subjectParentId": item.subject_parent_id,
        "subjectId": item.subject_id,
        "lessonNum": item.lesson_num,
        "durationSeconds": item.duration_seconds,
        "price": item.price,
        "cover": item.cover,
    }


def _question_to_dict(item) -> dict:
    return {
        "questionId": item.question_id,
        "videoId": item.video_id,
        "courseId": item.course_id,
        "questionType": item.question_type,
        "stem": item.stem,
        "origin": item.origin,
        "status": item.status,
        "createdAt": item.created_at,
    }


def _question_detail_to_dict(detail) -> dict:
    return {
        "questionId": detail.question_id,
        "videoId": detail.video_id,
        "courseId": detail.course_id,
        "questionType": detail.question_type,
        "content": detail.content,
        "referenceAnswer": detail.reference_answer,
        "explanation": detail.explanation,
        "origin": detail.origin,
        "status": detail.status,
        "createdAt": detail.created_at,
    }


def _lead_to_dict(item) -> dict:
    return {
        "leadId": item.lead_id,
        "conversationId": item.conversation_id,
        "contactType": item.contact_type,
        "contactValue": item.contact_value,
        "intentDirection": item.intent_direction,
        "remark": item.remark,
        "vipReported": item.vip_reported,
        "followStatus": item.follow_status,
        "followNote": item.follow_note,
        "createdAt": item.created_at,
        "updatedAt": item.updated_at,
    }


def _conversation_to_dict(item) -> dict:
    return {
        "conversationId": item.conversation_id,
        "source": item.source,
        "userId": item.user_id,
        "messageCount": item.message_count,
        "lastMessageAt": item.last_message_at,
    }


def _conversation_detail_to_dict(detail: ConversationDetail) -> dict:
    return {
        "conversationId": detail.conversation_id,
        "source": detail.source,
        "userId": detail.user_id,
        "messages": [
            {
                "messageId": msg.message_id,
                "role": msg.role,
                "message": msg.message,
                "sources": msg.sources,
                "createTime": msg.create_time,
            }
            for msg in detail.messages
        ],
    }


def _student_to_dict(item) -> dict:
    return {
        "studentId": item.student_id,
        "sessionCount": item.session_count,
        "submittedCount": item.submitted_count,
        "answerCount": item.answer_count,
        "overallAccuracy": item.overall_accuracy,
        "averageScore": item.average_score,
        "lastActiveAt": item.last_active_at.isoformat() if item.last_active_at else None,
    }


def _session_to_dict(item) -> dict:
    return {
        "practiceId": item.practice_id,
        "studentId": item.student_id,
        "sessionType": item.session_type,
        "courseId": item.course_id,
        "courseTitle": item.course_title,
        "status": item.status,
        "totalScore": item.total_score,
        "fullScore": item.full_score,
        "questionCount": item.question_count,
        "createdAt": item.created_at,
    }


def _answer_to_dict(item) -> dict:
    return {
        "answerId": item.answer_id,
        "questionId": item.question_id,
        "questionType": item.question_type,
        "stem": item.stem,
        "gradeStatus": item.grade_status,
        "isCorrect": item.is_correct,
        "score": item.score,
        "fullScore": item.full_score,
        "answeredAt": item.answered_at,
    }


class AdminConfigService:
    """FR-034: list / update whitelisted runtime parameters with audit."""

    def __init__(self, store: ConfigStore) -> None:
        self._store = store

    def list_items(self) -> dict:
        current = self._store.read_all()
        items = []
        for spec in get_whitelist():
            raw = current.get(spec.key, spec.value)
            items.append(
                {
                    "key": spec.key,
                    "value": raw,
                    "valueType": spec.value_type,
                    "group": spec.group,
                    "description": spec.description,
                    "minimum": spec.minimum,
                    "maximum": spec.maximum,
                    "options": list(spec.options),
                    "source": "env" if spec.key in current else "default",
                }
            )
        return {"items": items, "audit": self.list_audit()}

    def list_audit(self, limit: int = 50) -> list[dict]:
        return [
            {
                "configKey": rec.config_key,
                "oldValue": rec.old_value,
                "newValue": rec.new_value,
                "operator": rec.operator,
                "changedAt": rec.changed_at,
            }
            for rec in self._store.list_audit(limit)
        ]

    def update_many(self, updates: dict[str, str], operator: str) -> dict:
        """Validate, persist to override file + os.environ, clear settings cache."""
        if not updates:
            raise BadRequestError("没有要更新的配置")
        for key in updates:
            if not is_whitelisted(key):
                raise BadRequestError(f"不支持配置参数: {key}")
        normalized = {key: validate_value(key, raw) for key, raw in updates.items()}
        validate_cross_field({**self._store.read_all(), **normalized})
        old_values = self._store.write_values(normalized, operator)
        # Store mirrors whitelist keys into os.environ; clear the lru_cache so
        # the next request rebuilds Settings from those values (D-38, no restart).
        get_settings.cache_clear()
        return {
            key: {"oldValue": old_values.get(key), "newValue": normalized[key]}
            for key in normalized
        }
