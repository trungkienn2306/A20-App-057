from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from types import ModuleType
from typing import Any

import pytest

from src.agents.admin_agent.memory import conversation as admin_conversation
from src.agents.student_agent.memory import conversation as student_conversation


@pytest.fixture(params=[student_conversation, admin_conversation])
def conversation_module(request: pytest.FixtureRequest) -> ModuleType:
    module = request.param
    module._DB_WRITE_LOCKS.clear()
    return module


def _message_args(session_id: str) -> tuple[Any, str, str, str, str, str, datetime]:
    return (
        object,
        session_id,
        "user-1",
        "student",
        "content",
        "intent",
        datetime.now(timezone.utc),
    )


async def _wait_for_waiters(module: ModuleType, session_id: str, waiters: int) -> None:
    async def has_waiters() -> None:
        while module._DB_WRITE_LOCKS.get(session_id).waiters != waiters:
            await asyncio.sleep(0)

    await asyncio.wait_for(has_waiters(), timeout=0.1)


@pytest.mark.asyncio
async def test_db_write_gate_cleans_up_after_concurrent_writes_same_session(
    conversation_module: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = "session-concurrent"
    first_started = asyncio.Event()
    release_first = asyncio.Event()
    calls = 0

    async def fake_write_message(*_args: object) -> None:
        nonlocal calls
        calls += 1
        if calls == 1:
            first_started.set()
            await release_first.wait()

    monkeypatch.setattr(conversation_module, "_db_write_message", fake_write_message)

    first = asyncio.create_task(
        conversation_module._db_write_message_serialized(*_message_args(session_id))
    )
    await first_started.wait()
    second = asyncio.create_task(
        conversation_module._db_write_message_serialized(*_message_args(session_id))
    )
    await _wait_for_waiters(conversation_module, session_id, 2)

    release_first.set()
    await asyncio.gather(first, second)

    assert calls == 2
    assert session_id not in conversation_module._DB_WRITE_LOCKS


@pytest.mark.asyncio
async def test_db_write_gate_cleans_up_when_waiting_task_is_cancelled(
    conversation_module: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = "session-cancelled"
    first_started = asyncio.Event()
    release_first = asyncio.Event()

    async def fake_write_message(*_args: object) -> None:
        first_started.set()
        await release_first.wait()

    monkeypatch.setattr(conversation_module, "_db_write_message", fake_write_message)

    first = asyncio.create_task(
        conversation_module._db_write_message_serialized(*_message_args(session_id))
    )
    await first_started.wait()
    second = asyncio.create_task(
        conversation_module._db_write_message_serialized(*_message_args(session_id))
    )
    await _wait_for_waiters(conversation_module, session_id, 2)

    second.cancel()
    with pytest.raises(asyncio.CancelledError):
        await second

    release_first.set()
    await first

    assert session_id not in conversation_module._DB_WRITE_LOCKS
