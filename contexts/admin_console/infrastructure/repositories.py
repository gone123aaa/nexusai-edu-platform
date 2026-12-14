"""SQLAlchemy repositories for the admin console (read-mostly over shared tables)."""

from datetime import datetime

from sqlalchemy import Select, case, func, select
from sqlalchemy.orm import Session

from contexts.admin_console.domain.models import (
    AdminCredential,
    AdminRole,
    ConversationDetail,
    ConversationItem,
    LeadItem,
    MessageItem,
    Page,
    QuestionDetail,
    QuestionItem,
)
from shared.common.util.date_util import to_iso_utc
from shared.infrastructure.db.models import (
    AdminUser,
    ConversationMessage,
    Lead,
    PracticeQuestion,
)


class SqlAdminUserRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def find_by_username(self, username: str) -> AdminCredential | None:
        row = self._session.scalar(select(AdminUser).where(AdminUser.username == username))
        return _to_credential(row)

    def find_by_user_id(self, user_id: str) -> AdminCredential | None:
        row = self._session.get(AdminUser, user_id)
        return _to_credential(row)


class SqlQuestionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_questions(
        self,
        video_id: str | None,
        question_type: str | None,
        status: str | None,
        page: int,
        page_size: int,
    ) -> Page[QuestionItem]:
        conditions = []
        if video_id is not None:
            conditions.append(PracticeQuestion.video_id == video_id)
        if question_type is not None:
            conditions.append(PracticeQuestion.question_type == question_type)
        if status is not None:
            conditions.append(PracticeQuestion.status == status)

        total = (
            self._session.scalar(
                select(func.count()).select_from(PracticeQuestion).where(*conditions)
            )
            or 0
        )
        rows = self._session.scalars(
            select(PracticeQuestion)
            .where(*conditions)
            .order_by(PracticeQuestion.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        return Page(
            items=tuple(_to_question_item(row) for row in rows),
            total=total,
            page=page,
            page_size=page_size,
        )

    def find_by_id(self, question_id: str) -> QuestionDetail | None:
        row = self._session.get(PracticeQuestion, question_id)
        if row is None:
            return None
        content = dict(row.content or {})
        return QuestionDetail(
            question_id=row.question_id,
            video_id=str(row.video_id or ""),
            course_id=str(row.course_id),
            question_type=row.question_type,
            content={
                "stem": str(content.get("stem") or ""),
                "options": content.get("options") or [],
                "scenario": content.get("scenario"),
                "code": content.get("code"),
                "blankCount": content.get("blankCount"),
            },
            reference_answer=row.reference_answer,
            explanation=row.explanation,
            origin=row.origin,
            status=row.status,
            created_at=_iso(row.created_at),
        )

    def update_status(self, question_id: str, status: str) -> QuestionDetail | None:
        row = self._session.get(PracticeQuestion, question_id)
        if row is None:
            return None
        row.status = status
        self._session.commit()
        self._session.refresh(row)
        return self.find_by_id(question_id)


class SqlLeadRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_leads(
        self,
        direction: str | None,
        vip_reported: bool | None,
        follow_status: str | None,
        page: int,
        page_size: int,
    ) -> Page[LeadItem]:
        conditions = []
        if direction is not None:
            conditions.append(Lead.intent_direction == direction)
        if vip_reported is not None:
            conditions.append(Lead.vip_reported == vip_reported)
        if follow_status is not None:
            conditions.append(Lead.follow_status == follow_status)

        total = self._session.scalar(select(func.count()).select_from(Lead).where(*conditions)) or 0
        rows = self._session.scalars(
            select(Lead)
            .where(*conditions)
            .order_by(Lead.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        return Page(
            items=tuple(_to_lead_item(row) for row in rows),
            total=total,
            page=page,
            page_size=page_size,
        )

    def find_by_id(self, lead_id: str) -> LeadItem | None:
        row = self._session.get(Lead, lead_id)
        return None if row is None else _to_lead_item(row)

    def update_follow(self, lead_id: str, follow_status: str, follow_note: str) -> LeadItem | None:
        row = self._session.get(Lead, lead_id)
        if row is None:
            return None
        row.follow_status = follow_status
        row.follow_note = follow_note
        self._session.commit()
        self._session.refresh(row)
        return _to_lead_item(row)


class SqlConversationRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_conversations(
        self,
        sources: frozenset[str],
        student_id: str | None,
        start_time: str | None,
        end_time: str | None,
        page: int,
        page_size: int,
    ) -> Page[ConversationItem]:
        if not sources:
            return Page(items=(), total=0, page=page, page_size=page_size)

        filters = [ConversationMessage.source.in_(sorted(sources))]
        if student_id is not None:
            filters.append(ConversationMessage.user_id == student_id)
        if start_time is not None:
            filters.append(ConversationMessage.create_time >= _parse_iso(start_time))
        if end_time is not None:
            filters.append(ConversationMessage.create_time <= _parse_iso(end_time))

        grouped: Select = (
            select(
                ConversationMessage.conversation_id,
                ConversationMessage.source,
                ConversationMessage.user_id,
                func.count(ConversationMessage.message_id).label("message_count"),
                func.max(ConversationMessage.create_time).label("last_message_at"),
            )
            .where(*filters)
            .group_by(
                ConversationMessage.conversation_id,
                ConversationMessage.source,
                ConversationMessage.user_id,
            )
            .order_by(func.max(ConversationMessage.create_time).desc())
        )
        rows = self._session.execute(grouped).all()
        items = tuple(
            ConversationItem(
                conversation_id=str(row.conversation_id),
                source=str(row.source),
                user_id=str(row.user_id or ""),
                message_count=int(row.message_count),
                last_message_at=_iso(row.last_message_at),
            )
            for row in rows
        )
        total = len(items)
        start = (page - 1) * page_size
        return Page(
            items=items[start : start + page_size],
            total=total,
            page=page,
            page_size=page_size,
        )

    def find_detail(self, conversation_id: str) -> ConversationDetail | None:
        role_order = case((ConversationMessage.role == "user", 0), else_=1)
        rows = self._session.scalars(
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == conversation_id)
            .order_by(
                ConversationMessage.create_time.asc(),
                role_order.asc(),
                ConversationMessage.message_id.asc(),
            )
        ).all()
        if not rows:
            return None
        first = rows[0]
        return ConversationDetail(
            conversation_id=conversation_id,
            source=str(first.source),
            user_id=str(first.user_id or ""),
            messages=tuple(
                MessageItem(
                    message_id=str(row.message_id),
                    role=row.role,
                    message=row.message,
                    sources=row.sources,
                    create_time=_iso(row.create_time),
                )
                for row in rows
            ),
        )


def _to_credential(row: AdminUser | None) -> AdminCredential | None:
    if row is None:
        return None
    return AdminCredential(
        user_id=str(row.user_id),
        username=row.username,
        password_hash=row.password_hash,
        role=AdminRole(row.role),
    )


def _to_question_item(row: PracticeQuestion) -> QuestionItem:
    content = dict(row.content or {})
    return QuestionItem(
        question_id=str(row.question_id),
        video_id=str(row.video_id or ""),
        course_id=str(row.course_id),
        question_type=row.question_type,
        stem=str(content.get("stem") or ""),
        origin=row.origin,
        status=row.status,
        created_at=_iso(row.created_at),
    )


def _to_lead_item(row: Lead) -> LeadItem:
    return LeadItem(
        lead_id=str(row.lead_id),
        conversation_id=str(row.conversation_id),
        contact_type=row.contact_type,
        contact_value=row.contact_value or "",
        intent_direction=row.intent_direction,
        remark=row.remark,
        vip_reported=bool(row.vip_reported),
        follow_status=row.follow_status,
        follow_note=row.follow_note,
        created_at=_iso(row.created_at),
        updated_at=_iso(row.updated_at),
    )


def _iso(value: datetime | None) -> str:
    return to_iso_utc(value) if value is not None else ""


def _parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))
