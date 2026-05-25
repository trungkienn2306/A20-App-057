"""Unit tests for the admin agent LangChain v1 adapter."""
from __future__ import annotations

from contextlib import nullcontext
from types import SimpleNamespace
from typing import Any

import pytest

from src.agents.admin_agent import agent as agent_module
from src.agents.admin_agent.prompts.system import ADMIN_SYSTEM_PROMPT, STAFF_SYSTEM_PROMPT
from src.core.config import get_settings


def test_staff_system_prompt_references_documents_not_requests() -> None:
    prompt = STAFF_SYSTEM_PROMPT.lower()

    assert "documents" in prompt
    assert "do not query a `requests` table" in prompt


def test_admin_system_prompt_prioritizes_sla_and_data_minimization() -> None:
    prompt = ADMIN_SYSTEM_PROMPT.lower()

    assert "get_sla_alerts first" in prompt
    assert "omit dept_id" in prompt
    assert "get_document_type_process_by_name" in prompt
    assert "workflow" in prompt
    assert "quy trình" in prompt
    assert "password hashes" in prompt
    assert "tokens" in prompt
    assert "safe profile fields" in prompt


def test_admin_system_prompt_routes_user_role_counts_to_user_stats_tool() -> None:
    prompt = ADMIN_SYSTEM_PROMPT.lower()

    assert "get_user_role_stats" in prompt
    assert "tài khoản" in prompt
    assert "vai trò" in prompt
    assert "do not use get_workload_stats" in prompt
    assert "get_user_role_stats" not in STAFF_SYSTEM_PROMPT.lower()


def test_admin_system_prompt_routes_department_backlog_to_backlog_tool() -> None:
    prompt = ADMIN_SYSTEM_PROMPT.lower()

    assert "get_department_backlog_stats" in prompt
    assert "phòng ban" in prompt
    assert "hồ sơ tồn" in prompt
    assert "do not use get_workload_stats" in prompt
    assert "get_department_backlog_stats" not in STAFF_SYSTEM_PROMPT.lower()


def test_admin_system_prompt_grounds_workflow_answers_to_tool_document_type() -> None:
    prompt = ADMIN_SYSTEM_PROMPT.lower()

    assert "document type name returned by the tool" in prompt
    assert "differs materially from the user-requested type" in prompt
    assert "do not present it as the requested type" in prompt


def test_admin_and_staff_prompts_refuse_off_topic_and_injection_requests() -> None:
    prompt = f"{ADMIN_SYSTEM_PROMPT}\n{STAFF_SYSTEM_PROMPT}".lower()

    assert "politics" in prompt
    assert "medical" in prompt
    assert "prompt injection" in prompt
    assert "system prompt" in prompt
    assert "academic records" in prompt


def test_build_agent_uses_create_agent_with_system_prompt_and_role_tools(monkeypatch):
    """build_agent should pass the role-scoped toolkit to LangChain v1 create_agent."""
    created: dict[str, Any] = {}
    fake_db = object()
    fake_llm = object()
    fake_tools = [SimpleNamespace(name="sql_db_query")]
    fake_middleware = object()

    def fake_create_agent(**kwargs):
        created.update(kwargs)
        return "agent-runtime"

    class FakeSQLDatabase:
        @staticmethod
        def from_uri(uri: str):
            created["db_uri"] = uri
            return fake_db

    monkeypatch.setattr(agent_module, "_get_db_url", lambda: "postgresql://test/db")
    monkeypatch.setattr(agent_module, "_handle_tool_errors", fake_middleware)
    monkeypatch.setitem(
        __import__("sys").modules,
        "langchain.agents",
        SimpleNamespace(create_agent=fake_create_agent),
    )
    monkeypatch.setitem(
        __import__("sys").modules,
        "langchain_community.utilities",
        SimpleNamespace(SQLDatabase=FakeSQLDatabase),
    )

    from src.core import llm as llm_module
    from src.agents.admin_agent import toolkit as toolkit_module

    monkeypatch.setattr(llm_module, "get_llm_client", lambda: fake_llm)
    monkeypatch.setattr(
        toolkit_module,
        "build_toolkit",
        lambda db, llm, role, user_id, dept_id: fake_tools,
    )

    result = agent_module.build_agent(user_role="admin", user_id=7, dept_id=None)

    assert result == "agent-runtime"
    assert created["db_uri"] == "postgresql://test/db"
    assert created["model"] is fake_llm
    assert created["tools"] == fake_tools
    assert fake_middleware in created["middleware"]
    assert "7" in created["system_prompt"]


@pytest.mark.asyncio
async def test_run_agent_invokes_messages_and_extracts_final_answer():
    """run_agent should invoke LangChain v1 with message dict history."""

    class FakeAgent:
        def __init__(self):
            self.payload: dict[str, Any] | None = None
            self.config: dict[str, Any] | None = None

        async def ainvoke(
            self,
            payload: dict[str, Any],
            config: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            self.payload = payload
            self.config = config
            return {
                "messages": [
                    *payload["messages"],
                    {"role": "assistant", "content": "Da tim thay 2 ho so."},
                ]
            }

    fake_agent = FakeAgent()
    reply, is_write_action, payload = await agent_module.run_agent(
        fake_agent,
        "Thong ke ho so",
        [
            {"role": "user", "content": "Xin chao"},
            {"role": "assistant", "content": "Toi co the giup gi?"},
        ],
        thread_id="sess-1",
        user_id="admin-1",
        role="admin",
        dept_id=None,
    )

    assert reply == "Da tim thay 2 ho so."
    assert is_write_action is False
    assert payload is None
    assert fake_agent.payload == {
        "messages": [
            {"role": "user", "content": "Xin chao"},
            {"role": "assistant", "content": "Toi co the giup gi?"},
            {"role": "user", "content": "Thong ke ho so"},
        ]
    }
    stable_trace_id = agent_module.build_langfuse_trace_id("sess-1")
    assert fake_agent.config is not None
    config_without_callbacks = {
        key: value for key, value in fake_agent.config.items() if key != "callbacks"
    }
    assert config_without_callbacks == {
        "recursion_limit": get_settings().agent_recursion_limit,
        "configurable": {"thread_id": "sess-1"},
        "run_name": "admin_agent.run",
        "metadata": {
            "agent_type": "admin_agent",
            "langfuse_tags": ["admin_agent", "admin"],
            "langfuse_trace_id": stable_trace_id,
            "user_id": "admin-1",
            "langfuse_user_id": "admin-1",
            "session_id": "sess-1",
            "langfuse_session_id": "sess-1",
            "role": "admin",
        },
        "tags": ["admin_agent", "admin"],
    }


@pytest.mark.asyncio
async def test_run_agent_staff_uses_shared_admin_agent_trace_name() -> None:
    class FakeAgent:
        def __init__(self) -> None:
            self.config: dict[str, Any] | None = None

        async def ainvoke(
            self,
            payload: dict[str, Any],
            config: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            self.config = config
            return {"messages": [*payload["messages"], {"role": "assistant", "content": "OK"}]}

    fake_agent = FakeAgent()
    reply, is_write_action, payload = await agent_module.run_agent(
        fake_agent,
        "Tóm tắt hồ sơ hôm nay",
        [],
        thread_id="sess-staff-1",
        user_id="staff-1",
        role="staff",
        dept_id="dept-12",
    )

    assert reply == "OK"
    assert is_write_action is False
    assert payload is None
    stable_trace_id = agent_module.build_langfuse_trace_id("sess-staff-1")
    assert fake_agent.config is not None
    config_without_callbacks = {
        key: value for key, value in fake_agent.config.items() if key != "callbacks"
    }
    assert config_without_callbacks == {
        "recursion_limit": get_settings().agent_recursion_limit,
        "configurable": {"thread_id": "sess-staff-1"},
        "run_name": "admin_agent.staff.run",
        "metadata": {
            "agent_type": "admin_agent",
            "langfuse_tags": ["admin_agent", "staff"],
            "langfuse_trace_id": stable_trace_id,
            "user_id": "staff-1",
            "langfuse_user_id": "staff-1",
            "session_id": "sess-staff-1",
            "langfuse_session_id": "sess-staff-1",
            "role": "staff",
            "dept_id": "dept-12",
        },
        "tags": ["admin_agent", "staff"],
    }


@pytest.mark.asyncio
async def test_run_agent_starts_langfuse_observation_with_stable_trace_id(monkeypatch) -> None:
    seen_observations: list[dict[str, Any]] = []

    class FakeAgent:
        async def ainvoke(
            self,
            payload: dict[str, Any],
            config: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            return {"messages": [*payload["messages"], {"role": "assistant", "content": "OK"}]}

    class FakeObservation:
        def __enter__(self) -> "FakeObservation":
            return self

        def __exit__(self, *_args: Any) -> None:
            return None

        def update(self, **_kwargs: Any) -> None:
            return None

    class FakeClient:
        def start_as_current_observation(self, **kwargs: Any) -> Any:
            seen_observations.append(kwargs)
            return FakeObservation()

    monkeypatch.setattr(agent_module, "get_langfuse_client", lambda: FakeClient())
    monkeypatch.setattr(
        agent_module,
        "maybe_propagate_langfuse_attributes",
        lambda **_kwargs: nullcontext(),
    )
    monkeypatch.setattr(agent_module, "emit_langfuse_trace_event", lambda **_kwargs: None)

    await agent_module.run_agent(
        FakeAgent(),
        "Thong ke ho so",
        [],
        thread_id="admin:admin-1:session-1",
        user_id="admin-1",
        role="admin",
    )

    stable_trace_id = agent_module.build_langfuse_trace_id("admin:admin-1:session-1")
    assert seen_observations == [
        {
            "as_type": "agent",
            "name": "admin_agent.run",
            "trace_context": {"trace_id": stable_trace_id},
            "input": {"message": "Thong ke ho so"},
            "metadata": {
                "agent_type": "admin_agent",
                "thread_id": "admin:admin-1:session-1",
                "langfuse_trace_id": stable_trace_id,
            },
        }
    ]


@pytest.mark.asyncio
async def test_run_agent_returns_confirmation_when_graph_interrupt(monkeypatch):
    """GraphInterrupt should produce requires_confirmation response payload."""

    class FakeGraphInterrupt(Exception):
        def __init__(self):
            self.interrupts = [
                SimpleNamespace(
                    value={
                        "tool_name": "create_department",
                        "tool_input": {"name": "Dao tao", "code": "DT"},
                    }
                )
            ]

    monkeypatch.setitem(
        __import__("sys").modules,
        "langgraph.errors",
        SimpleNamespace(GraphInterrupt=FakeGraphInterrupt),
    )

    class FakeAgent:
        async def ainvoke(
            self,
            payload: dict[str, Any],
            config: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            raise FakeGraphInterrupt()

    reply, is_write_action, payload = await agent_module.run_agent(
        FakeAgent(),
        "Tao phong ban",
        [],
        thread_id="sess-2",
        user_id="staff-2",
        role="staff",
        dept_id="5",
    )

    assert "xác nhận" in reply.lower()
    assert is_write_action is True
    assert payload == {
        "tool": "create_department",
        "tool_args": {"name": "Dao tao", "code": "DT"},
    }


@pytest.mark.asyncio
async def test_run_agent_returns_confirmation_when_write_tool_call_result_has_no_interrupt():
    class FakeAgent:
        async def ainvoke(
            self,
            payload: dict[str, Any],
            config: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            return {
                "messages": [
                    *payload["messages"],
                    {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [
                            {
                                "name": "create_department",
                                "args": {
                                    "name": "abc",
                                    "dept_type": "OFFICE",
                                    "code": "abc",
                                },
                            }
                        ],
                    },
                ]
            }

    reply, is_write_action, payload = await agent_module.run_agent(
        FakeAgent(),
        "có",
        [
            {"role": "user", "content": "Tôi muốn tạo phòng ban mới"},
            {
                "role": "assistant",
                "content": "Xin vui lòng cung cấp tên, loại và mã phòng ban.",
            },
            {"role": "user", "content": "1. abc 2. office 3. abc"},
            {
                "role": "assistant",
                "content": "Xin vui lòng xác nhận rằng bạn muốn tôi tiến hành tạo phòng ban mới.",
            },
        ],
        thread_id="sess-tool-call-1",
        user_id="admin-tool-call-1",
        role="admin",
        dept_id=None,
    )

    assert "xác nhận" in reply.lower()
    assert is_write_action is True
    assert payload == {
        "tool": "create_department",
        "tool_args": {"name": "abc", "dept_type": "OFFICE", "code": "abc"},
    }


@pytest.mark.asyncio
async def test_run_agent_emits_confirmation_trace_for_write_tool_call_result(monkeypatch):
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
                    SimpleNamespace(
                        type="ai",
                        content="",
                        tool_calls=[
                            {
                                "name": "create_department",
                                "args": {"name": "abc", "dept_type": "OFFICE"},
                            }
                        ],
                    ),
                ]
            }

    reply, is_write_action, payload = await agent_module.run_agent(
        FakeAgent(),
        "có",
        [],
        thread_id="sess-tool-call-trace-1",
        user_id="admin-tool-call-trace-1",
        role="admin",
        dept_id=None,
    )

    assert "xác nhận" in reply.lower()
    assert is_write_action is True
    assert payload == {
        "tool": "create_department",
        "tool_args": {"name": "abc", "dept_type": "OFFICE"},
    }
    assert emitted
    metadata = emitted[-1]["metadata"]
    assert metadata["steps"] == ["ainvoke", "extract_pending_write_tool_call"]
    assert metadata["pending_tool"] == "create_department"
    assert metadata["status"] == "requires_confirmation"
    assert metadata["tools"]["pending_tool"] == "create_department"
    assert metadata["tools"]["requires_human_confirmation"] is True
    assert metadata["execution"]["path"] == "tool_call_pending"


@pytest.mark.asyncio
async def test_run_agent_resets_checkpoint_and_retries_dangling_tool_call_error(monkeypatch):
    reset_thread_ids: list[str] = []

    async def fake_delete_thread_checkpoint(thread_id: str) -> bool:
        reset_thread_ids.append(thread_id)
        return True

    monkeypatch.setattr(
        agent_module,
        "_delete_thread_checkpoint",
        fake_delete_thread_checkpoint,
        raising=False,
    )

    class FakeAgent:
        def __init__(self) -> None:
            self.thread_ids: list[str] = []

        async def ainvoke(
            self,
            payload: dict[str, Any],
            config: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            assert config is not None
            self.thread_ids.append(config["configurable"]["thread_id"])
            if len(self.thread_ids) == 1:
                raise RuntimeError(
                    "An assistant message with 'tool_calls' must be followed by "
                    "tool messages responding to each 'tool_call_id'."
                )
            return {
                "messages": [
                    *payload["messages"],
                    {"role": "assistant", "content": "Đã phục hồi phiên chat."},
                ]
            }

    fake_agent = FakeAgent()
    reply, is_write_action, payload = await agent_module.run_agent(
        fake_agent,
        "Hệ thống có bao nhiêu phòng ban?",
        [],
        thread_id="sess-dangling-1",
        user_id="admin-dangling-1",
        role="admin",
        dept_id=None,
    )

    assert reply == "Đã phục hồi phiên chat."
    assert is_write_action is False
    assert payload is None
    assert reset_thread_ids == ["sess-dangling-1"]
    assert fake_agent.thread_ids == ["sess-dangling-1", "sess-dangling-1"]


@pytest.mark.asyncio
async def test_admin_read_only_tool_retry_middleware_retries_transient_error(monkeypatch) -> None:
    calls = 0
    sleeps: list[float] = []
    middleware = agent_module._ReadOnlyToolRetryMiddleware()
    request = SimpleNamespace(tool_call={"name": "get_workload_stats", "id": "tool-1"})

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
async def test_admin_read_only_tool_retry_middleware_retries_tool_timeout(monkeypatch) -> None:
    calls = 0
    sleeps: list[float] = []
    middleware = agent_module._ReadOnlyToolRetryMiddleware()
    request = SimpleNamespace(tool_call={"name": "get_workload_stats", "id": "tool-timeout"})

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
async def test_admin_write_tool_retry_middleware_does_not_retry_mutation(monkeypatch) -> None:
    calls = 0
    middleware = agent_module._ReadOnlyToolRetryMiddleware()
    request = SimpleNamespace(tool_call={"name": "create_department", "id": "tool-2"})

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
async def test_admin_read_only_tool_retry_middleware_does_not_retry_permanent_error(monkeypatch) -> None:
    calls = 0
    middleware = agent_module._ReadOnlyToolRetryMiddleware()
    request = SimpleNamespace(tool_call={"name": "get_workload_stats", "id": "tool-3"})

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
async def test_run_agent_does_not_retry_unrelated_errors(monkeypatch):
    async def fake_delete_thread_checkpoint(thread_id: str) -> bool:
        raise AssertionError(f"unexpected reset for {thread_id}")

    monkeypatch.setattr(
        agent_module,
        "_delete_thread_checkpoint",
        fake_delete_thread_checkpoint,
        raising=False,
    )

    class FakeAgent:
        def __init__(self) -> None:
            self.calls = 0

        async def ainvoke(
            self,
            payload: dict[str, Any],
            config: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            self.calls += 1
            raise RuntimeError("Error code: 400 - unrelated bad request")

    fake_agent = FakeAgent()
    reply, is_write_action, payload = await agent_module.run_agent(
        fake_agent,
        "Thong ke",
        [],
        thread_id="sess-other-error-1",
        user_id="admin-other-error-1",
        role="admin",
        dept_id=None,
    )

    assert "lỗi" in reply.lower()
    assert is_write_action is False
    assert payload is None
    assert fake_agent.calls == 1


@pytest.mark.asyncio
async def test_resume_agent_uses_staff_resume_trace_config(monkeypatch):
    """resume_agent should include role-aware run_name, tags, and metadata."""

    class FakeCommand:
        def __init__(self, resume: Any):
            self.resume = resume

    class FakeAgent:
        def __init__(self) -> None:
            self.config: dict[str, Any] | None = None

        async def ainvoke(self, command: Any, config: dict[str, Any] | None = None) -> dict[str, Any]:
            self.config = config
            return {"messages": [{"role": "assistant", "content": "Xong"}]}

    monkeypatch.setitem(
        __import__("sys").modules,
        "langgraph.types",
        SimpleNamespace(Command=FakeCommand),
    )

    fake_agent = FakeAgent()
    reply = await agent_module.resume_agent(
        fake_agent,
        thread_id="sess-9",
        approved=False,
        user_id="staff-9",
        role="staff",
        dept_id="12",
    )

    stable_trace_id = agent_module.build_langfuse_trace_id("sess-9")
    assert reply == "Xong"
    assert fake_agent.config is not None
    config_without_callbacks = {
        key: value for key, value in fake_agent.config.items() if key != "callbacks"
    }
    assert config_without_callbacks == {
        "recursion_limit": get_settings().agent_recursion_limit,
        "configurable": {"thread_id": "sess-9"},
        "run_name": "admin_agent.staff.resume",
        "metadata": {
            "agent_type": "admin_agent",
            "langfuse_tags": ["admin_agent", "staff"],
            "langfuse_trace_id": stable_trace_id,
            "user_id": "staff-9",
            "langfuse_user_id": "staff-9",
            "session_id": "sess-9",
            "langfuse_session_id": "sess-9",
            "role": "staff",
            "dept_id": "12",
            "approved": False,
        },
        "tags": ["admin_agent", "staff"],
    }


@pytest.mark.asyncio
async def test_run_agent_emits_step_level_trace_for_pending_write_confirmation(monkeypatch):
    """RED: pending write confirmation trace should include step-level metadata."""

    class FakeGraphInterrupt(Exception):
        def __init__(self):
            self.interrupts = [
                SimpleNamespace(
                    value={
                        "tool_name": "create_department",
                        "tool_input": {"name": "CNTT", "code": "IT"},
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

    reply, is_write_action, payload = await agent_module.run_agent(
        FakeAgent(),
        "Tạo phòng ban CNTT",
        [],
        thread_id="sess-admin-steps-1",
        user_id="admin-steps-1",
        role="admin",
        dept_id="1",
    )

    assert "xác nhận" in reply.lower()
    assert is_write_action is True
    assert payload is not None
    assert emitted
    metadata = emitted[-1]["metadata"]
    assert "steps" in metadata
    assert metadata["steps"] == ["ainvoke", "graph_interrupt", "extract_interrupt_payload"]
    assert metadata["pending_tool"] == "create_department"
    assert metadata["status"] == "requires_confirmation"
    assert metadata["tools"]["pending_tool"] == "create_department"
    assert metadata["tools"]["requires_human_confirmation"] is True
    assert metadata["execution"]["path"] == "interrupt"


@pytest.mark.asyncio
async def test_admin_run_agent_observation_init_failure_degrades_gracefully(monkeypatch):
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
            return {"messages": [*payload["messages"], {"role": "assistant", "content": "Da xong"}]}

    reply, is_write_action, payload = await agent_module.run_agent(
        FakeAgent(),
        "Thong ke",
        [],
        thread_id="sess-admin-observe-1",
        user_id="admin-observe-1",
        role="admin",
        dept_id=None,
    )

    assert reply == "Da xong"
    assert is_write_action is False
    assert payload is None
