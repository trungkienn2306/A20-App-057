import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from src.agents.admin_agent import router


def test_agent_thread_id_namespaces_by_user_and_session() -> None:
    assert router._agent_thread_id("00000000-0000-0000-0000-000000000001", "session-1") == "admin:00000000-0000-0000-0000-000000000001:session-1"


def test_claims_to_user_preserves_dept_id_when_present() -> None:
    user = router._claims_to_user(
        {
            "sub": "staff-1",
            "email": "staff@example.test",
            "role": "staff",
            "dept_id": "dept-12",
        }
    )

    assert user == {
        "id": "staff-1",
        "email": "staff@example.test",
        "role": "staff",
        "dept_id": "dept-12",
    }


@pytest.mark.asyncio
async def test_resolve_authenticated_user_loads_db_profile(monkeypatch) -> None:
    class FakeSession:
        async def execute(self, *_args: Any, **_kwargs: Any) -> object:
            return SimpleNamespace(
                fetchone=lambda: SimpleNamespace(
                    id="00000000-0000-0000-0000-000000000001",
                    email="admin@example.test",
                    role="ADMIN",
                    dept_id="dept-from-db",
                )
            )

    class FakeSessionContext:
        async def __aenter__(self) -> FakeSession:
            return FakeSession()

        async def __aexit__(self, *_args: Any) -> None:
            return None

    monkeypatch.setattr(router, "get_write_session_factory", lambda: FakeSessionContext)

    user = await router._resolve_authenticated_user(
        {"id": "00000000-0000-0000-0000-000000000001", "email": "token@example.test", "role": "staff", "dept_id": None}
    )

    assert user == {
        "id": "00000000-0000-0000-0000-000000000001",
        "email": "admin@example.test",
        "role": "admin",
        "dept_id": "dept-from-db",
    }


@pytest.mark.asyncio
async def test_resolve_authenticated_user_rejects_missing_db_user(monkeypatch) -> None:
    class FakeSession:
        async def execute(self, *_args: Any, **_kwargs: Any) -> object:
            return SimpleNamespace(fetchone=lambda: None)

    class FakeSessionContext:
        async def __aenter__(self) -> FakeSession:
            return FakeSession()

        async def __aexit__(self, *_args: Any) -> None:
            return None

    monkeypatch.setattr(router, "get_write_session_factory", lambda: FakeSessionContext)

    with pytest.raises(router.AuthenticatedUserNotFoundError):
        await router._resolve_authenticated_user(
            {
                "id": "00000000-0000-0000-0000-000000000099",
                "email": "",
                "role": "admin",
                "dept_id": None,
            }
        )


@pytest.mark.asyncio
async def test_resolve_user_dept_id_uses_db_fallback(monkeypatch) -> None:
    class FakeSession:
        async def execute(self, *_args: Any, **_kwargs: Any) -> object:
            return SimpleNamespace(
                fetchone=lambda: SimpleNamespace(effective_dept_id="dept-from-db")
            )

    class FakeSessionContext:
        async def __aenter__(self) -> FakeSession:
            return FakeSession()

        async def __aexit__(self, *_args: Any) -> None:
            return None

    monkeypatch.setattr(router, "get_write_session_factory", lambda: FakeSessionContext)

    assert await router._resolve_user_dept_id("staff-1", None) == "dept-from-db"


@pytest.mark.asyncio
async def test_resolve_user_dept_id_returns_none_when_db_has_no_dept(monkeypatch) -> None:
    class FakeSession:
        async def execute(self, *_args: Any, **_kwargs: Any) -> object:
            return SimpleNamespace(fetchone=lambda: SimpleNamespace(effective_dept_id=None))

    class FakeSessionContext:
        async def __aenter__(self) -> FakeSession:
            return FakeSession()

        async def __aexit__(self, *_args: Any) -> None:
            return None

    monkeypatch.setattr(router, "get_write_session_factory", lambda: FakeSessionContext)

    assert await router._resolve_user_dept_id("staff-1", None) is None


@pytest.mark.asyncio
async def test_run_pipeline_call_serializes_same_session(monkeypatch) -> None:
    active_calls = 0
    max_active_calls = 0

    async def fake_invoke_agent(
        message: str,
        user: dict[str, Any],
        session_id: str,
    ) -> dict[str, Any]:
        nonlocal active_calls, max_active_calls
        active_calls += 1
        max_active_calls = max(max_active_calls, active_calls)
        await asyncio.sleep(0.01)
        active_calls -= 1
        return {"answer": message, "intent": session_id, "is_write_action": False}

    monkeypatch.setattr(router, "_invoke_agent", fake_invoke_agent)

    user = {"id": "00000000-0000-0000-0000-000000000001", "role": "admin"}
    await asyncio.gather(
        router._run_pipeline_call("first", user, "session-locked"),
        router._run_pipeline_call("second", user, "session-locked"),
    )

    assert max_active_calls == 1
    assert "session-locked" not in router._PIPELINE_SESSION_LOCKS


@pytest.mark.asyncio
async def test_run_pipeline_call_allows_different_sessions_in_parallel(monkeypatch) -> None:
    active_calls = 0
    max_active_calls = 0

    async def fake_invoke_agent(
        message: str,
        user: dict[str, Any],
        session_id: str,
    ) -> dict[str, Any]:
        nonlocal active_calls, max_active_calls
        active_calls += 1
        max_active_calls = max(max_active_calls, active_calls)
        await asyncio.sleep(0.01)
        active_calls -= 1
        return {"answer": message, "intent": session_id, "is_write_action": False}

    monkeypatch.setattr(router, "_invoke_agent", fake_invoke_agent)

    user = {"id": "00000000-0000-0000-0000-000000000001", "role": "admin"}
    await asyncio.gather(
        router._run_pipeline_call("first", user, "session-a"),
        router._run_pipeline_call("second", user, "session-b"),
    )

    assert max_active_calls == 2
    assert "session-a" not in router._PIPELINE_SESSION_LOCKS
    assert "session-b" not in router._PIPELINE_SESSION_LOCKS


@pytest.mark.asyncio
async def test_invoke_agent_fails_when_staff_dept_cannot_be_resolved(monkeypatch) -> None:
    from src.agents.admin_agent import agent as agent_module

    def unexpected_build_agent(*_args: Any, **_kwargs: Any) -> object:
        raise AssertionError("build_agent should not run without dept_id")

    async def fake_resolve_user_dept_id(
        user_id: str, provided_dept_id: Any
    ) -> str | None:
        return None

    monkeypatch.setattr(agent_module, "build_agent", unexpected_build_agent)
    monkeypatch.setattr(router, "_resolve_user_dept_id", fake_resolve_user_dept_id)

    with pytest.raises(router.AgentPipelineError):
        await router._invoke_agent(
            "Tóm tắt hồ sơ hôm nay",
            {"id": "staff-1", "role": "staff"},
            "session-1",
        )


@pytest.mark.asyncio
async def test_resume_agent_confirmation_uses_same_thread_context(monkeypatch) -> None:
    from src.agents.admin_agent import agent as agent_module

    captured: dict[str, Any] = {}
    fake_agent = object()

    async def fake_build_user_agent_context(
        user: dict[str, Any],
    ) -> tuple[object, str, str, str | None]:
        captured["context_user"] = user
        return fake_agent, "admin", "00000000-0000-0000-0000-000000000001", None

    async def fake_resume_agent(
        agent: object,
        thread_id: str,
        approved: bool,
        user_id: str,
        role: str,
        dept_id: str | None,
    ) -> str:
        captured["resume"] = {
            "agent": agent,
            "thread_id": thread_id,
            "approved": approved,
            "user_id": user_id,
            "role": role,
            "dept_id": dept_id,
        }
        return "Đã tạo phòng ban."

    monkeypatch.setattr(
        router,
        "_build_user_agent_context",
        fake_build_user_agent_context,
    )
    monkeypatch.setattr(agent_module, "resume_agent", fake_resume_agent)

    result = await router._resume_agent_confirmation(
        True,
        {"id": "00000000-0000-0000-0000-000000000001", "role": "admin"},
        "session-1",
    )

    assert result == {
        "answer": "Đã tạo phòng ban.",
        "is_write_action": False,
        "intent": "write_action_confirmed",
        "confirmation_payload": None,
    }
    assert captured["resume"] == {
        "agent": fake_agent,
        "thread_id": "admin:00000000-0000-0000-0000-000000000001:session-1",
        "approved": True,
        "user_id": "00000000-0000-0000-0000-000000000001",
        "role": "admin",
        "dept_id": None,
    }


@pytest.mark.asyncio
async def test_invoke_agent_maps_approver_to_staff_role(monkeypatch) -> None:
    from src.agents.admin_agent import agent as agent_module
    from src.agents.admin_agent.memory import conversation

    captured: dict[str, Any] = {}

    def fake_build_agent(user_role: str, user_id: str, dept_id: str | None) -> object:
        captured["build"] = {
            "user_role": user_role,
            "user_id": user_id,
            "dept_id": dept_id,
        }
        return object()

    async def fake_run_agent(
        agent: object,
        message: str,
        history: list[dict[str, str]],
        thread_id: str,
        user_id: str,
        role: str,
        dept_id: str | None,
    ) -> tuple[str, bool, dict[str, Any] | None]:
        captured["run"] = {
            "message": message,
            "history": history,
            "thread_id": thread_id,
            "user_id": user_id,
            "role": role,
            "dept_id": dept_id,
        }
        return "ok", False, None

    async def fake_load_history(**_kwargs: Any) -> list[dict[str, str]]:
        return []

    monkeypatch.setattr(agent_module, "build_agent", fake_build_agent)
    monkeypatch.setattr(agent_module, "run_agent", fake_run_agent)
    monkeypatch.setattr(conversation, "load_history", fake_load_history)
    monkeypatch.setattr(router, "get_redis", lambda: object())
    monkeypatch.setattr(router, "get_write_session_factory", lambda: object())

    result = await router._invoke_agent(
        "Tóm tắt hồ sơ hôm nay",
        {"id": "approver-1", "role": "approver", "dept_id": "dept-12"},
        "session-1",
    )

    assert result == {
        "answer": "ok",
        "is_write_action": False,
        "intent": "query",
        "confirmation_payload": None,
    }
    assert captured["build"] == {
        "user_role": "staff",
        "user_id": "approver-1",
        "dept_id": "dept-12",
    }
    assert captured["run"] == {
        "message": "Tóm tắt hồ sơ hôm nay",
        "history": [],
        "thread_id": "admin:approver-1:session-1",
        "user_id": "approver-1",
        "role": "staff",
        "dept_id": "dept-12",
    }
