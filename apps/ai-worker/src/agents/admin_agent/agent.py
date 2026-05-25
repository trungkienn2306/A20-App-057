"""LangChain SQL Agent orchestrator for admin/staff roles.

Builds a LangChain v1 agent backed by the shared PostgreSQL database,
with role-appropriate system prompt and security wrapping.

Write actions (INSERT/UPDATE/DELETE via named tools) are intercepted
**before** execution by HumanInTheLoopMiddleware.  The agent pauses and
returns ``requires_confirmation=True``; callers must invoke
``resume_agent`` with the user's decision to proceed or cancel.
"""
from __future__ import annotations

import asyncio
import inspect
import json
import logging
import re
import time
from contextlib import nullcontext
from urllib.parse import urlparse, urlunparse
from typing import Any

from src.agents.admin_agent.security.sql_schema_contract import find_schema_error
from src.core.config import get_settings
from src.core.retry import is_transient_error

from src.agents.langfuse_tracing import (
    build_langfuse_metrics_metadata,
    build_langfuse_trace_id,
    build_traced_invoke_config,
    emit_langfuse_trace_event,
    get_langfuse_client,
    maybe_propagate_langfuse_attributes,
)

logger = logging.getLogger(__name__)

_WRITE_SIGNAL_RE = re.compile(r"\b(INSERT|UPDATE|DELETE)\b", re.IGNORECASE)
_LITERAL_RE = re.compile(r"'[^']*'|\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.IGNORECASE)
_DANGLING_TOOL_CALL_MARKERS = (
    "assistant message with 'tool_calls' must be followed by tool messages",
    "tool_call_id",
)
_WRITE_TOOL_NAMES = frozenset(
    {
        "create_department",
        "update_department",
        "create_document_type",
        "update_document_type",
        "configure_workflow",
        "manage_user_role",
    }
)
_READ_ONLY_TOOL_NAMES = frozenset(
    {
        "get_pending_documents",
        "get_document_detail",
        "get_workload_stats",
        "get_sla_alerts",
        "search_documents",
        "get_document_type_process",
        "get_document_type_process_by_name",
        "get_user_role_stats",
        "get_department_backlog_stats",
    }
)

# ---------------------------------------------------------------------------
# Optional middleware — gracefully degrade when langchain extras are absent
# ---------------------------------------------------------------------------

try:
    from langchain.agents.middleware import AgentMiddleware, HumanInTheLoopMiddleware
except ImportError:  # pragma: no cover - surfaced when dependencies are missing
    AgentMiddleware = None  # type: ignore[assignment,misc]
    HumanInTheLoopMiddleware = None  # type: ignore[assignment,misc]

try:
    from langchain.messages import ToolMessage
except ImportError:  # pragma: no cover - surfaced when dependencies are missing
    ToolMessage = None  # type: ignore[assignment,misc]


def _sanitize_tool_value(value: Any) -> str:
    text = str(value)
    return _LITERAL_RE.sub("?", text)


def _extract_failed_sql(tool_args: Any) -> str | None:
    if isinstance(tool_args, str):
        return tool_args
    if isinstance(tool_args, dict):
        for key in ("query", "sql", "command"):
            value = tool_args.get(key)
            if isinstance(value, str):
                return value
    return None


def _format_middleware_tool_error(request: Any, exc: Exception) -> str:
    tool_call = getattr(request, "tool_call", {}) or {}
    tool_name = str(tool_call.get("name", "unknown"))
    tool_args = tool_call.get("args", {})
    failed_sql = _extract_failed_sql(tool_args)
    safe_sql = _sanitize_tool_value(failed_sql) if failed_sql else None
    schema_error = find_schema_error(f"{failed_sql or ''}\n{exc}")

    lines = [
        "TOOL_STEP_FAILED",
        "recoverable: true",
        f"failed_tool: {tool_name}",
        f"error_type: {exc.__class__.__name__}",
        f"error_summary: {exc.__class__.__name__}",
    ]
    if safe_sql:
        lines.append(f"failed_sql: {safe_sql}")
    if schema_error is not None:
        lines.extend(
            [
                f"correction_hint: {schema_error.correction_hint}",
                f"allowed_schema_excerpt: {schema_error.allowed_schema_excerpt}",
            ]
        )
    lines.append("retry_instruction: Revise the tool input and retry once if safe.")
    return "\n".join(lines)


class _ReadOnlyToolRetryMiddleware(AgentMiddleware):
    async def awrap_tool_call(self, request: Any, handler: Any) -> Any:
        tool_call = getattr(request, "tool_call", {}) or {}
        tool_name = str(tool_call.get("name", "unknown"))
        if tool_name not in _READ_ONLY_TOOL_NAMES:
            return await handler(request)

        settings = get_settings()
        max_retries = settings.chat_tool_max_retries
        for attempt in range(max_retries + 1):
            try:
                return await asyncio.wait_for(
                    handler(request),
                    timeout=settings.chat_tool_timeout_seconds,
                )
            except Exception as exc:
                if attempt >= max_retries or not is_transient_error(exc):
                    raise
                delay = settings.chat_tool_retry_backoff_seconds * (2**attempt)
                logger.info(
                    "Retrying admin read-only tool after transient error tool=%s attempt=%s error_type=%s",
                    tool_name,
                    attempt + 1,
                    exc.__class__.__name__,
                )
                await asyncio.sleep(delay)
        raise RuntimeError("unreachable admin read-only tool retry state")


class _ToolErrorMiddleware(AgentMiddleware):
    async def awrap_tool_call(self, request: Any, handler: Any) -> Any:
        try:
            return await handler(request)
        except Exception as exc:  # pragma: no cover - exercised via agent runtime
            logger.warning("Admin agent tool failed: %s", exc)
            if ToolMessage is None:
                raise
            tool_call = getattr(request, "tool_call", {}) or {}
            return ToolMessage(
                content=_format_middleware_tool_error(request, exc),
                tool_call_id=tool_call.get("id", "unknown"),
            )


_retry_read_only_tools: Any = None
_handle_tool_errors: Any = None
if AgentMiddleware is not None and ToolMessage is not None:
    _retry_read_only_tools = _ReadOnlyToolRetryMiddleware()
    _handle_tool_errors = _ToolErrorMiddleware()

_hitl_middleware: Any = None
if HumanInTheLoopMiddleware is not None:
    _hitl_middleware = HumanInTheLoopMiddleware(
        interrupt_on={name: True for name in _WRITE_TOOL_NAMES}
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_db_url() -> str:
    """Return a synchronous database URL suitable for SQLDatabase."""
    from src.core.config import get_settings

    url = get_settings().database_url
    parsed = urlparse(url)
    return urlunparse(parsed._replace(scheme="postgresql"))


def _build_invoke_config(
    thread_id: str,
    recursion_limit: int,
    *,
    run_name: str,
    agent_type: str,
    user_id: str | None,
    role: str,
    dept_id: str | None,
    extra_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return build_traced_invoke_config(
        thread_id=thread_id,
        recursion_limit=recursion_limit,
        run_name=run_name,
        agent_type=agent_type,
        user_id=user_id,
        session_id=thread_id,
        role=role,
        dept_id=dept_id,
        extra_metadata=extra_metadata,
    )


def _is_dangling_tool_call_error(exc: Exception) -> bool:
    message = str(exc).lower()
    return all(marker in message for marker in _DANGLING_TOOL_CALL_MARKERS)


async def _delete_thread_checkpoint(thread_id: str) -> bool:
    try:
        from src.agents.memory.checkpointer import get_agent_checkpointer

        checkpointer = get_agent_checkpointer()
        delete_thread = getattr(checkpointer, "adelete_thread", None)
        if not callable(delete_thread):
            delete_thread = getattr(checkpointer, "delete_thread", None)
        if not callable(delete_thread):
            return False

        result = delete_thread(thread_id)
        if inspect.isawaitable(result):
            await result
        return True
    except Exception:
        logger.exception("Failed to delete admin agent checkpoint for thread=%s", thread_id)
        return False


def _extract_interrupt_payload(interrupt: Any) -> dict[str, Any]:
    """Extract pending tool info from a GraphInterrupt exception."""
    payload: dict[str, Any] = {"tool": "unknown"}
    try:
        interrupts = getattr(interrupt, "interrupts", None) or []
        if interrupts:
            value = getattr(interrupts[0], "value", {}) or {}
            if isinstance(value, dict):
                payload["tool"] = value.get("tool_name", "unknown")
                tool_args = value.get("tool_input")
                if tool_args is not None:
                    payload["tool_args"] = tool_args
    except Exception:  # pragma: no cover
        pass
    return payload


def _extract_tool_calls(message: Any) -> list[Any]:
    if isinstance(message, dict):
        tool_calls = message.get("tool_calls")
        additional_kwargs = message.get("additional_kwargs", {})
    else:
        tool_calls = getattr(message, "tool_calls", None)
        additional_kwargs = getattr(message, "additional_kwargs", {})

    if not tool_calls and isinstance(additional_kwargs, dict):
        tool_calls = additional_kwargs.get("tool_calls")
    return list(tool_calls or [])


def _parse_tool_args(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return value


def _normalize_tool_call(tool_call: Any) -> tuple[str | None, Any]:
    if not isinstance(tool_call, dict):
        name = getattr(tool_call, "name", None)
        args = getattr(tool_call, "args", None)
        return str(name) if name else None, args

    name = tool_call.get("name")
    args = tool_call.get("args")
    function = tool_call.get("function")
    if isinstance(function, dict):
        name = name or function.get("name")
        args = args if args is not None else function.get("arguments")

    return str(name) if name else None, _parse_tool_args(args)


def _extract_pending_write_tool_call(result: dict[str, Any]) -> dict[str, Any] | None:
    messages = result.get("messages", [])
    for message in reversed(messages):
        if _message_role(message) not in {"assistant", "ai"}:
            continue
        for tool_call in _extract_tool_calls(message):
            tool_name, tool_args = _normalize_tool_call(tool_call)
            if tool_name in _WRITE_TOOL_NAMES:
                payload: dict[str, Any] = {"tool": tool_name}
                if tool_args is not None:
                    payload["tool_args"] = tool_args
                return payload
        if _message_content(message).strip():
            return None
    return None


def _emit_pending_confirmation_trace(
    *,
    payload: dict[str, Any],
    thread_id: str,
    user_id: str | None,
    agent_type: str,
    run_name: str,
    role_lower: str,
    dept_id: str | None,
    message: str,
    started_at_ms: int,
    recursion_limit: int,
    history: list[dict[str, Any]],
    steps: list[str],
    execution_path: str,
    interrupt_type: str | None,
) -> str:
    pending_tool = str(payload.get("tool", "unknown"))
    safe_output_payload = {
        "requires_confirmation": True,
        "pending_tool": pending_tool,
        "has_tool_args": bool(payload.get("tool_args")),
    }
    metrics = build_langfuse_metrics_metadata(
        thread_id=thread_id,
        agent_type=agent_type,
        run_name=run_name,
        role=role_lower,
        dept_id=dept_id,
        status="requires_confirmation",
        started_at_ms=started_at_ms,
        ended_at_ms=_now_ms(),
        recursion_limit=recursion_limit,
        execution_path=execution_path,
        reply=None,
        output_payload=safe_output_payload,
        reasoning_steps=steps,
        interrupt_type=interrupt_type,
        resume_decision=None,
        has_history=bool(history),
        history_turn_count=len(history),
        pending_tool=pending_tool,
        failed_tool=None,
        requires_human_confirmation=True,
        tool_error_count=0,
        tools_called=[pending_tool] if pending_tool != "unknown" else [],
        llm_usage={"source": "unknown"},
    )
    emit_langfuse_trace_event(
        name=run_name,
        thread_id=thread_id,
        user_id=user_id,
        agent_type=agent_type,
        run_name=run_name,
        role=role_lower,
        dept_id=dept_id,
        input_payload={"message": message},
        output_payload=safe_output_payload,
        metadata={
            "fallback_mode": "direct_trace",
            "steps": steps,
            "pending_tool": pending_tool,
            **metrics,
        },
    )
    return "Hành động này sẽ thay đổi dữ liệu. Bạn có xác nhận thực hiện không?"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def build_agent(
    user_role: str,
    user_id: str,
    dept_id: str | None,
) -> Any:
    """Build and return a LangChain v1 agent for admin/staff.

    The returned agent uses an in-process MemorySaver checkpointer so that
    HumanInTheLoopMiddleware can pause and resume across async calls.
    Pass a consistent ``thread_id`` in the invoke config to maintain state.
    """
    from langchain.agents import create_agent
    from langchain_community.utilities import SQLDatabase

    from src.agents.memory.checkpointer import get_agent_checkpointer

    from src.agents.admin_agent.prompts.system import (
        ADMIN_SYSTEM_PROMPT,
        STAFF_SYSTEM_PROMPT,
    )
    from src.agents.admin_agent.toolkit import build_toolkit
    from src.core.llm import get_llm_client

    role_lower = user_role.lower()
    if role_lower not in {"admin", "staff"}:
        raise ValueError(f"Unknown user_role: {user_role!r}")

    db = SQLDatabase.from_uri(_get_db_url())
    llm = get_llm_client()
    tools = build_toolkit(db=db, llm=llm, role=role_lower, user_id=user_id, dept_id=dept_id)

    raw_prompt = ADMIN_SYSTEM_PROMPT if role_lower == "admin" else STAFF_SYSTEM_PROMPT
    system_text = raw_prompt.format(user_id=user_id, dept_id=dept_id or "N/A")

    middleware: list[Any] = []
    if _retry_read_only_tools is not None:
        middleware.append(_retry_read_only_tools)
    if _handle_tool_errors is not None:
        middleware.append(_handle_tool_errors)
    if _hitl_middleware is not None:
        middleware.append(_hitl_middleware)

    return create_agent(
        model=llm,
        tools=tools,
        system_prompt=system_text,
        middleware=middleware,
        checkpointer=get_agent_checkpointer(),
    )


def _history_to_message_dicts(history: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Convert persisted chat history into LangChain v1 message dictionaries."""
    messages: list[dict[str, str]] = []
    for turn in history:
        role = turn.get("role")
        if role in {"user", "assistant"}:
            messages.append({"role": role, "content": str(turn.get("content", ""))})
    return messages


def _message_content(message: Any) -> str:
    """Return text content from LangChain message objects or message dicts."""
    if isinstance(message, dict):
        content = message.get("content", "")
    else:
        content = getattr(message, "content", "")
    if isinstance(content, str):
        return content
    return str(content)


def _message_role(message: Any) -> str | None:
    """Return a normalized role/type for LangChain message objects or dicts."""
    if isinstance(message, dict):
        role = message.get("role") or message.get("type")
    else:
        role = getattr(message, "role", None) or getattr(message, "type", None)
    return str(role).lower() if role else None


def _now_ms() -> int:
    return int(time.time() * 1000)


def _extract_reply(result: dict[str, Any]) -> str:
    """Extract the final assistant answer from a LangChain v1 agent result."""
    messages = result.get("messages", [])
    for message in reversed(messages):
        role = _message_role(message)
        if role in {"assistant", "ai"}:
            return _message_content(message)
    return ""


async def run_agent(
    agent: Any,
    message: str,
    history: list[dict[str, Any]],
    thread_id: str,
    user_id: str | None = None,
    role: str = "admin",
    dept_id: str | None = None,
) -> tuple[str, bool, dict | None]:
    """Invoke *agent* with *message* and conversation *history*.

    Returns ``(reply, requires_confirmation, confirmation_payload)``.

    When a write tool is about to execute, HumanInTheLoopMiddleware raises
    a GraphInterrupt **before** any mutation occurs.  The agent is paused at
    the checkpoint identified by *thread_id*; call ``resume_agent`` with the
    same *thread_id* to approve or reject the pending action.
    """
    from src.core.config import get_settings

    try:
        from langgraph.errors import GraphInterrupt
    except ImportError:  # pragma: no cover
        GraphInterrupt = Exception  # type: ignore[assignment,misc]

    messages = _history_to_message_dicts(history)
    messages.append({"role": "user", "content": message})

    recursion_limit = get_settings().agent_recursion_limit
    role_lower = role.lower()
    agent_type = "admin_agent"
    run_name = "admin_agent.staff.run" if role_lower == "staff" else "admin_agent.run"
    invoke_config = _build_invoke_config(
        thread_id,
        recursion_limit,
        run_name=run_name,
        agent_type=agent_type,
        user_id=user_id,
        role=role_lower,
        dept_id=dept_id,
    )
    started_at_ms = _now_ms()

    tags = [agent_type, role_lower]
    langfuse_trace_id = build_langfuse_trace_id(thread_id)
    langfuse_client = get_langfuse_client()

    def _new_propagate_ctx() -> Any:
        return maybe_propagate_langfuse_attributes(
            user_id=user_id,
            session_id=thread_id,
            tags=tags,
        )

    start_observation = (
        getattr(langfuse_client, "start_as_current_observation", None)
        if langfuse_client is not None
        else None
    )

    def _new_observation_ctx() -> Any:
        if not callable(start_observation):
            return nullcontext()
        try:
            return start_observation(
                as_type="agent",
                name=run_name,
                trace_context={"trace_id": langfuse_trace_id},
                input={"message": message},
                metadata={
                    "agent_type": agent_type,
                    "thread_id": thread_id,
                    "langfuse_trace_id": langfuse_trace_id,
                },
            )
        except Exception:
            logger.exception("Admin agent Langfuse observation init failed")
            return nullcontext()

    try:
        recovered_checkpoint = False
        while True:
            with _new_observation_ctx() as observation:
                try:
                    with _new_propagate_ctx():
                        result = await agent.ainvoke(
                            {"messages": messages},
                            config=invoke_config,
                        )
                except Exception as exc:
                    if (
                        not recovered_checkpoint
                        and _is_dangling_tool_call_error(exc)
                        and await _delete_thread_checkpoint(thread_id)
                    ):
                        recovered_checkpoint = True
                        logger.warning(
                            "Recovered admin agent checkpoint with dangling tool call: thread=%s",
                            thread_id,
                        )
                        continue
                    raise
                if observation is not None:
                    update_observation = getattr(observation, "update", None)
                    if callable(update_observation):
                        update_observation(output={"reply": _extract_reply(result)})
                break
    except GraphInterrupt as interrupt:
        payload = _extract_interrupt_payload(interrupt)
        pending_msg = _emit_pending_confirmation_trace(
            payload=payload,
            thread_id=thread_id,
            user_id=user_id,
            agent_type=agent_type,
            run_name=run_name,
            role_lower=role_lower,
            dept_id=dept_id,
            message=message,
            started_at_ms=started_at_ms,
            recursion_limit=recursion_limit,
            history=history,
            steps=["ainvoke", "graph_interrupt", "extract_interrupt_payload"],
            execution_path="interrupt",
            interrupt_type="graph_interrupt",
        )
        return pending_msg, True, payload
    except Exception as exc:
        logger.exception("Agent execution error: %s", exc)
        ended_at_ms = _now_ms()
        metrics = build_langfuse_metrics_metadata(
            thread_id=thread_id,
            agent_type=agent_type,
            run_name=run_name,
            role=role_lower,
            dept_id=dept_id,
            status="error",
            started_at_ms=started_at_ms,
            ended_at_ms=ended_at_ms,
            recursion_limit=recursion_limit,
            execution_path="error",
            reply=None,
            output_payload={"error": "execution_error"},
            reasoning_steps=["ainvoke"],
            interrupt_type=None,
            resume_decision=None,
            has_history=bool(history),
            history_turn_count=len(history),
            pending_tool=None,
            failed_tool=None,
            requires_human_confirmation=False,
            tool_error_count=0,
            tools_called=[],
            llm_usage={"source": "unknown"},
            error_type=exc.__class__.__name__,
        )
        emit_langfuse_trace_event(
            name=run_name,
            thread_id=thread_id,
            user_id=user_id,
            agent_type=agent_type,
            run_name=run_name,
            role=role_lower,
            dept_id=dept_id,
            input_payload={"message": message},
            output_payload={"error": "execution_error"},
            metadata={
                "fallback_mode": "direct_trace",
                **metrics,
            },
        )
        return (
            "Xin lỗi, đã xảy ra lỗi khi xử lý yêu cầu của bạn. Vui lòng thử lại sau ít phút.",
            False,
            None,
        )

    pending_payload = _extract_pending_write_tool_call(result)
    if pending_payload is not None:
        pending_msg = _emit_pending_confirmation_trace(
            payload=pending_payload,
            thread_id=thread_id,
            user_id=user_id,
            agent_type=agent_type,
            run_name=run_name,
            role_lower=role_lower,
            dept_id=dept_id,
            message=message,
            started_at_ms=started_at_ms,
            recursion_limit=recursion_limit,
            history=history,
            steps=["ainvoke", "extract_pending_write_tool_call"],
            execution_path="tool_call_pending",
            interrupt_type=None,
        )
        return pending_msg, True, pending_payload

    reply = _extract_reply(result)
    ended_at_ms = _now_ms()
    steps = ["ainvoke", "extract_reply"]
    metrics = build_langfuse_metrics_metadata(
        thread_id=thread_id,
        agent_type=agent_type,
        run_name=run_name,
        role=role_lower,
        dept_id=dept_id,
        status="success",
        started_at_ms=started_at_ms,
        ended_at_ms=ended_at_ms,
        recursion_limit=recursion_limit,
        execution_path="run",
        reply=reply,
        output_payload={"reply": reply},
        reasoning_steps=steps,
        interrupt_type=None,
        resume_decision=None,
        has_history=bool(history),
        history_turn_count=len(history),
        pending_tool=None,
        failed_tool=None,
        requires_human_confirmation=False,
        tool_error_count=0,
        tools_called=[],
        llm_usage={"source": "unknown"},
    )
    emit_langfuse_trace_event(
        name=run_name,
        thread_id=thread_id,
        user_id=user_id,
        agent_type=agent_type,
        run_name=run_name,
        role=role_lower,
        dept_id=dept_id,
        input_payload={"message": message},
        output_payload={"reply": reply},
        metadata={
            "fallback_mode": "direct_trace",
            "steps": steps,
            **metrics,
        },
    )
    return reply, False, None


async def resume_agent(
    agent: Any,
    thread_id: str,
    approved: bool,
    user_id: str | None = None,
    role: str = "admin",
    dept_id: str | None = None,
) -> str:
    """Resume a paused agent after user confirms or rejects a write action.

    Pass ``approved=True`` to execute the pending tool call, or
    ``approved=False`` to cancel it.  Returns the agent's final reply.
    """
    from src.core.config import get_settings

    try:
        from langgraph.types import Command
    except ImportError:  # pragma: no cover
        logger.error("langgraph.types.Command not available; cannot resume agent")
        return "Không thể tiếp tục: thiếu dependency langgraph.types.Command."

    recursion_limit = get_settings().agent_recursion_limit
    role_lower = role.lower()
    agent_type = "admin_agent"
    run_name = "admin_agent.staff.resume" if role_lower == "staff" else "admin_agent.resume"
    invoke_config = _build_invoke_config(
        thread_id,
        recursion_limit,
        run_name=run_name,
        agent_type=agent_type,
        user_id=user_id,
        role=role_lower,
        dept_id=dept_id,
        extra_metadata={"approved": approved},
    )
    decision_type = "approve" if approved else "reject"
    started_at_ms = _now_ms()

    tags = [agent_type, role_lower]
    langfuse_trace_id = build_langfuse_trace_id(thread_id)
    langfuse_client = get_langfuse_client()
    propagate_ctx = maybe_propagate_langfuse_attributes(
        user_id=user_id,
        session_id=thread_id,
        tags=tags,
    )
    observation_ctx = nullcontext()
    start_observation = (
        getattr(langfuse_client, "start_as_current_observation", None)
        if langfuse_client is not None
        else None
    )
    if callable(start_observation):
        try:
            observation_ctx = start_observation(
                as_type="agent",
                name=run_name,
                trace_context={"trace_id": langfuse_trace_id},
                input={"approved": approved},
                metadata={
                    "agent_type": agent_type,
                    "thread_id": thread_id,
                    "langfuse_trace_id": langfuse_trace_id,
                },
            )
        except Exception:
            logger.exception("Admin agent Langfuse observation init failed")
            observation_ctx = nullcontext()

    try:
        with observation_ctx as observation:
            with propagate_ctx:
                result = await agent.ainvoke(
                    Command(resume={"decisions": [{"type": decision_type}]}),
                    config=invoke_config,
                )
            if observation is not None:
                update_observation = getattr(observation, "update", None)
                if callable(update_observation):
                    update_observation(output={"reply": _extract_reply(result)})
    except Exception as exc:
        logger.exception("Agent resume error: %s", exc)
        ended_at_ms = _now_ms()
        metrics = build_langfuse_metrics_metadata(
            thread_id=thread_id,
            agent_type=agent_type,
            run_name=run_name,
            role=role_lower,
            dept_id=dept_id,
            status="error",
            started_at_ms=started_at_ms,
            ended_at_ms=ended_at_ms,
            recursion_limit=recursion_limit,
            execution_path="error",
            reply=None,
            output_payload={"error": "resume_error"},
            reasoning_steps=["resume"],
            interrupt_type=None,
            resume_decision=decision_type,
            has_history=False,
            history_turn_count=0,
            pending_tool=None,
            failed_tool=None,
            requires_human_confirmation=False,
            tool_error_count=0,
            tools_called=[],
            llm_usage={"source": "unknown"},
            error_type=exc.__class__.__name__,
        )
        emit_langfuse_trace_event(
            name=run_name,
            thread_id=thread_id,
            user_id=user_id,
            agent_type=agent_type,
            run_name=run_name,
            role=role_lower,
            dept_id=dept_id,
            input_payload={"approved": approved},
            output_payload={"error": "resume_error"},
            metadata={
                "fallback_mode": "direct_trace",
                **metrics,
            },
        )
        return "Xin lỗi, đã xảy ra lỗi khi tiếp tục thực hiện. Vui lòng thử lại sau ít phút."

    reply = _extract_reply(result)
    ended_at_ms = _now_ms()
    metrics = build_langfuse_metrics_metadata(
        thread_id=thread_id,
        agent_type=agent_type,
        run_name=run_name,
        role=role_lower,
        dept_id=dept_id,
        status="success",
        started_at_ms=started_at_ms,
        ended_at_ms=ended_at_ms,
        recursion_limit=recursion_limit,
        execution_path="resume",
        reply=reply,
        output_payload={"reply": reply},
        reasoning_steps=["resume", "extract_reply"],
        interrupt_type=None,
        resume_decision=decision_type,
        has_history=False,
        history_turn_count=0,
        pending_tool=None,
        failed_tool=None,
        requires_human_confirmation=False,
        tool_error_count=0,
        tools_called=[],
        llm_usage={"source": "unknown"},
    )
    emit_langfuse_trace_event(
        name=run_name,
        thread_id=thread_id,
        user_id=user_id,
        agent_type=agent_type,
        run_name=run_name,
        role=role_lower,
        dept_id=dept_id,
        input_payload={"approved": approved},
        output_payload={"reply": reply},
        metadata={"fallback_mode": "direct_trace", **metrics},
    )
    return reply


__all__ = ["build_agent", "run_agent", "resume_agent"]
