"""LangChain student-agent orchestrator.

Builds a LangChain v1 agent for the authenticated student.  The agent has
read-only access to the student's own documents plus a special
``request_document_submission`` tool that is intercepted by
HumanInTheLoopMiddleware before execution.  When the model calls this tool,
the graph pauses and returns the form schema to the caller, who then renders
a dynamic form in the frontend.  The student fills the form, submits it
through the existing backend HTTP API, and the caller resumes the agent
with an approval/cancel decision.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator
from contextlib import nullcontext
from typing import Any

from src.agents.langfuse_tracing import (
    build_langfuse_metrics_metadata,
    build_langfuse_trace_id,
    build_traced_invoke_config,
    emit_langfuse_trace_event,
    get_langfuse_client,
    maybe_propagate_langfuse_attributes,
)
from src.core.config import get_settings
from src.core.retry import is_transient_error

logger = logging.getLogger(__name__)

_READ_ONLY_TOOL_NAMES = frozenset(
    {
        "get_my_documents",
        "get_my_document_detail",
        "get_document_types",
        "get_document_type_process",
        "get_document_type_process_by_name",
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


def _tool_call_mapping(request: Any) -> dict[str, Any]:
    tool_call = getattr(request, "tool_call", None)
    return tool_call if isinstance(tool_call, dict) else {}


def _safe_tool_name(request: Any) -> str:
    tool_call = _tool_call_mapping(request)
    name = tool_call.get("name") or getattr(request, "tool_name", None)
    return str(name or "unknown")


def _safe_tool_call_id(request: Any) -> str:
    tool_call = _tool_call_mapping(request)
    return str(tool_call.get("id") or "")


def _safe_tool_input_keys(request: Any) -> list[str]:
    tool_call = _tool_call_mapping(request)
    args = tool_call.get("args") or getattr(request, "tool_input", None)
    if isinstance(args, dict):
        return sorted(str(key) for key in args.keys())
    return []


def _tool_trace_context(request: Any) -> tuple[str, str | None]:
    config = getattr(request, "config", None)
    config = config if isinstance(config, dict) else {}
    metadata = config.get("metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    configurable = config.get("configurable")
    configurable = configurable if isinstance(configurable, dict) else {}
    thread_id = str(
        configurable.get("thread_id")
        or metadata.get("session_id")
        or metadata.get("langfuse_session_id")
        or "tool-call"
    )
    user_id = metadata.get("user_id") or metadata.get("langfuse_user_id")
    return thread_id, str(user_id) if user_id else None


def _emit_tool_call_telemetry(
    *,
    request: Any,
    tool_name: str,
    started_at: float,
    status: str,
    error_type: str | None = None,
) -> None:
    thread_id, user_id = _tool_trace_context(request)
    metadata: dict[str, Any] = {
        "fallback_mode": "direct_trace",
        "status": status,
        "tool_name": tool_name,
        "latency_ms": max(0, int((time.perf_counter() - started_at) * 1000)),
        "input_keys": _safe_tool_input_keys(request),
    }
    if error_type:
        metadata["error_type"] = error_type
    try:
        emit_langfuse_trace_event(
            name="student_agent.tool_call",
            thread_id=thread_id,
            user_id=user_id,
            agent_type="student_agent",
            run_name="student_agent.tool_call",
            role="student",
            input_payload={"tool_name": tool_name, "input_keys": metadata["input_keys"]},
            output_payload={"status": status},
            metadata=metadata,
        )
    except Exception:
        logger.exception("Student agent tool telemetry failed")


class _ReadOnlyToolRetryMiddleware(AgentMiddleware):
    async def awrap_tool_call(self, request: Any, handler: Any) -> Any:
        tool_name = _safe_tool_name(request)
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
                    "Retrying student read-only tool after transient error tool=%s attempt=%s error_type=%s",
                    tool_name,
                    attempt + 1,
                    exc.__class__.__name__,
                )
                await asyncio.sleep(delay)
        raise RuntimeError("unreachable student read-only tool retry state")


class _ToolErrorMiddleware(AgentMiddleware):
    async def awrap_tool_call(self, request: Any, handler: Any) -> Any:
        tool_name = _safe_tool_name(request)
        started_at = time.perf_counter()
        try:
            result = await handler(request)
        except Exception as exc:  # pragma: no cover - exercised via agent runtime
            error_type = exc.__class__.__name__
            logger.warning("Student agent tool failed: %s", error_type)
            _emit_tool_call_telemetry(
                request=request,
                tool_name=tool_name,
                started_at=started_at,
                status="error",
                error_type=error_type,
            )
            if ToolMessage is None:
                raise
            return ToolMessage(
                content=(
                    "Tool error: Khong the thuc hien cong cu nay. "
                    "Vui long kiem tra dau vao va thu lai."
                ),
                tool_call_id=_safe_tool_call_id(request),
            )
        _emit_tool_call_telemetry(
            request=request,
            tool_name=tool_name,
            started_at=started_at,
            status="success",
        )
        return result


_retry_read_only_tools: Any = None
_handle_tool_errors: Any = None
if AgentMiddleware is not None and ToolMessage is not None:
    _retry_read_only_tools = _ReadOnlyToolRetryMiddleware()
    _handle_tool_errors = _ToolErrorMiddleware()

_hitl_middleware: Any = None
if HumanInTheLoopMiddleware is not None:
    _hitl_middleware = HumanInTheLoopMiddleware(
        interrupt_on={"request_document_submission": True}
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _build_invoke_config(
    thread_id: str,
    recursion_limit: int,
    *,
    run_name: str,
    user_id: str | None,
    extra_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return build_traced_invoke_config(
        thread_id=thread_id,
        recursion_limit=recursion_limit,
        run_name=run_name,
        agent_type="student_agent",
        user_id=user_id,
        session_id=thread_id,
        extra_metadata=extra_metadata,
    )


def _find_doc_type_id(value: Any, depth: int = 0) -> str:
    if depth > 6:
        return ""

    if isinstance(value, dict):
        direct = value.get("doc_type_id")
        if direct is not None:
            return str(direct)
        for nested in value.values():
            found = _find_doc_type_id(nested, depth + 1)
            if found:
                return found
        return ""

    if isinstance(value, (list, tuple)):
        for item in value:
            found = _find_doc_type_id(item, depth + 1)
            if found:
                return found
        return ""

    if isinstance(value, str) and value.startswith("{") and value.endswith("}"):
        try:
            parsed = json.loads(value)
        except (ValueError, TypeError):
            return ""
        return _find_doc_type_id(parsed, depth + 1)

    return ""


def _extract_doc_type_id(tool_input: Any, source: Any | None = None) -> str:
    found = _find_doc_type_id(tool_input)
    if found:
        return found
    if source is not None:
        return _find_doc_type_id(source)
    return ""


def _extract_form_payload(interrupt: Any) -> dict[str, Any] | None:
    """Pull the show_form payload out of a GraphInterrupt-like payload."""
    try:
        interrupts = getattr(interrupt, "interrupts", None) or []
        if not interrupts and isinstance(interrupt, dict):
            interrupts = interrupt.get("__interrupt__") or interrupt.get("interrupts") or []
        if not interrupts:
            return None

        first = interrupts[0]
        value = getattr(first, "value", None)
        if value is None and isinstance(first, dict):
            value = first.get("value", first)
        value = value or {}
        if not isinstance(value, dict):
            return None

        tool_input = value.get("tool_input") or {}
        doc_type_id = _extract_doc_type_id(tool_input, value)

        produced = value.get("tool_output") or value.get("output")
        parsed: dict[str, Any] = {}
        if isinstance(produced, str):
            try:
                parsed = json.loads(produced)
            except (ValueError, TypeError):
                parsed = {}
        elif isinstance(produced, dict):
            parsed = produced

        if parsed and isinstance(parsed.get("action"), str):
            return parsed

        return {
            "action": "show_form",
            "doc_type_id": doc_type_id,
            "doc_type_name": "",
            "form_schema": {},
        }
    except Exception:  # pragma: no cover
        logger.exception("Failed to extract form payload from interrupt")
        return None


def _history_to_message_dicts(history: list[dict[str, Any]]) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    for turn in history:
        role = turn.get("role")
        if role in {"user", "assistant"}:
            messages.append({"role": role, "content": str(turn.get("content", ""))})
    return messages


def _message_content(message: Any) -> str:
    if isinstance(message, dict):
        content = message.get("content", "")
    else:
        content = getattr(message, "content", "")
    if isinstance(content, str):
        return content
    return str(content)


def _message_role(message: Any) -> str | None:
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


def _extract_token_text(token: Any) -> str:
    text = getattr(token, "text", None)
    if isinstance(text, str) and text:
        return text

    content_blocks = getattr(token, "content_blocks", None)
    if isinstance(content_blocks, list):
        parts = [
            str(block.get("text") or "")
            for block in content_blocks
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        if parts:
            return "".join(parts)

    content = getattr(token, "content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [
            str(block.get("text") or "")
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        return "".join(parts)
    return ""


def _stream_metadata_node(metadata: Any) -> str:
    if isinstance(metadata, dict):
        return str(metadata.get("langgraph_node") or metadata.get("node") or "").lower()
    return str(
        getattr(metadata, "langgraph_node", None)
        or getattr(metadata, "node", None)
        or ""
    ).lower()


def _should_stream_token(token: Any, metadata: Any) -> bool:
    role = _message_role(token)
    if role in {"tool", "function", "human", "user", "system"}:
        return False

    class_name = token.__class__.__name__.lower()
    if "toolmessage" in class_name:
        return False

    node_name = _stream_metadata_node(metadata)
    if node_name in {"tool", "tools"} or node_name.endswith(":tools"):
        return False

    return bool(
        role in {"assistant", "ai", "aimessage", "aimessagechunk"}
        or "aimessage" in class_name
        or "assistant" in class_name
    )


def _extract_stream_result(chunk: Any, current_result: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(chunk, dict):
        return current_result

    if "messages" in chunk or "__interrupt__" in chunk:
        return chunk

    if chunk.get("type") != "updates":
        return current_result

    data = chunk.get("data")
    if not isinstance(data, dict):
        return current_result
    if "__interrupt__" in data:
        return data

    for update in data.values():
        if isinstance(update, dict) and "messages" in update:
            current_result = update
    return current_result


def _stream_token_from_chunk(chunk: Any) -> str:
    if not isinstance(chunk, dict) or chunk.get("type") != "messages":
        return ""
    data = chunk.get("data")
    if not isinstance(data, tuple) or not data:
        return ""
    metadata = data[1] if len(data) > 1 else None
    token = data[0]
    if not _should_stream_token(token, metadata):
        return ""
    return _extract_token_text(token)


async def _agent_astream(agent: Any, payload: Any, config: dict[str, Any]) -> AsyncIterator[Any]:
    try:
        stream = agent.astream(
            payload,
            config=config,
            stream_mode=["messages", "updates"],
            version="v2",
        )
    except TypeError:
        stream = agent.astream(
            payload,
            config=config,
            stream_mode=["messages", "updates"],
        )

    async for chunk in stream:
        yield chunk


def _stream_final_event(
    reply: str | None,
    requires_form: bool,
    form_payload: dict[str, Any] | None,
) -> dict[str, Any]:
    return {
        "type": "final",
        "reply": reply,
        "requires_form": requires_form,
        "form_payload": form_payload,
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def build_agent(user_id: str) -> Any:
    """Build and return a LangChain v1 agent for the given student.

    The returned agent uses an in-process MemorySaver checkpointer so that
    HumanInTheLoopMiddleware can pause and resume across async calls.  Pass
    a consistent ``thread_id`` in the invoke config to maintain state.
    """
    from langchain.agents import create_agent

    from src.agents.memory.checkpointer import get_agent_checkpointer

    from src.agents.student_agent.prompts.system import STUDENT_SYSTEM_PROMPT
    from src.agents.student_agent.toolkit import build_toolkit
    from src.core.llm import get_llm_client

    llm = get_llm_client()
    tools = build_toolkit(user_id=user_id)
    system_text = STUDENT_SYSTEM_PROMPT.format(user_id=user_id)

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


async def run_agent_stream(
    agent: Any,
    message: str,
    thread_id: str,
    user_id: str | None = None,
    history: list[dict[str, Any]] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    from src.core.config import get_settings

    if not hasattr(agent, "astream"):
        reply, requires_form, payload = await run_agent(
            agent,
            message,
            thread_id,
            user_id=user_id,
            history=history,
        )
        yield _stream_final_event(reply, requires_form, payload)
        return

    try:
        from langgraph.errors import GraphInterrupt
    except ImportError:  # pragma: no cover
        class GraphInterrupt(Exception):  # type: ignore[no-redef]
            pass

    recursion_limit = get_settings().agent_recursion_limit
    run_name = "student_agent.run"
    history_messages = _history_to_message_dicts(history or [])
    messages = [*history_messages, {"role": "user", "content": message}]
    invoke_config = _build_invoke_config(
        thread_id,
        recursion_limit,
        run_name=run_name,
        user_id=user_id,
    )

    final_result: dict[str, Any] | None = None
    streamed_parts: list[str] = []
    try:
        async for chunk in _agent_astream(agent, {"messages": messages}, invoke_config):
            token_text = _stream_token_from_chunk(chunk)
            if token_text:
                streamed_parts.append(token_text)
                yield {"type": "token", "tokens": token_text}
            final_result = _extract_stream_result(chunk, final_result)
    except GraphInterrupt as interrupt:
        payload = _extract_form_payload(interrupt) or {
            "action": "show_form",
            "doc_type_id": "",
            "doc_type_name": "",
            "form_schema": {},
        }
        yield _stream_final_event(None, True, payload)
        return
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        logger.exception("Student agent streaming error: %s", exc)
        yield _stream_final_event(
            "Xin loi, da xay ra loi khi xu ly yeu cau cua ban. Vui long thu lai.",
            False,
            None,
        )
        return

    if final_result is None:
        final_result = {"messages": [{"role": "assistant", "content": "".join(streamed_parts)}]}

    interrupt_payload = _extract_form_payload(final_result)
    if interrupt_payload:
        action = str(interrupt_payload.get("action", ""))
        if action == "show_form":
            yield _stream_final_event(None, True, interrupt_payload)
            return
        if action == "error":
            msg = str(interrupt_payload.get("message") or "Không thể tải biểu mẫu.")
            yield _stream_final_event(msg, False, None)
            return

    reply = _extract_reply(final_result) or "".join(streamed_parts)
    yield _stream_final_event(reply, False, None)


async def run_agent(
    agent: Any,
    message: str,
    thread_id: str,
    user_id: str | None = None,
    history: list[dict[str, Any]] | None = None,
) -> tuple[str | None, bool, dict | None]:
    """Invoke *agent* with a user *message*.

    Returns ``(reply, requires_confirmation, form_payload)``.

    When ``request_document_submission`` is invoked, HumanInTheLoopMiddleware
    raises a GraphInterrupt **before** the tool is exposed to the user.  The
    agent is paused at the checkpoint identified by *thread_id*; call
    ``resume_agent`` with the same *thread_id* to approve or reject.
    """
    from src.core.config import get_settings

    try:
        from langgraph.errors import GraphInterrupt
    except ImportError:  # pragma: no cover
        class GraphInterrupt(Exception):  # type: ignore[no-redef]
            pass

    recursion_limit = get_settings().agent_recursion_limit
    run_name = "student_agent.run"
    history_messages = _history_to_message_dicts(history or [])
    messages = [*history_messages, {"role": "user", "content": message}]
    history_turn_count = len(history_messages)
    has_history = history_turn_count > 0

    invoke_config = _build_invoke_config(
        thread_id,
        recursion_limit,
        run_name=run_name,
        user_id=user_id,
    )
    started_at_ms = _now_ms()

    tags = ["student_agent"]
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
                input={"message": message},
                metadata={
                    "agent_type": "student_agent",
                    "thread_id": thread_id,
                    "langfuse_trace_id": langfuse_trace_id,
                },
            )
        except Exception:
            logger.exception("Student agent Langfuse observation init failed")
            observation_ctx = nullcontext()

    try:
        with observation_ctx as observation:
            with propagate_ctx:
                result = await agent.ainvoke(
                    {"messages": messages},
                    config=invoke_config,
                )
            if observation is not None:
                update_observation = getattr(observation, "update", None)
                if callable(update_observation):
                    update_observation(output={"reply": _extract_reply(result)})
    except GraphInterrupt as interrupt:
        payload = _extract_form_payload(interrupt) or {
            "action": "show_form",
            "doc_type_id": "",
            "doc_type_name": "",
            "form_schema": {},
        }
        ended_at_ms = _now_ms()
        steps = ["ainvoke", "graph_interrupt", "extract_form_payload"]
        metrics = build_langfuse_metrics_metadata(
            thread_id=thread_id,
            agent_type="student_agent",
            run_name=run_name,
            role="student",
            dept_id=None,
            status="requires_form",
            started_at_ms=started_at_ms,
            ended_at_ms=ended_at_ms,
            recursion_limit=recursion_limit,
            execution_path="interrupt",
            reply=None,
            output_payload={"requires_form": True, "form_payload": payload},
            reasoning_steps=steps,
            interrupt_type="graph_interrupt",
            resume_decision=None,
            has_history=has_history,
            history_turn_count=history_turn_count,
            pending_tool="request_document_submission",
            failed_tool=None,
            requires_human_confirmation=True,
            tool_error_count=0,
            tools_called=["request_document_submission"],
            llm_usage={"source": "unknown"},
        )
        safe_output_payload = {
            "requires_form": True,
            "action": "show_form",
            "doc_type_id": str(payload.get("doc_type_id") or ""),
        }
        emit_langfuse_trace_event(
            name=run_name,
            thread_id=thread_id,
            user_id=user_id,
            agent_type="student_agent",
            run_name=run_name,
            role="student",
            input_payload={"message": message},
            output_payload=safe_output_payload,
            metadata={
                "fallback_mode": "direct_trace",
                "steps": steps,
                **metrics,
            },
        )
        return None, True, payload
    except Exception as exc:
        logger.exception("Student agent execution error: %s", exc)
        ended_at_ms = _now_ms()
        metrics = build_langfuse_metrics_metadata(
            thread_id=thread_id,
            agent_type="student_agent",
            run_name=run_name,
            role="student",
            dept_id=None,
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
            has_history=has_history,
            history_turn_count=history_turn_count,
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
            agent_type="student_agent",
            run_name=run_name,
            role="student",
            input_payload={"message": message},
            output_payload={"error": "execution_error"},
            metadata={
                "fallback_mode": "direct_trace",
                **metrics,
            },
        )
        return (
            "Xin loi, da xay ra loi khi xu ly yeu cau cua ban. Vui long thu lai.",
            False,
            None,
        )

    interrupt_payload = _extract_form_payload(result)
    if interrupt_payload:
        action = str(interrupt_payload.get("action", ""))
        if action == "show_form":
            ended_at_ms = _now_ms()
            steps = ["ainvoke", "extract_form_payload"]
            safe_output_payload = {
                "requires_form": True,
                "action": "show_form",
                "doc_type_id": str(interrupt_payload.get("doc_type_id") or ""),
            }
            metrics = build_langfuse_metrics_metadata(
                thread_id=thread_id,
                agent_type="student_agent",
                run_name=run_name,
                role="student",
                dept_id=None,
                status="requires_form",
                started_at_ms=started_at_ms,
                ended_at_ms=ended_at_ms,
                recursion_limit=recursion_limit,
                execution_path="interrupt",
                reply=None,
                output_payload=safe_output_payload,
                reasoning_steps=steps,
                interrupt_type="result_interrupt",
                resume_decision=None,
                has_history=has_history,
                history_turn_count=history_turn_count,
                pending_tool="request_document_submission",
                failed_tool=None,
                requires_human_confirmation=True,
                tool_error_count=0,
                tools_called=["request_document_submission"],
                llm_usage={"source": "unknown"},
            )
            emit_langfuse_trace_event(
                name=run_name,
                thread_id=thread_id,
                user_id=user_id,
                agent_type="student_agent",
                run_name=run_name,
                role="student",
                input_payload={"message": message},
                output_payload=safe_output_payload,
                metadata={
                    "fallback_mode": "direct_trace",
                    "steps": steps,
                    **metrics,
                },
            )
            return None, True, interrupt_payload
        if action == "error":
            msg = str(interrupt_payload.get("message") or "Không thể tải biểu mẫu.")
            ended_at_ms = _now_ms()
            steps = ["ainvoke", "extract_form_payload", "map_error"]
            metrics = build_langfuse_metrics_metadata(
                thread_id=thread_id,
                agent_type="student_agent",
                run_name=run_name,
                role="student",
                dept_id=None,
                status="error",
                started_at_ms=started_at_ms,
                ended_at_ms=ended_at_ms,
                recursion_limit=recursion_limit,
                execution_path="error",
                reply=None,
                output_payload={"error": "form_unavailable"},
                reasoning_steps=steps,
                interrupt_type="result_interrupt",
                resume_decision=None,
                has_history=has_history,
                history_turn_count=history_turn_count,
                pending_tool="request_document_submission",
                failed_tool="request_document_submission",
                requires_human_confirmation=False,
                tool_error_count=1,
                tools_called=["request_document_submission"],
                llm_usage={"source": "unknown"},
                error_type="FormPayloadError",
            )
            emit_langfuse_trace_event(
                name=run_name,
                thread_id=thread_id,
                user_id=user_id,
                agent_type="student_agent",
                run_name=run_name,
                role="student",
                input_payload={"message": message},
                output_payload={"error": "form_unavailable"},
                metadata={
                    "fallback_mode": "direct_trace",
                    "steps": steps,
                    **metrics,
                },
            )
            return msg, False, None

    reply = _extract_reply(result)
    ended_at_ms = _now_ms()
    steps = ["ainvoke", "extract_reply"]
    metrics = build_langfuse_metrics_metadata(
        thread_id=thread_id,
        agent_type="student_agent",
        run_name=run_name,
        role="student",
        dept_id=None,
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
        has_history=has_history,
        history_turn_count=history_turn_count,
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
        agent_type="student_agent",
        run_name=run_name,
        role="student",
        input_payload={"message": message},
        output_payload={"reply": reply},
        metadata={
            "fallback_mode": "direct_trace",
            "steps": steps,
            **metrics,
        },
    )
    return reply, False, None


async def resume_agent_stream(
    agent: Any,
    thread_id: str,
    approved: bool,
    user_id: str | None = None,
) -> AsyncIterator[dict[str, Any]]:
    from src.core.config import get_settings

    if not hasattr(agent, "astream"):
        reply = await resume_agent(agent, thread_id, approved, user_id=user_id)
        yield _stream_final_event(reply, False, None)
        return

    try:
        from langgraph.types import Command
    except ImportError:  # pragma: no cover
        logger.error("langgraph.types.Command not available; cannot resume student agent")
        yield _stream_final_event(
            "Khong the tiep tuc: thieu dependency langgraph.types.Command.",
            False,
            None,
        )
        return

    try:
        from langchain_core.messages import HumanMessage
    except ImportError:  # pragma: no cover
        HumanMessage = None  # type: ignore[assignment,misc]

    recursion_limit = get_settings().agent_recursion_limit
    invoke_config = _build_invoke_config(
        thread_id,
        recursion_limit,
        run_name="student_agent.resume",
        user_id=user_id,
        extra_metadata={"approved": approved},
    )
    follow_up_text = (
        "Sinh viên đã nộp form thành công"
        if approved
        else "Sinh viên đã hủy nộp đơn"
    )
    resume_value: Any = [HumanMessage(content=follow_up_text)] if HumanMessage is not None else follow_up_text

    final_result: dict[str, Any] | None = None
    streamed_parts: list[str] = []
    try:
        async for chunk in _agent_astream(agent, Command(resume=resume_value), invoke_config):
            token_text = _stream_token_from_chunk(chunk)
            if token_text:
                streamed_parts.append(token_text)
                yield {"type": "token", "tokens": token_text}
            final_result = _extract_stream_result(chunk, final_result)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        logger.exception("Student agent resume streaming error: %s", exc)
        yield _stream_final_event(
            "Xin loi, da xay ra loi khi tiep tuc thuc hien. Vui long thu lai.",
            False,
            None,
        )
        return

    if final_result is None:
        final_result = {"messages": [{"role": "assistant", "content": "".join(streamed_parts)}]}

    reply = _extract_reply(final_result) or "".join(streamed_parts)
    if not reply:
        reply = (
            "Đã ghi nhận việc nộp đơn. Cảm ơn bạn!"
            if approved
            else "Đã hủy thao tác nộp đơn theo yêu cầu của bạn."
        )
    yield _stream_final_event(reply, False, None)


async def resume_agent(
    agent: Any,
    thread_id: str,
    approved: bool,
    user_id: str | None = None,
) -> str:
    """Resume a paused student agent after the form is submitted or cancelled.

    Pass ``approved=True`` after the student submits the form successfully,
    or ``approved=False`` if the student cancels.  The resume value is fed
    back as a HumanMessage so the agent can produce a natural confirmation
    or cancellation reply.
    """
    from src.core.config import get_settings

    try:
        from langgraph.types import Command
    except ImportError:  # pragma: no cover
        logger.error("langgraph.types.Command not available; cannot resume student agent")
        return "Khong the tiep tuc: thieu dependency langgraph.types.Command."

    try:
        from langchain_core.messages import HumanMessage
    except ImportError:  # pragma: no cover
        HumanMessage = None  # type: ignore[assignment,misc]

    recursion_limit = get_settings().agent_recursion_limit
    run_name = "student_agent.resume"
    invoke_config = _build_invoke_config(
        thread_id,
        recursion_limit,
        run_name=run_name,
        user_id=user_id,
        extra_metadata={"approved": approved},
    )
    started_at_ms = _now_ms()

    follow_up_text = (
        "Sinh viên đã nộp form thành công"
        if approved
        else "Sinh viên đã hủy nộp đơn"
    )

    if HumanMessage is not None:
        resume_value: Any = [HumanMessage(content=follow_up_text)]
    else:  # pragma: no cover
        resume_value = follow_up_text

    tags = ["student_agent"]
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
                    "agent_type": "student_agent",
                    "thread_id": thread_id,
                    "langfuse_trace_id": langfuse_trace_id,
                },
            )
        except Exception:
            logger.exception("Student agent Langfuse observation init failed")
            observation_ctx = nullcontext()

    try:
        with observation_ctx as observation:
            with propagate_ctx:
                result = await agent.ainvoke(
                    Command(resume=resume_value),
                    config=invoke_config,
                )
            if observation is not None:
                update_observation = getattr(observation, "update", None)
                if callable(update_observation):
                    update_observation(output={"reply": _extract_reply(result)})
    except Exception as exc:
        logger.exception("Student agent resume error: %s", exc)
        ended_at_ms = _now_ms()
        metrics = build_langfuse_metrics_metadata(
            thread_id=thread_id,
            agent_type="student_agent",
            run_name=run_name,
            role="student",
            dept_id=None,
            status="error",
            started_at_ms=started_at_ms,
            ended_at_ms=ended_at_ms,
            recursion_limit=recursion_limit,
            execution_path="error",
            reply=None,
            output_payload={"error": "resume_error"},
            reasoning_steps=["resume"],
            interrupt_type=None,
            resume_decision="approve" if approved else "reject",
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
            agent_type="student_agent",
            run_name=run_name,
            role="student",
            input_payload={"approved": approved},
            output_payload={"error": "resume_error"},
            metadata={
                "fallback_mode": "direct_trace",
                **metrics,
            },
        )
        return "Xin loi, da xay ra loi khi tiep tuc thuc hien. Vui long thu lai."

    reply = _extract_reply(result)
    if reply:
        ended_at_ms = _now_ms()
        metrics = build_langfuse_metrics_metadata(
            thread_id=thread_id,
            agent_type="student_agent",
            run_name=run_name,
            role="student",
            dept_id=None,
            status="success",
            started_at_ms=started_at_ms,
            ended_at_ms=ended_at_ms,
            recursion_limit=recursion_limit,
            execution_path="resume",
            reply=reply,
            output_payload={"reply": reply},
            reasoning_steps=["resume", "extract_reply"],
            interrupt_type=None,
            resume_decision="approve" if approved else "reject",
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
            agent_type="student_agent",
            run_name=run_name,
            role="student",
            input_payload={"approved": approved},
            output_payload={"reply": reply},
            metadata={"fallback_mode": "direct_trace", **metrics},
        )
        return reply

    fallback_reply = (
        "Đã ghi nhận việc nộp đơn. Cảm ơn bạn!"
        if approved
        else "Đã hủy thao tác nộp đơn theo yêu cầu của bạn."
    )
    ended_at_ms = _now_ms()
    metrics = build_langfuse_metrics_metadata(
        thread_id=thread_id,
        agent_type="student_agent",
        run_name=run_name,
        role="student",
        dept_id=None,
        status="success",
        started_at_ms=started_at_ms,
        ended_at_ms=ended_at_ms,
        recursion_limit=recursion_limit,
        execution_path="resume",
        reply=fallback_reply,
        output_payload={"reply": fallback_reply},
        reasoning_steps=["resume", "fallback_reply"],
        interrupt_type=None,
        resume_decision="approve" if approved else "reject",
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
        agent_type="student_agent",
        run_name=run_name,
        role="student",
        input_payload={"approved": approved},
        output_payload={"reply": fallback_reply},
        metadata={
            "fallback_mode": "direct_trace",
            "reply_source": "fallback",
            **metrics,
        },
    )
    return fallback_reply


__all__ = ["build_agent", "run_agent", "run_agent_stream", "resume_agent", "resume_agent_stream"]
