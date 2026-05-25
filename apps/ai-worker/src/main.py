"""FastAPI entry point for the AI worker."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.health import router as health_router

from src.agents.memory.checkpointer import (
    close_agent_checkpointer,
    init_agent_checkpointer,
)
from src.core.config import get_settings
from src.core.db import dispose_engine, get_engine
from src.core.redis import close_redis, get_redis

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):  # pragma: no cover - exercised via integration
    """Initialise / dispose process-wide resources."""
    settings = get_settings()
    try:
        settings.validate_runtime_config()
    except ValueError as exc:
        logger.error("ai-worker startup blocked by invalid runtime configuration: %s", exc)
        raise RuntimeError(str(exc)) from exc

    get_engine()
    get_redis()
    await init_agent_checkpointer()
    logger.info("ai-worker started")
    try:
        yield
    finally:
        from src.rag.retrieval.router import close_rag_answer_service

        try:
            close_rag_answer_service()
        except Exception as exc:  # noqa: BLE001
            logger.warning("RAG service shutdown cleanup failed: %s", exc)
        await close_agent_checkpointer()
        await close_redis()
        await dispose_engine()
        logger.info("ai-worker stopped")


def create_app() -> FastAPI:
    """Application factory."""
    settings = get_settings()
    app = FastAPI(
        title="AI Worker — Chatbot Agent",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health_router)

    from src.agents.admin_agent.router import router as admin_chat_router

    app.include_router(admin_chat_router, prefix="/api/v1/admin-chat", tags=["admin-chat"])

    from src.agents.student_agent.router import router as student_chat_router

    app.include_router(
        student_chat_router, prefix="/api/v1/student-chat", tags=["student-chat"]
    )

    from src.rag.retrieval.router import router as rag_router

    app.include_router(rag_router, prefix="/api/v1/rag", tags=["rag"])

    return app


app = create_app()
