from __future__ import annotations

import json
from unittest.mock import AsyncMock

import pytest

from src.workers import audit_consumer


class _BeginContext:
    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class _Session:
    def __init__(self) -> None:
        self.execute = AsyncMock()

    def begin(self) -> _BeginContext:
        return _BeginContext()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class _SessionFactory:
    def __init__(self, session: _Session) -> None:
        self.session = session

    def __call__(self) -> _Session:
        return self.session


def _valid_fields() -> dict[str, str]:
    return {
        "event_id": "00000000-0000-0000-0000-000000000001",
        "event_type": "message",
        "agent_type": "student_agent",
        "session_id": "00000000-0000-0000-0000-000000000002",
        "user_id": "00000000-0000-0000-0000-000000000003",
        "role": "student",
        "intent": "query",
        "created_at": "2026-05-15T08:00:00+00:00",
        "success": "true",
        "latency_ms": "25",
        "metadata_json": json.dumps({"channel": "rest"}),
    }


def test_map_event_to_row_uses_sanitized_legacy_columns() -> None:
    row = audit_consumer.map_event_to_row(_valid_fields())

    assert row["raw_question"] == "[redacted:message]"
    assert row["answer"] == "message"
    assert row["sql_validated"] is True
    assert row["latency_ms"] == 25


@pytest.mark.asyncio
async def test_process_audit_entry_inserts_then_acks(monkeypatch) -> None:
    redis = AsyncMock()
    session = _Session()
    monkeypatch.setattr(audit_consumer, "get_redis", lambda: redis)
    monkeypatch.setattr(audit_consumer, "get_write_session_factory", lambda: _SessionFactory(session))

    processed = await audit_consumer.process_audit_entry("1-0", _valid_fields())

    assert processed is True
    session.execute.assert_awaited_once()
    redis.xack.assert_awaited_once_with(
        audit_consumer.AUDIT_STREAM_KEY,
        audit_consumer.AUDIT_CONSUMER_GROUP,
        "1-0",
    )


@pytest.mark.asyncio
async def test_process_audit_entry_deadletters_missing_required_event(monkeypatch) -> None:
    redis = AsyncMock()
    monkeypatch.setattr(audit_consumer, "get_redis", lambda: redis)

    processed = await audit_consumer.process_audit_entry("1-1", {"event_id": "abc"})

    assert processed is False
    redis.xadd.assert_awaited_once()
    redis.xack.assert_awaited_once_with(
        audit_consumer.AUDIT_STREAM_KEY,
        audit_consumer.AUDIT_CONSUMER_GROUP,
        "1-1",
    )


@pytest.mark.asyncio
async def test_process_audit_entry_deadletters_invalid_uuid(monkeypatch) -> None:
    redis = AsyncMock()
    fields = _valid_fields() | {"session_id": "not-a-uuid"}
    monkeypatch.setattr(audit_consumer, "get_redis", lambda: redis)

    processed = await audit_consumer.process_audit_entry("1-2", fields)

    assert processed is False
    redis.xadd.assert_awaited_once()
    redis.xack.assert_awaited_once_with(
        audit_consumer.AUDIT_STREAM_KEY,
        audit_consumer.AUDIT_CONSUMER_GROUP,
        "1-2",
    )
