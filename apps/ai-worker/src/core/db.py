"""Async SQLAlchemy engine + session factories (read-only PostgreSQL access).

Phase 6 introduces **dual connection pools** so that the latency-sensitive
chatbot pipeline never contends with the throughput-oriented Redis→Postgres
sync job:

* ``pipeline_engine`` — small pool, short timeout, fails fast. Used by
  pipeline nodes (query_executor, etc.) and per-request FastAPI sessions.
* ``sync_engine``     — smaller concurrent pool but a longer timeout; the
  sync loop can tolerate waiting. Used by ``memory/sync_job.py``.

Both engines enforce read-only transactions via an ``after_begin`` event
listener. The chatbot is a **reader**; writes always go through the main
FastAPI backend, not this worker.
"""
from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from src.core.config import get_settings

# Module-level singletons — built lazily so test fixtures can override.
_pipeline_engine: AsyncEngine | None = None
_sync_engine: AsyncEngine | None = None

_pipeline_session_factory: async_sessionmaker[AsyncSession] | None = None
_sync_session_factory: async_sessionmaker[AsyncSession] | None = None


def _attach_readonly_listener(engine: AsyncEngine) -> None:
    """Force every transaction opened by ``engine`` into READ ONLY mode.

    Runs inside the SQLAlchemy ``after_begin`` event — emits
    ``SET TRANSACTION READ ONLY`` before any user query executes.
    """

    @event.listens_for(engine.sync_engine, "begin")
    def _set_read_only(conn):  # pragma: no cover - trivial wiring
        try:
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
        except Exception:  # noqa: BLE001 - SQLite/testing backends ignore
            pass


def _build_pipeline_engine() -> AsyncEngine:
    settings = get_settings()
    engine = create_async_engine(
        settings.database_url,
        pool_size=5,
        max_overflow=10,
        pool_timeout=5,
        pool_recycle=3600,
        pool_pre_ping=True,
        future=True,
    )
    _attach_readonly_listener(engine)
    return engine


def _build_sync_engine() -> AsyncEngine:
    settings = get_settings()
    engine = create_async_engine(
        settings.database_url,
        pool_size=3,
        max_overflow=2,
        pool_timeout=30,
        pool_recycle=3600,
        pool_pre_ping=True,
        future=True,
    )
    _attach_readonly_listener(engine)
    return engine


def get_pipeline_engine() -> AsyncEngine:
    """Return (and lazily build) the latency-sensitive engine."""
    global _pipeline_engine, _pipeline_session_factory
    if _pipeline_engine is None:
        _pipeline_engine = _build_pipeline_engine()
        _pipeline_session_factory = async_sessionmaker(
            _pipeline_engine, expire_on_commit=False, class_=AsyncSession
        )
    return _pipeline_engine


def get_sync_engine() -> AsyncEngine:
    """Return (and lazily build) the throughput-oriented engine."""
    global _sync_engine, _sync_session_factory
    if _sync_engine is None:
        _sync_engine = _build_sync_engine()
        _sync_session_factory = async_sessionmaker(
            _sync_engine, expire_on_commit=False, class_=AsyncSession
        )
    return _sync_engine


def get_pipeline_session_factory() -> async_sessionmaker[AsyncSession]:
    if _pipeline_session_factory is None:
        get_pipeline_engine()
    assert _pipeline_session_factory is not None
    return _pipeline_session_factory


def get_sync_session_factory() -> async_sessionmaker[AsyncSession]:
    if _sync_session_factory is None:
        get_sync_engine()
    assert _sync_session_factory is not None
    return _sync_session_factory


async def get_pipeline_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency — per-request pipeline session (READ ONLY)."""
    factory = get_pipeline_session_factory()
    async with factory() as session:
        try:
            await session.execute(text("SET TRANSACTION READ ONLY"))
        except Exception:  # noqa: BLE001 - not supported on SQLite test backend
            pass
        yield session


async def get_sync_db() -> AsyncIterator[AsyncSession]:
    """FastAPI/background dependency — per-call sync session (READ ONLY)."""
    factory = get_sync_session_factory()
    async with factory() as session:
        try:
            await session.execute(text("SET TRANSACTION READ ONLY"))
        except Exception:  # noqa: BLE001
            pass
        yield session


async def dispose_engine() -> None:
    """Dispose all engines on application shutdown."""
    global _pipeline_engine, _sync_engine, _write_engine
    global _pipeline_session_factory, _sync_session_factory, _write_session_factory
    if _pipeline_engine is not None:
        await _pipeline_engine.dispose()
        _pipeline_engine = None
        _pipeline_session_factory = None
    if _sync_engine is not None:
        await _sync_engine.dispose()
        _sync_engine = None
        _sync_session_factory = None
    if _write_engine is not None:
        await _write_engine.dispose()
        _write_engine = None
        _write_session_factory = None


# ─── Back-compat aliases (pre-Phase-6 callers) ─────────────────────────────────
# Legacy code still imports ``get_engine`` / ``get_db_session`` / ``_session_factory``.
# We keep them pointed at the pipeline pool so behaviour is unchanged for callers
# that haven't migrated yet.


def get_engine() -> AsyncEngine:
    """Alias retained for backward compatibility; prefer ``get_pipeline_engine``."""
    return get_pipeline_engine()


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """Alias retained for backward compatibility; prefer ``get_pipeline_db``."""
    async for session in get_pipeline_db():
        yield session


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Alias retained for backward compatibility; prefer ``get_pipeline_session_factory``."""
    return get_pipeline_session_factory()


def __getattr__(name: str):  # pragma: no cover - simple alias shim
    if name == "_session_factory":
        # Historical singleton kept for older tests that import the name directly.
        return get_pipeline_session_factory()
    if name == "_engine":
        return get_pipeline_engine()
    raise AttributeError(name)


# ─── Write engine (audit log, chat memory) ─────────────────────────────────────
# Separate from the read-only pipeline engine so audit/memory writes are allowed.

_write_engine: AsyncEngine | None = None
_write_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_write_engine() -> AsyncEngine:
    """Return a write-capable engine for audit logs and chat memory."""
    global _write_engine, _write_session_factory
    if _write_engine is None:
        settings = get_settings()
        _write_engine = create_async_engine(
            settings.database_url,
            pool_size=3,
            max_overflow=5,
            pool_timeout=10,
            pool_recycle=3600,
            pool_pre_ping=True,
            future=True,
            # No read-only listener attached — writes are intentional here.
        )
        _write_session_factory = async_sessionmaker(
            _write_engine, expire_on_commit=False, class_=AsyncSession
        )
    return _write_engine


def get_write_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return write-capable session factory for audit logs and chat memory."""
    if _write_session_factory is None:
        get_write_engine()
    assert _write_session_factory is not None
    return _write_session_factory
