"""REST routes for the sales assistant context."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from contexts.sales_assistant.application.services import SubjectTreeService
from contexts.sales_assistant.interface.dependencies import get_subject_tree_service
from contexts.sales_assistant.interface.schemas import SubjectNodeOut
from shared.infrastructure.web.response import ok

router = APIRouter(prefix="/api/v1/sales", tags=["sales"])


@router.get("/subjects")
def list_subjects(
    service: SubjectTreeService = Depends(get_subject_tree_service),
) -> dict[str, object]:
    """Public read-only classification tree (D-20); `data` is the root array."""
    tree = service.get_tree()
    return ok([SubjectNodeOut.from_domain(node).model_dump() for node in tree.roots])
