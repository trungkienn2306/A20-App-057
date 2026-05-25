"""Unit tests for shared Langfuse tracing helpers."""
from __future__ import annotations

import os
from copy import deepcopy
from types import SimpleNamespace

from src.agents import langfuse_tracing


class _FakeHandler:
    def __init__(self) -> None:
        self.langfuse = SimpleNamespace(flush=lambda: None)


class _FakeSettings:
    langfuse_public_key = "pk-test"
    langfuse_secret_key = "sk-test"
    langfuse_host = "http://localhost:3001"


class _FakeMissingKeysSettings:
    langfuse_public_key = ""
    langfuse_secret_key = ""
    langfuse_host = "http://localhost:3001"


def test_get_langfuse_callback_handler_returns_none_when_keys_missing() -> None:
    langfuse_tracing.reset_langfuse_callback_handler()

    handler = langfuse_tracing.get_langfuse_callback_handler(_FakeMissingKeysSettings())

    assert handler is None


def test_get_langfuse_callback_handler_returns_none_when_import_fails(monkeypatch) -> None:
    langfuse_tracing.reset_langfuse_callback_handler()

    def _raise(_settings: object):
        raise ImportError("langfuse callback unavailable")

    monkeypatch.setattr(langfuse_tracing, "_create_langfuse_callback_handler", _raise)

    handler = langfuse_tracing.get_langfuse_callback_handler(_FakeSettings())

    assert handler is None


def test_get_langfuse_client_returns_none_when_sdk_import_fails(monkeypatch) -> None:
    langfuse_tracing.reset_langfuse_callback_handler()

    def _raise(_settings: object):
        raise ImportError("langfuse sdk missing")

    monkeypatch.setattr(langfuse_tracing, "_create_langfuse_client", _raise)

    client = langfuse_tracing.get_langfuse_client(_FakeSettings())

    assert client is None


def test_get_langfuse_callback_handler_uses_v3_langchain_callback(monkeypatch) -> None:
    langfuse_tracing.reset_langfuse_callback_handler()

    captured: list[bool] = []

    class _FakeCallback:
        def __init__(self) -> None:
            captured.append(True)

    monkeypatch.setitem(
        __import__("sys").modules,
        "langfuse.langchain",
        SimpleNamespace(CallbackHandler=_FakeCallback),
    )

    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_HOST", raising=False)
    monkeypatch.delenv("LANGFUSE_BASE_URL", raising=False)

    handler = langfuse_tracing._create_langfuse_callback_handler(_FakeSettings())

    assert handler is not None
    assert captured == [True]
    assert os.environ["LANGFUSE_PUBLIC_KEY"] == "pk-test"
    assert os.environ["LANGFUSE_SECRET_KEY"] == "sk-test"
    assert os.environ["LANGFUSE_HOST"] == "http://localhost:3001"
    assert os.environ["LANGFUSE_BASE_URL"] == "http://localhost:3001"


def test_build_traced_invoke_config_includes_callbacks_metadata_tags(monkeypatch) -> None:
    langfuse_tracing.reset_langfuse_callback_handler()

    fake_handler = _FakeHandler()
    monkeypatch.setattr(
        langfuse_tracing,
        "get_langfuse_callback_handler",
        lambda _settings=None: fake_handler,
    )

    config = langfuse_tracing.build_traced_invoke_config(
        thread_id="sess-1",
        recursion_limit=15,
        run_name="student_agent.run",
        agent_type="student_agent",
        user_id="student-1",
        session_id="sess-1",
        role="student",
        dept_id=None,
    )

    stable_trace_id = langfuse_tracing.build_langfuse_trace_id("sess-1")
    assert config["recursion_limit"] == 15
    assert config["configurable"] == {"thread_id": "sess-1"}
    assert config["callbacks"] == [fake_handler]
    assert config["run_name"] == "student_agent.run"
    assert config["tags"] == ["student_agent", "student"]
    assert config["metadata"] == {
        "agent_type": "student_agent",
        "langfuse_tags": ["student_agent", "student"],
        "langfuse_trace_id": stable_trace_id,
        "user_id": "student-1",
        "langfuse_user_id": "student-1",
        "session_id": "sess-1",
        "langfuse_session_id": "sess-1",
        "role": "student",
    }


def test_flush_langfuse_is_safe_when_handler_missing(monkeypatch) -> None:
    langfuse_tracing.reset_langfuse_callback_handler()
    monkeypatch.setattr(
        langfuse_tracing,
        "get_langfuse_callback_handler",
        lambda _settings=None: None,
    )

    langfuse_tracing.flush_langfuse()


def test_emit_langfuse_trace_event_can_force_direct_emit_with_callback(monkeypatch) -> None:
    seen_observation_kwargs: list[dict[str, object]] = []
    seen_propagation_kwargs: list[dict[str, object]] = []
    seen_updates: list[dict[str, object]] = []

    class _FakeObservation:
        def __enter__(self) -> "_FakeObservation":
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def update(self, **kwargs: object) -> None:
            seen_updates.append(kwargs)

    class _FakeClient:
        def start_as_current_observation(self, **kwargs: object) -> _FakeObservation:
            seen_observation_kwargs.append(kwargs)
            return _FakeObservation()

    class _FakePropagation:
        def __enter__(self) -> None:
            return None

        def __exit__(self, *_args: object) -> None:
            return None

    def _fake_propagate(**kwargs: object) -> _FakePropagation:
        seen_propagation_kwargs.append(kwargs)
        return _FakePropagation()

    monkeypatch.setattr(
        langfuse_tracing,
        "get_langfuse_callback_handler",
        lambda _settings=None: _FakeHandler(),
    )
    monkeypatch.setattr(
        langfuse_tracing,
        "get_langfuse_client",
        lambda _settings=None: _FakeClient(),
    )
    monkeypatch.setattr(
        langfuse_tracing,
        "get_langfuse_propagate_attributes",
        lambda: _fake_propagate,
    )

    langfuse_tracing.emit_langfuse_trace_event(
        name="student_agent.fast_path.get_my_documents",
        thread_id="session-1",
        user_id="student-1",
        agent_type="student_agent",
        run_name="student_agent.fast_path.get_my_documents",
        output_payload={"reply": "ok"},
        force=True,
    )

    stable_trace_id = langfuse_tracing.build_langfuse_trace_id("session-1")
    assert seen_observation_kwargs
    assert seen_observation_kwargs[0]["name"] == "student_agent.fast_path.get_my_documents"
    assert seen_observation_kwargs[0]["trace_context"] == {"trace_id": stable_trace_id}
    assert seen_propagation_kwargs == [
        {
            "trace_name": "student_agent.fast_path.get_my_documents",
            "user_id": "student-1",
            "session_id": "session-1",
            "tags": ["student_agent"],
        }
    ]
    assert seen_updates == [{"output": {"reply": "ok"}}]


def test_emit_langfuse_trace_event_uses_legacy_trace_fallback(monkeypatch) -> None:
    seen_trace_kwargs: list[dict[str, object]] = []
    seen_updates: list[dict[str, object]] = []

    class _FakeTrace:
        def update(self, **kwargs: object) -> None:
            seen_updates.append(kwargs)

    class _FakeClient:
        def trace(self, **kwargs: object) -> _FakeTrace:
            seen_trace_kwargs.append(kwargs)
            return _FakeTrace()

    monkeypatch.setattr(
        langfuse_tracing,
        "get_langfuse_callback_handler",
        lambda _settings=None: None,
    )
    monkeypatch.setattr(
        langfuse_tracing,
        "get_langfuse_client",
        lambda _settings=None: _FakeClient(),
    )

    langfuse_tracing.emit_langfuse_trace_event(
        name="student_agent.run",
        thread_id="legacy-session-1",
        user_id="student-legacy-1",
        agent_type="student_agent",
        run_name="student_agent.run",
        input_payload={"message": "hello"},
        output_payload={"reply": "ok"},
    )

    stable_trace_id = langfuse_tracing.build_langfuse_trace_id("legacy-session-1")
    assert seen_trace_kwargs
    assert seen_trace_kwargs[0]["id"] == stable_trace_id
    assert seen_trace_kwargs[0]["name"] == "student_agent.run"
    assert seen_trace_kwargs[0]["user_id"] == "student-legacy-1"
    assert seen_trace_kwargs[0]["session_id"] == "legacy-session-1"
    assert seen_trace_kwargs[0]["input"] == {"message": "hello"}
    assert seen_updates == [{"output": {"reply": "ok"}}]


def test_build_langfuse_metrics_metadata_returns_all_metric_groups() -> None:
    metrics = langfuse_tracing.build_langfuse_metrics_metadata(
        thread_id="sess-metrics-1",
        agent_type="student_agent",
        run_name="student_agent.run",
        role="student",
        dept_id=None,
        status="success",
        started_at_ms=1000,
        ended_at_ms=1250,
        recursion_limit=15,
        execution_path="run",
        reply="Done",
        output_payload={"reply": "Done"},
        reasoning_steps=["ainvoke", "extract_reply"],
        interrupt_type=None,
        resume_decision=None,
        has_history=False,
        history_turn_count=0,
        pending_tool=None,
        failed_tool=None,
        requires_human_confirmation=False,
        tool_error_count=0,
        tools_called=[],
        llm_usage={"source": "unknown"},
    )

    assert metrics["metrics_version"] == "v1"
    assert metrics["thread_id"] == "sess-metrics-1"
    assert metrics["status"] == "success"
    assert metrics["execution"]["duration_ms"] == 250
    assert metrics["llm"]["usage_source"] == "unknown"
    assert metrics["tools"]["count"] == 0
    assert metrics["reasoning"]["step_count"] == 2
    assert metrics["quality"]["output_type"] == "reply"


def test_emit_langfuse_trace_event_merges_metrics_without_mutating_metadata(monkeypatch) -> None:
    seen_observation_kwargs: list[dict[str, object]] = []
    seen_metadata: list[dict[str, object]] = []

    class _FakeObservation:
        def __enter__(self) -> "_FakeObservation":
            return self

        def __exit__(self, *_args: object) -> None:
            return None

    class _FakeClient:
        def start_as_current_observation(self, **kwargs: object) -> _FakeObservation:
            seen_observation_kwargs.append(kwargs)
            seen_metadata.append(kwargs["metadata"])
            return _FakeObservation()

    monkeypatch.setattr(
        langfuse_tracing,
        "get_langfuse_callback_handler",
        lambda _settings=None: None,
    )
    monkeypatch.setattr(
        langfuse_tracing,
        "get_langfuse_client",
        lambda _settings=None: _FakeClient(),
    )
    monkeypatch.setattr(
        langfuse_tracing,
        "get_langfuse_propagate_attributes",
        lambda: None,
    )

    original_metadata = {
        "fallback_mode": "direct_trace",
        "steps": ["ainvoke", "extract_reply"],
    }
    metadata_input = deepcopy(original_metadata)
    metrics = {
        "metrics_version": "v1",
        "execution": {"duration_ms": 100},
        "llm": {"usage_source": "unknown"},
        "tools": {"count": 0},
        "reasoning": {"step_count": 2},
        "quality": {"output_type": "reply"},
    }

    langfuse_tracing.emit_langfuse_trace_event(
        name="student_agent.run",
        thread_id="sess-merge-1",
        user_id="student-merge-1",
        agent_type="student_agent",
        run_name="student_agent.run",
        metadata=metadata_input,
        metrics=metrics,
    )

    stable_trace_id = langfuse_tracing.build_langfuse_trace_id("sess-merge-1")
    assert metadata_input == original_metadata
    assert seen_observation_kwargs
    assert seen_observation_kwargs[0]["trace_context"] == {"trace_id": stable_trace_id}
    assert seen_metadata
    assert seen_metadata[0]["thread_id"] == "sess-merge-1"
    assert seen_metadata[0]["langfuse_trace_id"] == stable_trace_id
    assert seen_metadata[0]["metrics_version"] == "v1"
    assert seen_metadata[0]["execution"] == {"duration_ms": 100}


def test_emit_langfuse_trace_event_preserves_step_metadata(monkeypatch) -> None:
    seen_metadata: list[dict[str, object]] = []
    updated_outputs: list[dict[str, object]] = []

    class _FakeObservation:
        def __enter__(self) -> "_FakeObservation":
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def update(self, **kwargs: object) -> None:
            updated_outputs.append(kwargs)

    class _FakeClient:
        def start_as_current_observation(self, **kwargs: object) -> _FakeObservation:
            seen_metadata.append(kwargs["metadata"])
            return _FakeObservation()

    monkeypatch.setattr(
        langfuse_tracing,
        "get_langfuse_callback_handler",
        lambda _settings=None: None,
    )
    monkeypatch.setattr(
        langfuse_tracing,
        "get_langfuse_client",
        lambda _settings=None: _FakeClient(),
    )
    monkeypatch.setattr(
        langfuse_tracing,
        "get_langfuse_propagate_attributes",
        lambda: None,
    )

    langfuse_tracing.emit_langfuse_trace_event(
        name="student_agent.run",
        thread_id="sess-step-emit-1",
        user_id="student-emit-1",
        agent_type="student_agent",
        run_name="student_agent.run",
        input_payload={"message": "test"},
        output_payload={"reply": "ok"},
        metadata={"steps": ["ainvoke", "extract_reply"]},
    )

    assert updated_outputs == [{"output": {"reply": "ok"}}]
    assert seen_metadata[0]["steps"] == ["ainvoke", "extract_reply"]
