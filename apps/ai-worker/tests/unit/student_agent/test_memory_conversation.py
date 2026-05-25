from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

import pytest

from src.agents.student_agent.memory import conversation as conv


class _ScalarResult:
    def __init__(self, value: int | None) -> None:
        self._value = value

    def scalar(self) -> int | None:
        return self._value


class _BeginCtx:
    async def __aenter__(self) -> "_BeginCtx":
        return self

    async def __aexit__(self, *_exc: object) -> None:
        return None


class _Session:
    def __init__(self, scalar_values: list[int | None]) -> None:
        self.scalar_values = scalar_values
        self.execute_calls: list[tuple[object, dict[str, Any]]] = []

    def begin(self) -> _BeginCtx:
        return _BeginCtx()

    async def commit(self) -> None:
        return None

    async def execute(
        self, sql: object, params: dict[str, Any] | None = None
    ) -> _ScalarResult:
        normalized = params or {}
        self.execute_calls.append((sql, normalized))
        sql_text = str(sql)
        if "SET LOCAL lock_timeout" in sql_text or "FOR UPDATE" in sql_text:
            return _ScalarResult(1)
        return _ScalarResult(self.scalar_values.pop(0))


class _SessionFactory:
    def __init__(self, session: _Session) -> None:
        self._session = session

    def __call__(self) -> "_SessionFactory":
        return self

    async def __aenter__(self) -> _Session:
        return self._session

    async def __aexit__(self, *_exc: object) -> None:
        return None


class _RedisPipe:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []

    def rpush(self, key: str, value: str) -> None:
        self.calls.append(("rpush", key, value))

    def expire(self, key: str, ttl: int) -> None:
        self.calls.append(("expire", key, ttl))

    async def execute(self) -> None:
        return None


class _Redis:
    def __init__(self) -> None:
        self.pipe = _RedisPipe()
        self.lrange_calls: list[tuple[str, int, int]] = []

    def pipeline(self) -> _RedisPipe:
        return self.pipe

    async def lrange(self, key: str, start: int, end: int) -> list[str]:
        self.lrange_calls.append((key, start, end))
        return []


@pytest.mark.asyncio
async def test_db_write_message_retries_conflict_until_inserted() -> None:
    session = _Session([None, 1])

    await conv._db_write_message(
        db_session=_SessionFactory(session),
        session_id="sess-1",
        user_id="student-1",
        role="assistant",
        content="reply",
        intent="unknown",
        ts=datetime.now(timezone.utc),
    )

    # Two attempts -> each attempt sets lock timeout + row lock + insert.
    assert len(session.execute_calls) == 6
    assert "SET LOCAL lock_timeout" in str(session.execute_calls[0][0])
    lock_sql_text = str(session.execute_calls[1][0])
    assert "FOR UPDATE" in lock_sql_text
    assert "NOWAIT" not in lock_sql_text
    sql_text = str(session.execute_calls[2][0])
    assert "RETURNING seq_num" in sql_text
    assert "ON CONFLICT (session_id, seq_num) DO NOTHING" in sql_text


@pytest.mark.asyncio
async def test_db_write_message_logs_warning_when_retries_exhausted(caplog: pytest.LogCaptureFixture) -> None:
    session = _Session([None, None, None, None, None])

    with caplog.at_level("WARNING"):
        await conv._db_write_message(
            db_session=_SessionFactory(session),
            session_id="sess-2",
            user_id="student-1",
            role="assistant",
            content="reply",
            intent="unknown",
            ts=datetime.now(timezone.utc),
        )

    # Five attempts -> 5 * (set lock timeout + row lock + insert)
    assert len(session.execute_calls) == 15
    assert "exhausted retries" in caplog.text


@pytest.mark.asyncio
async def test_db_write_message_retries_transient_exception_then_succeeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _RetrySession(_Session):
        def __init__(self) -> None:
            super().__init__([1])
            self._insert_failed = False

        async def execute(
            self, sql: object, params: dict[str, Any] | None = None
        ) -> _ScalarResult:
            sql_text = str(sql)
            if "INSERT INTO chat_messages" in sql_text and not self._insert_failed:
                self._insert_failed = True
                raise RuntimeError("transient lock timeout")
            return await super().execute(sql, params)

    session = _RetrySession()
    monkeypatch.setattr(conv, "_is_retryable_db_error", lambda exc: isinstance(exc, RuntimeError))

    await conv._db_write_message(
        db_session=_SessionFactory(session),
        session_id="sess-transient",
        user_id="student-1",
        role="assistant",
        content="reply",
        intent="unknown",
        ts=datetime.now(timezone.utc),
    )

    assert session._insert_failed is True
    inserts = [call for call in session.execute_calls if "INSERT INTO chat_messages" in str(call[0])]
    assert len(inserts) == 1


@pytest.mark.asyncio
async def test_append_turn_pushes_to_redis_and_tracks_db_task() -> None:
    redis = _Redis()
    tracked: list[asyncio.Task[Any]] = []

    async def _noop(*_args: Any, **_kwargs: Any) -> None:
        return None

    original = conv._db_write_message_serialized
    conv._db_write_message_serialized = _noop
    try:
        await conv.append_turn(
            session_id="sess-1",
            role="user",
            content="hello",
            redis=redis,
            db_session=lambda: None,
            user_id="student-1",
            intent="unknown",
            task_tracker=tracked.append,
        )
        await asyncio.gather(*tracked)
    finally:
        conv._db_write_message_serialized = original

    assert tracked
    assert redis.pipe.calls[0][0] == "rpush"
    assert redis.pipe.calls[1] == ("expire", "student_chat:history:sess-1", 7200)


@pytest.mark.asyncio
async def test_db_writes_are_serialized_per_session() -> None:
    active = 0
    max_active = 0

    async def _slow_write(*_args: Any, **_kwargs: Any) -> None:
        nonlocal active, max_active
        active += 1
        max_active = max(max_active, active)
        await asyncio.sleep(0.01)
        active -= 1

    original = conv._db_write_message
    conv._db_write_message = _slow_write
    try:
        await asyncio.gather(
            conv._db_write_message_serialized(
                db_session=lambda: None,
                session_id="sess-serialize",
                user_id="student-1",
                role="user",
                content="q",
                intent="user_input",
                ts=datetime.now(timezone.utc),
            ),
            conv._db_write_message_serialized(
                db_session=lambda: None,
                session_id="sess-serialize",
                user_id="student-1",
                role="assistant",
                content="a",
                intent="query",
                ts=datetime.now(timezone.utc),
            ),
        )
    finally:
        conv._db_write_message = original

    assert max_active == 1


@pytest.mark.asyncio
async def test_db_writes_for_different_sessions_can_run_in_parallel() -> None:
    active = 0
    max_active = 0

    async def _slow_write(*_args: Any, **_kwargs: Any) -> None:
        nonlocal active, max_active
        active += 1
        max_active = max(max_active, active)
        await asyncio.sleep(0.01)
        active -= 1

    original = conv._db_write_message
    conv._db_write_message = _slow_write
    try:
        await asyncio.gather(
            conv._db_write_message_serialized(
                db_session=lambda: None,
                session_id="sess-a",
                user_id="student-1",
                role="user",
                content="q",
                intent="user_input",
                ts=datetime.now(timezone.utc),
            ),
            conv._db_write_message_serialized(
                db_session=lambda: None,
                session_id="sess-b",
                user_id="student-1",
                role="assistant",
                content="a",
                intent="query",
                ts=datetime.now(timezone.utc),
            ),
        )
    finally:
        conv._db_write_message = original

    assert max_active >= 2


@pytest.mark.asyncio
async def test_db_write_message_retries_when_row_lock_wait_times_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _RetryLockSession(_Session):
        def __init__(self) -> None:
            super().__init__([1])
            self._lock_failed = False

        async def execute(
            self, sql: object, params: dict[str, Any] | None = None
        ) -> _ScalarResult:
            sql_text = str(sql)
            if "FOR UPDATE" in sql_text and not self._lock_failed:
                self._lock_failed = True
                raise RuntimeError("lock timeout")
            return await super().execute(sql, params)

    session = _RetryLockSession()
    monkeypatch.setattr(conv, "_is_retryable_db_error", lambda exc: isinstance(exc, RuntimeError))

    await conv._db_write_message(
        db_session=_SessionFactory(session),
        session_id="sess-lock-timeout",
        user_id="student-1",
        role="assistant",
        content="reply",
        intent="unknown",
        ts=datetime.now(timezone.utc),
    )

    assert session._lock_failed is True
    lock_calls = [call for call in session.execute_calls if "FOR UPDATE" in str(call[0])]
    assert len(lock_calls) == 1


@pytest.mark.asyncio
async def test_load_history_applies_limit_on_redis_path() -> None:
    redis = _Redis()

    await conv.load_history(
        session_id="sess-1",
        redis=redis,
        db_session=None,
        user_id=None,
        limit=5,
    )

    assert redis.lrange_calls == [("student_chat:history:sess-1", -5, -1)]
