"""Pydantic schemas for the sales REST interface (camelCase aliases per D-24)."""

from __future__ import annotations

from pydantic import BaseModel, Field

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
