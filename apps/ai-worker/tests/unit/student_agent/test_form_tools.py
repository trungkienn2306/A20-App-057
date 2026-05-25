"""Unit tests for student_agent form tools."""
from __future__ import annotations

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock

import json
import pytest

from src.agents.student_agent.tools import form_tools


DOCTYPE_NGHI_HOC = "11111111-1111-1111-1111-111111111111"
DOCTYPE_KHIEU_NAI = "22222222-2222-2222-2222-222222222222"


class _Result:
    def __init__(self, rows: list[dict]):
        self._rows = rows

    def mappings(self) -> MagicMock:
        mappings = MagicMock()
        mappings.all.return_value = self._rows
        return mappings


class _Connection:
    def __init__(self, responses: list[list[dict] | Exception], calls: list[tuple[object, dict]]) -> None:
        self._responses = responses
        self._calls = calls

    async def execute(self, sql: object, params: dict) -> _Result:
        self._calls.append((sql, params))
        response = self._responses.pop(0) if self._responses else []
        if isinstance(response, Exception):
            raise response
        return _Result(response)


class _Engine:
    def __init__(self, responses: list[list[dict] | Exception]) -> None:
        self.calls: list[tuple[object, dict]] = []
        self._responses = responses

    @asynccontextmanager
    async def connect(self):
        yield _Connection(self._responses, self.calls)


def _patch_engine(
    monkeypatch: pytest.MonkeyPatch,
    responses: list[list[dict] | Exception],
) -> _Engine:
    engine = _Engine(responses)
    monkeypatch.setattr(form_tools, "get_pipeline_engine", lambda: engine)
    return engine


@pytest.fixture(autouse=True)
def _disable_cache_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_get(key: str) -> dict | None:
        return None

    async def fake_set(key: str, value: dict, ttl_seconds: int) -> None:
        return None

    monkeypatch.setattr(form_tools, "cache_get_json", fake_get)
    monkeypatch.setattr(form_tools, "cache_set_json", fake_set)


@pytest.mark.asyncio
async def test_resolve_document_type_ids_by_name_escapes_like_wildcards(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = _patch_engine(monkeypatch, [[]])

    result = await form_tools.resolve_document_type_ids_by_name("%_", limit=2)

    assert result == []
    sql, params = engine.calls[0]
    assert "ESCAPE" in str(sql)
    assert params["pattern"] == r"%\%\_%"
    assert params["query"] == "%_"
    assert params["limit"] == 2


@pytest.mark.asyncio
async def test_load_document_submission_payload_by_identifier_returns_direct_id_match(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_engine(
        monkeypatch,
        [[{"id": DOCTYPE_NGHI_HOC, "name": "Đơn xin nghỉ học", "form_schema": {"fields": []}, "sla_hours": 24, "is_active": True, "allow_eform": True}]],
    )

    payload = await form_tools.load_document_submission_payload_by_identifier("student-1", DOCTYPE_NGHI_HOC)

    assert payload["action"] == "show_form"
    assert payload["doc_type_id"] == DOCTYPE_NGHI_HOC
    assert payload["doc_type_name"] == "Đơn xin nghỉ học"


@pytest.mark.asyncio
async def test_load_document_submission_payload_by_identifier_resolves_single_name_candidate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_engine(
        monkeypatch,
        [
            [{"id": DOCTYPE_NGHI_HOC, "name": "Đơn khiếu nại điểm thi"}],
            [{"id": DOCTYPE_NGHI_HOC, "name": "Đơn khiếu nại điểm thi", "form_schema": {"fields": [{"id": "reason"}]}, "sla_hours": 48, "is_active": True, "allow_eform": True}],
        ],
    )

    payload = await form_tools.load_document_submission_payload_by_identifier(
        "student-1", "khiếu nại điểm thi"
    )

    assert payload["action"] == "show_form"
    assert payload["doc_type_id"] == DOCTYPE_NGHI_HOC
    assert payload["doc_type_name"] == "Đơn khiếu nại điểm thi"


@pytest.mark.asyncio
async def test_load_document_submission_payload_by_identifier_returns_ambiguity_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_engine(
        monkeypatch,
        [
            [
                {"id": DOCTYPE_NGHI_HOC, "name": "Đơn khiếu nại điểm thi"},
                {"id": DOCTYPE_KHIEU_NAI, "name": "Đơn phúc khảo điểm"},
            ],
        ],
    )

    payload = await form_tools.load_document_submission_payload_by_identifier(
        "student-1", "khiếu nại điểm"
    )

    assert payload["action"] == "error"
    assert "Có nhiều loại hồ sơ phù hợp" in payload["message"]


@pytest.mark.asyncio
async def test_load_document_submission_payload_by_identifier_returns_unknown_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_engine(monkeypatch, [[]])

    payload = await form_tools.load_document_submission_payload_by_identifier(
        "student-1", "loại hồ sơ không tồn tại"
    )

    assert payload["action"] == "error"
    assert "Không xác định được loại hồ sơ" in payload["message"]


@pytest.mark.asyncio
async def test_load_document_submission_payload_by_identifier_keeps_uuid_not_found_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_engine(monkeypatch, [[]])

    payload = await form_tools.load_document_submission_payload_by_identifier(
        "student-1", "00000000-0000-0000-0000-000000000999"
    )

    assert payload["action"] == "error"
    assert "Không tìm thấy loại hồ sơ" in payload["message"]


@pytest.mark.asyncio
async def test_request_document_submission_accepts_document_type_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loader = AsyncMock(
        return_value={
            "action": "show_form",
            "doc_type_id": DOCTYPE_NGHI_HOC,
            "doc_type_name": "Đơn xin nghỉ học",
            "form_schema": {"fields": []},
            "user_id": "student-1",
        }
    )
    monkeypatch.setattr(form_tools, "load_document_submission_payload_by_identifier", loader)

    raw = await form_tools.request_document_submission.ainvoke(
        {"user_id": "student-1", "doc_type_id": "đơn xin nghỉ học"}
    )

    payload = json.loads(raw)
    assert payload["action"] == "show_form"
    assert payload["doc_type_id"] == DOCTYPE_NGHI_HOC
    loader.assert_awaited_once_with("student-1", "đơn xin nghỉ học")


@pytest.mark.asyncio
async def test_load_document_submission_payload_query_has_no_limit_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = _patch_engine(
        monkeypatch,
        [[{"id": DOCTYPE_NGHI_HOC, "name": "Đơn xin nghỉ học", "form_schema": {"fields": []}, "sla_hours": 24, "is_active": True, "allow_eform": True}]],
    )

    payload = await form_tools.load_document_submission_payload("student-a", DOCTYPE_NGHI_HOC)

    assert payload["action"] == "show_form"
    sql, _params = engine.calls[0]
    assert "WHERE id = :doc_type_id" in str(sql)
    assert "LIMIT 1" not in str(sql).upper()


@pytest.mark.asyncio
async def test_load_document_submission_payload_cache_does_not_leak_user_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cached_values: dict[str, dict] = {}

    async def fake_get(key: str) -> dict | None:
        return cached_values.get(key)

    async def fake_set(key: str, value: dict, ttl_seconds: int) -> None:
        cached_values[key] = value

    engine = _patch_engine(
        monkeypatch,
        [[{"id": DOCTYPE_NGHI_HOC, "name": "Đơn xin nghỉ học", "form_schema": {"fields": []}, "sla_hours": 24, "is_active": True, "allow_eform": True}]],
    )
    monkeypatch.setattr(form_tools, "cache_get_json", fake_get)
    monkeypatch.setattr(form_tools, "cache_set_json", fake_set)

    first = await form_tools.load_document_submission_payload("student-a", DOCTYPE_NGHI_HOC)
    second = await form_tools.load_document_submission_payload("student-b", DOCTYPE_NGHI_HOC)

    assert first["user_id"] == "student-a"
    assert second["user_id"] == "student-b"
    assert len(engine.calls) == 1
    assert list(cached_values.values())[0].get("user_id") is None


@pytest.mark.asyncio
async def test_load_document_submission_payload_does_not_cache_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_calls: list[dict] = []

    async def fake_get(key: str) -> dict | None:
        return None

    async def fake_set(key: str, value: dict, ttl_seconds: int) -> None:
        set_calls.append(value)

    _patch_engine(monkeypatch, [[]])
    monkeypatch.setattr(form_tools, "cache_get_json", fake_get)
    monkeypatch.setattr(form_tools, "cache_set_json", fake_set)

    payload = await form_tools.load_document_submission_payload("student-a", "missing-type")

    assert payload["action"] == "error"
    assert set_calls == []
