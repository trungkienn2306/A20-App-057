"""
FastAPI application factory.

Registers middleware, exception handlers, and all v1 API routes.
Unified Dev1 + Dev2 backend — single document router, single auth dependency.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import get_settings
from app.core.logging_config import setup_logging
from app.core.db import AsyncSessionLocal
from app.exceptions.base import AppException
from app.middleware.correlation_id import CorrelationIdMiddleware
from app.middleware.error_handler import (
    app_exception_handler,
    http_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from app.middleware.security_headers import SecurityHeadersMiddleware
from app.integrations.depends import (
    init_integration_redis_pool,
    close_integration_redis_pool,
    ping_integration_redis,
)
from app.integrations.factory import AdapterFactory
from app.services.storage_service import StorageService, StorageError

settings = get_settings()
setup_logging(settings.log_level)
logger = logging.getLogger(__name__)

_ALLOWED_CORS_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
_ALLOWED_CORS_HEADERS = ["Authorization", "Content-Type", "X-API-Key", "X-Request-ID"]


# ── Lifespan ──────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle hooks."""
    logger.info("Starting %s v%s", settings.app_name, settings.app_version)
    try:
        AdapterFactory.validate_settings(settings)
        await init_integration_redis_pool()
        await StorageService().validate_startup_storage()
    except StorageError as exc:
        logger.exception("Storage startup validation failed: %s", exc)
        raise
    except RuntimeError as exc:
        logger.exception("Integration adapter configuration invalid: %s", exc)
        raise
    yield
    await close_integration_redis_pool()
    logger.info("Shutting down %s", settings.app_name)


# ── App factory ───────────────────────────────────────────────────────────────

def create_app() -> FastAPI:
    app = FastAPI(
        title="AI20K-013 Academic Document Workflow API",
        version=settings.app_version,
        description=(
            "API for managing academic document workflows with AI-powered processing. "
            "Manages staff routing, admin configuration, and document approval FSM."
        ),
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    # ── Middleware (order matters — outermost applied last) ─────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=_ALLOWED_CORS_METHODS,
        allow_headers=_ALLOWED_CORS_HEADERS,
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(CorrelationIdMiddleware)

    # ── Exception handlers ──────────────────────────────────────────────────
    app.add_exception_handler(AppException, app_exception_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)

    # ── Auth routes ──────────────────────────────────────────────────────────
    from app.api.v1.endpoints import auth as auth_router
    app.include_router(
        auth_router.router,
        prefix="/api/v1/auth",
        tags=["Authentication"],
    )

    # ── All v1 routes (Admin + Staff + Documents) ────────────────────────────
    from app.api.v1.router import router, register_routes
    register_routes(router)
    app.include_router(router)

    # ── Health check ─────────────────────────────────────────────────────────
    @app.get("/api/health", tags=["Health"], include_in_schema=False)
    async def health_check():
        return {
            "status": "ok",
            "version": settings.app_version,
            "environment": settings.environment,
        }

    @app.get("/api/ready", tags=["Health"], include_in_schema=False)
    async def readiness_check():
        checks: dict[str, str] = {}

        try:
            async with AsyncSessionLocal() as session:
                await session.execute(text("SELECT 1"))
            checks["database"] = "ok"
        except Exception as exc:
            logger.warning("Readiness database check failed: %s", exc)
            checks["database"] = "error"

        try:
            checks["redis"] = "ok" if await ping_integration_redis() else "error"
        except Exception as exc:
            logger.warning("Readiness Redis check failed: %s", exc)
            checks["redis"] = "error"

        ready = all(value == "ok" for value in checks.values())
        payload = {"status": "ready" if ready else "not_ready"}
        if not settings.is_production:
            payload = {
                **payload,
                "version": settings.app_version,
                "environment": settings.environment,
                "checks": checks,
            }
        if ready:
            return payload
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload,
        )

    return app


app = create_app()
