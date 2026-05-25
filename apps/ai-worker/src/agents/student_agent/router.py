"""Student chatbot HTTP + WebSocket router.

Endpoints
---------
POST   /api/v1/student-chat/sessions
    Create a new chat session. Requires student role (admin/staff → 403).

POST   /api/v1/student-chat/message
    Send a message and receive a synchronous reply. Rate-limited.

GET    /api/v1/student-chat/sessions/{session_id}/history
    Return persisted conversation history for the caller's session
    (ownership check enforced).

WebSocket /api/v1/student-chat/ws/{session_id}
    Streaming chat with HITL form-submission support.
    Auth via first-message ``{"type":"auth","token":"<jwt>"}``

Auth guard: ``require_student`` dependency blocks non-student roles with 403.

HITL protocol
-------------
When the student agent invokes ``request_document_submission``, the LangGraph
HITL middleware raises ``GraphInterrupt`` and the router emits::

    {"type": "form_action",
     "action": "show_form",
     "doc_type_id": "...",
     "doc_type_name": "...",
     "form_schema": {...}}

The pending payload is also stored in Redis under
``student_hitl:{user_id}:{session_id}`` (TTL=600s) so a subsequent
``/message`` or ``form_result`` can resume the agent. The client replies::

    {"type": "form_result", "success": true|false, "document_id": "..."}

The router then calls ``resume_agent`` and streams the confirmation reply
back as normal ``{"type":"stream","tokens":"..."}`` plus ``{"type":"done"}``.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import re
import time
import unicodedata
from collections.abc import AsyncIterator, Callable, Coroutine
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Path,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.rate_limiter import RateLimiter, rate_limit_retry_message
from src.agents.langfuse_tracing import (
    emit_langfuse_trace_event,
    get_langfuse_client,
    maybe_propagate_langfuse_attributes,
)
from src.agents.student_agent.guardrails.registry import (
    FALLBACK_RESPONSE,
    GuardrailResult,
    get_registry,
)
from src.agents.student_agent.memory.conversation import (
    append_turn as _mem_append_turn,
    load_history as _mem_load_history,
)
from src.agents.student_agent.schemas import (
    StudentChatMessage,
    StudentChatRequest,
    StudentChatResponse,
    StudentSessionCreateResponse,
)
from src.core.audit_log import emit_audit_event
from src.core.config import get_settings
from src.core.db import get_db_session, get_session_factory, get_write_session_factory
from src.core.distributed_lock import (
    PipelineAcquireTimeoutError,
    PipelineConcurrencyLimiter,
    PipelineLease,
    PipelineLeaseLostError,
)
from src.core.redis import get_redis
from src.core.security import InvalidTokenError, verify_jwt_token

logger = logging.getLogger(__name__)

router = APIRouter()
bearer_scheme = HTTPBearer(auto_error=False)

STREAM_BATCH_MS = 35
_settings = get_settings()
MAX_CONCURRENT_PIPELINES = _settings.pipeline_max_concurrent
PIPELINE_SEM_TIMEOUT_SECONDS = _settings.pipeline_sem_timeout_seconds
PIPELINE_INVOKE_TIMEOUT_SECONDS = _settings.pipeline_invoke_timeout_seconds
PIPELINE_LOCK_LEASE_TTL_SECONDS = _settings.pipeline_lock_lease_ttl_seconds
PIPELINE_CANCEL_GRACE_SECONDS = 1.0
HITL_TTL_SECONDS = 600
AUTH_TIMEOUT_SECONDS = 10.0
PROGRESS_SEARCHING_MESSAGE = "Đang tìm kiếm thông tin, đợi một chút..."
PROGRESS_GENERATING_MESSAGE = "Đang sinh câu trả lời..."
PROGRESS_UPDATING_FORM_MESSAGE = "Đang cập nhật hồ sơ và chuẩn bị phản hồi..."
FORM_RESULT_ALLOWED_STATUSES = {
    "SUBMITTED",
    "PENDING_AI",
    "PENDING_REVIEW_MANUAL",
    "PROCESSING",
}
FORM_REQUEST_PATTERN = re.compile(
    r"(?:muốn|can|cần|xin|cho|nộp|làm|tạo|gửi).{0,40}(?:nộp|làm|tạo|gửi)?\s*(?:đơn|hồ sơ)",
    re.IGNORECASE,
)
DIRECT_DOCUMENT_LIST_LIMIT = 10
DOCUMENT_FAST_PATH_FAILURE_PREFIX = "Hiện không thể truy vấn danh sách hồ sơ"
DOCUMENT_LIST_FAST_PATH_PHRASES = (
    "ho so cua toi",
    "cac ho so cua toi",
    "danh sach ho so",
    "liet ke ho so",
    "liet ke cac ho so",
    "ho so gan day",
    "ho so moi nhat",
    "xem ho so da nop",
)
DOCUMENT_LIST_FAST_PATH_DENY_TERMS = (
    "chi tiet",
    "tai sao",
    "vi sao",
    "giai thich",
    "can bo sung",
    "can lam gi",
    "nen lam gi",
    "tu van",
    "phan tich",
    "so sanh",
    "muon nop",
    "can nop",
    "xin nop",
    "cho nop",
    "nop don",
    "nop ho so",
    "lam don",
    "lam ho so",
    "tao don",
    "tao ho so",
    "gui don",
    "gui ho so",
    "xoa",
    "sua",
    "cap nhat",
    "upload",
    "tai len",
)
DOCUMENT_LIST_FAST_PATH_ID_PATTERN = re.compile(
    r"\b(?:[0-9a-f]{8}-[0-9a-f-]{13,}|doc-[\w-]+|[a-z]{2,}-\d+)\b",
    re.IGNORECASE,
)
INPUT_GUARDRAIL_HISTORY_MARKER = "[blocked_by_input_guardrail]"

@dataclass
class _PipelineOwnerGate:
    lock: asyncio.Lock
    waiters: int = 0


MAX_BACKGROUND_TASKS = 1000
BACKGROUND_TASK_WARN_THRESHOLD = 500

_PIPELINE_SEM = asyncio.Semaphore(MAX_CONCURRENT_PIPELINES)
_PIPELINE_SESSION_LOCKS: dict[str, _PipelineOwnerGate] = {}
_PIPELINE_SESSION_GUARD = asyncio.Lock()
_PIPELINE_LIMITER = PipelineConcurrencyLimiter(
    redis=get_redis(),
    namespace="student_chat",
    max_concurrent=MAX_CONCURRENT_PIPELINES,
)
_BACKGROUND_TASKS: set[asyncio.Task[Any]] = set()
_RATE_LIMITER: RateLimiter | None = None


def _track(task: asyncio.Task[Any], *, critical: bool = False) -> None:
    task_count = len(_BACKGROUND_TASKS)
    if task_count >= MAX_BACKGROUND_TASKS and not critical:
        logger.error("dropping background task because pending task count reached %d", task_count)
        task.cancel()
        return
    if task_count >= BACKGROUND_TASK_WARN_THRESHOLD:
        logger.warning("background task count is high: %d", task_count)

    _BACKGROUND_TASKS.add(task)

    def _cleanup(done_task: asyncio.Task[Any]) -> None:
        _BACKGROUND_TASKS.discard(done_task)
        if done_task.cancelled():
            return
        try:
            exc = done_task.exception()
        except asyncio.CancelledError:
            return
        if exc is not None:
            logger.exception("background task failed", exc_info=exc)

    task.add_done_callback(_cleanup)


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
                agent_type="student_agent",
                session_id=session_id,
                user_id=str(user["id"]),
                role=str(user.get("role") or "student"),
                intent=intent,
                success=success,
                latency_ms=latency_ms,
                metadata=metadata,
                **optional_fields,
            )
        ),
        critical=True,
    )


class PipelineBusyError(Exception):
    """Raised when the pipeline semaphore cannot be acquired in time."""


class PipelineInvokeTimeoutError(Exception):
    """Raised when the agent invocation itself exceeds the invoke timeout."""


class _StaleGateError(Exception):
    """Raised internally when a gate was replaced in _PIPELINE_SESSION_LOCKS
    while this coroutine was waiting to acquire it.  NOT a cancellation."""


async def _acquire_pipeline_owner_gate(owner_key: str) -> _PipelineOwnerGate:
    async with _PIPELINE_SESSION_GUARD:
        lock_count = len(_PIPELINE_SESSION_LOCKS)
        if lock_count > 500:
            logger.warning(
                "_PIPELINE_SESSION_LOCKS size=%d — possible memory leak", lock_count
            )
        gate = _PIPELINE_SESSION_LOCKS.get(owner_key)
        if gate is None:
            gate = _PipelineOwnerGate(lock=asyncio.Lock())
            _PIPELINE_SESSION_LOCKS[owner_key] = gate
        gate.waiters += 1
    acquired = False
    try:
        await gate.lock.acquire()
        acquired = True
        # asyncio is cooperative and single-threaded: after gate.lock.acquire()
        # returns no other coroutine can mutate _PIPELINE_SESSION_LOCKS until the
        # next await point, so we can read the dict without holding the guard.
        # Acquiring _PIPELINE_SESSION_GUARD here while holding gate.lock would
        # create a lock-ordering inversion risk if any guard-protected block ever
        # tried to acquire gate.lock (even indirectly).
        if _PIPELINE_SESSION_LOCKS.get(owner_key) is not gate:
            gate.lock.release()
            acquired = False
            raise _StaleGateError("stale gate replaced during acquisition")
        return gate
    finally:
        if not acquired:
            # The guard IS needed here: this branch is reached after cancellation
            # during `await gate.lock.acquire()`, at which point other coroutines
            # may have run and modified _PIPELINE_SESSION_LOCKS.
            async with _PIPELINE_SESSION_GUARD:
                gate.waiters -= 1
                current = _PIPELINE_SESSION_LOCKS.get(owner_key)
                if current is gate and gate.waiters == 0 and not gate.lock.locked():
                    _PIPELINE_SESSION_LOCKS.pop(owner_key, None)


async def _release_pipeline_owner_gate(owner_key: str, gate: _PipelineOwnerGate) -> None:
    gate.lock.release()
    async with _PIPELINE_SESSION_GUARD:
        gate.waiters -= 1
        current = _PIPELINE_SESSION_LOCKS.get(owner_key)
        if current is gate and gate.waiters == 0 and not gate.lock.locked():
            _PIPELINE_SESSION_LOCKS.pop(owner_key, None)


async def _acquire_pipeline_resources(
    lock_key: str,
) -> tuple[asyncio.Semaphore | None, _PipelineOwnerGate | None, PipelineLease | None]:
    settings = get_settings()
    if settings.pipeline_distributed_locks_enabled:
        lease = await _PIPELINE_LIMITER.acquire(
            owner_key=lock_key,
            wait_timeout_seconds=PIPELINE_SEM_TIMEOUT_SECONDS,
            lease_ttl_seconds=PIPELINE_LOCK_LEASE_TTL_SECONDS,
        )
        return None, None, lease

    owner_gate = await asyncio.wait_for(
        _acquire_pipeline_owner_gate(lock_key),
        timeout=PIPELINE_SEM_TIMEOUT_SECONDS,
    )
    try:
        await asyncio.wait_for(
            _PIPELINE_SEM.acquire(),
            timeout=PIPELINE_SEM_TIMEOUT_SECONDS,
        )
    except BaseException:
        await _release_pipeline_owner_gate(lock_key, owner_gate)
        raise
    return _PIPELINE_SEM, owner_gate, None


async def _release_pipeline_resources(
    lock_key: str,
    sem: asyncio.Semaphore | None,
    gate: _PipelineOwnerGate | None,
    lease: PipelineLease | None,
) -> None:
    if lease is not None:
        try:
            await lease.release()
        except Exception:
            logger.exception("student pipeline lease release failed for key=%s", lock_key)
        return
    if sem is not None:
        sem.release()
    if gate is not None:
        await _release_pipeline_owner_gate(lock_key, gate)


async def _cancel_and_drain_task(task: asyncio.Task[Any]) -> None:
    if not task.done():
        task.cancel()
    with contextlib.suppress(asyncio.CancelledError, Exception):
        await task


async def _anext_with_lease(
    stream: AsyncIterator[dict[str, Any]],
    lease: PipelineLease | None,
) -> dict[str, Any]:
    next_task = asyncio.create_task(anext(stream))
    if lease is None:
        try:
            return await asyncio.wait_for(next_task, timeout=PIPELINE_INVOKE_TIMEOUT_SECONDS)
        except BaseException:
            await _cancel_and_drain_task(next_task)
            raise

    lease_lost_task = asyncio.create_task(lease.wait_lost())
    try:
        done, _ = await asyncio.wait(
            {next_task, lease_lost_task},
            timeout=PIPELINE_INVOKE_TIMEOUT_SECONDS,
            return_when=asyncio.FIRST_COMPLETED,
        )
        if next_task in done:
            return await next_task
        if lease_lost_task in done:
            raise PipelineLeaseLostError("pipeline lease lost ownership")
        raise TimeoutError
    except BaseException:
        await _cancel_and_drain_task(next_task)
        raise
    finally:
        await _cancel_and_drain_task(lease_lost_task)


async def _wait_for_pipeline_task(
    task: asyncio.Task[dict[str, Any]],
    lease: PipelineLease | None,
) -> dict[str, Any]:
    if lease is None:
        done, _ = await asyncio.wait({task}, timeout=PIPELINE_INVOKE_TIMEOUT_SECONDS)
        if task in done:
            return await task
        raise TimeoutError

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
    sem: asyncio.Semaphore | None,
    gate: _PipelineOwnerGate | None,
    lock_key: str,
    lease: PipelineLease | None = None,
) -> None:
    """Release semaphore and gate once a hung task finishes or hits a hard deadline.

    This replaces ``add_done_callback`` for the case where ``invoke_task`` did
    not stop within the grace period.  Using an async task guarantees the
    resources are freed even if the task truly hangs indefinitely: after
    ``PIPELINE_INVOKE_TIMEOUT_SECONDS * 4`` the watchdog force-cancels the task
    and releases regardless.
    """
    logger.warning(
        "pipeline watchdog started for lock_key=%s — task did not stop within cancel grace",
        lock_key,
    )
    hard_deadline = PIPELINE_INVOKE_TIMEOUT_SECONDS * 4
    try:
        done, _ = await asyncio.wait({task}, timeout=hard_deadline)
        if not done:
            logger.critical(
                "pipeline watchdog: force-cancelling stuck task after %.1fs", hard_deadline
            )
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
    except Exception:  # noqa: BLE001
        pass
    finally:
        if lease is not None:
            with contextlib.suppress(Exception):
                await lease.release()
        elif sem is not None:
            with contextlib.suppress(Exception):
                sem.release()
        if gate is not None:
            try:
                await _release_pipeline_owner_gate(lock_key, gate)
            except Exception:
                logger.critical(
                    "pipeline watchdog: failed to release gate for key=%s — potential memory leak",
                    lock_key,
                    exc_info=True,
                )


async def _run_bounded_pipeline_call(
    session_id: str,
    call_label: str,
    coro_factory: Callable[[], Coroutine[Any, Any, dict[str, Any]]],
    owner_key: str | None = None,
) -> dict[str, Any]:
    release_resources = True
    pipeline_sem: asyncio.Semaphore | None = None
    owner_gate: _PipelineOwnerGate | None = None
    lease: PipelineLease | None = None
    lock_key = owner_key or session_id
    try:
        pipeline_sem, owner_gate, lease = await _acquire_pipeline_resources(lock_key)
    except (asyncio.TimeoutError, PipelineAcquireTimeoutError) as exc:
        logger.warning(
            "student %s pipeline busy: resources not acquired within %.1fs (session=%s)",
            call_label,
            PIPELINE_SEM_TIMEOUT_SECONDS,
            session_id,
        )
        raise PipelineBusyError("pipeline busy") from exc

    try:
        invoke_task = asyncio.create_task(coro_factory())
        try:
            return await _wait_for_pipeline_task(invoke_task, lease)
        except PipelineLeaseLostError as exc:
            logger.error(
                "student %s pipeline lease lost ownership (session=%s)",
                call_label,
                session_id,
            )
            raise PipelineInvokeTimeoutError("pipeline lease lost ownership") from exc
        except TimeoutError:
            pass

        invoke_task.cancel()
        cancel_done, _cancel_pending = await asyncio.wait(
            {invoke_task},
            timeout=PIPELINE_CANCEL_GRACE_SECONDS,
        )
        if invoke_task in cancel_done:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await invoke_task
        else:
            release_resources = False
            logger.error(
                "student %s pipeline task did not stop within %.1fs after timeout (session=%s)",
                call_label,
                PIPELINE_CANCEL_GRACE_SECONDS,
                session_id,
            )
            _track(
                asyncio.create_task(
                    _pipeline_resource_watchdog(
                        invoke_task,
                        pipeline_sem,
                        owner_gate,
                        lock_key,
                        lease,
                    )
                ),
                critical=True,
            )

        logger.warning(
            "student %s pipeline invoke timeout after %.1fs (session=%s)",
            call_label,
            PIPELINE_INVOKE_TIMEOUT_SECONDS,
            session_id,
        )
        raise PipelineInvokeTimeoutError("pipeline invoke timeout")
    finally:
        if release_resources:
            await _release_pipeline_resources(lock_key, pipeline_sem, owner_gate, lease)


async def _run_pipeline_call(
    message: str,
    user: dict[str, Any],
    session_id: str,
) -> dict[str, Any]:
    return await _run_bounded_pipeline_call(
        session_id,
        "message",
        lambda: _invoke_agent(message, user, session_id),
        owner_key=str(user["id"]),
    )


async def _run_resume_pipeline_call(
    session_id: str,
    user: dict[str, Any],
    approved: bool,
) -> dict[str, Any]:
    return await _run_bounded_pipeline_call(
        session_id,
        "resume",
        lambda: _resume_agent_after_form(session_id, user, approved),
        owner_key=str(user["id"]),
    )


async def _run_bounded_pipeline_stream(
    session_id: str,
    call_label: str,
    stream_factory: Callable[[], AsyncIterator[dict[str, Any]]],
    owner_key: str | None = None,
    initial_progress: str | None = None,
) -> AsyncIterator[dict[str, Any]]:
    pipeline_sem: asyncio.Semaphore | None = None
    owner_gate: _PipelineOwnerGate | None = None
    lease: PipelineLease | None = None
    lock_key = owner_key or session_id
    stream: AsyncIterator[dict[str, Any]] | None = None
    resources_acquired = False
    try:
        try:
            pipeline_sem, owner_gate, lease = await _acquire_pipeline_resources(lock_key)
            resources_acquired = True
        except (asyncio.TimeoutError, PipelineAcquireTimeoutError) as exc:
            logger.warning(
                "student %s pipeline busy: stream resources not acquired within %.1fs (session=%s)",
                call_label,
                PIPELINE_SEM_TIMEOUT_SECONDS,
                session_id,
            )
            raise PipelineBusyError("pipeline busy") from exc

        if initial_progress:
            yield {"type": "progress", "message": initial_progress}

        stream = stream_factory()
        while True:
            try:
                item = await _anext_with_lease(stream, lease)
            except StopAsyncIteration:
                break
            except PipelineLeaseLostError as exc:
                logger.error(
                    "student %s stream lease lost ownership (session=%s)",
                    call_label,
                    session_id,
                )
                raise PipelineInvokeTimeoutError("pipeline lease lost ownership") from exc
            except (asyncio.TimeoutError, TimeoutError) as exc:
                logger.warning(
                    "student %s stream timeout after %.1fs (session=%s)",
                    call_label,
                    PIPELINE_INVOKE_TIMEOUT_SECONDS,
                    session_id,
                )
                raise PipelineInvokeTimeoutError("pipeline invoke timeout") from exc
            yield item
    finally:
        cancel_exc: asyncio.CancelledError | None = None
        if stream is not None:
            aclose = getattr(stream, "aclose", None)
            if callable(aclose):
                try:
                    await aclose()
                except asyncio.CancelledError as exc:
                    cancel_exc = exc
                except Exception:
                    logger.exception("student %s stream cleanup failed", call_label)
        if resources_acquired:
            await _release_pipeline_resources(lock_key, pipeline_sem, owner_gate, lease)
        if cancel_exc is not None:
            raise cancel_exc


# ──────────────────────────────────────────────────────────────────────────────
# Auth helpers
# ──────────────────────────────────────────────────────────────────────────────


def _claims_to_user(payload: dict[str, Any]) -> dict[str, Any]:
    user_id = payload.get("sub") or payload.get("id") or payload.get("user_id")
    if not user_id:
        raise InvalidTokenError("JWT missing subject claim")
    return {
        "id": str(user_id),
        "email": payload.get("email", ""),
        "role": payload.get("role", "student"),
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
        return _claims_to_user(payload)
    except InvalidTokenError as exc:
        logger.info("student REST auth rejected: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        ) from exc


def require_student(
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    """Allow only role=='student'; block admin/staff with 403."""
    role = str(current_user.get("role", "")).lower()
    if role != "student":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only students can use the student chatbot",
        )
    return current_user


# ──────────────────────────────────────────────────────────────────────────────
# Rate limiting
# ──────────────────────────────────────────────────────────────────────────────


async def _check_rate_limit(user_id: str) -> Any:
    """Token-bucket rate check via Redis Lua script. Fails closed on Redis error."""
    global _RATE_LIMITER
    settings = get_settings()
    limit_per_minute = getattr(settings, "rate_limit_per_minute", 30)
    try:
        if _RATE_LIMITER is None:
            redis = get_redis()
            _RATE_LIMITER = RateLimiter(
                redis=redis,
                capacity=limit_per_minute,
                window_seconds=60,
                key_prefix="rate:student_chat",
            )
        return await _RATE_LIMITER.check(user_id)
    except Exception:  # noqa: BLE001
        logger.exception("student rate limiter degraded; failing closed")

        class _Closed:
            allowed = False

        return _Closed()


# ──────────────────────────────────────────────────────────────────────────────
# Guardrails
# ──────────────────────────────────────────────────────────────────────────────


def _emit_guardrail_trace(
    *,
    guardrail_type: str,
    channel: str,
    session_id: str,
    user_id: str,
    input_payload: dict[str, Any],
    output_payload: dict[str, Any],
    metadata: dict[str, Any],
) -> None:
    try:
        emit_langfuse_trace_event(
            name=f"student_agent.{guardrail_type}_guardrail",
            thread_id=session_id,
            user_id=user_id,
            agent_type="student_agent",
            run_name=f"student_agent.{guardrail_type}_guardrail",
            input_payload=input_payload,
            output_payload=output_payload,
            metadata={
                "channel": channel,
                "guardrail_type": guardrail_type,
                **metadata,
            },
        )
    except Exception:  # noqa: BLE001
        logger.exception("student %s guardrail trace failed", guardrail_type)


def _emit_input_guardrail_trace(
    *,
    message: str,
    session_id: str,
    user_id: str,
    channel: str,
    result: GuardrailResult,
    blocked_reason: str | None,
) -> None:
    metadata = {"rail_type": result.rail_type}
    if blocked_reason is not None:
        metadata = {**metadata, "blocked_reason": blocked_reason}
    _emit_guardrail_trace(
        guardrail_type="input",
        channel=channel,
        session_id=session_id,
        user_id=user_id,
        input_payload={"message": message},
        output_payload={"passed": result.passed, "blocked": not result.passed},
        metadata=metadata,
    )


def _emit_output_guardrail_trace(
    *,
    answer: str,
    question: str,
    final_answer: str,
    session_id: str,
    user_id: str,
    channel: str,
    result: GuardrailResult,
    blocked: bool,
) -> None:
    sanitized = final_answer != answer
    _emit_guardrail_trace(
        guardrail_type="output",
        channel=channel,
        session_id=session_id,
        user_id=user_id,
        input_payload={"question": question},
        output_payload={
            "answer": final_answer,
            "passed": result.passed,
            "blocked": blocked,
            "sanitized": sanitized,
        },
        metadata={
            "rail_type": result.rail_type,
            "failed_validators": list(result.failed_validators),
        },
    )


async def _blocked_input_reason(
    message: str,
    session_id: str,
    user_id: str,
    channel: str,
) -> str | None:
    try:
        result = await get_registry().check_input(message, session_id)
    except Exception:  # noqa: BLE001
        logger.exception("student input guardrail failed closed for session=%s", session_id)
        result = GuardrailResult(
            passed=False,
            blocked_reason=FALLBACK_RESPONSE,
            rail_type="input_error",
        )
    blocked_reason = None if result.passed else result.blocked_reason or FALLBACK_RESPONSE
    _emit_input_guardrail_trace(
        message=message,
        session_id=session_id,
        user_id=user_id,
        channel=channel,
        result=result,
        blocked_reason=blocked_reason,
    )
    return blocked_reason


def _guarded_output(
    answer: str,
    question: str,
    session_id: str,
    user_id: str,
    channel: str,
) -> tuple[str, bool]:
    if not answer:
        return answer, False
    try:
        result = get_registry().check_output(answer, question)
    except Exception:  # noqa: BLE001
        logger.exception("student output guardrail failed closed")
        result = GuardrailResult(
            passed=False,
            blocked_reason=FALLBACK_RESPONSE,
            failed_validators=("GuardrailError",),
            rail_type="output_error",
        )
    blocked = not result.passed
    final_answer = (
        result.blocked_reason or FALLBACK_RESPONSE
        if blocked
        else result.sanitized_output if result.sanitized_output is not None else answer
    )
    _emit_output_guardrail_trace(
        answer=answer,
        question=question,
        final_answer=final_answer,
        session_id=session_id,
        user_id=user_id,
        channel=channel,
        result=result,
        blocked=blocked,
    )
    return final_answer, blocked


# ──────────────────────────────────────────────────────────────────────────────
# HITL Redis helpers
# ──────────────────────────────────────────────────────────────────────────────


def _agent_thread_id(user_id: str, session_id: str) -> str:
    return f"student:{user_id}:{session_id}"


def _hitl_key(user_id: str, session_id: str) -> str:
    return f"student_hitl:{user_id}:{session_id}"


async def _store_pending_form(
    user_id: str, session_id: str, payload: dict[str, Any]
) -> None:
    """Persist the pending HITL form payload in Redis with TTL."""
    try:
        redis = get_redis()
        await redis.set(
            _hitl_key(user_id, session_id),
            json.dumps(payload),
            ex=HITL_TTL_SECONDS,
        )
    except Exception:  # noqa: BLE001
        logger.exception("failed to store HITL payload for session %s", session_id)


async def _get_pending_form(user_id: str, session_id: str) -> dict[str, Any] | None:
    """Return the pending HITL payload if any."""
    try:
        redis = get_redis()
        raw = await redis.get(_hitl_key(user_id, session_id))
    except Exception:  # noqa: BLE001
        logger.exception("failed to read HITL payload for session %s", session_id)
        return None

    if raw is None:
        return None
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    try:
        parsed = json.loads(raw)
    except (ValueError, TypeError):
        return None
    return parsed if isinstance(parsed, dict) else None


async def _clear_pending_form(user_id: str, session_id: str) -> None:
    try:
        redis = get_redis()
        await redis.delete(_hitl_key(user_id, session_id))
    except Exception:  # noqa: BLE001
        logger.exception("failed to clear HITL payload for session %s", session_id)


def _is_allowed_form_result_status(status_value: Any) -> bool:
    status_text = str(status_value or "").upper()
    return status_text in FORM_RESULT_ALLOWED_STATUSES or status_text.startswith("ROUTED_STEP_")


async def _verify_submitted_document_for_pending_form(
    *,
    user_id: str,
    document_id: str,
    pending: dict[str, Any],
) -> tuple[bool, str, str | None]:
    document_id = document_id.strip()
    if not document_id:
        return False, "missing_document_id", None

    expected_doc_type_id = str(pending.get("doc_type_id") or "").strip()
    if not expected_doc_type_id:
        return False, "missing_pending_doc_type", None

    sql = text(
        """
        SELECT id, student_id, doc_type_id, status
        FROM documents
        WHERE id = :document_id
        """
    )
    try:
        async with get_write_session_factory()() as db:
            result = await db.execute(sql, {"document_id": document_id})
            row = result.mappings().first()
    except Exception:  # noqa: BLE001
        logger.exception("failed to verify submitted document for HITL form_result")
        return False, "document_verification_failed", None

    if row is None:
        return False, "document_not_found", None

    document_student_id = str(row.get("student_id") or "")
    if document_student_id != user_id:
        return False, "document_owner_mismatch", str(row.get("status") or "")

    document_doc_type_id = str(row.get("doc_type_id") or "")
    if document_doc_type_id != expected_doc_type_id:
        return False, "document_type_mismatch", str(row.get("status") or "")

    status_value = str(row.get("status") or "")
    if not _is_allowed_form_result_status(status_value):
        return False, "document_status_not_allowed", status_value

    return True, "ok", status_value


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
            "VALUES (:id, :uid, 'student_agent', :ts, :ts) "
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
            "WHERE id = :sid AND agent_type = 'student_agent'"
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
        raise PermissionError("session does not belong to authenticated student")

    await _create_session_row(db, session_id=session_id, user_id=user_id)
    owner = await _get_session_owner(db, session_id)
    if owner != user_id:
        raise PermissionError("session does not belong to authenticated student")


async def _load_db_history(
    db: AsyncSession, session_id: str
) -> list[StudentChatMessage]:
    result = await db.execute(
        text(
            "SELECT role, content, intent, created_at "
            "FROM chat_messages WHERE session_id = :sid "
            "ORDER BY seq_num ASC"
        ),
        {"sid": session_id},
    )
    return [
        StudentChatMessage(
            role=r.role, content=r.content, intent=r.intent, ts=r.created_at
        )
        for r in result.fetchall()
    ]


# ──────────────────────────────────────────────────────────────────────────────
# Agent invocation
# ──────────────────────────────────────────────────────────────────────────────


def _normalize_direct_intent_text(message: str) -> str:
    normalized = unicodedata.normalize(
        "NFKD", message.strip().casefold().replace("đ", "d")
    )
    without_marks = "".join(
        char for char in normalized if not unicodedata.combining(char)
    )
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s-]", " ", without_marks)).strip()


def _is_direct_document_list_request(message: str) -> bool:
    normalized = _normalize_direct_intent_text(message)
    if not normalized:
        return False
    if DOCUMENT_LIST_FAST_PATH_ID_PATTERN.search(normalized):
        return False
    if any(term in normalized for term in DOCUMENT_LIST_FAST_PATH_DENY_TERMS):
        return False
    return any(phrase in normalized for phrase in DOCUMENT_LIST_FAST_PATH_PHRASES)


def _is_document_fast_path_failure(result: str) -> bool:
    return result.strip().startswith(DOCUMENT_FAST_PATH_FAILURE_PREFIX)


async def _get_my_documents_for_fast_path(*, user_id: str, limit: int) -> str:
    from src.agents.student_agent.tools.read_tools import get_my_documents

    coroutine = getattr(get_my_documents, "coroutine", None)
    if callable(coroutine):
        return await coroutine(user_id=user_id, limit=limit)
    return await get_my_documents.ainvoke({"user_id": user_id, "limit": limit})


def _emit_direct_documents_fast_path_trace(
    *,
    session_id: str,
    user_id: str,
    message: str,
    answer: str,
    started_at: float,
    tool_latency_ms: int,
) -> None:
    emit_langfuse_trace_event(
        name="student_agent.fast_path.get_my_documents",
        thread_id=session_id,
        user_id=user_id,
        agent_type="student_agent",
        run_name="student_agent.fast_path.get_my_documents",
        role="student",
        input_payload={"message": message},
        output_payload={"reply": answer},
        metadata={
            "path": "student_agent.fast_path.get_my_documents",
            "matched_intent": "recent_documents",
            "confidence": "high",
            "bypassed_langgraph": True,
            "bypassed_llm_calls": 2,
            "tool_latency_ms": tool_latency_ms,
            "total_latency_ms": _latency_ms(started_at),
        },
        force=True,
    )


async def _try_direct_documents_request(
    message: str,
    user_id: str,
    session_id: str,
) -> str | None:
    if not _is_direct_document_list_request(message):
        return None

    started_at = time.perf_counter()
    try:
        tool_started_at = time.perf_counter()
        answer = await _get_my_documents_for_fast_path(
            user_id=user_id,
            limit=DIRECT_DOCUMENT_LIST_LIMIT,
        )
        tool_latency_ms = _latency_ms(tool_started_at)
    except Exception:  # noqa: BLE001
        logger.exception("direct document list fast path failed")
        return None

    if _is_document_fast_path_failure(answer):
        return None

    _emit_direct_documents_fast_path_trace(
        session_id=session_id,
        user_id=user_id,
        message=message,
        answer=answer,
        started_at=started_at,
        tool_latency_ms=tool_latency_ms,
    )
    return answer


def _is_direct_form_request(message: str) -> bool:
    return bool(FORM_REQUEST_PATTERN.search(message.strip()))


def _direct_form_identifier(message: str) -> str:
    identifier = message.strip()
    identifier = re.sub(
        r"^(?:em\s+)?(?:muốn|can|cần|xin|cho)\s+(?:nộp|làm|tạo|gửi)?\s*",
        "",
        identifier,
        flags=re.IGNORECASE,
    ).strip()
    identifier = re.sub(
        r"^(?:nộp|làm|tạo|gửi)\s+",
        "",
        identifier,
        flags=re.IGNORECASE,
    ).strip()
    identifier = re.sub(
        r"^(?:đơn|hồ sơ)(?:\s+|$)",
        "",
        identifier,
        flags=re.IGNORECASE,
    ).strip()
    return identifier


async def _try_direct_form_request(
    message: str,
    user_id: str,
    session_id: str,
) -> dict[str, Any] | None:
    if not _is_direct_form_request(message):
        return None

    from src.agents.student_agent.tools.form_tools import (
        load_document_submission_payload_by_identifier,
    )

    identifier = _direct_form_identifier(message)
    if not identifier:
        return None

    payload = await load_document_submission_payload_by_identifier(
        user_id,
        identifier,
    )
    if payload.get("action") == "error" and "Không xác định được loại hồ sơ" in str(payload.get("message") or ""):
        return None
    traced_payload = payload if payload.get("action") else None

    if traced_payload is not None:
        langfuse_client = get_langfuse_client()
        start_observation = (
            getattr(langfuse_client, "start_as_current_observation", None)
            if langfuse_client is not None
            else None
        )
        if callable(start_observation):
            try:
                with maybe_propagate_langfuse_attributes(
                    user_id=user_id,
                    session_id=session_id,
                    tags=["student_agent", "direct_form_request"],
                ):
                    with start_observation(
                        as_type="tool",
                        name="student_agent.direct_form_request",
                        input={"detected": True},
                        metadata={
                            "agent_type": "student_agent",
                            "doc_type_id": str(traced_payload.get("doc_type_id") or ""),
                        },
                    ) as observation:
                        if observation is not None:
                            update_observation = getattr(observation, "update", None)
                            if callable(update_observation):
                                update_observation(
                                    output={
                                        "action": traced_payload.get("action"),
                                        "doc_type_name": traced_payload.get("doc_type_name", ""),
                                    }
                                )
            except Exception:  # noqa: BLE001
                logger.exception("_try_direct_form_request: failed to emit Langfuse observation")
        else:
            emit_langfuse_trace_event(
                name="student_agent.direct_form_request",
                thread_id=session_id,
                user_id=user_id,
                agent_type="student_agent",
                run_name="student_agent.direct_form_request",
                input_payload={"detected": True},
                output_payload={
                    "action": traced_payload.get("action"),
                    "doc_type_name": traced_payload.get("doc_type_name", ""),
                },
                metadata={
                    "doc_type_id": str(traced_payload.get("doc_type_id") or ""),
                },
            )

    return traced_payload


async def _hydrate_form_payload(
    payload: dict[str, Any] | None,
    user_id: str,
) -> dict[str, Any] | None:
    if not payload or payload.get("action") != "show_form":
        return payload

    form_schema = payload.get("form_schema")
    doc_type_name = str(payload.get("doc_type_name") or "").strip()
    payload_user_id = str(payload.get("user_id") or "").strip()
    if doc_type_name and isinstance(form_schema, dict) and payload_user_id == user_id:
        return payload

    doc_type_id_or_name = str(payload.get("doc_type_id") or "").strip()
    if not doc_type_id_or_name:
        return {
            "action": "error",
            "message": "Không xác định được loại hồ sơ cần mở biểu mẫu. Vui lòng thử lại.",
        }

    from src.agents.student_agent.tools.form_tools import (
        load_document_submission_payload_by_identifier,
    )

    hydrated = await load_document_submission_payload_by_identifier(user_id, doc_type_id_or_name)
    if hydrated.get("action") != "show_form":
        return hydrated

    hydrated_doc_type_name = str(hydrated.get("doc_type_name") or "").strip()
    hydrated_form_schema = hydrated.get("form_schema")
    if hydrated_doc_type_name and isinstance(hydrated_form_schema, dict):
        return hydrated

    return {
        "action": "error",
        "message": "Không thể tải biểu mẫu hợp lệ lúc này. Vui lòng thử lại sau.",
    }


async def _invoke_agent(
    message: str,
    user: dict[str, Any],
    session_id: str,
) -> dict[str, Any]:
    """Invoke the student agent.

    Returns a dict with keys:
        ``answer`` (str | None),
        ``requires_form`` (bool),
        ``form_payload`` (dict | None),
        ``intent`` (str).

    When ``requires_form`` is True the form payload is also stashed in Redis
    so a follow-up ``form_result`` message can resume the paused graph.
    """
    try:
        from src.agents.student_agent.agent import build_agent, run_agent

        loop = asyncio.get_running_loop()
        user_id = str(user["id"])

        direct_payload = await _try_direct_form_request(
            message,
            user_id,
            session_id,
        )
        if direct_payload:
            if direct_payload.get("action") == "error":
                return {
                    "answer": direct_payload.get("message") or "Không thể tải biểu mẫu.",
                    "requires_form": False,
                    "form_payload": None,
                    "intent": "query",
                }
            await _store_pending_form(user_id, session_id, direct_payload)
            return {
                "answer": None,
                "requires_form": True,
                "form_payload": direct_payload,
                "intent": "form_request",
            }

        direct_documents_answer = await _try_direct_documents_request(
            message,
            user_id,
            session_id,
        )
        if direct_documents_answer is not None:
            return {
                "answer": direct_documents_answer,
                "requires_form": False,
                "form_payload": None,
                "intent": "query",
            }

        agent = await loop.run_in_executor(
            None,
            lambda: build_agent(user_id=user_id),
        )
        redis = get_redis()
        history_msgs = await _mem_load_history(
            session_id=session_id,
            redis=redis,
            db_session=get_session_factory(),
            user_id=user_id,
            limit=get_settings().agent_history_message_limit,
        )
        history: list[dict[str, str]] = [
            {"role": m["role"], "content": m["content"]}
            for m in history_msgs
            if isinstance(m, dict)
        ]

        reply, requires_form, payload = await run_agent(
            agent,
            message,
            _agent_thread_id(user_id, session_id),
            user_id=user_id,
            history=history,
        )

        if requires_form and payload:
            payload = await _hydrate_form_payload(payload, user_id)
            if payload and payload.get("action") == "error":
                return {
                    "answer": payload.get("message") or "Không thể tải biểu mẫu.",
                    "requires_form": False,
                    "form_payload": None,
                    "intent": "query",
                }
            await _store_pending_form(user_id, session_id, payload)

        return {
            "answer": reply,
            "requires_form": requires_form,
            "form_payload": payload if requires_form else None,
            "intent": "form_request" if requires_form else "query",
        }
    except Exception:  # noqa: BLE001
        logger.exception("_invoke_agent: pipeline error")
        return {
            "answer": "Xin lỗi, đã xảy ra lỗi khi xử lý yêu cầu. Vui lòng thử lại.",
            "requires_form": False,
            "form_payload": None,
            "intent": "unknown",
        }


async def _invoke_agent_stream(
    message: str,
    user: dict[str, Any],
    session_id: str,
) -> AsyncIterator[dict[str, Any]]:
    try:
        from src.agents.student_agent.agent import build_agent, run_agent_stream

        loop = asyncio.get_running_loop()
        user_id = str(user["id"])

        direct_payload = await _try_direct_form_request(message, user_id, session_id)
        if direct_payload:
            if direct_payload.get("action") == "error":
                yield {
                    "type": "final",
                    "answer": direct_payload.get("message") or "Không thể tải biểu mẫu.",
                    "requires_form": False,
                    "form_payload": None,
                    "intent": "query",
                }
                return
            await _store_pending_form(user_id, session_id, direct_payload)
            yield {
                "type": "final",
                "answer": None,
                "requires_form": True,
                "form_payload": direct_payload,
                "intent": "form_request",
            }
            return

        direct_documents_answer = await _try_direct_documents_request(
            message,
            user_id,
            session_id,
        )
        if direct_documents_answer is not None:
            yield {
                "type": "final",
                "answer": direct_documents_answer,
                "requires_form": False,
                "form_payload": None,
                "intent": "query",
            }
            return

        agent = await loop.run_in_executor(None, lambda: build_agent(user_id=user_id))
        redis = get_redis()
        history_msgs = await _mem_load_history(
            session_id=session_id,
            redis=redis,
            db_session=get_session_factory(),
            user_id=user_id,
            limit=get_settings().agent_history_message_limit,
        )
        history: list[dict[str, str]] = [
            {"role": m["role"], "content": m["content"]}
            for m in history_msgs
            if isinstance(m, dict)
        ]

        async for event in run_agent_stream(
            agent,
            message,
            _agent_thread_id(user_id, session_id),
            user_id=user_id,
            history=history,
        ):
            if event.get("type") == "token":
                yield event
                continue

            requires_form = bool(event.get("requires_form", False))
            payload = event.get("form_payload") if requires_form else None
            if requires_form and isinstance(payload, dict):
                payload = await _hydrate_form_payload(payload, user_id)
                if payload and payload.get("action") == "error":
                    yield {
                        "type": "final",
                        "answer": payload.get("message") or "Không thể tải biểu mẫu.",
                        "requires_form": False,
                        "form_payload": None,
                        "intent": "query",
                    }
                    return
                await _store_pending_form(user_id, session_id, payload)

            yield {
                "type": "final",
                "answer": event.get("reply"),
                "requires_form": requires_form,
                "form_payload": payload if requires_form else None,
                "intent": "form_request" if requires_form else "query",
            }
            return
    except asyncio.CancelledError:
        raise
    except Exception:  # noqa: BLE001
        logger.exception("_invoke_agent_stream: pipeline error")
        yield {
            "type": "final",
            "answer": "Xin lỗi, đã xảy ra lỗi khi xử lý yêu cầu. Vui lòng thử lại.",
            "requires_form": False,
            "form_payload": None,
            "intent": "unknown",
        }


async def _resume_agent_after_form(
    session_id: str,
    user: dict[str, Any],
    approved: bool,
) -> dict[str, Any]:
    """Resume a paused student agent after the form was submitted/cancelled."""
    user_id = str(user["id"])
    pending = await _get_pending_form(user_id, session_id)
    if pending is None:
        return {
            "answer": (
                "Phiên làm việc với form đã hết hạn. "
                "Vui lòng yêu cầu nộp đơn lại."
            ),
            "intent": "form_expired",
        }

    try:
        from src.agents.student_agent.agent import build_agent, resume_agent

        loop = asyncio.get_running_loop()

        agent = await loop.run_in_executor(
            None,
            lambda: build_agent(user_id=user_id),
        )
        reply = await resume_agent(
            agent,
            _agent_thread_id(user_id, session_id),
            approved,
            user_id=user_id,
        )
        return {
            "answer": reply,
            "intent": "form_submitted" if approved else "form_cancelled",
        }
    except Exception:  # noqa: BLE001
        logger.exception("_resume_agent_after_form: failure")
        return {
            "answer": "Xin lỗi, đã xảy ra lỗi khi tiếp tục thao tác.",
            "intent": "unknown",
        }
    finally:
        await _clear_pending_form(user_id, session_id)


async def _resume_agent_after_form_stream(
    session_id: str,
    user: dict[str, Any],
    approved: bool,
) -> AsyncIterator[dict[str, Any]]:
    user_id = str(user["id"])
    pending = await _get_pending_form(user_id, session_id)
    if pending is None:
        yield {
            "type": "final",
            "answer": (
                "Phiên làm việc với form đã hết hạn. "
                "Vui lòng yêu cầu nộp đơn lại."
            ),
            "intent": "form_expired",
        }
        return

    try:
        from src.agents.student_agent.agent import build_agent, resume_agent_stream

        loop = asyncio.get_running_loop()
        agent = await loop.run_in_executor(None, lambda: build_agent(user_id=user_id))
        async for event in resume_agent_stream(
            agent,
            _agent_thread_id(user_id, session_id),
            approved,
            user_id=user_id,
        ):
            if event.get("type") == "token":
                yield event
                continue
            yield {
                "type": "final",
                "answer": event.get("reply"),
                "intent": "form_submitted" if approved else "form_cancelled",
            }
            return
    except asyncio.CancelledError:
        raise
    except Exception:  # noqa: BLE001
        logger.exception("_resume_agent_after_form_stream: failure")
        yield {
            "type": "final",
            "answer": "Xin lỗi, đã xảy ra lỗi khi tiếp tục thao tác.",
            "intent": "unknown",
        }
    finally:
        await _clear_pending_form(user_id, session_id)


# ──────────────────────────────────────────────────────────────────────────────
# REST endpoints
# ──────────────────────────────────────────────────────────────────────────────


@router.post(
    "/sessions",
    response_model=StudentSessionCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_session(
    current_user: dict[str, Any] = Depends(require_student),
) -> StudentSessionCreateResponse:
    """Create a new student chat session. Non-students are blocked (403)."""
    rate_result = await _check_rate_limit(current_user["id"])
    if not rate_result.allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=rate_limit_retry_message(rate_result),
        )

    session_id = str(uuid4())
    try:
        async with get_write_session_factory()() as db:
            created_at = await _create_session_row(
                db, session_id=session_id, user_id=current_user["id"]
            )
    except Exception as exc:  # noqa: BLE001
        logger.exception("create_session: DB write failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Chat session is temporarily unavailable",
        ) from exc
    return StudentSessionCreateResponse(session_id=session_id, created_at=created_at)


@router.post("/message", response_model=StudentChatResponse)
async def send_message(
    request: StudentChatRequest,
    current_user: dict[str, Any] = Depends(require_student),
) -> StudentChatResponse:
    """Send a message to the student agent.

    If the agent requests a form, ``requires_form=True`` is returned with
    the form payload; the caller should render the form, submit it through
    the existing backend HTTP API, then call ``/message`` again with a
    follow-up message to resume the conversation (or use the WebSocket
    ``form_result`` flow for streaming).
    """
    rate_result = await _check_rate_limit(current_user["id"])
    if not rate_result.allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=rate_limit_retry_message(rate_result),
        )

    session_id = str(request.session_id or uuid4())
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

    _audit_event(
        event_type="message",
        session_id=session_id,
        user=current_user,
        intent="user_input",
        success=True,
        metadata={"channel": "rest"},
    )

    blocked_reason = await _blocked_input_reason(
        request.message,
        session_id,
        str(current_user["id"]),
        "rest",
    )
    if blocked_reason is not None:
        _audit_event(
            event_type="guardrail_blocked",
            session_id=session_id,
            user=current_user,
            intent="guardrail_blocked",
            success=False,
            metadata={"channel": "rest", "error_code": "input_guardrail"},
            error_code="input_guardrail",
        )
        _track(
            asyncio.create_task(
                _persist_turn(
                    current_user["id"],
                    session_id,
                    INPUT_GUARDRAIL_HISTORY_MARKER,
                    blocked_reason,
                    "guardrail_blocked",
                )
            )
        )
        return StudentChatResponse(
            answer=blocked_reason,
            intent="guardrail_blocked",
            session_id=session_id,
            requires_form=False,
            form_payload=None,
            timestamp=datetime.now(timezone.utc),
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
            detail="Chat pipeline is busy. Please retry shortly.",
        ) from exc
    except PipelineInvokeTimeoutError as exc:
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
            detail="The request took too long to process. Please try again.",
        ) from exc

    answer = result.get("answer") or ""
    intent = result.get("intent", "unknown")
    requires_form = bool(result.get("requires_form", False))
    form_payload = result.get("form_payload")
    if answer:
        answer, blocked_output = _guarded_output(
            answer,
            request.message,
            session_id,
            str(current_user["id"]),
            "rest",
        )
        if blocked_output:
            intent = "guardrail_blocked"
            requires_form = False
            form_payload = None
            _audit_event(
                event_type="guardrail_blocked",
                session_id=session_id,
                user=current_user,
                intent=intent,
                success=False,
                latency_ms=_latency_ms(started_at),
                metadata={"channel": "rest", "error_code": "output_guardrail"},
                error_code="output_guardrail",
            )

    if intent != "guardrail_blocked":
        _audit_event(
            event_type="message",
            session_id=session_id,
            user=current_user,
            intent=intent,
            success=True,
            latency_ms=_latency_ms(started_at),
            metadata={"channel": "rest", "requires_form": requires_form},
        )

    if not requires_form and answer and intent != "guardrail_blocked":
        _track(
            asyncio.create_task(
                _persist_turn(
                    current_user["id"], session_id, request.message, answer, intent
                )
            )
        )

    return StudentChatResponse(
        answer=answer,
        intent=intent,
        session_id=session_id,
        requires_form=requires_form,
        form_payload=form_payload,
        timestamp=datetime.now(timezone.utc),
    )


@router.get(
    "/sessions/{session_id}/history",
    response_model=list[StudentChatMessage],
)
async def get_history(
    session_id: str = Path(..., max_length=128, pattern=r"^[a-zA-Z0-9_-]+$"),
    current_user: dict[str, Any] = Depends(require_student),
    db: AsyncSession = Depends(get_db_session),
) -> list[StudentChatMessage]:
    """Return persisted history for the caller's session (ownership enforced)."""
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
    """Word-batched streaming back to the client."""
    loop = asyncio.get_running_loop()
    words = text_value.split(" ")
    buffer: list[str] = []
    last_flush = loop.time()
    for word in words:
        buffer.append(word + " ")
        if loop.time() - last_flush >= flush_interval:
            await websocket.send_json(
                {"type": "stream", "tokens": "".join(buffer)}
            )
            buffer.clear()
            last_flush = loop.time()
    if buffer:
        await websocket.send_json({"type": "stream", "tokens": "".join(buffer)})


@router.websocket("/ws/{session_id}")
async def websocket_chat(
    websocket: WebSocket,
    session_id: str = Path(..., max_length=128, pattern=r"^[a-zA-Z0-9_-]+$"),
) -> None:
    """Streaming WebSocket chat for student users with HITL form support.

    Auth: first-message ``{"type":"auth","token":"<jwt>"}``.
    Auth failure closes with policy code 1008.
    """
    await websocket.accept()

    try:
        first_msg = await asyncio.wait_for(
            websocket.receive_json(), timeout=AUTH_TIMEOUT_SECONDS
        )
        if str(first_msg.get("type", "")).lower() != "auth":
            raise ValueError("unexpected auth message type")
        token = first_msg.get("token")
        if not token:
            raise ValueError("no token in auth message")
    except asyncio.TimeoutError:
        await websocket.send_json({"type": "error", "detail": "auth timeout"})
        await websocket.close(code=1008)
        return
    except Exception:  # noqa: BLE001
        await websocket.send_json(
            {"type": "error", "detail": "invalid auth message"}
        )
        await websocket.close(code=1008)
        return

    try:
        payload = verify_jwt_token(token)
        user = _claims_to_user(payload)
    except InvalidTokenError as exc:
        logger.info("student ws: auth rejected: %s", exc)
        await websocket.send_json({"type": "error", "detail": "invalid token"})
        await websocket.close(code=1008)
        return

    role = str(user.get("role", "")).lower()
    if role != "student":
        await websocket.send_json(
            {"type": "error", "detail": "Only students can use the student chatbot"}
        )
        await websocket.close(code=1008)
        return

    rate_result = await _check_rate_limit(user["id"])
    if not rate_result.allowed:
        await websocket.send_json({"type": "error", "detail": rate_limit_retry_message(rate_result)})
        await websocket.close(code=1008)
        return

    await websocket.send_json({"type": "auth_ok", "user_id": user["id"]})

    try:
        async with get_write_session_factory()() as db:
            await _ensure_owned_session(db, session_id=session_id, user_id=user["id"])
    except PermissionError:
        await websocket.send_json({"type": "error", "detail": "Not your session"})
        await websocket.close(code=1008)
        return
    except Exception:  # noqa: BLE001
        logger.exception("student ws: failed to prepare session")
        await websocket.send_json(
            {"type": "error", "detail": "Chat session is temporarily unavailable"}
        )
        await websocket.close(code=1011)
        return

    try:
        while True:
            raw = await websocket.receive_json()
            msg_type = str(raw.get("type", "message")).lower()

            if msg_type == "form_result":
                rate_result = await _check_rate_limit(user["id"])
                if not rate_result.allowed:
                    await websocket.send_json(
                        {"type": "error", "detail": rate_limit_retry_message(rate_result)}
                    )
                    continue
                await _handle_form_result(websocket, raw, session_id, user)
                continue

            message = str(raw.get("message", "")).strip()
            if not message:
                await websocket.send_json(
                    {"type": "error", "detail": "empty message"}
                )
                continue

            rate_result = await _check_rate_limit(user["id"])
            if not rate_result.allowed:
                await websocket.send_json(
                    {"type": "error", "detail": rate_limit_retry_message(rate_result)}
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

            blocked_reason = await _blocked_input_reason(
                    message,
                    session_id,
                    str(user["id"]),
                    "websocket",
                )
            if blocked_reason is not None:
                _audit_event(
                    event_type="guardrail_blocked",
                    session_id=session_id,
                    user=user,
                    intent="guardrail_blocked",
                    success=False,
                    metadata={"channel": "websocket", "error_code": "input_guardrail"},
                    error_code="input_guardrail",
                )
                _track(
                    asyncio.create_task(
                        _persist_turn(
                            user["id"],
                            session_id,
                            INPUT_GUARDRAIL_HISTORY_MARKER,
                            blocked_reason,
                            "guardrail_blocked",
                        )
                    )
                )
                await websocket.send_json({"type": "error", "detail": blocked_reason})
                continue

            started_at = time.perf_counter()
            try:
                events = _run_bounded_pipeline_stream(
                    session_id,
                    "message",
                    lambda: _invoke_agent_stream(message, user, session_id),
                    owner_key=str(user["id"]),
                    initial_progress=PROGRESS_SEARCHING_MESSAGE,
                )
                await _emit_stream_events(websocket, events, session_id, user, message)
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
                    {"type": "error", "detail": "chat pipeline busy"}
                )
                continue
            except PipelineInvokeTimeoutError:
                _audit_event(
                    event_type="error",
                    session_id=session_id,
                    user=user,
                    intent="pipeline_timeout",
                    success=False,
                    latency_ms=_latency_ms(started_at),
                    metadata={"channel": "websocket", "error_code": "pipeline_timeout"},
                    error_code="pipeline_timeout",
                )
                await websocket.send_json(
                    {"type": "error", "detail": "request timed out, please try again"}
                )
                continue
    except WebSocketDisconnect:
        logger.info(
            "student ws: disconnected user=%s session=%s", user["id"], session_id
        )
    except Exception:
        logger.exception("student ws: unexpected failure")
        try:
            await websocket.close(code=1011)
        except Exception:  # noqa: BLE001
            pass


async def _emit_stream_events(
    websocket: WebSocket,
    events: AsyncIterator[dict[str, Any]],
    session_id: str,
    user: dict[str, Any],
    user_message: str,
) -> None:
    answer_parts: list[str] = []
    sent_generating_progress = False

    async with contextlib.aclosing(events):
        async for event in events:
            event_type = str(event.get("type") or "")
            if event_type == "progress":
                await websocket.send_json(
                    {"type": "progress", "message": str(event.get("message") or "")}
                )
                continue

            if event_type == "token":
                tokens = str(event.get("tokens") or "")
                if not tokens:
                    continue
                if not sent_generating_progress:
                    await websocket.send_json(
                        {"type": "progress", "message": PROGRESS_GENERATING_MESSAGE}
                    )
                    sent_generating_progress = True
                answer_parts.append(tokens)
                continue

            if event_type != "final":
                continue

            if event.get("requires_form") and event.get("form_payload"):
                payload = event["form_payload"]
                _audit_event(
                    event_type="message",
                    session_id=session_id,
                    user=user,
                    intent="form_request",
                    success=True,
                    metadata={"channel": "websocket", "requires_form": True},
                )
                await websocket.send_json(
                    {
                        "type": "form_action",
                        "action": "show_form",
                        "doc_type_id": payload.get("doc_type_id", ""),
                        "doc_type_name": payload.get("doc_type_name", ""),
                        "form_schema": payload.get("form_schema", {}),
                    }
                )
                return

            original_answer = str(event.get("answer") or "".join(answer_parts))
            answer = original_answer
            intent = str(event.get("intent") or "unknown")
            blocked_output = False
            if answer:
                answer, blocked_output = _guarded_output(
                    answer,
                    user_message,
                    session_id,
                    str(user["id"]),
                    "websocket",
                )
                if blocked_output:
                    intent = "guardrail_blocked"
                    _audit_event(
                        event_type="guardrail_blocked",
                        session_id=session_id,
                        user=user,
                        intent=intent,
                        success=False,
                        metadata={"channel": "websocket", "error_code": "output_guardrail"},
                        error_code="output_guardrail",
                    )
                if not sent_generating_progress:
                    await websocket.send_json(
                        {"type": "progress", "message": PROGRESS_GENERATING_MESSAGE}
                    )
                    sent_generating_progress = True
                if answer_parts and answer == "".join(answer_parts) and answer == original_answer:
                    for tokens in answer_parts:
                        await websocket.send_json({"type": "stream", "tokens": tokens})
                else:
                    await _stream_text(websocket, answer, STREAM_BATCH_MS / 1000)

            await websocket.send_json(
                {
                    "type": "done",
                    "session_id": session_id,
                    "intent": intent,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            )

            if not blocked_output:
                _audit_event(
                    event_type="message",
                    session_id=session_id,
                    user=user,
                    intent=intent,
                    success=True,
                    metadata={"channel": "websocket", "requires_form": False},
                )

            if answer and not blocked_output:
                _track(
                    asyncio.create_task(
                        _persist_turn(user["id"], session_id, user_message, answer, intent)
                    )
                )
            return

    original_answer = "".join(answer_parts)
    answer = original_answer
    intent = "unknown"
    blocked_output = False
    if answer:
        answer, blocked_output = _guarded_output(
            answer,
            user_message,
            session_id,
            str(user["id"]),
            "websocket",
        )
        if blocked_output:
            intent = "guardrail_blocked"
            _audit_event(
                event_type="guardrail_blocked",
                session_id=session_id,
                user=user,
                intent=intent,
                success=False,
                metadata={"channel": "websocket", "error_code": "output_guardrail"},
                error_code="output_guardrail",
            )
        if not sent_generating_progress:
            await websocket.send_json(
                {"type": "progress", "message": PROGRESS_GENERATING_MESSAGE}
            )
        if answer_parts and answer == original_answer:
            for tokens in answer_parts:
                await websocket.send_json({"type": "stream", "tokens": tokens})
        else:
            await _stream_text(websocket, answer, STREAM_BATCH_MS / 1000)
    await websocket.send_json(
        {
            "type": "done",
            "session_id": session_id,
            "intent": intent,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )
    if not blocked_output:
        _audit_event(
            event_type="message",
            session_id=session_id,
            user=user,
            intent=intent,
            success=True,
            metadata={"channel": "websocket", "requires_form": False},
        )

    if answer and not blocked_output:
        _track(
            asyncio.create_task(
                _persist_turn(user["id"], session_id, user_message, answer, intent)
            )
        )


async def _emit_invocation_result(
    websocket: WebSocket,
    result: dict[str, Any],
    session_id: str,
    user: dict[str, Any],
    user_message: str,
    flush_interval: float,
) -> None:
    """Emit either a ``form_action`` or a streamed answer back to the client."""
    if result.get("requires_form") and result.get("form_payload"):
        payload = result["form_payload"]
        await websocket.send_json(
            {
                "type": "form_action",
                "action": "show_form",
                "doc_type_id": payload.get("doc_type_id", ""),
                "doc_type_name": payload.get("doc_type_name", ""),
                "form_schema": payload.get("form_schema", {}),
            }
        )
        return

    answer = result.get("answer") or ""
    intent = result.get("intent", "unknown")
    blocked_output = False

    if answer:
        answer, blocked_output = _guarded_output(
                answer,
                user_message,
                session_id,
                str(user["id"]),
                "websocket",
            )
        if blocked_output:
            intent = "guardrail_blocked"
        await websocket.send_json(
            {"type": "progress", "message": PROGRESS_GENERATING_MESSAGE}
        )
        await _stream_text(websocket, answer, flush_interval)

    await websocket.send_json(
        {
            "type": "done",
            "session_id": session_id,
            "intent": intent,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )

    if answer and not blocked_output:
        _track(
            asyncio.create_task(
                _persist_turn(
                    user["id"], session_id, user_message, answer, intent
                )
            )
        )


async def _handle_form_result(
    websocket: WebSocket,
    raw: dict[str, Any],
    session_id: str,
    user: dict[str, Any],
) -> None:
    """Resume the paused agent after the client submitted (or cancelled) a form."""
    approved = bool(raw.get("success", False))
    user_id = str(user["id"])
    pending = await _get_pending_form(user_id, session_id)
    if pending is None:
        await websocket.send_json(
            {
                "type": "error",
                "detail": "No pending form for this session (form may have expired).",
            }
        )
        return

    verification_status: str | None = None
    if approved:
        document_id = str(raw.get("document_id") or "").strip()
        verified, error_code, verification_status = await _verify_submitted_document_for_pending_form(
            user_id=user_id,
            document_id=document_id,
            pending=pending,
        )
        if not verified:
            _audit_event(
                event_type="error",
                session_id=session_id,
                user=user,
                intent="form_result_verification_failed",
                success=False,
                metadata={
                    "channel": "websocket",
                    "error_code": error_code,
                    "document_id": document_id,
                    "doc_type_id": str(pending.get("doc_type_id") or ""),
                    "status": verification_status,
                },
                error_code=error_code,
            )
            await websocket.send_json(
                {
                    "type": "error",
                    "detail": "Không xác minh được hồ sơ vừa nộp. Vui lòng thử lại.",
                }
            )
            return

    _audit_event(
        event_type="message",
        session_id=session_id,
        user=user,
        intent="form_submitted" if approved else "form_cancelled",
        success=True,
        metadata={
            "channel": "websocket",
            "form_result": approved,
            "document_id": str(raw.get("document_id") or "") if approved else None,
            "status": verification_status,
        },
    )

    try:
        followup = "[form_submitted]" if approved else "[form_cancelled]"
        events = _run_bounded_pipeline_stream(
            session_id,
            "resume",
            lambda: _resume_agent_after_form_stream(session_id, user, approved),
            owner_key=user_id,
            initial_progress=PROGRESS_UPDATING_FORM_MESSAGE,
        )
        await _emit_stream_events(websocket, events, session_id, user, followup)
    except PipelineBusyError:
        await websocket.send_json(
            {"type": "error", "detail": "chat pipeline busy"}
        )
        return
    except PipelineInvokeTimeoutError:
        await websocket.send_json(
            {"type": "error", "detail": "request timed out, please try again"}
        )
        return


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


__all__ = ["router"]
