"""Admin/Staff chatbot HTTP + WebSocket router.

Endpoints
---------
POST   /api/v1/admin-chat/sessions
    Create a new chat session. Requires non-student role (students → 403).

POST   /api/v1/admin-chat/message
    Send a message and receive a synchronous reply. Rate-limited.

GET    /api/v1/admin-chat/sessions/{session_id}/history
    Return persisted conversation history for the caller's session.

WebSocket /api/v1/admin-chat/ws/{session_id}
    Streaming chat. Auth via first-message ``{"type":"auth","token":"<jwt>"}``
    or deprecated ``?token=<jwt>`` query param.

Auth guard: ``require_non_student`` dependency blocks role=="student" with 403.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Path,
    Query,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.agents.admin_agent.guardrails.input_rail import (
    classify_blocked_input,
    validate_input,
)
from src.agents.admin_agent.memory.conversation import (
    append_turn as _mem_append_turn,
)
from src.core.audit_log import emit_audit_event
from src.core.config import get_settings
from src.core.db import get_db_session, get_write_session_factory
from src.core.distributed_lock import (
    PipelineAcquireTimeoutError,
    PipelineConcurrencyLimiter,
    PipelineLease,
    PipelineLeaseLostError,
)
from src.core.rate_limiter import RateLimiter, rate_limit_retry_message
from src.core.redis import get_redis
from src.core.security import InvalidTokenError, verify_jwt_token

logger = logging.getLogger(__name__)

router = APIRouter()
bearer_scheme = HTTPBearer(auto_error=False)

STREAM_BATCH_MS = 35
_settings = get_settings()
MAX_CONCURRENT_PIPELINES = _settings.pipeline_max_concurrent
PIPELINE_SEM_TIMEOUT_SECONDS = _settings.admin_pipeline_sem_timeout_seconds
PIPELINE_INVOKE_TIMEOUT_SECONDS = _settings.pipeline_invoke_timeout_seconds
PIPELINE_LOCK_LEASE_TTL_SECONDS = _settings.pipeline_lock_lease_ttl_seconds
PIPELINE_CANCEL_GRACE_SECONDS = 1.0


class AgentPipelineError(RuntimeError):
    """Raised when admin-agent execution fails unexpectedly."""


class PipelineBusyError(RuntimeError):
    """Raised when pipeline semaphore cannot be acquired in time."""


class PipelineInvokeTimeoutError(RuntimeError):
    """Raised when agent invocation exceeds runtime timeout."""


class AuthenticatedUserNotFoundError(RuntimeError):
    """Raised when a valid JWT subject no longer exists in the database."""


def _agent_thread_id(user_id: str, session_id: str) -> str:
    return f"admin:{user_id}:{session_id}"


@dataclass
class _PipelineSessionGate:
    lock: asyncio.Lock
    waiters: int = 0


_PIPELINE_SEM = asyncio.Semaphore(MAX_CONCURRENT_PIPELINES)
_PIPELINE_SESSION_LOCKS: dict[str, _PipelineSessionGate] = {}
_PIPELINE_SESSION_LOCKS_GUARD = asyncio.Lock()
_PIPELINE_LIMITER = PipelineConcurrencyLimiter(
    redis=get_redis(),
    namespace="admin_chat",
    max_concurrent=MAX_CONCURRENT_PIPELINES,
)
_BACKGROUND_TASKS: set[asyncio.Task[Any]] = set()
_RATE_LIMITER: RateLimiter | None = None
_ALLOWED_NON_STUDENT_ROLES = {"admin", "staff", "approver"}


def _track(task: asyncio.Task[Any]) -> None:
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)


def _latency_ms(started_at: float) -> int:
    return max(0, int((time.perf_counter() - started_at) * 1000))


def _audit_event(
    *,
    event_type: str,
    session_id: str,
    user: dict[str, Any],
    intent: str,
    success: bool,
    latency_ms: int = 0,
    metadata: dict[str, Any] | None = None,
    **optional_fields: Any,
) -> None:
    _track(
        asyncio.create_task(
            emit_audit_event(
                event_type=event_type,
                agent_type="admin_agent",
                session_id=session_id,
                user_id=str(user["id"]),
                role=str(user.get("role") or "admin"),
                intent=intent,
                success=success,
                latency_ms=latency_ms,
                metadata=metadata,
                **optional_fields,
            )
        )
    )


def _blocked_input_reason(message: str) -> str | None:
    allowed, reason = validate_input(message)
    return None if allowed else reason


async def _acquire_pipeline_session_gate(session_id: str) -> _PipelineSessionGate:
    async with _PIPELINE_SESSION_LOCKS_GUARD:
        gate = _PIPELINE_SESSION_LOCKS.get(session_id)
        if gate is None:
            gate = _PipelineSessionGate(lock=asyncio.Lock())
            _PIPELINE_SESSION_LOCKS[session_id] = gate
        gate.waiters += 1

    try:
        await gate.lock.acquire()
    except BaseException:
        await _release_pipeline_session_gate(session_id, gate, lock_acquired=False)
        raise
    return gate


async def _release_pipeline_session_gate(
    session_id: str,
    gate: _PipelineSessionGate,
    *,
    lock_acquired: bool = True,
) -> None:
    if lock_acquired:
        gate.lock.release()

    async with _PIPELINE_SESSION_LOCKS_GUARD:
        gate.waiters -= 1
        if (
            gate.waiters == 0
            and not gate.lock.locked()
            and _PIPELINE_SESSION_LOCKS.get(session_id) is gate
        ):
            del _PIPELINE_SESSION_LOCKS[session_id]


async def _acquire_pipeline_resources(
    session_id: str,
) -> tuple[asyncio.Semaphore | None, _PipelineSessionGate | None, PipelineLease | None]:
    settings = get_settings()
    if settings.pipeline_distributed_locks_enabled:
        lease = await _PIPELINE_LIMITER.acquire(
            owner_key=session_id,
            wait_timeout_seconds=PIPELINE_SEM_TIMEOUT_SECONDS,
            lease_ttl_seconds=PIPELINE_LOCK_LEASE_TTL_SECONDS,
        )
        return None, None, lease

    session_gate = await _acquire_pipeline_session_gate(session_id)
    try:
        await asyncio.wait_for(
            _PIPELINE_SEM.acquire(),
            timeout=PIPELINE_SEM_TIMEOUT_SECONDS,
        )
    except BaseException:
        await _release_pipeline_session_gate(session_id, session_gate)
        raise
    return _PIPELINE_SEM, session_gate, None


async def _release_pipeline_resources(
    session_id: str,
    sem: asyncio.Semaphore | None,
    gate: _PipelineSessionGate | None,
    lease: PipelineLease | None,
) -> None:
    if lease is not None:
        try:
            await lease.release()
        except Exception:
            logger.exception("admin pipeline lease release failed for session=%s", session_id)
        return
    if sem is not None:
        sem.release()
    if gate is not None:
        await _release_pipeline_session_gate(session_id, gate)


async def _wait_for_pipeline_task(
    task: asyncio.Task[dict[str, Any]],
    lease: PipelineLease | None,
) -> dict[str, Any]:
    if lease is None:
        return await asyncio.wait_for(task, timeout=PIPELINE_INVOKE_TIMEOUT_SECONDS)

    lease_lost_task = asyncio.create_task(lease.wait_lost())
    try:
        done, _ = await asyncio.wait(
            {task, lease_lost_task},
            timeout=PIPELINE_INVOKE_TIMEOUT_SECONDS,
            return_when=asyncio.FIRST_COMPLETED,
        )
        if task in done:
            return await task
        if lease_lost_task in done:
            task.cancel()
            raise PipelineLeaseLostError("pipeline lease lost ownership")
        raise TimeoutError
    finally:
        lease_lost_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await lease_lost_task


async def _pipeline_resource_watchdog(
    task: asyncio.Task[Any],
    session_id: str,
    sem: asyncio.Semaphore | None,
    gate: _PipelineSessionGate | None,
    lease: PipelineLease | None,
) -> None:
    hard_deadline = PIPELINE_INVOKE_TIMEOUT_SECONDS * 4
    try:
        done, _ = await asyncio.wait({task}, timeout=hard_deadline)
        if not done:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
    except Exception:  # noqa: BLE001
        pass
    finally:
        await _release_pipeline_resources(session_id, sem, gate, lease)


async def _run_bounded_pipeline_call(
    session_id: str,
    call_factory: Any,
) -> dict[str, Any]:
    """Run one admin pipeline call with bounded queue wait + invoke timeout."""
    resources_acquired = False
    pipeline_sem: asyncio.Semaphore | None = None
    session_gate: _PipelineSessionGate | None = None
    lease: PipelineLease | None = None
    invoke_task: asyncio.Task[dict[str, Any]] | None = None
    try:
        try:
            pipeline_sem, session_gate, lease = await _acquire_pipeline_resources(session_id)
            resources_acquired = True
        except (asyncio.TimeoutError, PipelineAcquireTimeoutError) as exc:
            raise PipelineBusyError("pipeline busy") from exc

        invoke_task = asyncio.create_task(call_factory())
        try:
            return await _wait_for_pipeline_task(invoke_task, lease)
        except PipelineLeaseLostError as exc:
            raise PipelineInvokeTimeoutError("pipeline lease lost ownership") from exc
        except TimeoutError as exc:
            if not invoke_task.done():
                invoke_task.cancel()
                cancel_done, _ = await asyncio.wait(
                    {invoke_task},
                    timeout=PIPELINE_CANCEL_GRACE_SECONDS,
                )
                if invoke_task not in cancel_done:
                    resources_acquired = False
                    _track(
                        asyncio.create_task(
                            _pipeline_resource_watchdog(
                                invoke_task,
                                session_id,
                                pipeline_sem,
                                session_gate,
                                lease,
                            )
                        )
                    )
                else:
                    with contextlib.suppress(asyncio.CancelledError, Exception):
                        await invoke_task
            raise PipelineInvokeTimeoutError("pipeline invoke timeout") from exc
    finally:
        if resources_acquired:
            await _release_pipeline_resources(session_id, pipeline_sem, session_gate, lease)


async def _run_pipeline_call(
    message: str,
    user: dict[str, Any],
    session_id: str,
) -> dict[str, Any]:
    return await _run_bounded_pipeline_call(
        session_id,
        lambda: _invoke_agent(message, user, session_id),
    )


async def _run_confirmation_pipeline_call(
    approved: bool,
    user: dict[str, Any],
    session_id: str,
) -> dict[str, Any]:
    return await _run_bounded_pipeline_call(
        session_id,
        lambda: _resume_agent_confirmation(approved, user, session_id),
    )


# ──────────────────────────────────────────────────────────────────────────────
# Pydantic schemas
# ──────────────────────────────────────────────────────────────────────────────


class AdminChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=500)
    session_id: str | None = None


class AdminChatResponse(BaseModel):
    answer: str
    intent: str = "unknown"
    session_id: str
    is_write_action: bool = False
    confirmation_payload: dict[str, Any] | None = None
    timestamp: datetime | None = None


class AdminChatConfirmRequest(BaseModel):
    approved: bool


class AdminSessionCreateResponse(BaseModel):
    session_id: str
    created_at: datetime


class AdminChatMessage(BaseModel):
    role: str
    content: str
    intent: str | None = None
    ts: datetime | None = None


# ──────────────────────────────────────────────────────────────────────────────
# Auth helpers
# ──────────────────────────────────────────────────────────────────────────────


def _claims_to_user(payload: dict[str, Any]) -> dict[str, Any]:
    user_id = payload.get("sub") or payload.get("id") or payload.get("user_id")
    if not user_id:
        raise InvalidTokenError("JWT missing subject claim")

    dept_id = (
        payload.get("current_dept_id")
        or payload.get("dept_id")
        or payload.get("department_id")
    )
    return {
        "id": str(user_id),
        "email": payload.get("email", ""),
        "role": payload.get("role", "student"),
        "dept_id": str(dept_id) if dept_id else None,
    }


async def _resolve_authenticated_user(token_user: dict[str, Any]) -> dict[str, Any]:
    try:
        user_id = str(UUID(str(token_user["id"])))
    except (TypeError, ValueError) as exc:
        raise AuthenticatedUserNotFoundError("authenticated user id is invalid") from exc

    async with get_write_session_factory()() as db:
        result = await db.execute(
            text(
                "SELECT id::text AS id, email, role::text AS role, "
                "COALESCE(current_dept_id, dept_id)::text AS dept_id "
                "FROM users WHERE id = :uid LIMIT 1"
            ),
            {"uid": user_id},
        )
        row = result.fetchone()

    if row is None:
        raise AuthenticatedUserNotFoundError("authenticated user not found")

    return {
        "id": str(row.id),
        "email": str(row.email or token_user.get("email", "")),
        "role": str(row.role).lower(),
        "dept_id": str(row.dept_id) if row.dept_id else None,
    }


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any]:
    """Verify ``Authorization: Bearer`` and return user dict."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token",
        )
    try:
        payload = verify_jwt_token(credentials.credentials)
        return await _resolve_authenticated_user(_claims_to_user(payload))
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {exc}",
        ) from exc
    except AuthenticatedUserNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user no longer exists",
        ) from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("get_current_user: failed to resolve authenticated user")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is temporarily unavailable",
        ) from exc


def require_non_student(
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    """Allow only chatbot-enabled non-student roles."""
    role = str(current_user.get("role", "")).lower()
    if role not in _ALLOWED_NON_STUDENT_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admin/staff/approver can use admin chat",
        )
    return current_user


# ──────────────────────────────────────────────────────────────────────────────
# Rate limiting
# ──────────────────────────────────────────────────────────────────────────────


async def _check_rate_limit(user_id: str) -> Any:
    """Token-bucket rate check via Redis Lua script. Fails open on Redis error."""
    global _RATE_LIMITER
    settings = get_settings()
    limit_per_minute = settings.rate_limit_per_minute
    try:
        if _RATE_LIMITER is None:
            redis = get_redis()
            _RATE_LIMITER = RateLimiter(
                redis=redis,
                capacity=limit_per_minute,
                window_seconds=60,
                key_prefix="rate:admin_chat",
            )
        return await _RATE_LIMITER.check(user_id)
    except Exception:  # noqa: BLE001
        logger.exception("admin rate limiter degraded; failing closed")

        class _Closed:
            allowed = False

        return _Closed()


# ──────────────────────────────────────────────────────────────────────────────
# DB helpers
# ──────────────────────────────────────────────────────────────────────────────


async def _create_session_row(
    db: AsyncSession, *, session_id: str, user_id: str
) -> datetime:
    now = datetime.now(timezone.utc)
    await db.execute(
        text(
            "INSERT INTO chat_sessions (id, user_id, agent_type, created_at, updated_at) "
            "VALUES (:id, :uid, 'admin', :ts, :ts) "
            "ON CONFLICT (id) DO UPDATE SET updated_at = EXCLUDED.updated_at "
            "WHERE chat_sessions.user_id = EXCLUDED.user_id "
            "AND chat_sessions.agent_type = EXCLUDED.agent_type"
        ),
        {"id": session_id, "uid": user_id, "ts": now.replace(tzinfo=None)},
    )
    await db.commit()
    return now


async def _get_session_owner(db: AsyncSession, session_id: str) -> str | None:
    result = await db.execute(
        text(
            "SELECT user_id FROM chat_sessions "
            "WHERE id = :sid AND agent_type = 'admin'"
        ),
        {"sid": session_id},
    )
    row = result.fetchone()
    return str(row[0]) if row else None


async def _ensure_owned_session(
    db: AsyncSession, *, session_id: str, user_id: str
) -> None:
    owner = await _get_session_owner(db, session_id)
    if owner == user_id:
        return
    if owner is not None:
        raise PermissionError("session does not belong to authenticated user")

    await _create_session_row(db, session_id=session_id, user_id=user_id)
    owner = await _get_session_owner(db, session_id)
    if owner != user_id:
        raise PermissionError("session does not belong to authenticated user")


async def _load_db_history(
    db: AsyncSession, session_id: str
) -> list[AdminChatMessage]:
    result = await db.execute(
        text(
            "SELECT role, content, intent, created_at "
            "FROM chat_messages WHERE session_id = :sid "
            "ORDER BY seq_num ASC"
        ),
        {"sid": session_id},
    )
    return [
        AdminChatMessage(role=r.role, content=r.content, intent=r.intent, ts=r.created_at)
        for r in result.fetchall()
    ]


async def _resolve_user_dept_id(user_id: str, provided_dept_id: Any) -> str | None:
    if provided_dept_id:
        return str(provided_dept_id)

    async with get_write_session_factory()() as db:
        result = await db.execute(
            text(
                "SELECT COALESCE(current_dept_id, dept_id) AS effective_dept_id "
                "FROM users WHERE id = :uid"
            ),
            {"uid": user_id},
        )
        row = result.fetchone()
    if row is None or row.effective_dept_id is None:
        return None
    return str(row.effective_dept_id)


# ──────────────────────────────────────────────────────────────────────────────
# Agent invocation
# ──────────────────────────────────────────────────────────────────────────────


async def _build_user_agent_context(user: dict[str, Any]) -> tuple[Any, str, str, str | None]:
    from src.agents.admin_agent.agent import build_agent  # type: ignore[import]

    role = str(user.get("role", "admin")).lower()
    if role == "approver":
        # Approver follows non-destructive assistant policy, same as staff.
        role = "staff"
    user_id = str(user["id"])
    dept_id = user.get("dept_id")
    if role == "staff":
        dept_id = await _resolve_user_dept_id(user_id, dept_id)
        if dept_id is None:
            raise ValueError("dept_id is required for staff/approver admin chat")

    # Build agent (synchronous — offload to thread once per call to avoid
    # blocking the event loop; LangChain SQLDatabase init is sync).
    loop = asyncio.get_running_loop()
    agent = await loop.run_in_executor(
        None,
        lambda: build_agent(
            user_role=role,
            user_id=user_id,
            dept_id=dept_id,
        ),
    )
    return agent, role, user_id, dept_id


async def _invoke_agent(
    message: str,
    user: dict[str, Any],
    session_id: str,
) -> dict[str, Any]:
    """Invoke the admin/staff SQL agent pipeline.

    Builds a per-user LangChain agent and runs it in a
    thread pool so the async event loop is not blocked.

    Returns a dict with at least ``answer`` and ``is_write_action`` keys.
    """
    try:
        from src.agents.admin_agent.agent import run_agent  # type: ignore[import]

        agent, role, user_id, dept_id = await _build_user_agent_context(user)

        # Load conversation history from memory store
        redis = get_redis()
        from src.agents.admin_agent.memory.conversation import load_history as _load  # type: ignore[import]
        history_msgs = await _load(
            session_id=session_id,
            redis=redis,
            db_session=get_write_session_factory(),
            user_id=user_id,
            limit=get_settings().agent_history_message_limit,
        )
        history: list[dict[str, str]] = [
            {"role": m["role"], "content": m["content"]}
            for m in history_msgs
            if isinstance(m, dict)
        ]

        # Run agent (async — supports both sync SQL tools and async write tools)
        reply, requires_confirmation, payload = await run_agent(
            agent,
            message,
            history,
            thread_id=_agent_thread_id(user_id, session_id),
            user_id=user_id,
            role=role,
            dept_id=dept_id,
        )

        return {
            "answer": reply,
            "is_write_action": requires_confirmation,
            "intent": "write_action" if requires_confirmation else "query",
            "confirmation_payload": payload if requires_confirmation else None,
        }

    except Exception as exc:  # noqa: BLE001
        logger.exception("_invoke_agent: pipeline error")
        raise AgentPipelineError("Admin chatbot pipeline error") from exc


async def _resume_agent_confirmation(
    approved: bool,
    user: dict[str, Any],
    session_id: str,
) -> dict[str, Any]:
    """Resume a paused write action for the same user/session thread."""
    try:
        from src.agents.admin_agent.agent import resume_agent  # type: ignore[import]

        agent, role, user_id, dept_id = await _build_user_agent_context(user)
        reply = await resume_agent(
            agent,
            thread_id=_agent_thread_id(user_id, session_id),
            approved=approved,
            user_id=user_id,
            role=role,
            dept_id=dept_id,
        )
        return {
            "answer": reply,
            "is_write_action": False,
            "intent": "write_action_confirmed" if approved else "write_action_cancelled",
            "confirmation_payload": None,
        }
    except Exception as exc:  # noqa: BLE001
        logger.exception("_resume_agent_confirmation: pipeline error")
        raise AgentPipelineError("Admin chatbot confirmation pipeline error") from exc


# ──────────────────────────────────────────────────────────────────────────────
# REST endpoints
# ──────────────────────────────────────────────────────────────────────────────


@router.post(
    "/sessions",
    response_model=AdminSessionCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_session(
    current_user: dict[str, Any] = Depends(require_non_student),
) -> AdminSessionCreateResponse:
    """Create a new admin chat session. Students are blocked (403)."""
    session_id = str(uuid4())
    try:
        async with get_write_session_factory()() as db:
            created_at = await _create_session_row(
                db, session_id=session_id, user_id=current_user["id"]
            )
    except Exception:  # noqa: BLE001
        logger.exception("create_session: DB write failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Chat session is temporarily unavailable",
        ) from None
    return AdminSessionCreateResponse(session_id=session_id, created_at=created_at)


@router.post("/message", response_model=AdminChatResponse)
async def send_message(
    request: AdminChatRequest,
    current_user: dict[str, Any] = Depends(require_non_student),
) -> AdminChatResponse:
    """Send a message to the admin agent and receive a full reply."""
    rate_result = await _check_rate_limit(current_user["id"])
    if not rate_result.allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=rate_limit_retry_message(rate_result),
        )

    session_id = request.session_id or str(uuid4())
    try:
        async with get_write_session_factory()() as db:
            await _ensure_owned_session(
                db, session_id=session_id, user_id=current_user["id"]
            )
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not your session",
        ) from exc
    except Exception:  # noqa: BLE001
        logger.exception("send_message: failed to prepare session")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Chat session is temporarily unavailable",
        ) from None

    blocked_reason = _blocked_input_reason(request.message)
    if blocked_reason is not None:
        _audit_event(
            event_type="guardrail_blocked",
            session_id=session_id,
            user=current_user,
            intent="guardrail_blocked",
            success=True,
            metadata={
                "channel": "rest",
                "block_type": classify_blocked_input(request.message),
            },
        )
        return AdminChatResponse(
            answer=blocked_reason,
            intent="guardrail_blocked",
            session_id=session_id,
            is_write_action=False,
            confirmation_payload=None,
            timestamp=datetime.now(timezone.utc),
        )

    _audit_event(
        event_type="message",
        session_id=session_id,
        user=current_user,
        intent="user_input",
        success=True,
        metadata={"channel": "rest"},
    )

    started_at = time.perf_counter()
    try:
        result = await _run_pipeline_call(request.message, current_user, session_id)
    except PipelineBusyError as exc:
        _audit_event(
            event_type="error",
            session_id=session_id,
            user=current_user,
            intent="pipeline_busy",
            success=False,
            latency_ms=_latency_ms(started_at),
            metadata={"channel": "rest", "error_code": "pipeline_busy"},
            error_code="pipeline_busy",
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin chatbot pipeline is busy. Please retry shortly.",
        ) from exc
    except PipelineInvokeTimeoutError:
        _audit_event(
            event_type="error",
            session_id=session_id,
            user=current_user,
            intent="pipeline_timeout",
            success=False,
            latency_ms=_latency_ms(started_at),
            metadata={"channel": "rest", "error_code": "pipeline_timeout"},
            error_code="pipeline_timeout",
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin chatbot pipeline is temporarily unavailable",
        ) from None
    except AgentPipelineError:
        _audit_event(
            event_type="error",
            session_id=session_id,
            user=current_user,
            intent="pipeline_error",
            success=False,
            latency_ms=_latency_ms(started_at),
            metadata={"channel": "rest", "error_code": "pipeline_error"},
            error_code="pipeline_error",
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin chatbot pipeline is temporarily unavailable",
        ) from None

    answer = result.get("answer", "")
    intent = result.get("intent", "unknown")
    is_write = bool(result.get("is_write_action", False))
    confirmation_payload = result.get("confirmation_payload")

    _audit_event(
        event_type="write_confirmation" if is_write else "message",
        session_id=session_id,
        user=current_user,
        intent=intent,
        success=True,
        latency_ms=_latency_ms(started_at),
        metadata={"channel": "rest", "is_write_action": is_write},
    )

    _track(
        asyncio.create_task(
            _persist_turn(current_user["id"], session_id, request.message, answer, intent)
        )
    )

    return AdminChatResponse(
        answer=answer,
        intent=intent,
        session_id=session_id,
        is_write_action=is_write,
        confirmation_payload=confirmation_payload,
        timestamp=datetime.now(timezone.utc),
    )


@router.post("/sessions/{session_id}/confirm", response_model=AdminChatResponse)
async def confirm_session_action(
    request: AdminChatConfirmRequest,
    session_id: str = Path(..., max_length=128, pattern=r"^[a-zA-Z0-9_-]+$"),
    current_user: dict[str, Any] = Depends(require_non_student),
) -> AdminChatResponse:
    """Approve or reject a paused admin write action for this chat session."""
    try:
        async with get_write_session_factory()() as db:
            await _ensure_owned_session(
                db, session_id=session_id, user_id=current_user["id"]
            )
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not your session",
        ) from exc
    except Exception:  # noqa: BLE001
        logger.exception("confirm_session_action: failed to prepare session")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Chat session is temporarily unavailable",
        ) from None

    rate_result = await _check_rate_limit(current_user["id"])
    if not rate_result.allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=rate_limit_retry_message(rate_result),
        )

    started_at = time.perf_counter()
    try:
        result = await _run_confirmation_pipeline_call(
            request.approved,
            current_user,
            session_id,
        )
    except PipelineBusyError as exc:
        _audit_event(
            event_type="error",
            session_id=session_id,
            user=current_user,
            intent="pipeline_busy",
            success=False,
            latency_ms=_latency_ms(started_at),
            metadata={"channel": "rest", "error_code": "pipeline_busy", "approved": request.approved},
            error_code="pipeline_busy",
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin chatbot pipeline is busy. Please retry shortly.",
        ) from exc
    except (PipelineInvokeTimeoutError, AgentPipelineError):
        _audit_event(
            event_type="error",
            session_id=session_id,
            user=current_user,
            intent="pipeline_error",
            success=False,
            latency_ms=_latency_ms(started_at),
            metadata={"channel": "rest", "error_code": "pipeline_error", "approved": request.approved},
            error_code="pipeline_error",
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin chatbot pipeline is temporarily unavailable",
        ) from None

    answer = result.get("answer", "")
    intent = result.get("intent", "unknown")
    _audit_event(
        event_type="write_executed" if request.approved else "write_cancelled",
        session_id=session_id,
        user=current_user,
        intent=intent,
        success=True,
        latency_ms=_latency_ms(started_at),
        metadata={"channel": "rest", "approved": request.approved},
    )
    _track(
        asyncio.create_task(
            _persist_turn(
                current_user["id"],
                session_id,
                "Đã xác nhận thao tác." if request.approved else "Đã hủy thao tác.",
                answer,
                intent,
            )
        )
    )
    return AdminChatResponse(
        answer=answer,
        intent=intent,
        session_id=session_id,
        is_write_action=False,
        confirmation_payload=None,
        timestamp=datetime.now(timezone.utc),
    )


@router.get(
    "/sessions/{session_id}/history",
    response_model=list[AdminChatMessage],
)
async def get_history(
    session_id: str = Path(..., max_length=128, pattern=r"^[a-zA-Z0-9_-]+$"),
    current_user: dict[str, Any] = Depends(require_non_student),
    db: AsyncSession = Depends(get_db_session),
) -> list[AdminChatMessage]:
    """Return persisted conversation history for the caller's session."""
    owner = await _get_session_owner(db, session_id)
    if owner is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    if owner != current_user["id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not your session",
        )
    return await _load_db_history(db, session_id)


# ──────────────────────────────────────────────────────────────────────────────
# WebSocket endpoint
# ──────────────────────────────────────────────────────────────────────────────


async def _stream_text(
    websocket: WebSocket, text_value: str, flush_interval: float
) -> None:
    loop = asyncio.get_running_loop()
    words = text_value.split(" ")
    buffer: list[str] = []
    last_flush = loop.time()
    for word in words:
        buffer.append(word + " ")
        if loop.time() - last_flush >= flush_interval:
            await websocket.send_json({"type": "stream", "tokens": "".join(buffer)})
            buffer.clear()
            last_flush = loop.time()
    if buffer:
        await websocket.send_json({"type": "stream", "tokens": "".join(buffer)})


@router.websocket("/ws/{session_id}")
async def websocket_chat(
    websocket: WebSocket,
    session_id: str = Path(..., max_length=128, pattern=r"^[a-zA-Z0-9_-]+$"),
    token: str | None = Query(default=None),
) -> None:
    """Streaming WebSocket chat for admin/staff users.

    Auth: first-message ``{"type":"auth","token":"<jwt>"}``.
    Token auth failure closes with policy code 1008.
    """
    await websocket.accept()

    if token:
        await websocket.send_json({"type": "error", "detail": "token query parameter is not supported"})
        await websocket.close(code=1008)
        return

    try:
        first_msg = await asyncio.wait_for(websocket.receive_json(), timeout=10.0)
        if str(first_msg.get("type", "")).lower() != "auth":
            raise ValueError("unexpected auth message type")
        token = first_msg.get("token")
        if not token:
            raise ValueError("no token in auth message")
    except asyncio.TimeoutError:
        await websocket.send_json({"type": "error", "detail": "auth timeout"})
        await websocket.close(code=1008)
        return
    except Exception:
        await websocket.send_json({"type": "error", "detail": "invalid auth message"})
        await websocket.close(code=1008)
        return

    try:
        payload = verify_jwt_token(token)
        user = await _resolve_authenticated_user(_claims_to_user(payload))
    except InvalidTokenError as exc:
        logger.info("admin ws: auth rejected: %s", exc)
        await websocket.send_json({"type": "error", "detail": "invalid token"})
        await websocket.close(code=1008)
        return
    except AuthenticatedUserNotFoundError as exc:
        logger.info("admin ws: auth rejected: %s", exc)
        await websocket.send_json({"type": "error", "detail": "authenticated user not found"})
        await websocket.close(code=1008)
        return
    except Exception:
        logger.exception("admin ws: failed to resolve authenticated user")
        await websocket.send_json(
            {"type": "error", "detail": "Authentication service is temporarily unavailable"}
        )
        await websocket.close(code=1011)
        return

    role = str(user.get("role", "")).lower()
    if role not in _ALLOWED_NON_STUDENT_ROLES:
        await websocket.send_json(
            {"type": "error", "detail": "Only admin/staff/approver can use admin chat"}
        )
        await websocket.close(code=1008)
        return

    # Ensure session row exists so chat_messages FK is satisfied
    try:
        async with get_write_session_factory()() as db:
            await _ensure_owned_session(db, session_id=session_id, user_id=user["id"])
    except PermissionError:
        await websocket.send_json({"type": "error", "detail": "Not your session"})
        await websocket.close(code=1008)
        return
    except Exception:  # noqa: BLE001
        logger.exception("admin ws: failed to prepare session")
        await websocket.send_json(
            {"type": "error", "detail": "Chat session is temporarily unavailable"}
        )
        await websocket.close(code=1011)
        return

    await websocket.send_json({"type": "auth_ok", "user_id": user["id"]})

    flush_interval = STREAM_BATCH_MS / 1000

    try:
        while True:
            raw = await websocket.receive_json()
            frame_type = str(raw.get("type", "message")).lower()
            if frame_type == "confirmation":
                approved = raw.get("approved")
                if not isinstance(approved, bool):
                    await websocket.send_json(
                        {"type": "error", "detail": "confirmation approved must be boolean"}
                    )
                    continue
                rate_result = await _check_rate_limit(user["id"])
                if not rate_result.allowed:
                    await websocket.send_json({"type": "error", "detail": rate_limit_retry_message(rate_result)})
                    continue

                started_at = time.perf_counter()
                try:
                    result = await _run_confirmation_pipeline_call(approved, user, session_id)
                except PipelineBusyError:
                    _audit_event(
                        event_type="error",
                        session_id=session_id,
                        user=user,
                        intent="pipeline_busy",
                        success=False,
                        latency_ms=_latency_ms(started_at),
                        metadata={"channel": "websocket", "error_code": "pipeline_busy", "approved": approved},
                        error_code="pipeline_busy",
                    )
                    await websocket.send_json(
                        {"type": "error", "detail": "admin chat pipeline busy"}
                    )
                    continue
                except (PipelineInvokeTimeoutError, AgentPipelineError):
                    _audit_event(
                        event_type="error",
                        session_id=session_id,
                        user=user,
                        intent="pipeline_error",
                        success=False,
                        latency_ms=_latency_ms(started_at),
                        metadata={"channel": "websocket", "error_code": "pipeline_error", "approved": approved},
                        error_code="pipeline_error",
                    )
                    await websocket.send_json(
                        {
                            "type": "error",
                            "detail": "Admin chatbot pipeline is temporarily unavailable",
                        }
                    )
                    continue

                answer = result.get("answer", "")
                intent = result.get("intent", "unknown")
                _audit_event(
                    event_type="write_executed" if approved else "write_cancelled",
                    session_id=session_id,
                    user=user,
                    intent=intent,
                    success=True,
                    latency_ms=_latency_ms(started_at),
                    metadata={"channel": "websocket", "approved": approved},
                )
                await _stream_text(websocket, answer, flush_interval)
                await websocket.send_json(
                    {
                        "type": "done",
                        "session_id": session_id,
                        "intent": intent,
                        "is_write_action": False,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    }
                )
                _track(
                    asyncio.create_task(
                        _persist_turn(
                            user["id"],
                            session_id,
                            "Đã xác nhận thao tác." if approved else "Đã hủy thao tác.",
                            answer,
                            intent,
                        )
                    )
                )
                continue

            message = str(raw.get("message", "")).strip()
            if not message:
                await websocket.send_json({"type": "error", "detail": "empty message"})
                continue

            rate_result = await _check_rate_limit(user["id"])
            if not rate_result.allowed:
                await websocket.send_json({"type": "error", "detail": rate_limit_retry_message(rate_result)})
                continue

            blocked_reason = _blocked_input_reason(message)
            if blocked_reason is not None:
                _audit_event(
                    event_type="guardrail_blocked",
                    session_id=session_id,
                    user=user,
                    intent="guardrail_blocked",
                    success=True,
                    metadata={
                        "channel": "websocket",
                        "block_type": classify_blocked_input(message),
                    },
                )
                await _stream_text(websocket, blocked_reason, flush_interval)
                await websocket.send_json(
                    {
                        "type": "done",
                        "session_id": session_id,
                        "intent": "guardrail_blocked",
                        "is_write_action": False,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    }
                )
                continue

            _audit_event(
                event_type="message",
                session_id=session_id,
                user=user,
                intent="user_input",
                success=True,
                metadata={"channel": "websocket"},
            )

            started_at = time.perf_counter()
            try:
                result = await _run_pipeline_call(message, user, session_id)
            except PipelineBusyError:
                _audit_event(
                    event_type="error",
                    session_id=session_id,
                    user=user,
                    intent="pipeline_busy",
                    success=False,
                    latency_ms=_latency_ms(started_at),
                    metadata={"channel": "websocket", "error_code": "pipeline_busy"},
                    error_code="pipeline_busy",
                )
                await websocket.send_json(
                    {"type": "error", "detail": "admin chat pipeline busy"}
                )
                continue
            except (PipelineInvokeTimeoutError, AgentPipelineError):
                _audit_event(
                    event_type="error",
                    session_id=session_id,
                    user=user,
                    intent="pipeline_error",
                    success=False,
                    latency_ms=_latency_ms(started_at),
                    metadata={"channel": "websocket", "error_code": "pipeline_error"},
                    error_code="pipeline_error",
                )
                await websocket.send_json(
                    {
                        "type": "error",
                        "detail": "Admin chatbot pipeline is temporarily unavailable",
                    }
                )
                continue

            answer = result.get("answer", "")
            intent = result.get("intent", "unknown")
            is_write = bool(result.get("is_write_action", False))
            confirmation_payload = result.get("confirmation_payload")

            if is_write and isinstance(confirmation_payload, dict):
                _audit_event(
                    event_type="write_confirmation",
                    session_id=session_id,
                    user=user,
                    intent=intent,
                    success=True,
                    latency_ms=_latency_ms(started_at),
                    metadata={"channel": "websocket", "is_write_action": True},
                )
                await websocket.send_json(
                    {
                        "type": "requires_confirmation",
                        "session_id": session_id,
                        "reply": answer,
                        "payload": confirmation_payload,
                        "intent": intent,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    }
                )
                continue

            _audit_event(
                event_type="message",
                session_id=session_id,
                user=user,
                intent=intent,
                success=True,
                latency_ms=_latency_ms(started_at),
                metadata={"channel": "websocket", "is_write_action": is_write},
            )
            await _stream_text(websocket, answer, flush_interval)

            await websocket.send_json(
                {
                    "type": "done",
                    "session_id": session_id,
                    "intent": intent,
                    "is_write_action": is_write,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            )
            _track(
                asyncio.create_task(
                    _persist_turn(user["id"], session_id, message, answer, intent)
                )
            )
    except WebSocketDisconnect:
        logger.info("admin ws: disconnected user=%s session=%s", user["id"], session_id)
    except Exception:
        logger.exception("admin ws: unexpected failure")
        try:
            await websocket.close(code=1011)
        except Exception:  # noqa: BLE001
            pass


# ──────────────────────────────────────────────────────────────────────────────
# Background persistence
# ──────────────────────────────────────────────────────────────────────────────


async def _persist_turn(
    user_id: str,
    session_id: str,
    question: str,
    answer: str,
    intent: str,
) -> None:
    """Dual-write the (user, assistant) turn to Redis and PostgreSQL."""
    try:
        redis = get_redis()
        await _mem_append_turn(
            session_id=session_id,
            role="user",
            content=question,
            redis=redis,
            db_session=get_write_session_factory(),
            user_id=user_id,
            intent="user_input",
            task_tracker=_track,
        )
        await _mem_append_turn(
            session_id=session_id,
            role="assistant",
            content=answer,
            redis=redis,
            db_session=get_write_session_factory(),
            user_id=user_id,
            intent=intent,
            task_tracker=_track,
        )
    except Exception:  # noqa: BLE001
        logger.exception("_persist_turn failed for session=%s", session_id)
