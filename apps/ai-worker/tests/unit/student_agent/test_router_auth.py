from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from jose import jwt

from src.core.config import get_settings
from src.main import create_app


_TEST_SECRET = "student-chat-test-secret-32-chars!"
_ALGORITHM = "HS256"


class _AllowedRate:
    allowed = True


class _DeniedRate:
    allowed = False
    reset_at = 0.0


class _DeniedRateWithReset:
    allowed = False

    def __init__(self, reset_at: float) -> None:
        self.reset_at = reset_at


def _student_token(user_id: str = "student-1") -> str:
    payload = {
        "sub": user_id,
        "email": "student@example.com",
        "role": "student",
        "type": "access",
        "exp": datetime.now(timezone.utc) + timedelta(minutes=15),
    }
    return jwt.encode(payload, _TEST_SECRET, algorithm=_ALGORITHM)


@pytest.fixture()
def app(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", _TEST_SECRET)
    monkeypatch.setenv("JWT_ALGORITHM", _ALGORITHM)
    get_settings.cache_clear()

    application = create_app()
    yield application

    get_settings.cache_clear()


def test_student_rest_create_session_accepts_valid_bearer(app, monkeypatch) -> None:
    from src.agents.student_agent import router as student_router

    class _Ctx:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setattr(student_router, "_check_rate_limit", AsyncMock(return_value=_AllowedRate()))
    monkeypatch.setattr(student_router, "get_write_session_factory", lambda: _Ctx)
    monkeypatch.setattr(
        student_router,
        "_create_session_row",
        AsyncMock(return_value=datetime.now(timezone.utc)),
    )

    response = TestClient(app).post(
        "/api/v1/student-chat/sessions",
        headers={"Authorization": f"Bearer {_student_token()}"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["session_id"]


def test_student_rest_create_session_returns_429_when_rate_limited(app, monkeypatch) -> None:
    from src.agents.student_agent import router as student_router

    monkeypatch.setattr("src.core.rate_limiter.time.time", lambda: 100.0)
    monkeypatch.setattr(
        student_router,
        "_check_rate_limit",
        AsyncMock(return_value=_DeniedRateWithReset(110.0)),
    )

    response = TestClient(app).post(
        "/api/v1/student-chat/sessions",
        headers={"Authorization": f"Bearer {_student_token()}"},
    )

    assert response.status_code == 429
    assert response.json()["detail"] == "Rate limit exceeded. Please try again in 10 seconds."


def test_student_rest_create_session_returns_503_when_db_fails(app, monkeypatch) -> None:
    from src.agents.student_agent import router as student_router

    class _Ctx:
        async def __aenter__(self):
            raise RuntimeError("db unavailable")

        async def __aexit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setattr(student_router, "_check_rate_limit", AsyncMock(return_value=_AllowedRate()))
    monkeypatch.setattr(student_router, "get_write_session_factory", lambda: _Ctx)

    response = TestClient(app).post(
        "/api/v1/student-chat/sessions",
        headers={"Authorization": f"Bearer {_student_token()}"},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "Chat session is temporarily unavailable"


def test_student_rest_auth_rejects_invalid_token_with_generic_detail(app) -> None:
    response = TestClient(app).post(
        "/api/v1/student-chat/sessions",
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid token"


def test_student_ws_auth_accepts_valid_token_message(app, monkeypatch) -> None:
    from src.agents.student_agent import router as student_router

    class _Ctx:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setattr(student_router, "_ensure_owned_session", AsyncMock(return_value=None))
    monkeypatch.setattr(student_router, "get_write_session_factory", lambda: _Ctx)
    monkeypatch.setattr(student_router, "_check_rate_limit", AsyncMock(return_value=_AllowedRate()))

    with TestClient(app) as client:
        with client.websocket_connect("/api/v1/student-chat/ws/test-session-1") as websocket:
            websocket.send_json({"type": "auth", "token": _student_token()})
            auth_message = websocket.receive_json()

            assert auth_message["type"] == "auth_ok"
            assert auth_message["user_id"] == "student-1"


def test_student_ws_auth_rejects_rate_limited_user(app, monkeypatch) -> None:
    from src.agents.student_agent import router as student_router

    monkeypatch.setattr("src.core.rate_limiter.time.time", lambda: 100.0)
    monkeypatch.setattr(
        student_router,
        "_check_rate_limit",
        AsyncMock(return_value=_DeniedRateWithReset(107.0)),
    )

    with TestClient(app) as client:
        with client.websocket_connect("/api/v1/student-chat/ws/test-rate-limited-auth") as websocket:
            websocket.send_json({"type": "auth", "token": _student_token()})
            error = websocket.receive_json()
            assert error == {
                "type": "error",
                "detail": "Rate limit exceeded. Please try again in 7 seconds.",
            }


def test_student_rest_message_returns_503_when_pipeline_busy(app, monkeypatch) -> None:
    from src.agents.student_agent import router as student_router

    class _Ctx:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setattr(student_router, "_ensure_owned_session", AsyncMock(return_value=None))
    monkeypatch.setattr(student_router, "get_write_session_factory", lambda: _Ctx)
    monkeypatch.setattr(student_router, "_PIPELINE_SEM", asyncio.Semaphore(0))
    monkeypatch.setattr(student_router, "PIPELINE_SEM_TIMEOUT_SECONDS", 0.01)

    response = TestClient(app).post(
        "/api/v1/student-chat/message",
        headers={"Authorization": f"Bearer {_student_token()}"},
        json={"message": "hello"},
    )

    assert response.status_code == 503
    assert "pipeline is busy" in response.json()["detail"].lower()


def test_student_ws_message_emits_busy_error_when_pipeline_busy(app, monkeypatch) -> None:
    from src.agents.student_agent import router as student_router

    class _Ctx:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    class _Allowed:
        allowed = True

    monkeypatch.setattr(student_router, "_ensure_owned_session", AsyncMock(return_value=None))
    monkeypatch.setattr(student_router, "get_write_session_factory", lambda: _Ctx)
    monkeypatch.setattr(student_router, "_check_rate_limit", AsyncMock(return_value=_Allowed()))
    monkeypatch.setattr(student_router, "_PIPELINE_SEM", asyncio.Semaphore(0))
    monkeypatch.setattr(student_router, "PIPELINE_SEM_TIMEOUT_SECONDS", 0.01)

    with TestClient(app) as client:
        with client.websocket_connect("/api/v1/student-chat/ws/test-busy-session") as websocket:
            websocket.send_json({"type": "auth", "token": _student_token()})
            auth_message = websocket.receive_json()
            assert auth_message["type"] == "auth_ok"

            websocket.send_json({"message": "hello"})
            busy_error = websocket.receive_json()
            assert busy_error["type"] == "error"
            assert busy_error["detail"] == "chat pipeline busy"


def test_student_ws_message_streams_agent_tokens_before_done(app, monkeypatch) -> None:
    from src.agents.student_agent import router as student_router

    class _Ctx:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    class _Allowed:
        allowed = True

    async def _stream(*_args: object, **_kwargs: object):
        yield {"type": "token", "tokens": "Xin "}
        yield {"type": "token", "tokens": "chào"}
        yield {
            "type": "final",
            "answer": "Xin chào",
            "requires_form": False,
            "form_payload": None,
            "intent": "query",
        }

    monkeypatch.setattr(student_router, "_ensure_owned_session", AsyncMock(return_value=None))
    monkeypatch.setattr(student_router, "get_write_session_factory", lambda: _Ctx)
    monkeypatch.setattr(student_router, "_check_rate_limit", AsyncMock(return_value=_Allowed()))
    monkeypatch.setattr(student_router, "_invoke_agent_stream", _stream)
    monkeypatch.setattr(student_router, "_persist_turn", AsyncMock(return_value=None))

    with TestClient(app) as client:
        with client.websocket_connect("/api/v1/student-chat/ws/test-token-stream") as websocket:
            websocket.send_json({"type": "auth", "token": _student_token()})
            assert websocket.receive_json()["type"] == "auth_ok"

            websocket.send_json({"message": "hello"})
            assert websocket.receive_json() == {
                "type": "progress",
                "message": student_router.PROGRESS_SEARCHING_MESSAGE,
            }
            assert websocket.receive_json() == {
                "type": "progress",
                "message": student_router.PROGRESS_GENERATING_MESSAGE,
            }
            assert websocket.receive_json() == {"type": "stream", "tokens": "Xin "}
            assert websocket.receive_json() == {"type": "stream", "tokens": "chào"}
            done = websocket.receive_json()
            assert done["type"] == "done"
            assert done["intent"] == "query"


def test_student_ws_form_result_streams_resume_tokens_before_done(app, monkeypatch) -> None:
    from src.agents.student_agent import router as student_router

    class _Ctx:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    async def _stream(*_args: object, **_kwargs: object):
        yield {"type": "token", "tokens": "Đã "}
        yield {"type": "token", "tokens": "nhận"}
        yield {"type": "final", "answer": "Đã nhận", "intent": "form_submitted"}

    monkeypatch.setattr(student_router, "_ensure_owned_session", AsyncMock(return_value=None))
    monkeypatch.setattr(student_router, "get_write_session_factory", lambda: _Ctx)
    monkeypatch.setattr(student_router, "_check_rate_limit", AsyncMock(return_value=_AllowedRate()))
    monkeypatch.setattr(student_router, "_get_pending_form", AsyncMock(return_value={"action": "show_form", "doc_type_id": "type-1"}))
    monkeypatch.setattr(
        student_router,
        "_verify_submitted_document_for_pending_form",
        AsyncMock(return_value=(True, "ok", "PENDING_REVIEW_MANUAL")),
    )
    monkeypatch.setattr(student_router, "_resume_agent_after_form_stream", _stream)
    monkeypatch.setattr(student_router, "_persist_turn", AsyncMock(return_value=None))

    with TestClient(app) as client:
        with client.websocket_connect("/api/v1/student-chat/ws/test-resume-token-stream") as websocket:
            websocket.send_json({"type": "auth", "token": _student_token()})
            assert websocket.receive_json()["type"] == "auth_ok"

            websocket.send_json({"type": "form_result", "success": True, "document_id": "doc-1"})
            assert websocket.receive_json() == {
                "type": "progress",
                "message": student_router.PROGRESS_UPDATING_FORM_MESSAGE,
            }
            assert websocket.receive_json() == {
                "type": "progress",
                "message": student_router.PROGRESS_GENERATING_MESSAGE,
            }
            assert websocket.receive_json() == {"type": "stream", "tokens": "Đã "}
            assert websocket.receive_json() == {"type": "stream", "tokens": "nhận"}
            done = websocket.receive_json()
            assert done["type"] == "done"
            assert done["intent"] == "form_submitted"


def test_student_ws_form_result_requires_verified_document(app, monkeypatch) -> None:
    from src.agents.student_agent import router as student_router

    class _Ctx:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    async def _resume(*_args: object, **_kwargs: object):
        raise AssertionError("resume should not be called")
        yield {}

    verify = AsyncMock(return_value=(False, "missing_document_id", None))
    monkeypatch.setattr(student_router, "_ensure_owned_session", AsyncMock(return_value=None))
    monkeypatch.setattr(student_router, "get_write_session_factory", lambda: _Ctx)
    monkeypatch.setattr(student_router, "_check_rate_limit", AsyncMock(return_value=_AllowedRate()))
    monkeypatch.setattr(student_router, "_get_pending_form", AsyncMock(return_value={"action": "show_form", "doc_type_id": "type-1"}))
    monkeypatch.setattr(student_router, "_verify_submitted_document_for_pending_form", verify)
    monkeypatch.setattr(student_router, "_resume_agent_after_form_stream", _resume)

    with TestClient(app) as client:
        with client.websocket_connect("/api/v1/student-chat/ws/test-form-verification") as websocket:
            websocket.send_json({"type": "auth", "token": _student_token()})
            assert websocket.receive_json()["type"] == "auth_ok"

            websocket.send_json({"type": "form_result", "success": True})
            error = websocket.receive_json()
            assert error["type"] == "error"
            assert "xác minh" in error["detail"]

    verify.assert_awaited_once()


def test_student_ws_form_result_emits_busy_error_when_pipeline_busy(app, monkeypatch) -> None:
    from src.agents.student_agent import router as student_router

    class _Ctx:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setattr(student_router, "_ensure_owned_session", AsyncMock(return_value=None))
    monkeypatch.setattr(student_router, "get_write_session_factory", lambda: _Ctx)
    monkeypatch.setattr(student_router, "_check_rate_limit", AsyncMock(return_value=_AllowedRate()))
    monkeypatch.setattr(student_router, "_PIPELINE_SEM", asyncio.Semaphore(0))
    monkeypatch.setattr(student_router, "PIPELINE_SEM_TIMEOUT_SECONDS", 0.01)
    monkeypatch.setattr(student_router, "_get_pending_form", AsyncMock(return_value={"action": "show_form", "doc_type_id": "type-1"}))
    monkeypatch.setattr(
        student_router,
        "_verify_submitted_document_for_pending_form",
        AsyncMock(return_value=(True, "ok", "PENDING_REVIEW_MANUAL")),
    )

    with TestClient(app) as client:
        with client.websocket_connect("/api/v1/student-chat/ws/test-busy-form-session") as websocket:
            websocket.send_json({"type": "auth", "token": _student_token()})
            auth_message = websocket.receive_json()
            assert auth_message["type"] == "auth_ok"

            websocket.send_json({"type": "form_result", "success": True, "document_id": "doc-1"})
            busy_error = websocket.receive_json()
            assert busy_error["type"] == "error"
            assert busy_error["detail"] == "chat pipeline busy"


# ──────────────────────────────────────────────────────────────────────────────
# Invoke timeout tests
# ──────────────────────────────────────────────────────────────────────────────


def test_student_rest_message_returns_503_on_invoke_timeout(app, monkeypatch) -> None:
    """When _invoke_agent runs longer than PIPELINE_INVOKE_TIMEOUT_SECONDS, REST returns 503
    with a timeout-specific message (not 'pipeline is busy')."""
    from src.agents.student_agent import router as student_router

    class _Ctx:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    async def _slow_invoke(*_args: object, **_kwargs: object) -> dict:
        await asyncio.sleep(0.2)
        return {"answer": "never", "requires_form": False, "form_payload": None, "intent": "query"}

    monkeypatch.setattr(student_router, "_ensure_owned_session", AsyncMock(return_value=None))
    monkeypatch.setattr(student_router, "get_write_session_factory", lambda: _Ctx)
    monkeypatch.setattr(student_router, "_check_rate_limit", AsyncMock(return_value=_AllowedRate()))
    monkeypatch.setattr(student_router, "_invoke_agent", _slow_invoke)
    monkeypatch.setattr(student_router, "PIPELINE_INVOKE_TIMEOUT_SECONDS", 0.01)

    response = TestClient(app).post(
        "/api/v1/student-chat/message",
        headers={"Authorization": f"Bearer {_student_token()}"},
        json={"message": "hello"},
    )

    assert response.status_code == 503
    detail = response.json()["detail"].lower()
    assert "busy" not in detail
    assert "time" in detail or "long" in detail


def test_student_ws_message_emits_timeout_error_on_invoke_timeout(app, monkeypatch) -> None:
    """When _invoke_agent_stream times out on WebSocket, error detail must not say 'chat pipeline busy'."""
    from src.agents.student_agent import router as student_router

    class _Ctx:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    class _Allowed:
        allowed = True

    async def _slow_invoke(*_args: object, **_kwargs: object):
        await asyncio.sleep(0.2)
        yield {"type": "final", "answer": "never", "requires_form": False, "intent": "query"}

    monkeypatch.setattr(student_router, "_ensure_owned_session", AsyncMock(return_value=None))
    monkeypatch.setattr(student_router, "get_write_session_factory", lambda: _Ctx)
    monkeypatch.setattr(student_router, "_check_rate_limit", AsyncMock(return_value=_Allowed()))
    monkeypatch.setattr(student_router, "_invoke_agent_stream", _slow_invoke)
    monkeypatch.setattr(student_router, "PIPELINE_INVOKE_TIMEOUT_SECONDS", 0.01)

    with TestClient(app) as client:
        with client.websocket_connect("/api/v1/student-chat/ws/test-invoke-timeout") as websocket:
            websocket.send_json({"type": "auth", "token": _student_token()})
            assert websocket.receive_json()["type"] == "auth_ok"

            websocket.send_json({"message": "hello"})
            progress_msg = websocket.receive_json()
            assert progress_msg["type"] == "progress"
            error_msg = websocket.receive_json()
            assert error_msg["type"] == "error"
            assert error_msg["detail"] != "chat pipeline busy"


def test_student_ws_form_result_emits_timeout_error_on_invoke_timeout(app, monkeypatch) -> None:
    """When _resume_agent_after_form_stream times out, error detail must not say 'chat pipeline busy'."""
    from src.agents.student_agent import router as student_router

    class _Ctx:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    async def _slow_resume(*_args: object, **_kwargs: object):
        await asyncio.sleep(0.2)
        yield {"type": "final", "answer": "never", "intent": "form_submitted"}

    monkeypatch.setattr(student_router, "_ensure_owned_session", AsyncMock(return_value=None))
    monkeypatch.setattr(student_router, "get_write_session_factory", lambda: _Ctx)
    monkeypatch.setattr(student_router, "_check_rate_limit", AsyncMock(return_value=_AllowedRate()))
    monkeypatch.setattr(student_router, "_resume_agent_after_form_stream", _slow_resume)
    monkeypatch.setattr(student_router, "_get_pending_form", AsyncMock(return_value={"action": "show_form", "doc_type_id": "type-1"}))
    monkeypatch.setattr(
        student_router,
        "_verify_submitted_document_for_pending_form",
        AsyncMock(return_value=(True, "ok", "PENDING_REVIEW_MANUAL")),
    )
    monkeypatch.setattr(student_router, "PIPELINE_INVOKE_TIMEOUT_SECONDS", 0.01)

    with TestClient(app) as client:
        with client.websocket_connect("/api/v1/student-chat/ws/test-resume-timeout") as websocket:
            websocket.send_json({"type": "auth", "token": _student_token()})
            assert websocket.receive_json()["type"] == "auth_ok"

            websocket.send_json({"type": "form_result", "success": True, "document_id": "doc-1"})
            progress_msg = websocket.receive_json()
            assert progress_msg["type"] == "progress"
            error_msg = websocket.receive_json()
            assert error_msg["type"] == "error"
            assert error_msg["detail"] != "chat pipeline busy"


def test_slow_invoke_task_is_cancelled_on_invoke_timeout(app, monkeypatch) -> None:
    """The internal asyncio.Task must receive CancelledError when invoke times out."""
    from src.agents.student_agent import router as student_router

    cancelled_flag: list[bool] = []

    async def _slow_and_detect_cancel(*_args: object, **_kwargs: object) -> dict:
        try:
            await asyncio.sleep(0.5)
        except asyncio.CancelledError:
            cancelled_flag.append(True)
            raise
        return {"answer": "never", "requires_form": False, "form_payload": None, "intent": "query"}

    monkeypatch.setattr(student_router, "_invoke_agent", _slow_and_detect_cancel)
    monkeypatch.setattr(student_router, "PIPELINE_INVOKE_TIMEOUT_SECONDS", 0.01)

    with pytest.raises(student_router.PipelineInvokeTimeoutError):
        import asyncio as _asyncio
        _asyncio.run(
            student_router._run_pipeline_call("hello", {"id": "u1", "email": "", "role": "student"}, "s1")
        )

    assert cancelled_flag == [True]
