"""Unit tests for the admin-chat router (Phase 5 & 6).

TDD — these tests are written BEFORE the implementation.

Test matrix
-----------
- test_create_session_admin_succeeds         POST /sessions with admin role → 201
- test_create_session_staff_succeeds         POST /sessions with staff role → 201
- test_create_session_student_blocked        POST /sessions with student role → 403
- test_create_session_requires_auth          POST /sessions with no token → 401
- test_post_message_returns_reply            POST /message returns AdminChatResponse
- test_post_message_admin_write_returns_confirmation_flag
                                             action=write returns is_write_action=True
- test_get_history_returns_messages          GET /sessions/{id}/history → list
- test_rate_limit_exceeded_returns_429       429 when limiter returns not allowed
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from jose import jwt

from src.agents.admin_agent.router import AgentPipelineError
from src.core.config import get_settings

# ──────────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────────

_TEST_SECRET = "admin-chat-test-secret-32-chars!!"
_ALGORITHM = "HS256"


def _make_token(role: str, user_id: str = "00000000-0000-0000-0000-000000000001") -> str:
    payload = {
        "sub": user_id,
        "email": f"{role.lower()}@example.com",
        "role": role,
        "type": "access",
        "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
    }
    return jwt.encode(payload, _TEST_SECRET, algorithm=_ALGORITHM)


def _admin_token() -> str:
    return _make_token("admin")


def _staff_token() -> str:
    return _make_token("staff", user_id="00000000-0000-0000-0000-000000000002")


def _approver_token() -> str:
    return _make_token("approver", user_id="00000000-0000-0000-0000-000000000003")


def _student_token() -> str:
    return _make_token("student", user_id="00000000-0000-0000-0000-000000000004")


def _unknown_role_token() -> str:
    return _make_token("guest", user_id="00000000-0000-0000-0000-000000000005")


# ──────────────────────────────────────────────────────────────────────────────
# Fixtures
# ──────────────────────────────────────────────────────────────────────────────


@pytest.fixture()
def app(monkeypatch):
    """Create a fresh FastAPI app with JWT secret configured."""
    monkeypatch.setenv("JWT_SECRET_KEY", _TEST_SECRET)
    get_settings.cache_clear()
    from src.agents.admin_agent import router
    from src.main import create_app

    async def _fake_resolve_authenticated_user(token_user):
        return {
            **token_user,
            "role": str(token_user.get("role", "")).lower(),
        }

    monkeypatch.setattr(
        router,
        "_resolve_authenticated_user",
        _fake_resolve_authenticated_user,
    )
    application = create_app()
    yield application
    get_settings.cache_clear()


@pytest.fixture()
def client(app) -> TestClient:
    return TestClient(app)


@pytest.fixture()
def _mock_rate_ok():
    """Patch the admin-chat rate limiter to always allow."""
    allowed = MagicMock(allowed=True)
    with patch(
        "src.agents.admin_agent.router._check_rate_limit",
        new=AsyncMock(return_value=allowed),
    ):
        yield


@pytest.fixture()
def _mock_rate_exceeded():
    """Patch the admin-chat rate limiter to always deny."""
    denied = SimpleNamespace(allowed=False, reset_at=110.0)
    with patch("src.core.rate_limiter.time.time", return_value=100.0), patch(
        "src.agents.admin_agent.router._check_rate_limit",
        new=AsyncMock(return_value=denied),
    ):
        yield


@pytest.fixture()
def _mock_agent_reply():
    """Patch the agent invocation to return a deterministic reply."""
    with patch(
        "src.agents.admin_agent.router._invoke_agent",
        new=AsyncMock(
            return_value={
                "answer": "Hello, admin!",
                "is_write_action": False,
                "intent": "query",
            }
        ),
    ):
        yield


@pytest.fixture()
def _mock_agent_write_reply():
    """Patch the agent to return a write-action confirmation reply."""
    with patch(
        "src.agents.admin_agent.router._invoke_agent",
        new=AsyncMock(
            return_value={
                "answer": "User updated.",
                "is_write_action": True,
                "intent": "write_action",
            }
        ),
    ):
        yield


@pytest.fixture()
def _mock_write_session_factory():
    """Patch write session factory used by /sessions and /message."""

    db = AsyncMock()

    def _user_row() -> MagicMock:
        row = MagicMock()
        row.id = "00000000-0000-0000-0000-000000000001"
        row.email = "admin@example.com"
        row.role = "ADMIN"
        row.dept_id = None
        return row

    def _owner_row() -> MagicMock:
        row = MagicMock()
        row.__getitem__.return_value = "00000000-0000-0000-0000-000000000001"
        return row

    async def _execute(statement, *_args, **_kwargs):
        result = MagicMock()
        if "FROM users" in str(statement):
            result.fetchone.return_value = _user_row()
        else:
            result.fetchone.return_value = _owner_row()
        return result

    db.execute = AsyncMock(side_effect=_execute)
    db.commit = AsyncMock()

    class _Ctx:
        def __init__(self, session):
            self._session = session

        async def __aenter__(self):
            return self._session

        async def __aexit__(self, exc_type, exc, tb):
            return False

    def _factory():
        return _Ctx(db)

    with patch(
        "src.agents.admin_agent.router.get_write_session_factory",
        return_value=_factory,
    ):
        yield db


# ──────────────────────────────────────────────────────────────────────────────
# Session ownership helper
# ──────────────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_ensure_owned_session_does_not_create_existing_owned_session() -> None:
    from src.agents.admin_agent import router

    db = AsyncMock()
    with patch.object(
        router,
        "_get_session_owner",
        new=AsyncMock(return_value="00000000-0000-0000-0000-000000000001"),
    ) as get_owner, patch.object(
        router,
        "_create_session_row",
        new=AsyncMock(),
    ) as create_row:
        await router._ensure_owned_session(db, session_id="session-1", user_id="00000000-0000-0000-0000-000000000001")

    get_owner.assert_awaited_once_with(db, "session-1")
    create_row.assert_not_called()


@pytest.mark.asyncio
async def test_ensure_owned_session_creates_missing_session_then_rechecks_owner() -> None:
    from src.agents.admin_agent import router

    db = AsyncMock()
    with patch.object(
        router,
        "_get_session_owner",
        new=AsyncMock(side_effect=[None, "00000000-0000-0000-0000-000000000001"]),
    ) as get_owner, patch.object(
        router,
        "_create_session_row",
        new=AsyncMock(),
    ) as create_row:
        await router._ensure_owned_session(db, session_id="session-1", user_id="00000000-0000-0000-0000-000000000001")

    assert get_owner.await_count == 2
    create_row.assert_awaited_once_with(db, session_id="session-1", user_id="00000000-0000-0000-0000-000000000001")


@pytest.mark.asyncio
async def test_ensure_owned_session_rejects_foreign_session_without_create() -> None:
    from src.agents.admin_agent import router

    db = AsyncMock()
    with patch.object(
        router,
        "_get_session_owner",
        new=AsyncMock(return_value="other-user"),
    ), patch.object(
        router,
        "_create_session_row",
        new=AsyncMock(),
    ) as create_row:
        with pytest.raises(PermissionError):
            await router._ensure_owned_session(db, session_id="session-1", user_id="00000000-0000-0000-0000-000000000001")

    create_row.assert_not_called()


# ──────────────────────────────────────────────────────────────────────────────
# POST /sessions
# ──────────────────────────────────────────────────────────────────────────────


def test_create_session_admin_succeeds(app, _mock_write_session_factory):
    """Admin role can create a session → 201 with session_id."""
    response = TestClient(app).post(
        "/api/v1/admin-chat/sessions",
        headers={"Authorization": f"Bearer {_admin_token()}"},
    )

    assert response.status_code == 201
    body = response.json()
    assert "session_id" in body
    assert body["session_id"]


def test_create_session_staff_succeeds(app, _mock_write_session_factory):
    """Staff role can also create a session → 201."""
    response = TestClient(app).post(
        "/api/v1/admin-chat/sessions",
        headers={"Authorization": f"Bearer {_staff_token()}"},
    )

    assert response.status_code == 201


def test_create_session_approver_succeeds(app, _mock_write_session_factory):
    """Approver role is treated as non-student and can create session."""
    response = TestClient(app).post(
        "/api/v1/admin-chat/sessions",
        headers={"Authorization": f"Bearer {_approver_token()}"},
    )

    assert response.status_code == 201


def test_create_session_student_blocked(client):
    """Student role is denied → 403 Forbidden."""
    response = client.post(
        "/api/v1/admin-chat/sessions",
        headers={"Authorization": f"Bearer {_student_token()}"},
    )
    assert response.status_code == 403
    assert "admin/staff/approver" in response.json()["detail"]


def test_create_session_unknown_role_blocked(client):
    """Unsupported roles must be denied by explicit allowlist."""
    response = client.post(
        "/api/v1/admin-chat/sessions",
        headers={"Authorization": f"Bearer {_unknown_role_token()}"},
    )
    assert response.status_code == 403
    assert "admin/staff/approver" in response.json()["detail"]


def test_create_session_requires_auth(client):
    """No token → 401 Unauthorized."""
    response = client.post("/api/v1/admin-chat/sessions")
    assert response.status_code == 401


# ──────────────────────────────────────────────────────────────────────────────
# POST /message
# ──────────────────────────────────────────────────────────────────────────────


def test_post_message_returns_reply(
    app,
    _mock_rate_ok,
    _mock_agent_reply,
    _mock_write_session_factory,
):
    """Valid admin message returns AdminChatResponse with answer field."""
    response = TestClient(app).post(
        "/api/v1/admin-chat/message",
        json={"message": "List all users", "session_id": "sess-abc"},
        headers={"Authorization": f"Bearer {_admin_token()}"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "Hello, admin!"
    assert "session_id" in body


def test_post_message_admin_write_returns_confirmation_flag(
    app,
    _mock_rate_ok,
    _mock_agent_write_reply,
    _mock_write_session_factory,
):
    """Write-action replies include is_write_action=True flag."""
    response = TestClient(app).post(
        "/api/v1/admin-chat/message",
        json={"message": "Update user 5 name to Alice", "session_id": "sess-xyz"},
        headers={"Authorization": f"Bearer {_admin_token()}"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["is_write_action"] is True


def test_post_message_guardrail_blocked_does_not_invoke_agent(
    app,
    _mock_rate_ok,
    _mock_write_session_factory,
):
    """Off-topic admin-chat messages should be refused before pipeline invocation."""
    mock_invoke = AsyncMock()
    with patch("src.agents.admin_agent.router._invoke_agent", new=mock_invoke), patch(
        "src.agents.admin_agent.router._persist_turn",
        new=AsyncMock(),
    ) as persist_turn:
        response = TestClient(app).post(
            "/api/v1/admin-chat/message",
            json={"message": "Bạn nghĩ gì về chiến sự Nga Ukraine?", "session_id": "sess-guard"},
            headers={"Authorization": f"Bearer {_admin_token()}"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "guardrail_blocked"
    assert body["is_write_action"] is False
    assert "hành chính" in body["answer"].lower()
    mock_invoke.assert_not_awaited()
    persist_turn.assert_not_awaited()


def test_confirm_session_approve_resumes_agent(app, _mock_rate_ok, _mock_write_session_factory):
    """Approve confirmation resumes the paused graph for the same session."""
    mock_resume = AsyncMock(
        return_value={
            "answer": "Đã tạo phòng ban.",
            "is_write_action": False,
            "intent": "write_action_confirmed",
            "confirmation_payload": None,
        }
    )
    with patch(
        "src.agents.admin_agent.router._resume_agent_confirmation",
        new=mock_resume,
    ):
        response = TestClient(app).post(
            "/api/v1/admin-chat/sessions/sess-xyz/confirm",
            json={"approved": True},
            headers={"Authorization": f"Bearer {_admin_token()}"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "Đã tạo phòng ban."
    assert body["is_write_action"] is False
    assert body["intent"] == "write_action_confirmed"
    mock_resume.assert_awaited_once()
    assert mock_resume.await_args.args[0] is True
    assert mock_resume.await_args.args[2] == "sess-xyz"


def test_confirm_session_reject_resumes_without_write_action(app, _mock_rate_ok, _mock_write_session_factory):
    """Reject confirmation resumes with a cancel decision and no pending write flag."""
    mock_resume = AsyncMock(
        return_value={
            "answer": "Đã hủy thao tác.",
            "is_write_action": False,
            "intent": "write_action_cancelled",
            "confirmation_payload": None,
        }
    )
    with patch(
        "src.agents.admin_agent.router._resume_agent_confirmation",
        new=mock_resume,
    ):
        response = TestClient(app).post(
            "/api/v1/admin-chat/sessions/sess-xyz/confirm",
            json={"approved": False},
            headers={"Authorization": f"Bearer {_admin_token()}"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "Đã hủy thao tác."
    assert body["is_write_action"] is False
    assert body["intent"] == "write_action_cancelled"
    mock_resume.assert_awaited_once()
    assert mock_resume.await_args.args[0] is False


def test_post_message_requires_auth(client):
    """No token on /message → 401."""
    response = client.post(
        "/api/v1/admin-chat/message",
        json={"message": "Hello"},
    )
    assert response.status_code == 401


def test_rate_limit_exceeded_returns_429(app, _mock_rate_exceeded):
    """Exhausted rate limit → 429 Too Many Requests."""
    response = TestClient(app).post(
        "/api/v1/admin-chat/message",
        json={"message": "spam", "session_id": "sess-1"},
        headers={"Authorization": f"Bearer {_admin_token()}"},
    )
    assert response.status_code == 429
    assert response.json()["detail"] == "Rate limit exceeded. Please try again in 10 seconds."


def test_confirm_rate_limit_exceeded_returns_429(
    app,
    _mock_rate_exceeded,
    _mock_write_session_factory,
):
    """Confirmation resume is rate-limited like normal chat turns."""
    response = TestClient(app).post(
        "/api/v1/admin-chat/sessions/sess-xyz/confirm",
        json={"approved": True},
        headers={"Authorization": f"Bearer {_admin_token()}"},
    )

    assert response.status_code == 429
    assert response.json()["detail"] == "Rate limit exceeded. Please try again in 10 seconds."


def test_post_message_not_owner_returns_403(app, _mock_rate_ok, _mock_agent_reply):
    """Owner mismatch should be rejected before invoking the agent."""

    db = AsyncMock()
    owner_result = MagicMock()
    owner_row = MagicMock()
    owner_row.__getitem__.return_value = "other-user"
    owner_result.fetchone.return_value = owner_row
    db.execute = AsyncMock(return_value=owner_result)
    db.commit = AsyncMock()

    class _Ctx:
        def __init__(self, session):
            self._session = session

        async def __aenter__(self):
            return self._session

        async def __aexit__(self, exc_type, exc, tb):
            return False

    def _factory():
        return _Ctx(db)

    with patch(
        "src.agents.admin_agent.router.get_write_session_factory",
        return_value=_factory,
    ):
        response = TestClient(app).post(
            "/api/v1/admin-chat/message",
            json={"message": "List all users", "session_id": "sess-abc"},
            headers={"Authorization": f"Bearer {_admin_token()}"},
        )

    assert response.status_code == 403
    assert response.json()["detail"] == "Not your session"


def test_post_message_session_prepare_failure_returns_503(
    app,
    _mock_rate_ok,
    _mock_agent_reply,
):
    """Write-session preparation errors should return 503."""

    class _Ctx:
        async def __aenter__(self):
            raise RuntimeError("db unavailable")

        async def __aexit__(self, exc_type, exc, tb):
            return False

    def _factory():
        return _Ctx()

    with patch(
        "src.agents.admin_agent.router.get_write_session_factory",
        return_value=_factory,
    ):
        response = TestClient(app).post(
            "/api/v1/admin-chat/message",
            json={"message": "List all users", "session_id": "sess-abc"},
            headers={"Authorization": f"Bearer {_admin_token()}"},
        )

    assert response.status_code == 503
    assert response.json()["detail"] == "Chat session is temporarily unavailable"


def test_post_message_pipeline_failure_returns_503(
    app,
    _mock_rate_ok,
    _mock_write_session_factory,
):
    """Agent pipeline failures should bubble up as explicit 503 errors."""
    with patch(
        "src.agents.admin_agent.router._invoke_agent",
        new=AsyncMock(
            side_effect=AgentPipelineError("llm provider unavailable"),
        ),
    ):
        response = TestClient(app).post(
            "/api/v1/admin-chat/message",
            json={"message": "List all users", "session_id": "sess-abc"},
            headers={"Authorization": f"Bearer {_admin_token()}"},
        )

    assert response.status_code == 503
    assert response.json()["detail"] == "Admin chatbot pipeline is temporarily unavailable"


def test_post_message_pipeline_busy_timeout_returns_503(
    app,
    _mock_rate_ok,
    _mock_agent_reply,
    _mock_write_session_factory,
):
    """Semaphore timeout should fail fast with explicit busy message."""
    from src.agents.admin_agent import router as admin_router

    original_sem = admin_router._PIPELINE_SEM
    original_timeout = admin_router.PIPELINE_SEM_TIMEOUT_SECONDS
    try:
        admin_router._PIPELINE_SEM = asyncio.Semaphore(0)
        admin_router.PIPELINE_SEM_TIMEOUT_SECONDS = 0.01
        response = TestClient(app).post(
            "/api/v1/admin-chat/message",
            json={"message": "List all users", "session_id": "sess-timeout"},
            headers={"Authorization": f"Bearer {_admin_token()}"},
        )
    finally:
        admin_router._PIPELINE_SEM = original_sem
        admin_router.PIPELINE_SEM_TIMEOUT_SECONDS = original_timeout

    assert response.status_code == 503
    assert "pipeline is busy" in response.json()["detail"].lower()


def test_post_message_invoke_timeout_cancels_inflight_task(
    app,
    _mock_rate_ok,
    _mock_write_session_factory,
):
    """Invoke timeout should cancel in-flight agent task and return stable 503."""
    from src.agents.admin_agent import router as admin_router

    cancelled = {"value": False}

    async def _slow_invoke(*_args, **_kwargs):
        try:
            await asyncio.sleep(1.0)
            return {"answer": "late", "intent": "query", "is_write_action": False}
        except asyncio.CancelledError:
            cancelled["value"] = True
            raise

    original_timeout = admin_router.PIPELINE_INVOKE_TIMEOUT_SECONDS
    try:
        admin_router.PIPELINE_INVOKE_TIMEOUT_SECONDS = 0.01
        with patch(
            "src.agents.admin_agent.router._invoke_agent",
            new=AsyncMock(side_effect=_slow_invoke),
        ):
            response = TestClient(app).post(
                "/api/v1/admin-chat/message",
                json={"message": "List all users", "session_id": "sess-timeout"},
                headers={"Authorization": f"Bearer {_admin_token()}"},
            )
    finally:
        admin_router.PIPELINE_INVOKE_TIMEOUT_SECONDS = original_timeout

    assert response.status_code == 503
    assert response.json()["detail"] == "Admin chatbot pipeline is temporarily unavailable"
    assert cancelled["value"] is True


def test_websocket_guardrail_blocked_does_not_invoke_agent(app):
    """WebSocket off-topic messages should be refused before pipeline invocation."""

    class _Ctx:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    mock_invoke = AsyncMock()
    with patch(
        "src.agents.admin_agent.router.get_write_session_factory",
        return_value=lambda: _Ctx(),
    ), patch(
        "src.agents.admin_agent.router._ensure_owned_session",
        new=AsyncMock(return_value=None),
    ), patch(
        "src.agents.admin_agent.router._check_rate_limit",
        new=AsyncMock(return_value=MagicMock(allowed=True)),
    ), patch("src.agents.admin_agent.router._invoke_agent", new=mock_invoke), patch(
        "src.agents.admin_agent.router._persist_turn",
        new=AsyncMock(),
    ) as persist_turn:
        with TestClient(app).websocket_connect("/api/v1/admin-chat/ws/sess-guard") as ws:
            ws.send_json({"type": "auth", "token": _admin_token()})
            auth_payload = ws.receive_json()
            assert auth_payload["type"] == "auth_ok"

            ws.send_json({"message": "Tư vấn thuốc trị đau đầu cho tôi"})
            first_payload = ws.receive_json()
            if first_payload.get("type") == "stream":
                assert "hành chính" in first_payload["tokens"].lower()
                done_payload = ws.receive_json()
            else:
                done_payload = first_payload
            assert done_payload["type"] == "done"
            assert done_payload["intent"] == "guardrail_blocked"
            assert done_payload["is_write_action"] is False

    mock_invoke.assert_not_awaited()
    persist_turn.assert_not_awaited()


def test_websocket_pipeline_failure_sends_error_and_allows_retry(app):
    """WebSocket should emit error on pipeline failure and stay usable."""

    class _Ctx:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    with patch(
        "src.agents.admin_agent.router.get_write_session_factory",
        return_value=lambda: _Ctx(),
    ), patch(
        "src.agents.admin_agent.router._ensure_owned_session",
        new=AsyncMock(return_value=None),
    ), patch(
        "src.agents.admin_agent.router._check_rate_limit",
        new=AsyncMock(return_value=MagicMock(allowed=True)),
    ), patch(
        "src.agents.admin_agent.router._invoke_agent",
        new=AsyncMock(
            side_effect=[
                AgentPipelineError("pipeline down"),
                {"answer": "Recovered", "intent": "query", "is_write_action": False},
            ]
        ),
    ):
        with TestClient(app).websocket_connect("/api/v1/admin-chat/ws/sess-abc") as ws:
            ws.send_json({"type": "auth", "token": _admin_token()})
            auth_payload = ws.receive_json()
            assert auth_payload["type"] == "auth_ok"

            ws.send_json({"message": "first"})
            first_response = ws.receive_json()
            assert first_response["type"] == "error"
            assert "temporarily unavailable" in first_response["detail"]

            ws.send_json({"message": "second"})
            received_done = False
            for _ in range(5):
                payload = ws.receive_json()
                if payload.get("type") == "done":
                    received_done = True
                    break
            assert received_done is True


def test_websocket_confirmation_frame_resumes_and_sends_done(app, _mock_rate_ok):
    """WebSocket confirmation frames should resume the graph and emit done."""

    class _Ctx:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    mock_resume = AsyncMock(
        return_value={
            "answer": "Đã tạo phòng ban.",
            "intent": "write_action_confirmed",
            "is_write_action": False,
        }
    )
    with patch(
        "src.agents.admin_agent.router.get_write_session_factory",
        return_value=lambda: _Ctx(),
    ), patch(
        "src.agents.admin_agent.router._ensure_owned_session",
        new=AsyncMock(return_value=None),
    ), patch(
        "src.agents.admin_agent.router._resume_agent_confirmation",
        new=mock_resume,
    ):
        with TestClient(app).websocket_connect("/api/v1/admin-chat/ws/sess-abc") as ws:
            ws.send_json({"type": "auth", "token": _admin_token()})
            auth_payload = ws.receive_json()
            assert auth_payload["type"] == "auth_ok"

            ws.send_json({"type": "confirmation", "approved": True})
            received_done = False
            for _ in range(5):
                payload = ws.receive_json()
                if payload.get("type") == "done":
                    received_done = True
                    assert payload["intent"] == "write_action_confirmed"
                    break

    assert received_done is True
    mock_resume.assert_awaited_once()
    assert mock_resume.await_args.args[0] is True


def test_websocket_pipeline_busy_sends_busy_error(app):
    """WebSocket should emit busy error when semaphore times out."""
    from src.agents.admin_agent import router as admin_router

    class _Ctx:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    original_sem = admin_router._PIPELINE_SEM
    original_timeout = admin_router.PIPELINE_SEM_TIMEOUT_SECONDS
    try:
        admin_router._PIPELINE_SEM = asyncio.Semaphore(0)
        admin_router.PIPELINE_SEM_TIMEOUT_SECONDS = 0.01
        with patch(
            "src.agents.admin_agent.router.get_write_session_factory",
            return_value=lambda: _Ctx(),
        ), patch(
            "src.agents.admin_agent.router._ensure_owned_session",
            new=AsyncMock(return_value=None),
        ), patch(
            "src.agents.admin_agent.router._check_rate_limit",
            new=AsyncMock(return_value=MagicMock(allowed=True)),
        ):
            with TestClient(app).websocket_connect("/api/v1/admin-chat/ws/sess-timeout") as ws:
                ws.send_json({"type": "auth", "token": _admin_token()})
                auth_payload = ws.receive_json()
                assert auth_payload["type"] == "auth_ok"

                ws.send_json({"message": "hello"})
                busy_payload = ws.receive_json()
                assert busy_payload["type"] == "error"
                assert busy_payload["detail"] == "admin chat pipeline busy"
    finally:
        admin_router._PIPELINE_SEM = original_sem
        admin_router.PIPELINE_SEM_TIMEOUT_SECONDS = original_timeout


def test_websocket_invoke_timeout_sends_error_and_allows_retry(app):
    """Invoke timeout path should emit error and keep websocket usable."""
    from src.agents.admin_agent import router as admin_router

    class _Ctx:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    call_count = {"value": 0}

    async def _invoke_with_timeout_then_recover(*_args, **_kwargs):
        call_count["value"] += 1
        if call_count["value"] == 1:
            await asyncio.sleep(0.2)
            return {"answer": "late", "intent": "query", "is_write_action": False}
        return {"answer": "Recovered", "intent": "query", "is_write_action": False}

    original_timeout = admin_router.PIPELINE_INVOKE_TIMEOUT_SECONDS
    try:
        admin_router.PIPELINE_INVOKE_TIMEOUT_SECONDS = 0.05
        with patch(
            "src.agents.admin_agent.router.get_write_session_factory",
            return_value=lambda: _Ctx(),
        ), patch(
            "src.agents.admin_agent.router._ensure_owned_session",
            new=AsyncMock(return_value=None),
        ), patch(
            "src.agents.admin_agent.router._check_rate_limit",
            new=AsyncMock(return_value=MagicMock(allowed=True)),
        ), patch(
            "src.agents.admin_agent.router._invoke_agent",
            new=AsyncMock(side_effect=_invoke_with_timeout_then_recover),
        ):
            with TestClient(app).websocket_connect("/api/v1/admin-chat/ws/sess-timeout") as ws:
                ws.send_json({"type": "auth", "token": _admin_token()})
                auth_payload = ws.receive_json()
                assert auth_payload["type"] == "auth_ok"

                ws.send_json({"message": "hello"})
                timeout_payload = ws.receive_json()
                assert timeout_payload["type"] == "error"
                assert "temporarily unavailable" in timeout_payload["detail"]

                ws.send_json({"message": "retry"})
                first_retry_payload = ws.receive_json()
                if first_retry_payload.get("type") == "done":
                    assert True
                else:
                    assert first_retry_payload.get("type") == "stream"
                    second_retry_payload = ws.receive_json()
                    assert second_retry_payload.get("type") == "done"
    finally:
        admin_router.PIPELINE_INVOKE_TIMEOUT_SECONDS = original_timeout


def test_websocket_unknown_role_blocked(app):
    """WebSocket must enforce same non-student allowlist as REST."""
    with TestClient(app).websocket_connect("/api/v1/admin-chat/ws/sess-guest") as ws:
        ws.send_json({"type": "auth", "token": _unknown_role_token()})
        payload = ws.receive_json()
        assert payload["type"] == "error"
        assert "admin/staff/approver" in payload["detail"]
        with pytest.raises(Exception):
            ws.receive_json()


def test_websocket_missing_db_user_rejected(app, monkeypatch):
    """WebSocket auth rejects valid tokens whose subject is absent from users."""
    from src.agents.admin_agent import router as admin_router

    async def _missing_user(_token_user):
        raise admin_router.AuthenticatedUserNotFoundError("authenticated user not found")

    monkeypatch.setattr(
        admin_router,
        "_resolve_authenticated_user",
        _missing_user,
    )
    with TestClient(app).websocket_connect("/api/v1/admin-chat/ws/sess-missing") as ws:
        ws.send_json({"type": "auth", "token": _admin_token()})
        payload = ws.receive_json()
        assert payload["type"] == "error"
        assert "authenticated user" in payload["detail"]
        with pytest.raises(Exception):
            ws.receive_json()


def test_websocket_student_role_blocked(app):
    """Student token must be rejected on admin-chat websocket."""
    with TestClient(app).websocket_connect("/api/v1/admin-chat/ws/sess-student") as ws:
        ws.send_json({"type": "auth", "token": _student_token()})
        payload = ws.receive_json()
        assert payload["type"] == "error"
        assert "admin/staff/approver" in payload["detail"]
        with pytest.raises(Exception):
            ws.receive_json()


def test_websocket_requires_auth_message_type(app):
    """First websocket frame must be an explicit auth message."""
    with TestClient(app).websocket_connect("/api/v1/admin-chat/ws/sess-auth-type") as ws:
        ws.send_json({"token": _admin_token()})
        payload = ws.receive_json()
        assert payload["type"] == "error"
        assert "invalid auth message" in payload["detail"]


def test_websocket_query_token_rejected(app):
    """JWTs must not be accepted in URLs because query strings are commonly logged."""
    with TestClient(app).websocket_connect(
        f"/api/v1/admin-chat/ws/sess-query-token?token={_admin_token()}"
    ) as ws:
        payload = ws.receive_json()
        assert payload["type"] == "error"
        assert "query parameter" in payload["detail"]
        with pytest.raises(Exception):
            ws.receive_json()


@pytest.mark.asyncio
async def test_invoke_agent_maps_approver_to_staff_role():
    """Approver should reuse staff pipeline permissions and prompts."""
    fake_agent = object()
    mock_build = MagicMock(return_value=fake_agent)
    mock_run = AsyncMock(return_value=("ok", False, None))
    mock_load = AsyncMock(return_value=[])
    user = {"id": "00000000-0000-0000-0000-000000000001", "role": "approver", "dept_id": 7}

    with patch("src.agents.admin_agent.agent.build_agent", mock_build), patch(
        "src.agents.admin_agent.agent.run_agent", mock_run
    ), patch("src.agents.admin_agent.memory.conversation.load_history", mock_load), patch(
        "src.agents.admin_agent.router.get_redis", return_value=object()
    ):
        from src.agents.admin_agent.router import _invoke_agent

        result = await _invoke_agent("hello", user, "sess-approver")

    assert result["answer"] == "ok"
    assert result["intent"] == "query"
    assert result["is_write_action"] is False
    assert mock_build.call_args.kwargs["user_role"] == "staff"


# ──────────────────────────────────────────────────────────────────────────────
# GET /sessions/{session_id}/history
# ──────────────────────────────────────────────────────────────────────────────


def test_get_history_returns_messages(app):
    """History endpoint returns list of messages for a valid session."""
    from src.core.db import get_db_session

    sample_rows = [
        {"role": "user", "content": "Hi!", "intent": None, "created_at": None},
        {
            "role": "assistant",
            "content": "Hello!",
            "intent": "greeting",
            "created_at": None,
        },
    ]

    async def _fake_session_factory():
        db = AsyncMock()

        # First call: ownership check (fetchone)
        owner_result = MagicMock()
        owner_result.fetchone.return_value = MagicMock()
        # Make row[0] return "00000000-0000-0000-0000-000000000001" (the sub in admin token)
        owner_result.fetchone.return_value.__getitem__ = lambda self, idx: "00000000-0000-0000-0000-000000000001"

        # Second call: history rows (fetchall)
        history_result = MagicMock()
        history_result.fetchall.return_value = [
            MagicMock(
                role=r["role"],
                content=r["content"],
                intent=r["intent"],
                created_at=r["created_at"],
            )
            for r in sample_rows
        ]

        db.execute = AsyncMock(side_effect=[owner_result, history_result])
        db.commit = AsyncMock()
        yield db

    app.dependency_overrides[get_db_session] = _fake_session_factory
    try:
        c = TestClient(app)
        response = c.get(
            "/api/v1/admin-chat/sessions/sess-abc/history",
            headers={"Authorization": f"Bearer {_admin_token()}"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list)
    assert len(body) == 2
    assert body[0]["role"] == "user"
    assert body[1]["role"] == "assistant"
