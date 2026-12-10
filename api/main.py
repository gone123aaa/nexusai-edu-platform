from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.handlers import register_exception_handlers
from api.routes import register_routes
from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.observability.tracing import TraceIdMiddleware


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create the FastAPI application without side effects on import."""
    cfg = settings if settings is not None else get_settings()
    app = FastAPI(title="码帮智 · 教育智能体平台", version="0.1.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(TraceIdMiddleware)

    register_exception_handlers(app)
    register_routes(app)
    return app


app = create_app()
