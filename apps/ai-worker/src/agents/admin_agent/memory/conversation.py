"""Admin-agent conversation memory — Redis cache + PostgreSQL persistence.

Provides Redis cache + PostgreSQL persistence scoped to the admin/staff
agent with ``agent_type="admin"`` stored on the chat_sessions row to
distinguish these sessions from student chat ones.

Public API
----------
- create_session(user_id, agent_type) → session_id (str UUID)
- append_turn(session_id, role, content)
- load_history(session_id, limit) → list[dict]
"""
from __future__ import annotations

import asyncio
import json
import logging
import random
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, OperationalError, TimeoutError as SATimeoutError

logger = logging.getLogger(__name__)

# Redis TTL: 2 hours (matches student chatbot default)
_CACHE_TTL = 7200
_DB_WRITE_MAX_RETRIES = 5
_DB_WRITE_RETRY_BASE_DELAY_SECONDS = 0.05
_DB_WRITE_RETRY_MAX_DELAY_SECONDS = 0.5
_DB_LOCK_TIMEOUT_MS = 1500

@dataclass
class _SessionWriteGate:
    lock: asyncio.Lock
    waiters: int = 0


_DB_WRITE_LOCKS: dict[str, _SessionWriteGate] = {}
_DB_WRITE_GUARD = asyncio.Lock()


# ──────────────────────────────────────────────────────────────────────────────
# Redis key helpers
# ──────────────────────────────────────────────────────────────────────────────


def _history_key(session_id: str) -> str:
    return f"admin_chat:history:{session_id}"


def _decode(value: Any) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8")
    return value


# ──────────────────────────────────────────────────────────────────────────────
# Public functions
# ──────────────────────────────────────────────────────────────────────────────


async def create_session(
    user_id: int | str,
    db_session: Callable[..., Any],
    agent_type: str = "admin",
) -> str:
    """Create a new chat session row and return its UUID string.

    The ``agent_type`` column distinguishes admin-agent sessions from the
    student chatbot sessions that share the same ``chat_sessions`` table.
    Falls back to an ephemeral UUID when the DB write fails so the caller
    always gets a usable session_id.
    """
    session_id = str(uuid4())
    now = datetime.now(timezone.utc)
    try:
        async with db_session() as session:
            await session.execute(
                text(
                    """
                    INSERT INTO chat_sessions
                        (id, user_id, agent_type, created_at, updated_at)
                    VALUES (:id, :uid, :agent_type, :ts, :ts)
                    ON CONFLICT (id) DO NOTHING
                    """
                ),
                {
                    "id": session_id,
                    "uid": str(user_id),
                    "agent_type": agent_type,
                    "ts": now.replace(tzinfo=None),
                },
            )
            await session.commit()
    except Exception:  # noqa: BLE001
        logger.exception(
            "create_session: DB write failed for user=%s; using ephemeral session",
            user_id,
        )
    return session_id


async def append_turn(
    session_id: str,
    role: str,
    content: str,
    redis: Any,
    db_session: Callable[..., Any] | None = None,
    user_id: str | None = None,
    intent: str = "unknown",
    task_tracker: Callable[[asyncio.Task[Any]], None] | None = None,
) -> None:
    """Append a single message turn to Redis (sync) and PostgreSQL (async).

    Args:
        session_id: UUID of the session.
        role: ``"user"`` or ``"assistant"``.
        content: Message text.
        redis: Async Redis client.
        db_session: Async session factory (optional; skipped when None).
        user_id: Required for the DB write; skipped when None.
        intent: Intent label for the assistant turn.
        task_tracker: Optional callback to register the DB background task.
    """
    key = _history_key(session_id)
    now = datetime.now(timezone.utc)
    entry = json.dumps({"role": role, "content": content, "ts": now.isoformat()})

    pipe = redis.pipeline()
    pipe.rpush(key, entry)
    pipe.expire(key, _CACHE_TTL)
    await pipe.execute()

    if db_session is not None and user_id is not None:
        task = asyncio.create_task(
            _db_write_message_serialized(
                db_session,
                session_id,
                user_id,
                role,
                content,
                intent,
                now,
            )
        )
        if task_tracker is not None:
            task_tracker(task)


async def load_history(
    session_id: str,
    redis: Any,
    db_session: Callable[..., Any] | None = None,
    user_id: str | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Load conversation history for *session_id*.

    Read path: Redis first → PostgreSQL fallback if cache is empty.
    """
    key = _history_key(session_id)
    if limit <= 0:
        return []
    raw = await redis.lrange(key, -limit, -1)
    if raw:
        return [json.loads(_decode(item)) for item in raw]

    if db_session is None or user_id is None:
        return []

    return await _load_from_db(db_session, session_id, user_id, limit)


# ──────────────────────────────────────────────────────────────────────────────
# Private helpers
# ──────────────────────────────────────────────────────────────────────────────


async def _load_from_db(
    db_session: Callable[..., Any],
    session_id: str,
    user_id: str,
    limit: int,
) -> list[dict[str, Any]]:
    """Fetch recent messages from ``chat_messages`` ordered oldest-first."""
    try:
        async with db_session() as session:
            result = await session.execute(
                text(
                    """
                    SELECT role, content, intent, created_at FROM (
                        SELECT role, content, intent, created_at, seq_num
                        FROM chat_messages
                        WHERE session_id = :sid
                          AND user_id    = :uid
                        ORDER BY seq_num DESC
                        LIMIT :limit
                    ) sub
                    ORDER BY sub.seq_num ASC
                    """
                ),
                {"sid": session_id, "uid": user_id, "limit": limit},
            )
            rows = result.fetchall()
    except Exception:  # noqa: BLE001
        logger.exception("load_from_db: SELECT failed for session %s", session_id)
        return []

    return [
        {
            "role": r.role,
            "content": r.content,
            "intent": r.intent,
            "ts": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


async def _db_write_message_serialized(
    db_session: Callable[..., Any],
    session_id: str,
    user_id: str,
    role: str,
    content: str,
    intent: str,
    ts: datetime,
) -> None:
    async with _DB_WRITE_GUARD:
        gate = _DB_WRITE_LOCKS.get(session_id)
        if gate is None:
            gate = _SessionWriteGate(lock=asyncio.Lock())
            _DB_WRITE_LOCKS[session_id] = gate
        gate.waiters += 1

    try:
        async with gate.lock:
            await _db_write_message(db_session, session_id, user_id, role, content, intent, ts)
    finally:
        async with _DB_WRITE_GUARD:
            gate.waiters -= 1
            if gate.waiters == 0 and not gate.lock.locked():
                current = _DB_WRITE_LOCKS.get(session_id)
                if current is gate:
                    _DB_WRITE_LOCKS.pop(session_id, None)


async def _db_write_message(
    db_session: Callable[..., Any],
    session_id: str,
    user_id: str,
    role: str,
    content: str,
    intent: str,
    ts: datetime,
) -> None:
    """Fire-and-forget PostgreSQL write for a single chat_messages row."""
    try:
        for attempt in range(1, _DB_WRITE_MAX_RETRIES + 1):
            if attempt > 1:
                await asyncio.sleep(_compute_retry_delay_seconds(attempt - 1))
            try:
                async with db_session() as session:
                    async with session.begin():
                        # Bound lock waits so retries can recover from transient contention.
                        await session.execute(
                            text(f"SET LOCAL lock_timeout = '{_DB_LOCK_TIMEOUT_MS}ms'"),
                            {},
                        )
                        # Lock only the exact parent session row; avoids hash-key collisions.
                        lock_row = await session.execute(
                            text(
                                """
                                SELECT id
                                FROM chat_sessions
                                WHERE id = :sid
                                FOR UPDATE
                                """
                            ),
                            {"sid": session_id},
                        )
                        if lock_row.scalar() is None:
                            logger.debug(
                                "_db_write_message: session row missing, skip DB write for %s",
                                session_id,
                            )
                            return
                        result = await session.execute(
                            text(
                                """
                                INSERT INTO chat_messages
                                    (session_id, user_id, seq_num, role, content, intent, created_at)
                                SELECT
                                    :sid,
                                    :uid,
                                    (
                                        SELECT COALESCE(MAX(seq_num), -1) + 1
                                        FROM chat_messages
                                        WHERE session_id = :sid
                                    ),
                                    :role,
                                    :content,
                                    :intent,
                                    :ts
                                ON CONFLICT (session_id, seq_num) DO NOTHING
                                RETURNING seq_num
                                """
                            ),
                            {
                                "sid": session_id,
                                "uid": user_id,
                                "role": role,
                                "content": content,
                                "intent": intent,
                                "ts": ts.replace(tzinfo=None),
                            },
                        )
                        if result.scalar() is not None:
                            return
            except Exception as exc:  # noqa: BLE001
                if attempt >= _DB_WRITE_MAX_RETRIES or not _is_retryable_db_error(exc):
                    raise
        logger.warning(
            "_db_write_message exhausted retries session=%s role=%s",
            session_id,
            role,
        )
    except Exception:  # noqa: BLE001
        logger.exception(
            "_db_write_message failed session=%s role=%s — data intact in Redis",
            session_id,
            role,
        )


def _is_retryable_db_error(exc: Exception) -> bool:
    if isinstance(exc, (OperationalError, SATimeoutError)):
        return True
    if isinstance(exc, DBAPIError):
        return exc.connection_invalidated
    message = str(exc).lower()
    retry_tokens = ("deadlock", "lock timeout", "could not obtain lock", "lock not available")
    return any(token in message for token in retry_tokens)


def _compute_retry_delay_seconds(attempt: int) -> float:
    exp_delay = _DB_WRITE_RETRY_BASE_DELAY_SECONDS * (2 ** max(attempt - 1, 0))
    bounded = min(exp_delay, _DB_WRITE_RETRY_MAX_DELAY_SECONDS)
    jitter = random.uniform(0, bounded / 2)  # noqa: S311
    return bounded + jitter


__all__ = ["create_session", "append_turn", "load_history"]
