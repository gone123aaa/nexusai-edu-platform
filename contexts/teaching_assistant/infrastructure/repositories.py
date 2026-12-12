from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import case, delete, func, or_, select
from sqlalchemy.orm import Session

from contexts.teaching_assistant.domain.models import (
    ConversationMessage,
    ConversationMessagesPage,
    ConversationSummary,
    ConversationSummaryPage,
    MessageRole,
    SourceItem,
)
from contexts.teaching_assistant.domain.rules import display_source_title
from shared.infrastructure.db.models.teaching import ConversationMessage as MessageModel

TEACHING_SOURCE = "teaching"


class SqlAlchemyConversationRepository:
    """SQLAlchemy adapter for the shared conversation_message table."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def is_owned_by_other_student(self, conversation_id: str, student_id: str) -> bool:
        statement = (
            select(MessageModel.message_id)
            .where(
                MessageModel.conversation_id == conversation_id,
                MessageModel.source == TEACHING_SOURCE,
                or_(MessageModel.user_id != student_id, MessageModel.user_id.is_(None)),
            )
            .limit(1)
        )
        return self._session.execute(statement).first() is not None

    def save_exchange(
        self,
        user_message: ConversationMessage,
        assistant_message: ConversationMessage,
    ) -> None:
        try:
            self._session.add_all(
                [
                    self._to_model(user_message),
                    self._to_model(assistant_message),
                ]
            )
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise

    def list_conversations(
        self,
        student_id: str,
        page: int,
        page_size: int,
    ) -> ConversationSummaryPage:
        grouped = (
            select(
                MessageModel.conversation_id.label("conversation_id"),
                func.count(MessageModel.message_id).label("message_count"),
                func.min(MessageModel.create_time).label("created_at"),
                func.max(MessageModel.create_time).label("updated_at"),
            )
            .where(
                MessageModel.user_id == student_id,
                MessageModel.source == TEACHING_SOURCE,
            )
            .group_by(MessageModel.conversation_id)
            .subquery()
        )
        total = self._session.scalar(select(func.count()).select_from(grouped)) or 0
        rows = self._session.execute(
            select(grouped)
            .order_by(grouped.c.updated_at.desc(), grouped.c.conversation_id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        if not rows:
            return ConversationSummaryPage((), page, page_size, int(total))

        conversation_ids = [str(row.conversation_id) for row in rows]
        role_order = case((MessageModel.role == MessageRole.USER, 0), else_=1)
        messages = list(
            self._session.scalars(
                select(MessageModel)
                .where(
                    MessageModel.user_id == student_id,
                    MessageModel.source == TEACHING_SOURCE,
                    MessageModel.conversation_id.in_(conversation_ids),
                )
                .order_by(
                    MessageModel.create_time.asc(),
                    role_order.asc(),
                    MessageModel.message_id.asc(),
                )
            )
        )
        grouped_messages: dict[str, list[MessageModel]] = defaultdict(list)
        for message in messages:
            grouped_messages[message.conversation_id].append(message)

        items = []
        for row in rows:
            conversation_messages = grouped_messages[str(row.conversation_id)]
            first_user = next(
                (message for message in conversation_messages if message.role == MessageRole.USER),
                None,
            )
            latest = conversation_messages[-1] if conversation_messages else None
            items.append(
                ConversationSummary(
                    conversation_id=str(row.conversation_id),
                    title=_truncate_display(
                        first_user.message if first_user is not None else "",
                        60,
                    ),
                    last_message=_truncate_display(
                        latest.message if latest is not None else "", 100
                    ),
                    message_count=int(row.message_count),
                    created_at=_as_utc(row.created_at),
                    updated_at=_as_utc(row.updated_at),
                )
            )
        return ConversationSummaryPage(tuple(items), page, page_size, int(total))

    def list_messages(
        self,
        student_id: str,
        conversation_id: str,
        page: int,
        page_size: int,
    ) -> ConversationMessagesPage | None:
        base_filter = (
            MessageModel.user_id == student_id,
            MessageModel.conversation_id == conversation_id,
            MessageModel.source == TEACHING_SOURCE,
        )
        total = self._session.scalar(
            select(func.count(MessageModel.message_id)).where(*base_filter)
        )
        if not total:
            return None

        role_order = case((MessageModel.role == MessageRole.USER, 0), else_=1)
        rows = list(
            self._session.scalars(
                select(MessageModel)
                .where(*base_filter)
                .order_by(
                    MessageModel.create_time.asc(),
                    role_order.asc(),
                    MessageModel.message_id.asc(),
                )
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return ConversationMessagesPage(
            conversation_id=conversation_id,
            items=tuple(self._to_domain(row) for row in rows),
            page=page,
            page_size=page_size,
            total=int(total),
        )

    def delete_conversation(self, student_id: str, conversation_id: str) -> int:
        try:
            result = self._session.execute(
                delete(MessageModel).where(
                    MessageModel.user_id == student_id,
                    MessageModel.conversation_id == conversation_id,
                    MessageModel.source == TEACHING_SOURCE,
                )
            )
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise
        return int(result.rowcount or 0)

    @staticmethod
    def _to_model(message: ConversationMessage) -> MessageModel:
        return MessageModel(
            message_id=message.message_id,
            conversation_id=message.conversation_id,
            user_id=message.student_id,
            role=message.role.value,
            message=message.message,
            source=message.source,
            sources=[source.to_mapping() for source in message.sources],
            meta=None,
            create_time=message.created_at,
        )

    @staticmethod
    def _to_domain(row: MessageModel) -> ConversationMessage:
        return ConversationMessage(
            message_id=row.message_id,
            conversation_id=row.conversation_id,
            student_id=str(row.user_id),
            role=MessageRole(row.role),
            message=row.message,
            sources=tuple(_source_from_mapping(item) for item in (row.sources or [])),
            created_at=_as_utc(row.create_time),
            source=row.source,
        )


def _source_from_mapping(value: dict[str, Any]) -> SourceItem:
    heading_path = tuple(str(item) for item in value.get("headingPath", []))
    doc_name = str(value.get("docName") or "")
    return SourceItem(
        title=str(value.get("title") or display_source_title(heading_path, doc_name)),
        snippet=str(value.get("snippet") or ""),
        score=float(value.get("score") or 0.0),
        doc_name=doc_name,
        heading_path=heading_path,
        chunk_id=str(value.get("chunkId") or ""),
        video_id=str(value["videoId"]) if value.get("videoId") is not None else None,
    )


def _truncate_display(text: str, max_length: int) -> str:
    normalized = " ".join(text.split())
    if len(normalized) <= max_length:
        return normalized
    return normalized[: max_length - 1].rstrip() + "…"


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
