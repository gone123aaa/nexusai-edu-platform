"""Pydantic schemas for the sales REST interface (camelCase aliases per D-24)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from contexts.sales_assistant.domain.models import SubjectNode


class SubjectNodeOut(BaseModel):
    id: str
    title: str
    description: str = ""
    icon: str = ""
    children: list[SubjectNodeOut] = Field(default_factory=list)

    @classmethod
    def from_domain(cls, node: SubjectNode) -> SubjectNodeOut:
        return cls(
            id=node.id,
            title=node.title,
            description=node.description,
            icon=node.icon,
            children=[cls.from_domain(child) for child in node.children],
        )


SubjectNodeOut.model_rebuild()


class ChatRequest(BaseModel):
    """`POST /api/v1/sales/chat` body (contract §3.1)."""

    model_config = ConfigDict(populate_by_name=True)

    conversation_id: str = Field(
        alias="conversationId",
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z0-9_-]+$",
    )
    message: str = Field(min_length=1, max_length=2000)

    @field_validator("conversation_id", "message", mode="before")
    @classmethod
    def _strip_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value
