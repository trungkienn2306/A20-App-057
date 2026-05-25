from __future__ import annotations

import json
from unittest.mock import AsyncMock

import pytest

from src.core import audit_log


@pytest.mark.asyncio
async def test_emit_audit_event_writes_sanitized_stream_payload(monkeypatch) -> None:
    redis = AsyncMock()
    monkeypatch.setattr(audit_log, "get_redis", lambda: redis)

    ok = await audit_log.emit_audit_event(
        event_type="message",
        agent_type="student_agent",
        session_id="00000000-0000-0000-0000-000000000001",
        user_id="00000000-0000-0000-0000-000000000002",
        role="student",
        intent="query",
        success=True,
        latency_ms=42,
        metadata={
            "channel": "rest",
            "block_type": "prompt_injection",
            "password": "secret",
            "authorization": "Bearer token",
            "requires_form": False,
        },
    )

    assert ok is True
    redis.xadd.assert_awaited_once()
    stream_key, payload = redis.xadd.await_args.args
    assert stream_key == audit_log.AUDIT_STREAM_KEY
    assert payload["success"] == "true"
    assert payload["latency_ms"] == "42"
    metadata = json.loads(payload["metadata_json"])
    assert metadata == {
        "block_type": "prompt_injection",
        "channel": "rest",
        "requires_form": "False",
    }
    assert "password" not in payload["metadata_json"]
    assert "authorization" not in payload["metadata_json"]


@pytest.mark.asyncio
async def test_emit_audit_event_returns_false_when_redis_fails(monkeypatch) -> None:
    redis = AsyncMock()
    redis.xadd.side_effect = RuntimeError("redis down")
    monkeypatch.setattr(audit_log, "get_redis", lambda: redis)

    ok = await audit_log.emit_audit_event(
        event_type="error",
        agent_type="admin_agent",
        session_id="00000000-0000-0000-0000-000000000001",
        user_id="00000000-0000-0000-0000-000000000002",
        role="admin",
        intent="pipeline_error",
        success=False,
    )

    assert ok is False


def test_validate_audit_event_reports_missing_required_fields() -> None:
    missing = audit_log.validate_audit_event({"event_id": "abc"})

    assert "event_type" in missing
    assert "session_id" in missing
