"""Shared Langfuse tracing helpers for LangChain/LangGraph agents."""
from __future__ import annotations

import hashlib
import logging
import os
from contextlib import nullcontext
from copy import deepcopy
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger(__name__)

_LANGFUSE_CALLBACK_HANDLER: Any | None = None
_LANGFUSE_HANDLER_INITIALIZED = False
_LANGFUSE_CLIENT: Any | None = None
_LANGFUSE_CLIENT_INITIALIZED = False
_LANGFUSE_PROPAGATE_ATTRIBUTES: Any | None = None
_LANGFUSE_PROPAGATE_ATTRIBUTES_INITIALIZED = False


def _create_langfuse_callback_handler(settings: Any) -> Any:
    """Create a Langfuse callback handler from runtime settings."""
    try:
        from langfuse.langchain import CallbackHandler
    except ImportError as exc:
        raise ImportError(
            "Langfuse LangChain callback is unavailable. Install langfuse v3+ to enable callback tracing."
        ) from exc

    os.environ["LANGFUSE_PUBLIC_KEY"] = settings.langfuse_public_key
    os.environ["LANGFUSE_SECRET_KEY"] = settings.langfuse_secret_key
    os.environ["LANGFUSE_HOST"] = settings.langfuse_host
    os.environ["LANGFUSE_BASE_URL"] = settings.langfuse_host

    return CallbackHandler()


def _create_langfuse_client(settings: Any) -> Any:
    """Create a low-level Langfuse client for direct trace events."""
    try:
        from langfuse import get_client
    except ImportError as exc:
        raise ImportError(
            "Langfuse SDK is not installed. Install dependency 'langfuse' to enable tracing."
        ) from exc

    os.environ["LANGFUSE_PUBLIC_KEY"] = settings.langfuse_public_key
    os.environ["LANGFUSE_SECRET_KEY"] = settings.langfuse_secret_key
    os.environ["LANGFUSE_HOST"] = settings.langfuse_host
    os.environ["LANGFUSE_BASE_URL"] = settings.langfuse_host

    return get_client()


def _create_langfuse_propagate_attributes() -> Any:
    """Resolve Langfuse propagate_attributes helper."""
    try:
        from langfuse import propagate_attributes
    except ImportError as exc:
        raise ImportError(
            "Langfuse propagate_attributes is unavailable. Install langfuse v3+ to enable nested traces."
        ) from exc

    return propagate_attributes


def reset_langfuse_callback_handler() -> None:
    """Reset cached callback/client handlers (used by tests)."""
    global _LANGFUSE_CALLBACK_HANDLER
    global _LANGFUSE_HANDLER_INITIALIZED
    global _LANGFUSE_CLIENT
    global _LANGFUSE_CLIENT_INITIALIZED
    global _LANGFUSE_PROPAGATE_ATTRIBUTES
    global _LANGFUSE_PROPAGATE_ATTRIBUTES_INITIALIZED
    _LANGFUSE_CALLBACK_HANDLER = None
    _LANGFUSE_HANDLER_INITIALIZED = False
    _LANGFUSE_CLIENT = None
    _LANGFUSE_CLIENT_INITIALIZED = False
    _LANGFUSE_PROPAGATE_ATTRIBUTES = None
    _LANGFUSE_PROPAGATE_ATTRIBUTES_INITIALIZED = False


def get_langfuse_callback_handler(settings: Any | None = None) -> Any | None:
    """Return cached Langfuse callback handler or None when unavailable."""
    global _LANGFUSE_CALLBACK_HANDLER
    global _LANGFUSE_HANDLER_INITIALIZED

    if settings is None:
        from src.core.config import get_settings

        settings = get_settings()

    if not settings.langfuse_public_key or not settings.langfuse_secret_key:
        return None

    if _LANGFUSE_HANDLER_INITIALIZED:
        return _LANGFUSE_CALLBACK_HANDLER

    try:
        _LANGFUSE_CALLBACK_HANDLER = _create_langfuse_callback_handler(settings)
    except Exception as exc:  # pragma: no cover - depends on optional dependency/runtime env
        logger.warning("Langfuse callback unavailable: %s", exc)
        _LANGFUSE_CALLBACK_HANDLER = None

    _LANGFUSE_HANDLER_INITIALIZED = True
    return _LANGFUSE_CALLBACK_HANDLER


def get_langfuse_client(settings: Any | None = None) -> Any | None:
    """Return cached Langfuse client or None when unavailable."""
    global _LANGFUSE_CLIENT
    global _LANGFUSE_CLIENT_INITIALIZED

    if settings is None:
        from src.core.config import get_settings

        settings = get_settings()

    if not settings.langfuse_public_key or not settings.langfuse_secret_key:
        return None

    if _LANGFUSE_CLIENT_INITIALIZED:
        return _LANGFUSE_CLIENT

    try:
        _LANGFUSE_CLIENT = _create_langfuse_client(settings)
    except Exception as exc:  # pragma: no cover - depends on optional dependency/runtime env
        logger.warning("Langfuse client unavailable: %s", exc)
        _LANGFUSE_CLIENT = None

    _LANGFUSE_CLIENT_INITIALIZED = True
    return _LANGFUSE_CLIENT


def get_langfuse_propagate_attributes() -> Any | None:
    """Return cached Langfuse propagate_attributes helper or None."""
    global _LANGFUSE_PROPAGATE_ATTRIBUTES
    global _LANGFUSE_PROPAGATE_ATTRIBUTES_INITIALIZED

    if _LANGFUSE_PROPAGATE_ATTRIBUTES_INITIALIZED:
        return _LANGFUSE_PROPAGATE_ATTRIBUTES

    try:
        _LANGFUSE_PROPAGATE_ATTRIBUTES = _create_langfuse_propagate_attributes()
    except Exception as exc:  # pragma: no cover - depends on optional dependency/runtime env
        logger.warning("Langfuse propagate_attributes unavailable: %s", exc)
        _LANGFUSE_PROPAGATE_ATTRIBUTES = None

    _LANGFUSE_PROPAGATE_ATTRIBUTES_INITIALIZED = True
    return _LANGFUSE_PROPAGATE_ATTRIBUTES


def build_langfuse_trace_id(thread_id: str) -> str:
    return hashlib.sha256(thread_id.encode("utf-8")).hexdigest()[:32]


def maybe_propagate_langfuse_attributes(
    *,
    user_id: str | None,
    session_id: str,
    tags: list[str],
) -> Any:
    """Return a context manager for Langfuse attribute propagation when available."""
    propagate = get_langfuse_propagate_attributes()
    if propagate is None:
        return nullcontext()

    try:
        return propagate(user_id=user_id, session_id=session_id, tags=tags)
    except Exception as exc:  # pragma: no cover - defensive for SDK/runtime variance
        logger.warning("Langfuse attribute propagation failed: %s", exc)
        return nullcontext()


def _iso_from_ms(ts_ms: int | None) -> str | None:
    if ts_ms is None:
        return None
    try:
        return datetime.fromtimestamp(ts_ms / 1000, tz=UTC).isoformat()
    except Exception:
        return None


def _safe_duration_ms(started_at_ms: int | None, ended_at_ms: int | None) -> int:
    if started_at_ms is None or ended_at_ms is None:
        return 0
    return max(0, int(ended_at_ms - started_at_ms))


def _extract_llm_usage(llm_usage: dict[str, Any] | None) -> dict[str, Any]:
    usage = llm_usage or {}
    return {
        "model": usage.get("model"),
        "provider": usage.get("provider"),
        "input_tokens": usage.get("input_tokens"),
        "output_tokens": usage.get("output_tokens"),
        "total_tokens": usage.get("total_tokens"),
        "cost_usd": usage.get("cost_usd"),
        "usage_source": usage.get("source", "unknown"),
    }


def _derive_quality_metrics(
    *,
    reply: str | None,
    output_payload: dict[str, Any] | None,
    status: str,
) -> dict[str, Any]:
    payload = output_payload or {}
    reply_text = reply or str(payload.get("reply") or "")
    has_error_output = bool(payload.get("error")) or status == "error"

    if status == "requires_form":
        output_type = "form"
    elif status == "requires_confirmation":
        output_type = "confirmation"
    elif has_error_output:
        output_type = "error"
    else:
        output_type = "reply"

    return {
        "reply_length_chars": len(reply_text),
        "is_empty_reply": len(reply_text.strip()) == 0,
        "has_error_output": has_error_output,
        "requires_followup_action": status in {"requires_form", "requires_confirmation", "interrupted"},
        "output_type": output_type,
    }


def build_langfuse_metrics_metadata(
    *,
    thread_id: str,
    agent_type: str,
    run_name: str,
    role: str | None,
    dept_id: str | None,
    status: str,
    started_at_ms: int | None,
    ended_at_ms: int | None,
    recursion_limit: int | None,
    execution_path: str,
    reply: str | None,
    output_payload: dict[str, Any] | None,
    reasoning_steps: list[str] | None,
    interrupt_type: str | None,
    resume_decision: str | None,
    has_history: bool,
    history_turn_count: int,
    pending_tool: str | None,
    failed_tool: str | None,
    requires_human_confirmation: bool,
    tool_error_count: int,
    tools_called: list[str] | None,
    llm_usage: dict[str, Any] | None,
    error_type: str | None = None,
    error_message_safe: str | None = None,
) -> dict[str, Any]:
    step_list = [step for step in (reasoning_steps or []) if isinstance(step, str)]
    called_tools = [tool for tool in (tools_called or []) if isinstance(tool, str)]

    quality = _derive_quality_metrics(reply=reply, output_payload=output_payload, status=status)

    return {
        "metrics_version": "v1",
        "agent_type": agent_type,
        "run_name": run_name,
        "thread_id": thread_id,
        "role": role,
        "dept_id": dept_id,
        "status": status,
        "execution": {
            "started_at": _iso_from_ms(started_at_ms),
            "ended_at": _iso_from_ms(ended_at_ms),
            "duration_ms": _safe_duration_ms(started_at_ms, ended_at_ms),
            "recursion_limit": recursion_limit,
            "path": execution_path,
            "error_type": error_type,
            "error_message_safe": error_message_safe,
        },
        "llm": _extract_llm_usage(llm_usage),
        "tools": {
            "called": called_tools,
            "count": len(called_tools),
            "pending_tool": pending_tool,
            "failed_tool": failed_tool,
            "requires_human_confirmation": requires_human_confirmation,
            "error_count": int(tool_error_count),
        },
        "reasoning": {
            "steps": step_list,
            "step_count": len(step_list),
            "interrupt_type": interrupt_type,
            "resume_decision": resume_decision,
            "has_history": has_history,
            "history_turn_count": history_turn_count,
        },
        "quality": quality,
    }


def build_traced_invoke_config(
    *,
    thread_id: str,
    recursion_limit: int,
    run_name: str,
    agent_type: str,
    user_id: str | None,
    session_id: str | None,
    role: str | None = None,
    dept_id: str | None = None,
    extra_metadata: dict[str, Any] | None = None,
    include_callbacks: bool = True,
) -> dict[str, Any]:
    """Build LangChain invoke config enriched with safe trace metadata."""
    tags = [agent_type]
    if role:
        tags.append(role)

    trace_id = build_langfuse_trace_id(thread_id)
    metadata: dict[str, Any] = {
        "agent_type": agent_type,
        "langfuse_tags": tags,
        "langfuse_trace_id": trace_id,
    }
    if user_id:
        metadata["user_id"] = user_id
        metadata["langfuse_user_id"] = user_id
    if session_id:
        metadata["session_id"] = session_id
        metadata["langfuse_session_id"] = session_id
    if role:
        metadata["role"] = role
    if dept_id is not None:
        metadata["dept_id"] = dept_id
    if extra_metadata:
        metadata.update(extra_metadata)

    config: dict[str, Any] = {
        "recursion_limit": recursion_limit,
        "configurable": {"thread_id": thread_id},
        "run_name": run_name,
        "metadata": metadata,
        "tags": tags,
    }

    callback_handler = get_langfuse_callback_handler() if include_callbacks else None
    if callback_handler is not None:
        config["callbacks"] = [callback_handler]

    return config


def emit_langfuse_trace_event(
    *,
    name: str,
    thread_id: str,
    user_id: str | None,
    agent_type: str,
    run_name: str,
    role: str | None = None,
    dept_id: str | None = None,
    input_payload: dict[str, Any] | None = None,
    output_payload: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
    metrics: dict[str, Any] | None = None,
    force: bool = False,
) -> None:
    """Emit a direct Langfuse trace event when callback tracing is unavailable."""
    if not force and get_langfuse_callback_handler() is not None:
        return

    langfuse_client = get_langfuse_client()
    if langfuse_client is None:
        return

    trace_id = build_langfuse_trace_id(thread_id)
    safe_metadata: dict[str, Any] = {
        "agent_type": agent_type,
        "run_name": run_name,
        "thread_id": thread_id,
        "langfuse_trace_id": trace_id,
    }
    if role:
        safe_metadata["role"] = role
    if dept_id is not None:
        safe_metadata["dept_id"] = dept_id

    metadata_copy = deepcopy(metadata) if metadata else {}
    safe_metadata.update(metadata_copy)
    if metrics:
        safe_metadata.update(deepcopy(metrics))

    start_observation = getattr(langfuse_client, "start_as_current_observation", None)
    if callable(start_observation):
        propagate = get_langfuse_propagate_attributes()
        propagation_ctx = nullcontext()
        if propagate is not None:
            try:
                propagation_ctx = propagate(
                    trace_name=name,
                    user_id=user_id,
                    session_id=thread_id,
                    tags=[agent_type],
                )
            except Exception as exc:  # pragma: no cover - defensive for SDK/runtime variance
                logger.warning("Langfuse attribute propagation failed: %s", exc)

        try:
            with propagation_ctx:
                with start_observation(
                    as_type="agent",
                    name=name,
                    trace_context={"trace_id": trace_id},
                    input=input_payload or {},
                    metadata=safe_metadata,
                ) as observation:
                    if output_payload is not None and observation is not None:
                        update_observation = getattr(observation, "update", None)
                        if callable(update_observation):
                            update_observation(output=output_payload)
            return
        except Exception as exc:  # pragma: no cover - network/runtime-dependent
            logger.warning("Langfuse observation emit failed: %s", exc)

    trace_fn = getattr(langfuse_client, "trace", None)
    if not callable(trace_fn):
        logger.warning("Langfuse trace emit skipped: no compatible trace API")
        return

    try:
        trace = trace_fn(
            id=trace_id,
            name=name,
            user_id=user_id,
            session_id=thread_id,
            input=input_payload or {},
            metadata=safe_metadata,
        )

        if output_payload is not None:
            trace.update(output=output_payload)
    except Exception as exc:  # pragma: no cover - network/runtime-dependent
        logger.warning("Langfuse trace emit failed: %s", exc)


def flush_langfuse() -> None:
    """Flush pending Langfuse events for callback/client integrations."""
    callback_handler = get_langfuse_callback_handler()
    callback_client = getattr(callback_handler, "langfuse", None) if callback_handler else None
    client = get_langfuse_client()

    if callback_client is not None:
        flush_fn = getattr(callback_client, "flush", None)
        if callable(flush_fn):
            try:
                flush_fn()
            except Exception as exc:  # pragma: no cover - defensive for optional runtime dependency
                logger.warning("Langfuse callback flush failed: %s", exc)

    if client is not None and client is not callback_client:
        flush_fn = getattr(client, "flush", None)
        if callable(flush_fn):
            try:
                flush_fn()
            except Exception as exc:  # pragma: no cover - defensive for optional runtime dependency
                logger.warning("Langfuse client flush failed: %s", exc)


__all__ = [
    "build_langfuse_trace_id",
    "build_traced_invoke_config",
    "emit_langfuse_trace_event",
    "flush_langfuse",
    "get_langfuse_callback_handler",
    "get_langfuse_client",
    "get_langfuse_propagate_attributes",
    "maybe_propagate_langfuse_attributes",
    "reset_langfuse_callback_handler",
]
