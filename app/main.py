from __future__ import annotations

import logging
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError

try:
    import structlog
except Exception: 
    structlog = None

try:
    from prometheus_fastapi_instrumentator import Instrumentator
except Exception: 
    Instrumentator = None

from app.logging_config import configure_logging
from app.health import router as health_router
from app.metrics import router as metrics_router
from app.ingestion import router as ingestion_router
from app.funnel import router as funnel_router
from app.heatmap import router as heatmap_router
from app.anomalies import router as anomalies_router
from app.insights import router as insights_router
from app.journeys import router as journeys_router
from app.stream import router as stream_router
from app.admin import router as admin_router


configure_logging()
log = structlog.get_logger(__name__) if structlog is not None else logging.getLogger(__name__)


def create_app() -> FastAPI:
    app = FastAPI(title="Store Intelligence API", version="0.1.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:3001",
            "http://127.0.0.1:3001",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health_router)
    app.include_router(metrics_router)
    app.include_router(ingestion_router)
    app.include_router(funnel_router)
    app.include_router(heatmap_router)
    app.include_router(anomalies_router)
    app.include_router(insights_router)
    app.include_router(journeys_router)
    app.include_router(stream_router)
    app.include_router(admin_router)

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request, exc: Exception):
        # Keep responses JSON for reviewer clarity.
        log.exception("unhandled_exception", path=str(request.url))
        return JSONResponse(status_code=500, content={"error": "INTERNAL_ERROR"})

    @app.exception_handler(SQLAlchemyError)
    async def db_exception_handler(request, exc: SQLAlchemyError):
        log.error("database_unavailable", path=str(request.url), error=str(exc))
        return JSONResponse(
            status_code=503,
            content={
                "error": "DATABASE_UNAVAILABLE",
                "message": "Database is temporarily unavailable",
                "retry_after": 30,
            },
        )

    if Instrumentator is not None:
        Instrumentator().instrument(app).expose(app, endpoint="/metrics")

    return app


app = create_app()
