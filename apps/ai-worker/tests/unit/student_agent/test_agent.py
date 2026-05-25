"""Unit tests for student agent HITL adapter behavior."""
from __future__ import annotations

from contextlib import nullcontext
from types import SimpleNamespace
from typing import Any

import pytest

from src.agents.student_agent import agent as agent_module
from src.core.config import get_settings


@pytest.mark.asyncio
async def test_run_agent_returns_form_when_graph_interrupt_raised(monkeypatch):
    """GraphInterrupt should produce requires_form response payload."""

    class FakeGraphInterrupt(Exception):
        def __init__(self):
            self.interrupts = [
                SimpleNamespace(
                    value={
                        "tool_name": "request_document_submission",
                        "tool_input": {"doc_type_id": "dt-001"},
                    }
                )
            ]

    monkeypatch.setitem(
        __import__("sys").modules,
        "langgraph.errors",
        SimpleNamespace(GraphInterrupt=FakeGraphInterrupt),
    )

    class FakeAgent:
        def __init__(self) -> None:
            self.config: dict[str, Any] | None = None

        async def ainvoke(
            self,
            payload: dict[str, Any],
            config: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            self.config = config
            raise FakeGraphInterrupt()

    fake_agent = FakeAgent()
    reply, requires_form, payload = await agent_module.run_agent(
        fake_agent,
        "Mình muốn nộp đơn xin nghỉ học",
        thread_id="sess-1",
        user_id="student-1",
    )

    stable_trace_id = agent_module.build_langfuse_trace_id("sess-1")
    assert reply is None
    assert requires_form is True
    assert payload is not None
    assert payload["action"] == "show_form"
    assert payload["doc_type_id"] == "dt-001"
    assert fake_agent.config is not None
    config_without_callbacks = {
        key: value for key, value in fake_agent.config.items() if key != "callbacks"
    }
    assert config_without_callbacks == {
        "recursion_limit": get_settings().agent_recursion_limit,
        "configurable": {"thread_id": "sess-1"},
        "run_name": "student_agent.run",
        "metadata": {
            "agent_type": "student_agent",
            "langfuse_tags": ["student_agent"],
            "langfuse_trace_id": stable_trace_id,
            "user_id": "student-1",
            "langfuse_user_id": "student-1",
            "session_id": "sess-1",
            "langfuse_session_id": "sess-1",
        },
        "tags": ["student_agent"],
    }


def test_student_invoke_config_includes_langchain_callbacks(monkeypatch):
    from src.agents import langfuse_tracing

    callback = object()
    monkeypatch.setattr(langfuse_tracing, "get_langfuse_callback_handler", lambda: callback)

    config = agent_module._build_invoke_config(
        "sess-with-callbacks",
        15,
        run_name="student_agent.run",
        user_id="student-1",
    )

    assert config["callbacks"] == [callback]
    assert config["metadata"]["agent_type"] == "student_agent"


@pytest.mark.asyncio
async def test_run_agent_returns_form_when_interrupt_in_result(monkeypatch):
    """Result with __interrupt__ should also produce requires_form payload."""

    monkeypatch.setitem(
        __import__("sys").modules,
        "langgraph.errors",
        SimpleNamespace(GraphInterrupt=Exception),
    )

    class FakeAgent:
        async def ainvoke(
            self,
            payload: dict[str, Any],
            config: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            return {
                "__interrupt__": [
                    {
                        "value": {
                            "tool_name": "request_document_submission",
                            "tool_input": {"doc_type_id": "dt-002"},
                        }
                    }
                ]
            }

    reply, requires_form, payload = await agent_module.run_agent(
        FakeAgent(),
        "Cho em nộp đơn xác nhận",
        thread_id="sess-2",
        user_id="student-2",
    )

    assert reply is None
    assert requires_form is True
    assert payload is not None
    assert payload["action"] == "show_form"
    assert payload["doc_type_id"] == "dt-002"


@pytest.mark.asyncio
async def test_run_agent_extracts_doc_type_id_from_nested_tool_args(monkeypatch):
    monkeypatch.setitem(
        __import__("sys").modules,
        "langgraph.errors",
        SimpleNamespace(GraphInterrupt=Exception),
    )

    class FakeAgent:
        async def ainvoke(
            self,
            payload: dict[str, Any],
            config: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            return {
                "__interrupt__": [
                    {
                        "value": {
                            "tool_name": "request_document_submission",
                            "tool_input": {
                                "args": {"doc_type_id": "00000000-0000-0000-0001-000000000003"}
                            },
                        }
                    }
                ]
            }

    reply, requires_form, payload = await agent_module.run_agent(
        FakeAgent(),
        "có",
        thread_id="sess-nested-1",
        user_id="student-nested-1",
    )

    assert reply is None
    assert requires_form is True
    assert payload is not None
    assert payload["action"] == "show_form"
    assert payload["doc_type_id"] == "00000000-0000-0000-0001-000000000003"


@pytest.mark.asyncio
async def test_run_agent_extracts_doc_type_id_from_interrupt_value_when_tool_input_empty(monkeypatch):
    monkeypatch.setitem(
        __import__("sys").modules,
        "langgraph.errors",
        SimpleNamespace(GraphInterrupt=Exception),
    )

    class FakeAgent:
        async def ainvoke(
            self,
            payload: dict[str, Any],
            config: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            return {
                "__interrupt__": [
                    {
                        "value": {
                            "tool_name": "request_document_submission",
                            "tool_input": {},
                            "action_request": {
                                "args": {
                                    "doc_type_id": "00000000-0000-0000-0001-000000000003"
                                }
                            },
                        }
                    }
                ]
            }

    reply, requires_form, payload = await agent_module.run_agent(
        FakeAgent(),
        "có",
        thread_id="sess-nested-2",
        user_id="student-nested-2",
    )

    assert reply is None
    assert requires_form is True
    assert payload is not None
    assert payload["action"] == "show_form"
    assert payload["doc_type_id"] == "00000000-0000-0000-0001-000000000003"


@pytest.mark.asyncio
async def test_run_agent_includes_history_messages_in_payload(monkeypatch):
    """run_agent should prepend persisted history before the new user message."""

    monkeypatch.setitem(
        __import__("sys").modules,
        "langgraph.errors",
        SimpleNamespace(GraphInterrupt=Exception),
    )

    class FakeAgent:
        def __init__(self) -> None:
            self.payload: dict[str, Any] | None = None

        async def ainvoke(
            self,
            payload: dict[str, Any],
            config: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            self.payload = payload
            return {
                "messages": [
                    *payload["messages"],
                    {"role": "assistant", "content": "Đã ghi nhớ"},
                ]
            }

    fake_agent = FakeAgent()
    reply, requires_form, payload = await agent_module.run_agent(
        fake_agent,
        "Câu hỏi mới",
        thread_id="sess-history-1",
        user_id="student-history-1",
        history=[
            {"role": "user", "content": "Tôi tên An"},
            {"role": "assistant", "content": "Chào An"},
        ],
    )

    assert reply == "Đã ghi nhớ"
    assert requires_form is False
    assert payload is None
    assert fake_agent.payload == {
        "messages": [
            {"role": "user", "content": "Tôi tên An"},
            {"role": "assistant", "content": "Chào An"},
            {"role": "user", "content": "Câu hỏi mới"},
        ]
    }


@pytest.mark.asyncio
async def test_run_agent_returns_error_message_when_interrupt_output_is_error(monkeypatch):
    """Interrupt output action=error should not force form rendering."""

    monkeypatch.setitem(
        __import__("sys").modules,
        "langgraph.errors",
        SimpleNamespace(GraphInterrupt=Exception),
    )

    class FakeAgent:
        async def ainvoke(
            self,
            payload: dict[str, Any],
            config: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            return {
                "__interrupt__": [
                    {
                        "value": {
                            "tool_name": "request_document_submission",
                            "tool_input": {"doc_type_id": "dt-003"},
                            "tool_output": '{"action":"error","message":"Không hỗ trợ e-form"}',
                        }
                    }
                ]
            }

    reply, requires_form, payload = await agent_module.run_agent(
        FakeAgent(),
        "Cho em nộp đơn",
        thread_id="sess-3",
        user_id="student-3",
    )

    assert reply == "Không hỗ trợ e-form"
    assert requires_form is False
    assert payload is None


@pytest.mark.asyncio
async def test_run_agent_stream_emits_tokens_before_final(monkeypatch):
    monkeypatch.setitem(
        __import__("sys").modules,
        "langgraph.errors",
        SimpleNamespace(GraphInterrupt=Exception),
    )

    class FakeToken:
        role = "assistant"

        def __init__(self, content: str) -> None:
            self.content = content

    class FakeAgent:
        async def astream(self, *_args: Any, **_kwargs: Any):
            yield {"type": "messages", "data": (FakeToken("Xin "), {})}
            yield {"type": "messages", "data": (FakeToken("chào"), {})}
            yield {
                "type": "updates",
                "data": {
                    "model": {
                        "messages": [
                            {"role": "assistant", "content": "Xin chào"},
                        ]
                    }
                },
            }

    events = [
        event
        async for event in agent_module.run_agent_stream(
            FakeAgent(),
            "Xin chào",
            thread_id="sess-stream-1",
            user_id="student-stream-1",
        )
    ]

    assert events == [
        {"type": "token", "tokens": "Xin "},
        {"type": "token", "tokens": "chào"},
        {
            "type": "final",
            "reply": "Xin chào",
            "requires_form": False,
            "form_payload": None,
        },
    ]


@pytest.mark.asyncio
async def test_run_agent_stream_ignores_tool_message_chunks(monkeypatch):
    monkeypatch.setitem(
        __import__("sys").modules,
        "langgraph.errors",
        SimpleNamespace(GraphInterrupt=Exception),
    )

    class FakeToolMessage:
        role = "tool"
        content = "Danh sách hồ sơ của bạn (5 hồ sơ): [Mã hồ sơ abc]"

    class FakeUnknownToolMessage:
        content = "Tool output without role"

    class FakeHumanMessage:
        role = "human"
        content = "Liệt kê hồ sơ"

    class FakeSystemMessage:
        role = "system"
        content = "System prompt"

    class FakeMetadata:
        langgraph_node = "tools"

    class FakeAssistantToken:
        role = "assistant"

        def __init__(self, content: str) -> None:
            self.content = content

    class FakeAgent:
        async def astream(self, *_args: Any, **_kwargs: Any):
            yield {
                "type": "messages",
                "data": (FakeToolMessage(), {"langgraph_node": "tools"}),
            }
            yield {
                "type": "messages",
                "data": (FakeUnknownToolMessage(), FakeMetadata()),
            }
            yield {
                "type": "messages",
                "data": (FakeHumanMessage(), {"langgraph_node": "model"}),
            }
            yield {
                "type": "messages",
                "data": (FakeSystemMessage(), {"langgraph_node": "model"}),
            }
            yield {
                "type": "messages",
                "data": (FakeAssistantToken("Dưới đây "), {"langgraph_node": "model"}),
            }
            yield {
                "type": "messages",
                "data": (
                    FakeAssistantToken("là danh sách."),
                    {"langgraph_node": "model"},
                ),
            }
            yield {
                "type": "updates",
                "data": {
                    "model": {
                        "messages": [
                            {"role": "assistant", "content": "Dưới đây là danh sách."},
                        ]
                    }
                },
            }

    events = [
        event
        async for event in agent_module.run_agent_stream(
            FakeAgent(),
            "Liệt kê hồ sơ",
            thread_id="sess-stream-tools",
            user_id="student-stream-tools",
        )
    ]

    assert events == [
        {"type": "token", "tokens": "Dưới đây "},
        {"type": "token", "tokens": "là danh sách."},
        {
            "type": "final",
            "reply": "Dưới đây là danh sách.",
            "requires_form": False,
            "form_payload": None,
        },
    ]


@pytest.mark.asyncio
async def test_run_agent_stream_returns_form_interrupt(monkeypatch):
    monkeypatch.setitem(
        __import__("sys").modules,
        "langgraph.errors",
        SimpleNamespace(GraphInterrupt=Exception),
    )

    class FakeAgent:
        async def astream(self, *_args: Any, **_kwargs: Any):
            yield {
                "type": "updates",
                "data": {
                    "__interrupt__": [
                        {
                            "value": {
                                "tool_name": "request_document_submission",
                                "tool_input": {"doc_type_id": "dt-stream-1"},
                            }
                        }
                    ]
                },
            }

    events = [
        event
        async for event in agent_module.run_agent_stream(
            FakeAgent(),
            "Nộp đơn",
            thread_id="sess-stream-2",
            user_id="student-stream-2",
        )
    ]

    assert events == [
        {
            "type": "final",
            "reply": None,
            "requires_form": True,
            "form_payload": {
                "action": "show_form",
                "doc_type_id": "dt-stream-1",
                "doc_type_name": "",
                "form_schema": {},
            },
        }
    ]


@pytest.mark.asyncio
async def test_student_read_only_tool_retry_middleware_retries_transient_error(monkeypatch) -> None:
    calls = 0
    sleeps: list[float] = []
    middleware = agent_module._ReadOnlyToolRetryMiddleware()
    request = SimpleNamespace(tool_call={"name": "get_my_documents", "id": "tool-1"})

    monkeypatch.setattr(
        agent_module,
        "get_settings",
        lambda: SimpleNamespace(
            chat_tool_max_retries=1,
            chat_tool_retry_backoff_seconds=0.2,
            chat_tool_timeout_seconds=10.0,
        ),
        raising=False,
    )

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)

    async def handler(_request: Any) -> str:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise TimeoutError("temporary timeout")
        return "ok"

    monkeypatch.setattr(agent_module.asyncio, "sleep", fake_sleep)

    result = await middleware.awrap_tool_call(request, handler)

    assert result == "ok"
    assert calls == 2
    assert sleeps == [0.2]


@pytest.mark.asyncio
async def test_student_read_only_tool_retry_middleware_retries_tool_timeout(monkeypatch) -> None:
    calls = 0
    sleeps: list[float] = []
    middleware = agent_module._ReadOnlyToolRetryMiddleware()
    request = SimpleNamespace(tool_call={"name": "get_my_documents", "id": "tool-timeout"})

    monkeypatch.setattr(
        agent_module,
        "get_settings",
        lambda: SimpleNamespace(
            chat_tool_max_retries=1,
            chat_tool_retry_backoff_seconds=0.2,
            chat_tool_timeout_seconds=0.001,
        ),
        raising=False,
    )

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)

    async def handler(_request: Any) -> str:
        nonlocal calls
        calls += 1
        await agent_module.asyncio.Event().wait()
        return "late"

    monkeypatch.setattr(agent_module.asyncio, "sleep", fake_sleep)

    with pytest.raises(TimeoutError):
        await middleware.awrap_tool_call(request, handler)

    assert calls == 2
    assert sleeps == [0.2]


@pytest.mark.asyncio
async def test_student_submission_tool_retry_middleware_does_not_retry_mutation(monkeypatch) -> None:
    calls = 0
    middleware = agent_module._ReadOnlyToolRetryMiddleware()
    request = SimpleNamespace(tool_call={"name": "request_document_submission", "id": "tool-2"})

    monkeypatch.setattr(
        agent_module,
        "get_settings",
        lambda: SimpleNamespace(
            chat_tool_max_retries=1,
            chat_tool_retry_backoff_seconds=0.2,
            chat_tool_timeout_seconds=10.0,
        ),
        raising=False,
    )

    async def handler(_request: Any) -> str:
        nonlocal calls
        calls += 1
        raise TimeoutError("temporary timeout")

    with pytest.raises(TimeoutError):
        await middleware.awrap_tool_call(request, handler)

    assert calls == 1


@pytest.mark.asyncio
async def test_student_read_only_tool_retry_middleware_does_not_retry_permanent_error(monkeypatch) -> None:
    calls = 0
    middleware = agent_module._ReadOnlyToolRetryMiddleware()
    request = SimpleNamespace(tool_call={"name": "get_my_documents", "id": "tool-3"})

    monkeypatch.setattr(
        agent_module,
        "get_settings",
        lambda: SimpleNamespace(
            chat_tool_max_retries=1,
            chat_tool_retry_backoff_seconds=0.2,
            chat_tool_timeout_seconds=10.0,
        ),
        raising=False,
    )

    async def handler(_request: Any) -> str:
        nonlocal calls
        calls += 1
        raise ValueError("invalid input")

    with pytest.raises(ValueError):
        await middleware.awrap_tool_call(request, handler)

    assert calls == 1


@pytest.mark.asyncio
async def test_resume_agent_stream_emits_tokens_before_final(monkeypatch):
    class FakeCommand:
        def __init__(self, resume: Any):
            self.resume = resume

    monkeypatch.setitem(
        __import__("sys").modules,
        "langgraph.types",
        SimpleNamespace(Command=FakeCommand),
    )

    class FakeToken:
        role = "assistant"

        def __init__(self, content: str) -> None:
            self.content = content

    class FakeAgent:
        async def astream(self, *_args: Any, **_kwargs: Any):
            yield {"type": "messages", "data": (FakeToken("Đã "), {})}
            yield {"type": "messages", "data": (FakeToken("nhận"), {})}
            yield {
                "type": "updates",
                "data": {
                    "model": {
                        "messages": [
                            {"role": "assistant", "content": "Đã nhận"},
                        ]
                    }
                },
            }

    events = [
        event
        async for event in agent_module.resume_agent_stream(
            FakeAgent(),
            thread_id="sess-resume-stream-1",
            approved=True,
            user_id="student-resume-stream-1",
        )
    ]

    assert events == [
        {"type": "token", "tokens": "Đã "},
        {"type": "token", "tokens": "nhận"},
        {
            "type": "final",
            "reply": "Đã nhận",
            "requires_form": False,
            "form_payload": None,
        },
    ]


@pytest.mark.asyncio
async def test_resume_agent_uses_student_resume_trace_config(monkeypatch):
    """resume_agent should include student trace run_name/metadata/tags."""

    class FakeCommand:
        def __init__(self, resume: Any):
            self.resume = resume

    class FakeAgent:
        def __init__(self) -> None:
            self.config: dict[str, Any] | None = None

        async def ainvoke(self, command: Any, config: dict[str, Any] | None = None) -> dict[str, Any]:
            self.config = config
            return {"messages": [{"role": "assistant", "content": "Đã xử lý"}]}

    monkeypatch.setitem(
        __import__("sys").modules,
        "langgraph.types",
        SimpleNamespace(Command=FakeCommand),
    )

    fake_agent = FakeAgent()
    reply = await agent_module.resume_agent(
        fake_agent,
        thread_id="sess-4",
        approved=True,
        user_id="student-4",
    )

    stable_trace_id = agent_module.build_langfuse_trace_id("sess-4")
    assert reply == "Đã xử lý"
    assert fake_agent.config is not None
    config_without_callbacks = {
        key: value for key, value in fake_agent.config.items() if key != "callbacks"
    }
    assert config_without_callbacks == {
        "recursion_limit": get_settings().agent_recursion_limit,
        "configurable": {"thread_id": "sess-4"},
        "run_name": "student_agent.resume",
        "metadata": {
            "agent_type": "student_agent",
            "langfuse_tags": ["student_agent"],
            "langfuse_trace_id": stable_trace_id,
            "user_id": "student-4",
            "langfuse_user_id": "student-4",
            "session_id": "sess-4",
            "langfuse_session_id": "sess-4",
            "approved": True,
        },
        "tags": ["student_agent"],
    }


@pytest.mark.asyncio
async def test_tool_middleware_emits_safe_success_telemetry(monkeypatch):
    emitted: list[dict[str, Any]] = []

    def _capture_emit(**kwargs: Any) -> None:
        emitted.append(kwargs)

    monkeypatch.setattr(agent_module, "emit_langfuse_trace_event", _capture_emit)
    middleware = agent_module._ToolErrorMiddleware()
    request = SimpleNamespace(
        tool_call={
            "id": "tool-call-1",
            "name": "get_my_document_detail",
            "args": {"document_id": "doc-1", "user_id": "student-1"},
        },
        config={
            "configurable": {"thread_id": "student:student-1:session-1"},
            "metadata": {"user_id": "student-1"},
        },
    )

    async def handler(_request: Any) -> str:
        return "raw tool result with sensitive data"

    result = await middleware.awrap_tool_call(request, handler)

    assert result == "raw tool result with sensitive data"
    assert emitted[0]["name"] == "student_agent.tool_call"
    assert emitted[0]["input_payload"] == {
        "tool_name": "get_my_document_detail",
        "input_keys": ["document_id", "user_id"],
    }
    assert emitted[0]["output_payload"] == {"status": "success"}
    assert emitted[0]["metadata"]["status"] == "success"
    assert "doc-1" not in str(emitted[0])
    assert "raw tool result" not in str(emitted[0])


@pytest.mark.asyncio
async def test_tool_middleware_emits_safe_error_telemetry(monkeypatch):
    emitted: list[dict[str, Any]] = []

    class FakeToolMessage:
        def __init__(self, content: str, tool_call_id: str) -> None:
            self.content = content
            self.tool_call_id = tool_call_id

    def _capture_emit(**kwargs: Any) -> None:
        emitted.append(kwargs)

    monkeypatch.setattr(agent_module, "emit_langfuse_trace_event", _capture_emit)
    monkeypatch.setattr(agent_module, "ToolMessage", FakeToolMessage)
    middleware = agent_module._ToolErrorMiddleware()
    request = SimpleNamespace(
        tool_call={
            "id": "tool-call-2",
            "name": "get_my_document_detail",
            "args": {"document_id": "doc-secret"},
        },
        config={"metadata": {"session_id": "session-2", "user_id": "student-2"}},
    )

    async def handler(_request: Any) -> str:
        raise ValueError("database leaked sensitive detail")

    result = await middleware.awrap_tool_call(request, handler)

    assert isinstance(result, FakeToolMessage)
    assert result.tool_call_id == "tool-call-2"
    assert "Khong the thuc hien cong cu nay" in result.content
    assert emitted[0]["output_payload"] == {"status": "error"}
    assert emitted[0]["metadata"]["error_type"] == "ValueError"
    assert "doc-secret" not in str(emitted[0])
    assert "database leaked" not in str(emitted[0])


@pytest.mark.asyncio
async def test_run_agent_emits_step_level_trace_metadata_for_success_path(monkeypatch):
    """RED: trace metadata should include step-level execution breadcrumbs."""

    monkeypatch.setitem(
        __import__("sys").modules,
        "langgraph.errors",
        SimpleNamespace(GraphInterrupt=Exception),
    )

    emitted: list[dict[str, Any]] = []

    def _capture_emit(**kwargs: Any) -> None:
        emitted.append(kwargs)

    monkeypatch.setattr(agent_module, "emit_langfuse_trace_event", _capture_emit)

    class FakeAgent:
        async def ainvoke(
            self,
            payload: dict[str, Any],
            config: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            return {
                "messages": [
                    *payload["messages"],
                    {"role": "assistant", "content": "Đã hoàn tất"},
                ]
            }

    reply, requires_form, payload = await agent_module.run_agent(
        FakeAgent(),
        "Kiểm tra trạng thái",
        thread_id="sess-steps-1",
        user_id="student-steps-1",
    )

    assert reply == "Đã hoàn tất"
    assert requires_form is False
    assert payload is None
    assert emitted
    metadata = emitted[-1]["metadata"]
    assert "steps" in metadata
    assert metadata["steps"] == ["ainvoke", "extract_reply"]
    assert metadata["status"] == "success"
    assert metadata["execution"]["path"] == "run"
    assert metadata["reasoning"]["step_count"] == 2
    assert metadata["quality"]["output_type"] == "reply"


@pytest.mark.asyncio
async def test_run_agent_emits_step_level_trace_metadata_for_interrupt_path(monkeypatch):
    """RED: interrupt path should include step-level execution breadcrumbs."""

    class FakeGraphInterrupt(Exception):
        def __init__(self):
            self.interrupts = [
                SimpleNamespace(
                    value={
                        "tool_name": "request_document_submission",
                        "tool_input": {"doc_type_id": "dt-steps-1"},
                    }
                )
            ]

    monkeypatch.setitem(
        __import__("sys").modules,
        "langgraph.errors",
        SimpleNamespace(GraphInterrupt=FakeGraphInterrupt),
    )

    emitted: list[dict[str, Any]] = []

    def _capture_emit(**kwargs: Any) -> None:
        emitted.append(kwargs)

    monkeypatch.setattr(agent_module, "emit_langfuse_trace_event", _capture_emit)

    class FakeAgent:
        async def ainvoke(
            self,
            payload: dict[str, Any],
            config: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            raise FakeGraphInterrupt()

    reply, requires_form, payload = await agent_module.run_agent(
        FakeAgent(),
        "Nộp đơn",
        thread_id="sess-steps-2",
        user_id="student-steps-2",
    )

    assert reply is None
    assert requires_form is True
    assert payload is not None
    assert emitted
    metadata = emitted[-1]["metadata"]
    assert "steps" in metadata
    assert metadata["steps"] == ["ainvoke", "graph_interrupt", "extract_form_payload"]
    assert metadata["status"] == "requires_form"
    assert metadata["execution"]["path"] == "interrupt"
    assert metadata["quality"]["output_type"] == "form"


@pytest.mark.asyncio
async def test_run_agent_uses_langfuse_observation_when_available(monkeypatch):
    monkeypatch.setitem(
        __import__("sys").modules,
        "langgraph.errors",
        SimpleNamespace(GraphInterrupt=Exception),
    )

    observed: list[dict[str, Any]] = []

    class _Obs:
        def __enter__(self) -> "_Obs":
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def update(self, **_kwargs: Any) -> None:
            return None

    class _Client:
        def start_as_current_observation(self, **kwargs: Any) -> _Obs:
            observed.append(kwargs)
            return _Obs()

    monkeypatch.setattr(agent_module, "get_langfuse_client", lambda: _Client())
    monkeypatch.setattr(
        agent_module,
        "maybe_propagate_langfuse_attributes",
        lambda **_kwargs: nullcontext(),
    )

    class FakeAgent:
        async def ainvoke(self, payload: dict[str, Any], config: dict[str, Any] | None = None) -> dict[str, Any]:
            return {"messages": [*payload["messages"], {"role": "assistant", "content": "OK"}]}

    reply, requires_form, payload = await agent_module.run_agent(
        FakeAgent(),
        "Xin chào",
        thread_id="sess-observe-1",
        user_id="student-observe-1",
    )

    assert reply == "OK"
    assert requires_form is False
    assert payload is None
    assert observed
    assert observed[0]["name"] == "student_agent.run"


@pytest.mark.asyncio
async def test_run_agent_observation_init_failure_degrades_gracefully(monkeypatch):
    monkeypatch.setitem(
        __import__("sys").modules,
        "langgraph.errors",
        SimpleNamespace(GraphInterrupt=Exception),
    )

    class _Client:
        def start_as_current_observation(self, **_kwargs: Any) -> object:
            raise RuntimeError("obs init failed")

    monkeypatch.setattr(agent_module, "get_langfuse_client", lambda: _Client())

    class FakeAgent:
        async def ainvoke(self, payload: dict[str, Any], config: dict[str, Any] | None = None) -> dict[str, Any]:
            return {"messages": [*payload["messages"], {"role": "assistant", "content": "OK"}]}

    reply, requires_form, payload = await agent_module.run_agent(
        FakeAgent(),
        "Xin chào",
        thread_id="sess-observe-2",
        user_id="student-observe-2",
    )

    assert reply == "OK"
    assert requires_form is False
    assert payload is None
