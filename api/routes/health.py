from typing import Any

from fastapi import APIRouter

from shared.infrastructure.web.response import ok

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check() -> dict[str, Any]:
    return ok({"status": "ok"})
