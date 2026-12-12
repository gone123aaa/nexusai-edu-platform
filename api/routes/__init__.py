from fastapi import FastAPI

from api.routes.health import router as health_router
from api.routes.video import router as video_router
from contexts.admin_console.interface.routes import router as admin_router
from contexts.learning_analytics.interface.routes import router as analytics_router
from contexts.sales_assistant.interface.routes import router as sales_router
from contexts.self_practice.interface.routes import router as practice_router
from contexts.teaching_assistant.interface.routes import router as teaching_router


def register_routes(app: FastAPI) -> None:
    """Register health check and all bounded-context routers (pre-wired on Day 1)."""
    app.include_router(health_router)
    app.include_router(video_router)
    app.include_router(sales_router)
    app.include_router(teaching_router)
    app.include_router(practice_router)
    app.include_router(analytics_router)
    app.include_router(admin_router)
