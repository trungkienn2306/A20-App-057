"""Unit tests for student_agent read tools."""
from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from unittest.mock import MagicMock

from sqlalchemy.exc import SQLAlchemyError

import pytest

from src.agents.student_agent.tools import read_tools


class _Result:
    def __init__(self, rows: list[dict]) -> None:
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
    monkeypatch: pytest.MonkeyPatch, responses: list[list[dict] | Exception]
) -> _Engine:
    engine = _Engine(responses)
    monkeypatch.setattr(read_tools, "get_pipeline_engine", lambda: engine)
    return engine


def _sql_text(sql: object) -> str:
    return str(sql)


@pytest.mark.asyncio
async def test_get_my_documents_uses_student_id_and_file_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = _patch_engine(
        monkeypatch,
        [
            [
                {
                    "id": "doc-1",
                    "file_name": "don.pdf",
                    "status": "SUBMITTED",
                    "submission_type": "EFORM",
                    "created_at": datetime.now(timezone.utc),
                    "doc_type_name": "Đơn khiếu nại điểm thi",
                }
            ]
        ],
    )

    result = await read_tools.get_my_documents.ainvoke(
        {"user_id": "student-1", "status": None, "limit": 20}
    )

    sql, params = engine.calls[0]
    assert "student_id" in _sql_text(sql)
    assert "submitter_id" not in _sql_text(sql)
    assert "d.title" not in _sql_text(sql)
    assert params["user_id"] == "student-1"
    assert result.startswith("Danh sách hồ sơ của bạn (1 hồ sơ):\n\n| Hồ sơ | Mã hồ sơ |")
    assert "\n  [Mã hồ sơ" not in result
    assert "don\\.pdf" in result
    assert "Đơn khiếu nại điểm thi" in result


@pytest.mark.asyncio
async def test_get_my_documents_formats_each_document_as_markdown_table_row(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_engine(
        monkeypatch,
        [
            [
                {
                    "id": "doc-1",
                    "file_name": "đơn phúc khảo.pdf",
                    "status": "SUBMITTED",
                    "submission_type": "EFORM",
                    "created_at": datetime.now(timezone.utc),
                    "doc_type_name": "Đơn khiếu nại điểm thi",
                    "current_dept_name": None,
                },
                {
                    "id": "doc-2",
                    "file_name": None,
                    "status": "APPROVED_FINAL",
                    "submission_type": "EFORM",
                    "created_at": datetime.now(timezone.utc),
                    "doc_type_name": "Xác nhận [sinh viên](https://example.invalid)",
                    "current_dept_name": None,
                },
            ]
        ],
    )

    result = await read_tools.get_my_documents.ainvoke(
        {"user_id": "student-1", "status": None, "limit": 20}
    )

    table_lines = [line for line in result.splitlines() if line.startswith("|")]
    assert table_lines[:2] == [
        "| Hồ sơ | Mã hồ sơ | Loại | Hình thức | Trạng thái | Ngày tạo |",
        "|---|---|---|---|---|---|",
    ]
    assert len(table_lines) == 4
    assert "đơn phúc khảo\\.pdf" in table_lines[2]
    assert "Xác nhận \\[sinh viên\\]\\(https://example\\.invalid\\)" in table_lines[3]


@pytest.mark.asyncio
async def test_get_my_documents_shows_processing_department_and_completed_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_engine(
        monkeypatch,
        [
            [
                {
                    "id": "doc-1",
                    "file_name": "don-1.pdf",
                    "status": "ROUTED_STEP_0",
                    "submission_type": "EFORM",
                    "created_at": datetime.now(timezone.utc),
                    "doc_type_name": "Khiếu nại điểm thi",
                    "current_dept_name": "Phòng Đào tạo",
                },
                {
                    "id": "doc-2",
                    "file_name": "don-2.pdf",
                    "status": "APPROVED_FINAL",
                    "submission_type": "EFORM",
                    "created_at": datetime.now(timezone.utc),
                    "doc_type_name": "Đơn xin học bổng",
                    "current_dept_name": None,
                },
            ]
        ],
    )

    result = await read_tools.get_my_documents.ainvoke(
        {"user_id": "student-1", "status": None, "limit": 20}
    )

    assert "Phòng Đào tạo đang xử lý" in result
    assert "Hoàn thành" in result
    assert "ROUTED_STEP_0" not in result
    assert "APPROVED_FINAL" not in result


@pytest.mark.asyncio
async def test_get_my_documents_normalizes_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = _patch_engine(monkeypatch, [[]])

    await read_tools.get_my_documents.ainvoke(
        {"user_id": "student-1", "status": "submitted", "limit": 20}
    )

    _, params = engine.calls[0]
    assert params["status"] == "SUBMITTED"


@pytest.mark.asyncio
@pytest.mark.parametrize(("limit", "expected"), [(500, 100), (0, 1)])
async def test_get_my_documents_clamps_limit(
    monkeypatch: pytest.MonkeyPatch,
    limit: int,
    expected: int,
) -> None:
    engine = _patch_engine(monkeypatch, [[]])

    await read_tools.get_my_documents.ainvoke(
        {"user_id": "student-1", "status": None, "limit": limit}
    )

    _, params = engine.calls[0]
    assert params["limit"] == expected


@pytest.mark.asyncio
async def test_get_my_document_detail_uses_student_id_and_redacts_sensitive_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = _patch_engine(
        monkeypatch,
        [
            [
                {
                    "id": "doc-1",
                    "status": "SUBMITTED",
                    "current_dept_id": "dept-1",
                    "doc_type_id": "type-1",
                    "student_id": "student-1",
                    "submission_type": "EFORM",
                    "has_attachment": True,
                    "file_name": "minh-chung.pdf",
                    "form_data": {"reason": "Phúc khảo", "course": "Toán"},
                    "created_at": datetime.now(timezone.utc),
                    "updated_at": datetime.now(timezone.utc),
                    "doc_type_name": "Đơn khiếu nại điểm thi",
                    "sla_hours": 48,
                }
            ],
            [
                {
                    "id": "approval-1",
                    "action": "APPROVE",
                    "step_index": 1,
                    "comment": "Internal reviewer note",
                    "previous_status": "SUBMITTED",
                    "new_status": "ROUTED_STEP_0",
                    "created_at": datetime.now(timezone.utc),
                    "actor_email": "reviewer@example.edu",
                    "actor_name": "Người duyệt nội bộ",
                }
            ],
        ],
    )

    result = await read_tools.get_my_document_detail.ainvoke(
        {"user_id": "student-1", "document_id": "doc-1"}
    )

    sql, params = engine.calls[0]
    sql_text = _sql_text(sql)
    assert "student_id" in sql_text
    assert "submitter_id" not in sql_text
    assert "d.title" not in sql_text
    assert "extracted_data" not in sql_text
    assert params == {"document_id": "doc-1", "user_id": "student-1"}
    assert "Đơn khiếu nại điểm thi" in result
    assert "Tệp đính kèm: Có (minh-chung.pdf)" in result
    assert "đã nộp 2 trường thông tin" in result
    assert "Phúc khảo" not in result
    assert "Toán" not in result
    assert "reviewer@example.edu" not in result
    assert "Người duyệt nội bộ" not in result
    assert "Internal reviewer note" not in result
    assert "Bước 1 | APPROVE" in result


@pytest.mark.asyncio
async def test_get_document_type_process_by_name_matches_query_terms(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = _patch_engine(
        monkeypatch,
        [
            [
                {
                    "id": "type-1",
                    "name": "Đơn khiếu nại điểm thi",
                    "workflow_steps": [
                        {
                            "name": "Tiếp nhận",
                            "role": "staff",
                            "sla_hours": 24,
                            "dept_id": "dept-dao-tao",
                        },
                        {
                            "name": "Xử lý",
                            "role": "approver",
                            "sla_hours": 24,
                            "dept_id": "dept-ctsv",
                        },
                    ],
                    "sla_hours": 48,
                }
            ],
            [
                {"id": "dept-dao-tao", "name": "Phòng Đào tạo"},
                {"id": "dept-ctsv", "name": "Phòng Công tác sinh viên"},
            ],
        ],
    )

    result = await read_tools.get_document_type_process_by_name.ainvoke(
        {"query": "Quy trình xử lý đơn khiếu nại điểm thi"}
    )

    _, params = engine.calls[0]
    assert any("khiếu" in value for value in params.values())
    assert "Mã loại hồ sơ: type-1" in result
    assert "Quy trình xét duyệt: Đơn khiếu nại điểm thi" in result
    assert "Tiếp nhận" in result
    assert "Phòng/Khoa phụ trách: Phòng Đào tạo" in result
    assert "Phòng/Khoa phụ trách: Phòng Công tác sinh viên" in result


@pytest.mark.asyncio
async def test_get_document_type_process_by_name_handles_empty_query(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = _patch_engine(monkeypatch, [])

    result = await read_tools.get_document_type_process_by_name.ainvoke({"query": "   "})

    assert engine.calls == []
    assert "Vui lòng cho biết tên" in result


@pytest.mark.asyncio
async def test_get_document_type_process_by_name_caps_query_terms(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = _patch_engine(monkeypatch, [[]])

    await read_tools.get_document_type_process_by_name.ainvoke(
        {"query": "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda"}
    )

    _, params = engine.calls[0]
    assert len(params) == 8


@pytest.mark.asyncio
async def test_get_document_type_process_includes_department_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_engine(
        monkeypatch,
        [
            [
                {
                    "id": "type-1",
                    "name": "Đơn khiếu nại điểm thi",
                    "workflow_steps": [
                        {
                            "step_name": "Tiếp nhận hồ sơ",
                            "role": "STAFF",
                            "sla_hours": 24,
                            "dept_id": "dept-dao-tao",
                        }
                    ],
                    "sla_hours": 72,
                }
            ],
            [{"id": "dept-dao-tao", "name": "Phòng Đào tạo"}],
        ],
    )

    result = await read_tools.get_document_type_process.ainvoke({"doc_type_id": "type-1"})

    assert "Quy trình xét duyệt: Đơn khiếu nại điểm thi" in result
    assert "Phòng/Khoa phụ trách: Phòng Đào tạo" in result
    assert "Vai trò xét duyệt: STAFF" in result


@pytest.mark.asyncio
async def test_get_document_type_process_falls_back_when_department_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_engine(
        monkeypatch,
        [
            [
                {
                    "id": "type-1",
                    "name": "Đơn khiếu nại điểm thi",
                    "workflow_steps": [
                        {
                            "step_name": "Tiếp nhận hồ sơ",
                            "role": "STAFF",
                            "sla_hours": 24,
                            "dept_id": "dept-unknown",
                        }
                    ],
                    "sla_hours": 72,
                }
            ],
            [],
        ],
    )

    result = await read_tools.get_document_type_process.ainvoke({"doc_type_id": "type-1"})

    assert "Phòng/Khoa phụ trách: Chưa xác định" in result
    assert "Vai trò xét duyệt: STAFF" in result


@pytest.mark.asyncio
async def test_get_document_type_process_handles_non_dict_step(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_engine(
        monkeypatch,
        [
            [
                {
                    "id": "type-1",
                    "name": "Đơn khiếu nại điểm thi",
                    "workflow_steps": ["legacy-step"],
                    "sla_hours": 72,
                }
            ]
        ],
    )

    result = await read_tools.get_document_type_process.ainvoke({"doc_type_id": "type-1"})

    assert "Phòng/Khoa phụ trách: Chưa xác định" in result
    assert "Vai trò xét duyệt: N/A" in result


@pytest.mark.asyncio
async def test_get_document_type_process_falls_back_when_department_lookup_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_engine(
        monkeypatch,
        [
            [
                {
                    "id": "type-1",
                    "name": "Đơn khiếu nại điểm thi",
                    "workflow_steps": [
                        {
                            "step_name": "Tiếp nhận hồ sơ",
                            "role": "STAFF",
                            "dept_id": "dept-1",
                        }
                    ],
                    "sla_hours": 72,
                }
            ],
            SQLAlchemyError("db-error"),
        ],
    )

    result = await read_tools.get_document_type_process.ainvoke({"doc_type_id": "type-1"})

    assert "Quy trình xét duyệt: Đơn khiếu nại điểm thi" in result
    assert "Phòng/Khoa phụ trách: Chưa xác định" in result
    assert "Vai trò xét duyệt: STAFF" in result


@pytest.mark.asyncio
async def test_get_document_types_uses_cache_on_second_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cached_values: dict[str, str] = {}

    async def fake_get(key: str) -> str | None:
        return cached_values.get(key)

    async def fake_set(key: str, value: str, ttl_seconds: int) -> None:
        cached_values[key] = value

    engine = _patch_engine(
        monkeypatch,
        [
            [
                {
                    "id": "type-1",
                    "name": "Đơn xin nghỉ học",
                    "sla_hours": 24,
                    "form_schema": {"fields": []},
                }
            ]
        ],
    )
    monkeypatch.setattr(read_tools, "cache_get_text", fake_get)
    monkeypatch.setattr(read_tools, "cache_set_text", fake_set)

    first = await read_tools.get_document_types.ainvoke({"limit": 20})
    second = await read_tools.get_document_types.ainvoke({"limit": 20})

    assert first == second
    assert len(engine.calls) == 1
    assert "Đơn xin nghỉ học" in second


@pytest.mark.asyncio
async def test_get_document_types_does_not_cache_db_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_calls: list[str] = []

    async def fake_get(key: str) -> str | None:
        return None

    async def fake_set(key: str, value: str, ttl_seconds: int) -> None:
        set_calls.append(value)

    _patch_engine(monkeypatch, [SQLAlchemyError("db-error")])
    monkeypatch.setattr(read_tools, "cache_get_text", fake_get)
    monkeypatch.setattr(read_tools, "cache_set_text", fake_set)

    result = await read_tools.get_document_types.ainvoke({"limit": 20})

    assert "Hiện không thể truy vấn" in result
    assert set_calls == []


@pytest.mark.asyncio
async def test_get_document_type_process_uses_shared_cache_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cache_calls: list[str] = []

    async def fake_get(key: str) -> str | None:
        cache_calls.append(key)
        return "cached workflow"

    async def fake_set(key: str, value: str, ttl_seconds: int) -> None:
        raise AssertionError("cache set should not run on hit")

    engine = _patch_engine(monkeypatch, [])
    monkeypatch.setattr(read_tools, "cache_get_text", fake_get)
    monkeypatch.setattr(read_tools, "cache_set_text", fake_set)

    result = await read_tools.get_document_type_process.ainvoke({"doc_type_id": "type-1"})

    assert result == "cached workflow"
    assert cache_calls == [read_tools._doc_type_process_cache_key("type-1")]
    assert engine.calls == []


@pytest.mark.asyncio
async def test_fetch_departments_by_ids_normalizes_cache_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cache_values: dict[str, dict[str, str]] = {}
    cache_keys: list[str] = []

    async def fake_get(key: str) -> dict[str, str] | None:
        cache_keys.append(key)
        return cache_values.get(key)

    async def fake_set(key: str, value: dict[str, str], ttl_seconds: int) -> None:
        cache_values[key] = value

    engine = _patch_engine(
        monkeypatch,
        [[{"id": "dept-1", "name": "Phòng Đào tạo"}, {"id": "dept-2", "name": "Khoa chuyên môn"}]],
    )
    monkeypatch.setattr(read_tools, "cache_get_json", fake_get)
    monkeypatch.setattr(read_tools, "cache_set_json", fake_set)

    first = await read_tools._fetch_departments_by_ids(["dept-2", "dept-1", "dept-1"])
    second = await read_tools._fetch_departments_by_ids(["dept-1", "dept-2"])

    assert first == second
    assert len(engine.calls) == 1
    assert cache_keys[0] == cache_keys[1]
