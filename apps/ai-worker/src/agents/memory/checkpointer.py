from __future__ import annotations

import asyncio
import logging
from typing import Any

from langgraph.checkpoint.memory import MemorySaver

from src.core.config import get_settings

logger = logging.getLogger(__name__)

_lock = asyncio.Lock()
_checkpointer: Any | None = None
_checkpointer_ctx: Any | None = None
_initialized = False


def _should_use_durable() -> bool:
    return bool(get_settings().agent_durable_memory_enabled)


def _backend_name() -> str:
    return get_settings().agent_checkpointer_backend.lower().strip()


async def _init_postgres_checkpointer() -> tuple[Any, Any]:
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    saver_ctx = AsyncPostgresSaver.from_conn_string(get_settings().database_url)
    saver = await saver_ctx.__aenter__()

    setup_fn = getattr(saver, "setup", None)
    if callable(setup_fn):
        await setup_fn()

    return saver, saver_ctx


async def init_agent_checkpointer() -> None:
    global _checkpointer, _checkpointer_ctx, _initialized
    async with _lock:
        if _initialized:
            return

        if not _should_use_durable():
            _checkpointer = MemorySaver()
            _checkpointer_ctx = None
            _initialized = True
            return

        backend = _backend_name()
        if backend != "postgres":
            raise RuntimeError(
                f"Unsupported durable checkpointer backend: {backend}. Supported: postgres"
            )

        try:
            saver, saver_ctx = await _init_postgres_checkpointer()
        except Exception as exc:
            logger.exception("Failed to initialize durable Postgres checkpointer")
            raise RuntimeError("Durable memory is enabled but checkpointer initialization failed") from exc

        _checkpointer = saver
        _checkpointer_ctx = saver_ctx
        _initialized = True


def get_agent_checkpointer() -> Any:
    global _checkpointer, _initialized
    if _checkpointer is not None:
        return _checkpointer

    if _should_use_durable():
        raise RuntimeError("Durable checkpointer is enabled but not initialized. Start app lifespan first.")

    _checkpointer = MemorySaver()
    _initialized = True
    return _checkpointer


async def close_agent_checkpointer() -> None:
    global _checkpointer, _checkpointer_ctx, _initialized
    async with _lock:
        if _checkpointer is None:
            _initialized = False
            _checkpointer_ctx = None
            return

        if _checkpointer_ctx is not None:
            try:
                await _checkpointer_ctx.__aexit__(None, None, None)
            except Exception:
                logger.exception("Failed to close Postgres checkpointer context")
        else:
            close_fn = getattr(_checkpointer, "aclose", None)
            if callable(close_fn):
                try:
                    await close_fn()
                except Exception:
                    logger.exception("Failed to close agent checkpointer")

        _checkpointer = None
        _checkpointer_ctx = None
        _initialized = False
