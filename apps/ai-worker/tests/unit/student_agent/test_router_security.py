"""Security regression tests for student_agent router helpers."""
from __future__ import annotations

import asyncio
import contextlib
from contextlib import nullcontext
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest

from src.agents.student_agent import agent as agent_module
from src.agents.student_agent import router
from src.agents.student_agent.tools import form_tools


class _Result:
    def __init__(self, row: tuple[str] | None) -> None:
        self._row = row

    def fetchone(self) -> tuple[str] | None:
        return self._row


class _Db:
    def __init__(self, owner: str | None) -> None:
        self.calls: list[tuple[object, dict[str, Any]]] = []
        self._owner = owner

    async def execute(self, sql: object, params: dict[str, Any]) -> _Result:
        self.calls.append((sql, params))
        if "SELECT user_id FROM chat_sessions" in str(sql):
            return _Result((self._owner,) if self._owner else None)
        return _Result(None)

    async def commit(self) -> None:
        return None


class _Redis:
    def __init__(self) -> None:
        self.keys: list[str] = []
        self.values: dict[str, str] = {}
        self.deleted: list[str] = []

    async def set(self, key: str, value: str, ex: int) -> None:
        self.keys.append(key)
        self.values = {**self.values, key: value}

    async def get(self, key: str) -> str | None:
        return self.values.get(key)

    async def delete(self, key: str) -> None:
        self.deleted.append(key)
        self.values = {k: v for k, v in self.values.items() if k != key}

    async def lrange(self, _key: str, _start: int, _end: int) -> list[str]:
        return []


class _FakeObservation:
    def __init__(self) -> None:
        self.updated_output: dict[str, Any] | None = None

    def __enter__(self) -> "_FakeObservation":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def update(self, output: dict[str, Any]) -> None:
        self.updated_output = output


class _FakeLangfuseClient:
    def __init__(self) -> None:
        self.observation_calls: list[dict[str, Any]] = []
        self.last_observation = _FakeObservation()

    def start_as_current_observation(self, **kwargs: Any) -> _FakeObservation:
        self.observation_calls.append(kwargs)
        return self.last_observation


class _RowsResult:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def mappings(self) -> "_RowsResult":
        return self

    def all(self) -> list[dict[str, Any]]:
        return self._rows

    def first(self) -> dict[str, Any] | None:
        return self._rows[0] if self._rows else None


async def _wait_for_session_lock_cleanup(session_id: str) -> None:
    while session_id in router._PIPELINE_SESSION_LOCKS:
        await asyncio.sleep(0)


async def _idle_task() -> None:
    await asyncio.sleep(60)


class _SessionFactory:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows
        self.calls: list[tuple[tuple[object, ...], dict[str, Any]]] = []

    def __call__(self) -> "_SessionFactory":
        return self

    async def __aenter__(self) -> "_SessionFactory":
        return self

    async def __aexit__(self, *_exc: object) -> None:
        return None

    async def execute(self, *args: object, **kwargs: Any) -> _RowsResult:
        self.calls.append((args, kwargs))
        return _RowsResult(self._rows)


@pytest.mark.asyncio
async def test_verify_submitted_document_accepts_owned_matching_inflight_document(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_factory = _SessionFactory(
        [
            {
                "id": "doc-1",
                "student_id": "student-1",
                "doc_type_id": "type-1",
                "status": "ROUTED_STEP_0",
            }
        ]
    )
    monkeypatch.setattr(router, "get_write_session_factory", lambda: session_factory)

    verified, error_code, status = await router._verify_submitted_document_for_pending_form(
        user_id="student-1",
        document_id="doc-1",
        pending={"doc_type_id": "type-1"},
    )

    args, _kwargs = session_factory.calls[0]
    assert verified is True
    assert error_code == "ok"
    assert status == "ROUTED_STEP_0"
    assert "WHERE id = :document_id" in str(args[0])


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("document_id", "rows", "pending", "expected_error"),
    [
        ("", [], {"doc_type_id": "type-1"}, "missing_document_id"),
        ("doc-1", [], {"doc_type_id": "type-1"}, "document_not_found"),
        (
            "doc-1",
            [{"student_id": "student-2", "doc_type_id": "type-1", "status": "ROUTED_STEP_0"}],
            {"doc_type_id": "type-1"},
            "document_owner_mismatch",
        ),
        (
            "doc-1",
            [{"student_id": "student-1", "doc_type_id": "type-2", "status": "ROUTED_STEP_0"}],
            {"doc_type_id": "type-1"},
            "document_type_mismatch",
        ),
        (
            "doc-1",
            [{"student_id": "student-1", "doc_type_id": "type-1", "status": "APPROVED_FINAL"}],
            {"doc_type_id": "type-1"},
            "document_status_not_allowed",
        ),
        ("doc-1", [], {}, "missing_pending_doc_type"),
    ],
)
async def test_verify_submitted_document_rejects_invalid_result(
    monkeypatch: pytest.MonkeyPatch,
    document_id: str,
    rows: list[dict[str, Any]],
    pending: dict[str, Any],
    expected_error: str,
) -> None:
    monkeypatch.setattr(router, "get_write_session_factory", lambda: _SessionFactory(rows))

    verified, error_code, _status = await router._verify_submitted_document_for_pending_form(
        user_id="student-1",
        document_id=document_id,
        pending=pending,
    )

    assert verified is False
    assert error_code == expected_error


@pytest.mark.asyncio
async def test_get_session_owner_scopes_to_student_agent() -> None:
    db = _Db("student-1")

    owner = await router._get_session_owner(db, "session-1")

    sql, params = db.calls[0]
    assert owner == "student-1"
    assert "agent_type = 'student_agent'" in str(sql)
    assert params == {"sid": "session-1"}


@pytest.mark.asyncio
async def test_ensure_owned_session_returns_when_owner_matches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = _Db("student-1")
    get_owner = AsyncMock(return_value="student-1")
    create_session = AsyncMock()
    monkeypatch.setattr(router, "_get_session_owner", get_owner)
    monkeypatch.setattr(router, "_create_session_row", create_session)

    await router._ensure_owned_session(db, session_id="session-1", user_id="student-1")

    get_owner.assert_awaited_once_with(db, "session-1")
    create_session.assert_not_awaited()


@pytest.mark.asyncio
async def test_ensure_owned_session_rejects_other_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = _Db("student-2")
    get_owner = AsyncMock(return_value="student-2")
    create_session = AsyncMock()
    monkeypatch.setattr(router, "_get_session_owner", get_owner)
    monkeypatch.setattr(router, "_create_session_row", create_session)

    with pytest.raises(PermissionError):
        await router._ensure_owned_session(db, session_id="session-1", user_id="student-1")

    get_owner.assert_awaited_once_with(db, "session-1")
    create_session.assert_not_awaited()


@pytest.mark.asyncio
async def test_ensure_owned_session_creates_missing_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = _Db(None)
    get_owner = AsyncMock(side_effect=[None, "student-1"])
    create_session = AsyncMock()
    monkeypatch.setattr(router, "_get_session_owner", get_owner)
    monkeypatch.setattr(router, "_create_session_row", create_session)

    await router._ensure_owned_session(db, session_id="session-1", user_id="student-1")

    assert get_owner.await_count == 2
    create_session.assert_awaited_once_with(
        db, session_id="session-1", user_id="student-1"
    )


def test_agent_thread_id_namespaces_by_user_and_session() -> None:
    assert router._agent_thread_id("student-1", "session-1") == "student:student-1:session-1"


@pytest.mark.asyncio
async def test_track_drops_new_background_task_when_at_max(monkeypatch: pytest.MonkeyPatch) -> None:
    existing_tasks = {asyncio.create_task(_idle_task()) for _ in range(3)}
    new_task = asyncio.create_task(_idle_task())
    router._BACKGROUND_TASKS.clear()
    router._BACKGROUND_TASKS.update(existing_tasks)
    monkeypatch.setattr(router, "MAX_BACKGROUND_TASKS", len(existing_tasks))

    router._track(new_task)

    assert router._BACKGROUND_TASKS == existing_tasks
    assert new_task.cancelled() or new_task.cancelling() > 0

    for task in [*existing_tasks, new_task]:
        task.cancel()
    await asyncio.gather(*existing_tasks, new_task, return_exceptions=True)
    router._BACKGROUND_TASKS.clear()


@pytest.mark.asyncio
async def test_track_keeps_critical_background_task_when_at_max(monkeypatch: pytest.MonkeyPatch) -> None:
    existing_tasks = {asyncio.create_task(_idle_task()) for _ in range(3)}
    critical_task = asyncio.create_task(_idle_task())
    router._BACKGROUND_TASKS.clear()
    router._BACKGROUND_TASKS.update(existing_tasks)
    monkeypatch.setattr(router, "MAX_BACKGROUND_TASKS", len(existing_tasks))

    router._track(critical_task, critical=True)

    assert critical_task in router._BACKGROUND_TASKS

    for task in [*existing_tasks, critical_task]:
        task.cancel()
    await asyncio.gather(*existing_tasks, critical_task, return_exceptions=True)
    router._BACKGROUND_TASKS.clear()


@pytest.mark.asyncio
async def test_track_removes_completed_task_and_logs_exception(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    logged: list[BaseException] = []

    async def failing_task() -> None:
        raise RuntimeError("boom")

    def fake_exception(_message: str, exc_info: BaseException) -> None:
        logged.append(exc_info)

    router._BACKGROUND_TASKS.clear()
    monkeypatch.setattr(router.logger, "exception", fake_exception)
    task = asyncio.create_task(failing_task())

    router._track(task)
    await asyncio.gather(task, return_exceptions=True)
    await asyncio.sleep(0)

    assert task not in router._BACKGROUND_TASKS
    assert [exc.__class__.__name__ for exc in logged] == ["RuntimeError"]


@pytest.mark.asyncio
async def test_run_bounded_pipeline_call_does_not_hang_when_cancel_is_swallowed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    semaphore = asyncio.Semaphore(1)
    allow_stop = asyncio.Event()
    router._BACKGROUND_TASKS.clear()
    router._PIPELINE_SESSION_LOCKS.clear()
    monkeypatch.setattr(router, "_PIPELINE_SEM", semaphore)
    monkeypatch.setattr(router, "PIPELINE_SEM_TIMEOUT_SECONDS", 0.01)
    monkeypatch.setattr(router, "PIPELINE_INVOKE_TIMEOUT_SECONDS", 0.01)
    monkeypatch.setattr(router, "PIPELINE_CANCEL_GRACE_SECONDS", 0.01, raising=False)

    async def ignores_cancel() -> dict[str, Any]:
        while True:
            try:
                await asyncio.sleep(1)
            except asyncio.CancelledError:
                await allow_stop.wait()
                raise

    with pytest.raises(router.PipelineInvokeTimeoutError):
        await asyncio.wait_for(
            router._run_bounded_pipeline_call(
                "session-1",
                "message",
                ignores_cancel,
                owner_key="student-1",
            ),
            timeout=0.2,
        )

    with pytest.raises(asyncio.TimeoutError):
        await asyncio.wait_for(semaphore.acquire(), timeout=0.01)

    assert "student-1" in router._PIPELINE_SESSION_LOCKS
    with pytest.raises(router.PipelineBusyError):
        await router._run_bounded_pipeline_call(
            "session-2",
            "message",
            ignores_cancel,
            owner_key="student-1",
        )

    background_tasks = set(router._BACKGROUND_TASKS)
    assert len(background_tasks) == 1
    allow_stop.set()
    await asyncio.gather(*background_tasks, return_exceptions=True)
    await asyncio.wait_for(semaphore.acquire(), timeout=0.05)
    semaphore.release()
    await asyncio.wait_for(_wait_for_session_lock_cleanup("student-1"), timeout=0.05)


@pytest.mark.asyncio
async def test_run_bounded_pipeline_stream_releases_resources_when_cancelled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _Settings:
        pipeline_distributed_locks_enabled = False

    sem = asyncio.Semaphore(1)
    started = asyncio.Event()
    cancelled = asyncio.Event()

    async def stream():
        try:
            started.set()
            await asyncio.sleep(1)
            yield {"type": "token", "tokens": "late"}
        except asyncio.CancelledError:
            cancelled.set()
            raise

    monkeypatch.setattr(router, "get_settings", lambda: _Settings())
    monkeypatch.setattr(router, "_PIPELINE_SEM", sem)
    monkeypatch.setattr(router, "PIPELINE_INVOKE_TIMEOUT_SECONDS", 1.0)
    router._PIPELINE_SESSION_LOCKS.clear()

    async def consume() -> None:
        async for _ in router._run_bounded_pipeline_stream(
            "session-cancel",
            "message",
            stream,
            owner_key="student-cancel",
        ):
            pass

    task = asyncio.create_task(consume())
    await asyncio.wait_for(started.wait(), timeout=0.1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert cancelled.is_set()
    await asyncio.wait_for(sem.acquire(), timeout=0.1)
    sem.release()
    await asyncio.wait_for(_wait_for_session_lock_cleanup("student-cancel"), timeout=0.1)


@pytest.mark.asyncio
async def test_run_bounded_pipeline_stream_stops_when_lease_is_lost(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _Settings:
        pipeline_distributed_locks_enabled = True

    class _Lease:
        def __init__(self) -> None:
            self.lost = asyncio.Event()
            self.released = False

        async def wait_lost(self) -> None:
            await self.lost.wait()

        async def release(self) -> None:
            self.released = True

    lease = _Lease()

    async def acquire(**_kwargs: Any) -> _Lease:
        return lease

    async def stream():
        lease.lost.set()
        await asyncio.sleep(1)
        yield {"type": "token", "tokens": "late"}

    monkeypatch.setattr(router, "get_settings", lambda: _Settings())
    monkeypatch.setattr(router._PIPELINE_LIMITER, "acquire", acquire)
    monkeypatch.setattr(router, "PIPELINE_INVOKE_TIMEOUT_SECONDS", 0.2)

    with pytest.raises(router.PipelineInvokeTimeoutError):
        async for _ in router._run_bounded_pipeline_stream(
            "session-1",
            "message",
            stream,
            owner_key="student-1",
        ):
            pass

    assert lease.released is True


@pytest.mark.asyncio
async def test_store_pending_form_keys_by_user_and_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    redis = _Redis()
    monkeypatch.setattr(router, "get_redis", lambda: redis)

    await router._store_pending_form("student-1", "session-1", {"doc_type_id": "type-1"})

    assert redis.keys == ["student_hitl:student-1:session-1"]


@pytest.mark.asyncio
async def test_hydrate_form_payload_loads_schema_for_minimal_interrupt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_load_by_identifier(user_id: str, doc_type_id_or_name: str) -> dict[str, Any]:
        return {
            "action": "show_form",
            "doc_type_id": "00000000-0000-0000-0001-000000000001",
            "doc_type_name": "Đơn xin nghỉ học",
            "form_schema": {
                "fields": [
                    {
                        "id": "reason",
                        "type": "PARAGRAPH",
                        "label": "Lý do",
                        "required": True,
                    }
                ]
            },
            "user_id": user_id,
        }

    monkeypatch.setattr(form_tools, "load_document_submission_payload_by_identifier", fake_load_by_identifier)

    payload = await router._hydrate_form_payload(
        {
            "action": "show_form",
            "doc_type_id": "leave-request",
            "doc_type_name": "",
            "form_schema": {},
        },
        "student-1",
    )

    assert payload is not None
    assert payload["doc_type_id"] == "00000000-0000-0000-0001-000000000001"
    assert payload["doc_type_name"] == "Đơn xin nghỉ học"
    assert payload["form_schema"]["fields"][0]["id"] == "reason"


@pytest.mark.asyncio
async def test_hydrate_form_payload_returns_error_when_unknown_doc_type(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_load_by_identifier(_user_id: str, _doc_type_id_or_name: str) -> dict[str, Any]:
        return {
            "action": "error",
            "message": "Không xác định được loại hồ sơ bạn muốn nộp.",
        }

    monkeypatch.setattr(form_tools, "load_document_submission_payload_by_identifier", fake_load_by_identifier)

    payload = await router._hydrate_form_payload(
        {
            "action": "show_form",
            "doc_type_id": "loai-ho-so-khong-ton-tai",
            "doc_type_name": "",
            "form_schema": {},
        },
        "student-1",
    )

    assert payload is not None
    assert payload["action"] == "error"
    assert "Không xác định được loại hồ sơ" in payload["message"]


def test_direct_form_identifier_strips_submission_intent() -> None:
    assert router._direct_form_identifier("em muốn nộp đơn xin nghỉ học") == "xin nghỉ học"
    assert router._direct_form_identifier("cần nộp hồ sơ học bổng") == "học bổng"
    assert router._direct_form_identifier("Em muốn nộp đơn") == ""


@pytest.mark.asyncio
async def test_direct_form_request_loads_canonical_form_schema(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen_identifier: list[str] = []

    async def fake_load(user_id: str, identifier: str) -> dict[str, Any]:
        seen_identifier.append(identifier)
        return {
            "action": "show_form",
            "doc_type_id": "type-1",
            "doc_type_name": "Đơn xin nghỉ học",
            "form_schema": {
                "fields": [
                    {
                        "id": "ly_do",
                        "type": "PARAGRAPH",
                        "label": "Lý do nghỉ học",
                        "required": True,
                    }
                ]
            },
            "user_id": user_id,
        }

    monkeypatch.setattr(form_tools, "load_document_submission_payload_by_identifier", fake_load)

    payload = await router._try_direct_form_request(
        "em muốn nộp đơn xin nghỉ học",
        "student-1",
        "session-1",
    )

    assert payload is not None
    assert seen_identifier == ["xin nghỉ học"]
    assert payload["action"] == "show_form"
    assert payload["doc_type_name"] == "Đơn xin nghỉ học"
    assert payload["form_schema"]["fields"][0]["id"] == "ly_do"


@pytest.mark.asyncio
async def test_direct_form_request_surfaces_ambiguity_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_load(_user_id: str, _identifier: str) -> dict[str, Any]:
        return {
            "action": "error",
            "message": "Có nhiều loại hồ sơ phù hợp, vui lòng chọn rõ một loại.",
        }

    monkeypatch.setattr(form_tools, "load_document_submission_payload_by_identifier", fake_load)

    payload = await router._try_direct_form_request(
        "em muốn nộp đơn điểm",
        "student-1",
        "session-1",
    )

    assert payload is not None
    assert payload["action"] == "error"
    assert "Có nhiều loại hồ sơ" in payload["message"]


@pytest.mark.asyncio
async def test_explicit_grade_complaint_form_request_opens_form(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    redis = _Redis()

    async def fake_load(user_id: str, _identifier: str) -> dict[str, Any]:
        return {
            "action": "show_form",
            "doc_type_id": "type-1",
            "doc_type_name": "Đơn khiếu nại điểm thi",
            "form_schema": {"fields": []},
            "user_id": user_id,
        }

    monkeypatch.setattr(router, "get_redis", lambda: redis)
    monkeypatch.setattr(form_tools, "load_document_submission_payload_by_identifier", fake_load)

    result = await router._invoke_agent(
        "em muốn nộp Đơn khiếu nại điểm thi",
        {"id": "student-1"},
        "session-1",
    )

    assert result["requires_form"] is True
    assert result["answer"] is None
    assert result["form_payload"]["doc_type_name"] == "Đơn khiếu nại điểm thi"


@pytest.mark.asyncio
async def test_document_list_query_uses_fast_path_without_agent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    answer = (
        "Danh sách hồ sơ của bạn (1 hồ sơ):\n"
        "  [Mã hồ sơ doc-1] Xác nhận sinh viên | Loại: Xác nhận sinh viên "
        "| Hình thức: EFORM | Trạng thái: Đang xử lý | Ngày tạo: 17/05/2026 08:30"
    )
    get_my_documents = AsyncMock(return_value=answer)
    build_agent = Mock()
    run_agent = AsyncMock()
    load_history = AsyncMock(return_value=[])
    emit_trace = Mock()

    monkeypatch.setattr(router, "get_redis", Mock())
    monkeypatch.setattr(router, "_mem_load_history", load_history)
    monkeypatch.setattr(agent_module, "build_agent", build_agent)
    monkeypatch.setattr(agent_module, "run_agent", run_agent)
    monkeypatch.setattr(router, "_get_my_documents_for_fast_path", get_my_documents)
    monkeypatch.setattr(router, "emit_langfuse_trace_event", emit_trace)

    result = await router._invoke_agent(
        "Liệt kê các hồ sơ gần đây của tôi",
        {"id": "student-1"},
        "session-1",
    )

    get_my_documents.assert_awaited_once_with(user_id="student-1", limit=10)
    build_agent.assert_not_called()
    run_agent.assert_not_awaited()
    load_history.assert_not_awaited()
    emit_trace.assert_called_once()
    trace_kwargs = emit_trace.call_args.kwargs
    assert trace_kwargs["name"] == "student_agent.fast_path.get_my_documents"
    assert trace_kwargs["thread_id"] == "session-1"
    assert trace_kwargs["user_id"] == "student-1"
    assert trace_kwargs["output_payload"] == {"reply": answer}
    assert trace_kwargs["metadata"]["matched_intent"] == "recent_documents"
    assert trace_kwargs["metadata"]["bypassed_langgraph"] is True
    assert trace_kwargs["force"] is True
    assert result == {
        "answer": answer,
        "requires_form": False,
        "form_payload": None,
        "intent": "query",
    }


@pytest.mark.parametrize(
    "message",
    [
        "Liệt kê các hồ sơ gần đây của tôi",
        "ho so cua toi",
        "xem hồ sơ đã nộp",
    ],
)
def test_document_list_fast_path_detects_high_confidence_queries(message: str) -> None:
    assert router._is_direct_document_list_request(message) is True


@pytest.mark.parametrize(
    "message",
    [
        "Chi tiết hồ sơ doc-1 của tôi",
        "Tôi muốn nộp hồ sơ xác nhận sinh viên",
        "Phân tích tình trạng các hồ sơ của tôi",
    ],
)
def test_document_list_fast_path_rejects_ambiguous_queries(message: str) -> None:
    assert router._is_direct_document_list_request(message) is False


@pytest.mark.asyncio
async def test_document_list_stream_uses_fast_path_without_agent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    get_my_documents = AsyncMock(return_value="Bạn chưa nộp hồ sơ nào.")
    build_agent = Mock()
    run_agent_stream = Mock()

    monkeypatch.setattr(router, "get_redis", Mock())
    monkeypatch.setattr(agent_module, "build_agent", build_agent)
    monkeypatch.setattr(agent_module, "run_agent_stream", run_agent_stream)
    monkeypatch.setattr(router, "_get_my_documents_for_fast_path", get_my_documents)

    events = [
        event
        async for event in router._invoke_agent_stream(
            "ho so cua toi",
            {"id": "student-1"},
            "session-1",
        )
    ]

    get_my_documents.assert_awaited_once_with(user_id="student-1", limit=10)
    build_agent.assert_not_called()
    run_agent_stream.assert_not_called()
    assert events == [
        {
            "type": "final",
            "answer": "Bạn chưa nộp hồ sơ nào.",
            "requires_form": False,
            "form_payload": None,
            "intent": "query",
        }
    ]


@pytest.mark.asyncio
async def test_document_list_fast_path_failure_falls_back_to_agent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    redis = _Redis()
    get_my_documents = AsyncMock(
        return_value="Hiện không thể truy vấn danh sách hồ sơ. Vui lòng thử lại sau."
    )
    run_agent = AsyncMock(return_value=("Agent fallback answer", False, None))
    build_agent = Mock(return_value=object())
    load_history = AsyncMock(return_value=[])

    monkeypatch.setattr(router, "get_redis", lambda: redis)
    monkeypatch.setattr(router, "_mem_load_history", load_history)
    monkeypatch.setattr(agent_module, "build_agent", build_agent)
    monkeypatch.setattr(agent_module, "run_agent", run_agent)
    monkeypatch.setattr(router, "_get_my_documents_for_fast_path", get_my_documents)

    result = await router._invoke_agent(
        "Danh sách hồ sơ của tôi",
        {"id": "student-1"},
        "session-1",
    )

    get_my_documents.assert_awaited_once_with(user_id="student-1", limit=10)
    build_agent.assert_called_once_with(user_id="student-1")
    run_agent.assert_awaited_once()
    assert result["answer"] == "Agent fallback answer"
    assert result["requires_form"] is False


@pytest.mark.asyncio
async def test_document_detail_query_keeps_agent_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    redis = _Redis()
    get_my_documents = AsyncMock(return_value="Bạn chưa nộp hồ sơ nào.")
    run_agent = AsyncMock(return_value=("Chi tiết hồ sơ", False, None))
    build_agent = Mock(return_value=object())

    monkeypatch.setattr(router, "get_redis", lambda: redis)
    monkeypatch.setattr(router, "_mem_load_history", AsyncMock(return_value=[]))
    monkeypatch.setattr(agent_module, "build_agent", build_agent)
    monkeypatch.setattr(agent_module, "run_agent", run_agent)
    monkeypatch.setattr(router, "_get_my_documents_for_fast_path", get_my_documents)

    result = await router._invoke_agent(
        "Chi tiết hồ sơ doc-1 của tôi",
        {"id": "student-1"},
        "session-1",
    )

    get_my_documents.assert_not_awaited()
    build_agent.assert_called_once_with(user_id="student-1")
    run_agent.assert_awaited_once()
    assert result["answer"] == "Chi tiết hồ sơ"


@pytest.mark.asyncio
async def test_grade_score_issue_routes_to_run_agent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    redis = _Redis()
    run_agent_called = {"value": False}

    async def fake_run_agent(
        _agent: object,
        _message: str,
        _thread_id: str,
        user_id: str | None = None,
        history: list[dict[str, Any]] | None = None,
    ) -> tuple[str, bool, None]:
        run_agent_called["value"] = True
        return "Bạn có thể nộp đơn phúc khảo theo hướng dẫn của phòng đào tạo.", False, None

    monkeypatch.setattr(router, "get_redis", lambda: redis)
    monkeypatch.setattr(router, "_mem_load_history", AsyncMock(return_value=[]))
    monkeypatch.setattr(agent_module, "build_agent", lambda user_id: object())
    monkeypatch.setattr(agent_module, "run_agent", fake_run_agent)

    result = await router._invoke_agent(
        "Điểm thi của em bị sai, em phải làm sao?",
        {"id": "student-1"},
        "session-1",
    )

    assert run_agent_called["value"] is True
    assert result["requires_form"] is False
    assert result["form_payload"] is None
    assert "phúc khảo" in result["answer"].casefold()


@pytest.mark.asyncio
async def test_generic_submission_intent_without_doc_type_routes_to_run_agent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    redis = _Redis()
    run_agent_called = {"value": False}

    async def fake_run_agent(
        _agent: object,
        _message: str,
        _thread_id: str,
        user_id: str | None = None,
        history: list[dict[str, Any]] | None = None,
    ) -> tuple[str, bool, None]:
        run_agent_called["value"] = True
        return "Bạn muốn nộp loại đơn nào để mình hỗ trợ đúng biểu mẫu?", False, None

    monkeypatch.setattr(router, "get_redis", lambda: redis)
    monkeypatch.setattr(router, "_mem_load_history", AsyncMock(return_value=[]))
    monkeypatch.setattr(agent_module, "build_agent", lambda user_id: object())
    monkeypatch.setattr(agent_module, "run_agent", fake_run_agent)

    result = await router._invoke_agent(
        "Em muốn nộp đơn",
        {"id": "student-1"},
        "session-1",
    )

    assert run_agent_called["value"] is True
    assert result["requires_form"] is False
    assert result["form_payload"] is None
    assert "loại đơn" in result["answer"].casefold()


@pytest.mark.asyncio
async def test_direct_form_request_emits_langfuse_observation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_load(user_id: str, _identifier: str) -> dict[str, Any]:
        return {
            "action": "show_form",
            "doc_type_id": "type-1",
            "doc_type_name": "Đơn xin nghỉ học",
            "form_schema": {"fields": []},
            "user_id": user_id,
        }

    fake_langfuse = _FakeLangfuseClient()

    monkeypatch.setattr(form_tools, "load_document_submission_payload_by_identifier", fake_load)
    monkeypatch.setattr(router, "get_langfuse_client", lambda: fake_langfuse)
    monkeypatch.setattr(
        router,
        "maybe_propagate_langfuse_attributes",
        lambda **_kwargs: nullcontext(),
    )

    payload = await router._try_direct_form_request(
        "em muốn nộp đơn xin nghỉ học",
        "student-1",
        "session-1",
    )

    assert payload is not None
    assert len(fake_langfuse.observation_calls) == 1
    observation_input = fake_langfuse.observation_calls[0]
    assert observation_input["name"] == "student_agent.direct_form_request"
    assert observation_input["as_type"] == "tool"
    assert observation_input["input"] == {"detected": True}
    assert observation_input["metadata"]["agent_type"] == "student_agent"


# ---------------------------------------------------------------------------
# Fix 1 regression: _acquire_pipeline_owner_gate finally-based cleanup
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_acquire_gate_decrements_waiters_on_cancellation() -> None:
    """Cancelling a waiting acquire must decrement waiters via the finally block.

    Previously only ``except asyncio.CancelledError`` was used, which would leave
    the counter wrong if any other exception occurred.  The ``finally`` + ``acquired``
    flag approach is tested here: after cancellation the counter must be back to 1
    (the holder) not 2 (holder + cancelled waiter).
    """
    router._PIPELINE_SESSION_LOCKS.clear()

    # Pre-populate a locked gate to force the coroutine under test to block.
    held_gate = router._PipelineOwnerGate(lock=asyncio.Lock())
    await held_gate.lock.acquire()  # lock held by "another coroutine"
    held_gate.waiters = 1
    router._PIPELINE_SESSION_LOCKS["user-cancel-test"] = held_gate

    task = asyncio.create_task(router._acquire_pipeline_owner_gate("user-cancel-test"))
    await asyncio.sleep(0)  # let task reach gate.lock.acquire() and block

    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task

    # Cleanup must have run: waiters decremented from 2 → 1 (the original holder).
    assert held_gate.waiters == 1
    # Gate stays in the dict because the holder (waiters=1) is still active.
    assert router._PIPELINE_SESSION_LOCKS.get("user-cancel-test") is held_gate

    # Tidy up to avoid polluting other tests.
    held_gate.lock.release()
    held_gate.waiters = 0
    router._PIPELINE_SESSION_LOCKS.pop("user-cancel-test", None)


@pytest.mark.asyncio
async def test_release_gate_removes_entry_when_last_holder_releases() -> None:
    """Releasing the gate when waiters drops to zero must pop the entry from the dict.

    This tests ``_release_pipeline_owner_gate`` which is the normal release path.
    The gate dict must be clean after the last holder is done.
    """
    router._PIPELINE_SESSION_LOCKS.clear()

    gate = router._PipelineOwnerGate(lock=asyncio.Lock())
    await gate.lock.acquire()  # simulate this coroutine holding the gate
    gate.waiters = 1
    router._PIPELINE_SESSION_LOCKS["user-release-test"] = gate

    await router._release_pipeline_owner_gate("user-release-test", gate)

    # waiters → 0 and lock unlocked → entry must be removed.
    assert "user-release-test" not in router._PIPELINE_SESSION_LOCKS


# ---------------------------------------------------------------------------
# Fix 2 regression: _pipeline_resource_watchdog replaces add_done_callback
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_pipeline_resource_watchdog_releases_semaphore_on_task_completion() -> None:
    """Watchdog must release the semaphore once the hung task eventually finishes."""
    sem = asyncio.Semaphore(1)
    await sem.acquire()  # deplete the slot — simulates it being held

    async def _finishing_task() -> dict[str, Any]:
        await asyncio.sleep(0.02)
        return {}

    task = asyncio.create_task(_finishing_task())

    watchdog = asyncio.create_task(
        router._pipeline_resource_watchdog(task, sem, None, "key-watchdog-test")
    )

    await asyncio.wait_for(watchdog, timeout=2.0)

    # Semaphore must now be re-acquirable (watchdog released the slot).
    slot_available = False
    try:
        await asyncio.wait_for(sem.acquire(), timeout=0.1)
        slot_available = True
        sem.release()
    except asyncio.TimeoutError:
        pass

    assert slot_available, "watchdog did not release the semaphore slot"


@pytest.mark.asyncio
async def test_pipeline_resource_watchdog_releases_gate_on_task_completion() -> None:
    """Watchdog must call _release_pipeline_owner_gate when the task finishes."""
    sem = asyncio.Semaphore(1)
    await sem.acquire()

    router._PIPELINE_SESSION_LOCKS.clear()
    gate = router._PipelineOwnerGate(lock=asyncio.Lock())
    await gate.lock.acquire()
    gate.waiters = 1
    router._PIPELINE_SESSION_LOCKS["user-watchdog-gate"] = gate

    async def _finishing_task() -> dict[str, Any]:
        await asyncio.sleep(0.02)
        return {}

    task = asyncio.create_task(_finishing_task())

    watchdog = asyncio.create_task(
        router._pipeline_resource_watchdog(task, sem, gate, "user-watchdog-gate")
    )

    await asyncio.wait_for(watchdog, timeout=2.0)

    # Gate should be released and removed (waiters goes to 0, lock unlocked).
    assert "user-watchdog-gate" not in router._PIPELINE_SESSION_LOCKS
    sem.release()  # from initial acquire


@pytest.mark.asyncio
async def test_acquire_stale_gate_raises_stale_gate_error_not_cancelled_error() -> None:
    """When the gate is replaced while this coroutine holds it, the raised
    exception must NOT be asyncio.CancelledError — it should be a dedicated
    _StaleGateError so callers can distinguish genuine cancellation from the
    stale-gate retry condition.
    """
    import asyncio
    from src.agents.student_agent import router

    router._PIPELINE_SESSION_LOCKS.clear()

    # Create gate, acquire it (simulating "other holder"), register in dict
    gate = router._PipelineOwnerGate(lock=asyncio.Lock())
    await gate.lock.acquire()
    gate.waiters = 1
    router._PIPELINE_SESSION_LOCKS["stale-test"] = gate

    # Start a waiter that will acquire once we release
    acquired_gate: list[router._PipelineOwnerGate] = []
    raised_exc: list[BaseException] = []

    async def _waiter() -> None:
        try:
            g = await router._acquire_pipeline_owner_gate("stale-test")
            acquired_gate.append(g)
        except BaseException as exc:
            raised_exc.append(exc)

    waiter_task = asyncio.create_task(_waiter())
    await asyncio.sleep(0)  # let waiter block on gate.lock.acquire()

    # Replace the gate in the dict BEFORE releasing lock
    replacement = router._PipelineOwnerGate(lock=asyncio.Lock())
    replacement.waiters = 1
    async with router._PIPELINE_SESSION_GUARD:
        router._PIPELINE_SESSION_LOCKS["stale-test"] = replacement

    # Now release the original lock — waiter acquires it, detects stale, raises
    gate.lock.release()
    await asyncio.wait_for(waiter_task, timeout=1.0)

    assert len(raised_exc) == 1
    # Must NOT be CancelledError
    assert not isinstance(raised_exc[0], asyncio.CancelledError), (
        f"Expected _StaleGateError but got {type(raised_exc[0])}"
    )
    # Must be the dedicated class
    assert type(raised_exc[0]).__name__ == "_StaleGateError"

    # Cleanup
    router._PIPELINE_SESSION_LOCKS.clear()


@pytest.mark.asyncio
async def test_pipeline_resource_watchdog_force_cancels_truly_stuck_task() -> None:
    """Watchdog must force-cancel a task that never finishes and still release resources.

    Simulates the worst case: a task that swallows CancelledError and loops
    forever.  The watchdog's hard_deadline is patched to a small value so the
    test completes quickly.
    """
    import asyncio
    import contextlib
    from src.agents.student_agent import router

    sem = asyncio.Semaphore(1)
    await sem.acquire()  # slot taken — simulates held semaphore

    router._PIPELINE_SESSION_LOCKS.clear()
    gate = router._PipelineOwnerGate(lock=asyncio.Lock())
    await gate.lock.acquire()
    gate.waiters = 1
    router._PIPELINE_SESSION_LOCKS["wdog-force-test"] = gate

    # Task that never stops (swallows cancellation once, then re-raises)
    cancel_count = {"n": 0}

    async def _stubborn() -> dict:
        try:
            while True:
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            cancel_count["n"] += 1
            if cancel_count["n"] < 2:
                # Swallow first cancel — simulate stuck task
                await asyncio.sleep(1)
            raise

    task = asyncio.create_task(_stubborn())

    # Patch hard_deadline to be very small so watchdog fires fast
    original = router.PIPELINE_INVOKE_TIMEOUT_SECONDS
    router.PIPELINE_INVOKE_TIMEOUT_SECONDS = 0.02  # hard_deadline = 0.08s
    try:
        watchdog = asyncio.create_task(
            router._pipeline_resource_watchdog(task, sem, gate, "wdog-force-test")
        )
        await asyncio.wait_for(watchdog, timeout=2.0)
    finally:
        router.PIPELINE_INVOKE_TIMEOUT_SECONDS = original

    # Semaphore slot must be released
    slot_available = False
    try:
        await asyncio.wait_for(sem.acquire(), timeout=0.1)
        slot_available = True
        sem.release()
    except asyncio.TimeoutError:
        pass
    assert slot_available, "watchdog did not release semaphore after force-cancel"

    # Gate must be released and removed
    assert "wdog-force-test" not in router._PIPELINE_SESSION_LOCKS

    # Watchdog must have triggered at least one cancel
    assert cancel_count["n"] >= 1

    # Cleanup
    with contextlib.suppress(Exception):
        task.cancel()
        await asyncio.wait({task}, timeout=0.1)
    router._PIPELINE_SESSION_LOCKS.clear()
