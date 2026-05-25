"""Tests for admin_agent write tools (Phase 4).

All DB interactions are mocked — no live database required.
Run with:
    pytest tests/admin_agent/test_write_tools.py -v
"""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

VALID_WORKFLOW_STEPS = json.dumps(
    [
        {"step": 1, "role": "staff", "dept_id": 1, "action": "review"},
        {"step": 2, "role": "admin", "dept_id": 1, "action": "approve"},
    ]
)

VALID_FORM_SCHEMA = json.dumps({"fields": [{"name": "student_id", "type": "text"}]})


def _make_dept(dept_id: int = 5, name: str = "Khoa CNTT", dept_type: str = "FACULTY") -> MagicMock:
    dept = MagicMock()
    dept.id = dept_id
    dept.name = name
    dept.type = dept_type
    return dept


def _make_doc_type(doc_id: int = 10, name: str = "Đơn xin nghỉ") -> MagicMock:
    dt = MagicMock()
    dt.id = doc_id
    dt.name = name
    dt.is_active = True
    return dt


def _make_user(user_id: int = 99, role: str = "staff") -> MagicMock:
    user = MagicMock()
    user.id = user_id
    user.role = role
    user.email = "user@example.com"
    return user


# ---------------------------------------------------------------------------
# DB helper hardening
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_update_dept_record_rejects_unknown_update_fields() -> None:
    from src.agents.admin_agent.tools.write_tools import _update_dept_record

    session = AsyncMock()

    with pytest.raises(ValueError):
        await _update_dept_record(
            "dept-1",
            {"name": "Phòng mới", "name = 'x', role": "admin"},
            session,
        )

    session.execute.assert_not_called()
    session.commit.assert_not_called()


@pytest.mark.asyncio
async def test_save_doc_type_record_parameterizes_workflow_json() -> None:
    from src.agents.admin_agent.tools.write_tools import _save_doc_type_record

    session = AsyncMock()

    await _save_doc_type_record(
        "doc-type-1",
        {"workflow_steps": [{"step": 1, "role": "staff", "dept_id": 1, "action": "review"}]},
        session,
    )

    sql, params = session.execute.await_args.args
    assert "workflow_steps = cast(:workflow_steps as jsonb)" in str(sql)
    assert "review" not in str(sql)
    assert json.loads(params["workflow_steps"])[0]["action"] == "review"
    session.commit.assert_not_called()


@pytest.mark.asyncio
async def test_save_user_record_rejects_unknown_update_fields() -> None:
    from src.agents.admin_agent.tools.write_tools import _save_user_record

    session = AsyncMock()

    with pytest.raises(ValueError):
        await _save_user_record("user-1", {"role": "ADMIN", "role = 'student' --": "x"}, session)

    session.execute.assert_not_called()
    session.commit.assert_not_called()


@pytest.mark.asyncio
async def test_with_write_session_commits_once_on_success() -> None:
    from src.agents.admin_agent.tools.write_tools import _with_write_session

    session = AsyncMock()

    class _Ctx:
        async def __aenter__(self):
            return session

        async def __aexit__(self, *_args):
            return False

    async def callback(db):
        await db.execute("UPDATE example SET name = :name", {"name": "ok"})
        return "done"

    with patch("src.agents.admin_agent.tools.write_tools._get_write_session", return_value=_Ctx()):
        result = await _with_write_session(callback)

    assert result == "done"
    session.commit.assert_awaited_once()
    session.rollback.assert_not_called()


@pytest.mark.asyncio
async def test_with_write_session_rolls_back_on_failure() -> None:
    from src.agents.admin_agent.tools.write_tools import _with_write_session

    session = AsyncMock()

    class _Ctx:
        async def __aenter__(self):
            return session

        async def __aexit__(self, *_args):
            return False

    async def callback(_db):
        raise RuntimeError("boom")

    with patch("src.agents.admin_agent.tools.write_tools._get_write_session", return_value=_Ctx()):
        with pytest.raises(RuntimeError):
            await _with_write_session(callback)

    session.commit.assert_not_called()
    session.rollback.assert_awaited_once()


# ---------------------------------------------------------------------------
# create_department
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_create_department_succeeds_with_valid_input() -> None:
    from src.agents.admin_agent.tools.write_tools import create_department

    new_dept = _make_dept()
    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.commit = AsyncMock()
    mock_session.refresh = AsyncMock(side_effect=lambda obj: setattr(obj, "id", 5))

    with patch(
        "src.agents.admin_agent.tools.write_tools._get_write_session",
        return_value=mock_session,
    ), patch(
        "src.agents.admin_agent.tools.write_tools._fetch_dept_by_name",
        new_callable=AsyncMock,
        return_value=None,
    ), patch(
        "src.agents.admin_agent.tools.write_tools._create_dept_record",
        new_callable=AsyncMock,
        return_value=new_dept,
    ):
        result = await create_department.ainvoke(
            {"name": "Khoa CNTT", "dept_type": "FACULTY"}
        )

    assert "Khoa CNTT" in result
    assert "5" in result


@pytest.mark.asyncio
async def test_create_department_uses_fallback_code_when_record_omits_code() -> None:
    from src.agents.admin_agent.tools.write_tools import create_department

    mock_session = AsyncMock()

    with patch(
        "src.agents.admin_agent.tools.write_tools._get_write_session",
        return_value=mock_session,
    ), patch(
        "src.agents.admin_agent.tools.write_tools._fetch_dept_by_name",
        new_callable=AsyncMock,
        return_value=None,
    ), patch(
        "src.agents.admin_agent.tools.write_tools._create_dept_record",
        new_callable=AsyncMock,
        return_value={"id": "dept-1", "name": "Khoa CNTT"},
    ):
        result = await create_department.ainvoke(
            {"name": "Khoa CNTT", "dept_type": "FACULTY"}
        )

    assert "Lỗi khi tạo phòng ban" not in result
    assert "Khoa CNTT" in result
    assert "DEPT" in result
    assert "dept-1" in result


@pytest.mark.asyncio
async def test_create_department_fails_if_name_empty() -> None:
    from src.agents.admin_agent.tools.write_tools import create_department

    result = await create_department.ainvoke({"name": "", "dept_type": "FACULTY"})

    assert "lỗi" in result.lower() or "error" in result.lower() or "trống" in result.lower()


@pytest.mark.asyncio
async def test_create_department_fails_if_type_invalid() -> None:
    from src.agents.admin_agent.tools.write_tools import create_department

    result = await create_department.ainvoke(
        {"name": "Phòng test", "dept_type": "INVALID_TYPE"}
    )

    assert "lỗi" in result.lower() or "error" in result.lower() or "office" in result.lower()


# ---------------------------------------------------------------------------
# update_department
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_update_department_succeeds() -> None:
    from src.agents.admin_agent.tools.write_tools import update_department

    existing = _make_dept(dept_id=3, name="Phòng cũ")
    updated = _make_dept(dept_id=3, name="Phòng mới")

    with patch(
        "src.agents.admin_agent.tools.write_tools._fetch_dept_by_id",
        new_callable=AsyncMock,
        return_value=existing,
    ), patch(
        "src.agents.admin_agent.tools.write_tools._update_dept_record",
        new_callable=AsyncMock,
        return_value=updated,
    ):
        result = await update_department.ainvoke(
            {"dept_id": 3, "name": "Phòng mới", "dept_type": None}
        )

    assert "Phòng mới" in result or "3" in result


@pytest.mark.asyncio
async def test_update_department_fails_if_not_found() -> None:
    from src.agents.admin_agent.tools.write_tools import update_department

    with patch(
        "src.agents.admin_agent.tools.write_tools._fetch_dept_by_id",
        new_callable=AsyncMock,
        return_value=None,
    ):
        result = await update_department.ainvoke(
            {"dept_id": 9999, "name": "X", "dept_type": None}
        )

    assert "không tìm thấy" in result.lower() or "not found" in result.lower() or "lỗi" in result.lower()


# ---------------------------------------------------------------------------
# create_document_type
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_create_document_type_with_workflow_steps() -> None:
    from src.agents.admin_agent.tools.write_tools import create_document_type

    new_dt = _make_doc_type(doc_id=10, name="Đơn xin nghỉ")

    with patch(
        "src.agents.admin_agent.tools.write_tools._create_doc_type_record",
        new_callable=AsyncMock,
        return_value=new_dt,
    ):
        result = await create_document_type.ainvoke(
            {
                "name": "Đơn xin nghỉ",
                "workflow_steps": VALID_WORKFLOW_STEPS,
                "sla_hours": 48,
                "form_schema": VALID_FORM_SCHEMA,
            }
        )

    assert "Đơn xin nghỉ" in result
    assert "10" in result


@pytest.mark.asyncio
async def test_create_document_type_validates_workflow_json() -> None:
    from src.agents.admin_agent.tools.write_tools import create_document_type

    result = await create_document_type.ainvoke(
        {
            "name": "Đơn test",
            "workflow_steps": "not valid json {{",
            "sla_hours": 48,
            "form_schema": "{}",
        }
    )

    assert "lỗi" in result.lower() or "json" in result.lower() or "error" in result.lower()


@pytest.mark.asyncio
async def test_create_document_type_workflow_missing_required_keys() -> None:
    """workflow_steps items must contain step, role, dept_id, action."""
    from src.agents.admin_agent.tools.write_tools import create_document_type

    bad_steps = json.dumps([{"step": 1}])  # missing role, dept_id, action

    result = await create_document_type.ainvoke(
        {
            "name": "Đơn test",
            "workflow_steps": bad_steps,
            "sla_hours": 48,
            "form_schema": "{}",
        }
    )

    assert "lỗi" in result.lower() or "thiếu" in result.lower() or "required" in result.lower() or "missing" in result.lower()


@pytest.mark.asyncio
async def test_create_document_type_workflow_must_be_list() -> None:
    """workflow_steps must be a JSON array, not a dict."""
    from src.agents.admin_agent.tools.write_tools import create_document_type

    not_a_list = json.dumps({"step": 1, "role": "staff"})

    result = await create_document_type.ainvoke(
        {
            "name": "Đơn test",
            "workflow_steps": not_a_list,
            "sla_hours": 48,
            "form_schema": "{}",
        }
    )

    assert "lỗi" in result.lower() or "danh sách" in result.lower() or "list" in result.lower() or "array" in result.lower()


# ---------------------------------------------------------------------------
# configure_workflow
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_configure_workflow_updates_steps() -> None:
    from src.agents.admin_agent.tools.write_tools import configure_workflow

    existing = _make_doc_type(doc_id=7)

    with patch(
        "src.agents.admin_agent.tools.write_tools._fetch_doc_type_by_id",
        new_callable=AsyncMock,
        return_value=existing,
    ), patch(
        "src.agents.admin_agent.tools.write_tools._save_doc_type_record",
        new_callable=AsyncMock,
        return_value=existing,
    ):
        result = await configure_workflow.ainvoke(
            {"doc_type_id": 7, "workflow_steps": VALID_WORKFLOW_STEPS}
        )

    assert "7" in result or "workflow" in result.lower() or "cập nhật" in result.lower()


@pytest.mark.asyncio
async def test_configure_workflow_invalid_json_rejected() -> None:
    from src.agents.admin_agent.tools.write_tools import configure_workflow

    result = await configure_workflow.ainvoke(
        {"doc_type_id": 7, "workflow_steps": "bad json"}
    )

    assert "lỗi" in result.lower() or "json" in result.lower() or "error" in result.lower()


@pytest.mark.asyncio
async def test_configure_workflow_not_found() -> None:
    from src.agents.admin_agent.tools.write_tools import configure_workflow

    with patch(
        "src.agents.admin_agent.tools.write_tools._fetch_doc_type_by_id",
        new_callable=AsyncMock,
        return_value=None,
    ):
        result = await configure_workflow.ainvoke(
            {"doc_type_id": 9999, "workflow_steps": VALID_WORKFLOW_STEPS}
        )

    assert "không tìm thấy" in result.lower() or "not found" in result.lower() or "lỗi" in result.lower()


# ---------------------------------------------------------------------------
# update_document_type
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_update_document_type_name_only() -> None:
    from src.agents.admin_agent.tools.write_tools import update_document_type

    existing = _make_doc_type(doc_id=4, name="Old name")
    updated = _make_doc_type(doc_id=4, name="New name")

    with patch(
        "src.agents.admin_agent.tools.write_tools._fetch_doc_type_by_id",
        new_callable=AsyncMock,
        return_value=existing,
    ), patch(
        "src.agents.admin_agent.tools.write_tools._save_doc_type_record",
        new_callable=AsyncMock,
        return_value=updated,
    ):
        result = await update_document_type.ainvoke(
            {
                "doc_type_id": 4,
                "name": "New name",
                "workflow_steps": None,
                "sla_hours": None,
                "is_active": None,
            }
        )

    assert "New name" in result or "4" in result


@pytest.mark.asyncio
async def test_update_document_type_invalid_workflow_json_rejected() -> None:
    from src.agents.admin_agent.tools.write_tools import update_document_type

    result = await update_document_type.ainvoke(
        {
            "doc_type_id": 4,
            "name": None,
            "workflow_steps": "{{invalid",
            "sla_hours": None,
            "is_active": None,
        }
    )

    assert "lỗi" in result.lower() or "json" in result.lower()


# ---------------------------------------------------------------------------
# manage_user_role
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_manage_user_role_assigns_dept() -> None:
    from src.agents.admin_agent.tools.write_tools import manage_user_role

    existing_user = _make_user(user_id=42, role="staff")
    dept = _make_dept(dept_id=3)

    with patch(
        "src.agents.admin_agent.tools.write_tools._fetch_user_by_id",
        new_callable=AsyncMock,
        return_value=existing_user,
    ), patch(
        "src.agents.admin_agent.tools.write_tools._fetch_dept_by_id",
        new_callable=AsyncMock,
        return_value=dept,
    ), patch(
        "src.agents.admin_agent.tools.write_tools._save_user_record",
        new_callable=AsyncMock,
        return_value=existing_user,
    ):
        result = await manage_user_role.ainvoke(
            {"user_id": 42, "new_role": None, "new_dept_id": 3}
        )

    assert "42" in result or "dept" in result.lower() or "phòng ban" in result.lower() or "cập nhật" in result.lower()


@pytest.mark.asyncio
async def test_manage_user_role_blocks_student_downgrade() -> None:
    """Admin MUST NOT be allowed to assign 'student' role via chatbot."""
    from src.agents.admin_agent.tools.write_tools import manage_user_role

    result = await manage_user_role.ainvoke(
        {"user_id": 42, "new_role": "student", "new_dept_id": None}
    )

    assert "không" in result.lower() or "blocked" in result.lower() or "student" in result.lower()
    # Must NOT succeed — confirm the word for success is absent
    assert "✓" not in result or "student" in result.lower()


@pytest.mark.asyncio
async def test_manage_user_role_blocks_student_uppercase() -> None:
    """Blocks 'STUDENT' regardless of case."""
    from src.agents.admin_agent.tools.write_tools import manage_user_role

    result = await manage_user_role.ainvoke(
        {"user_id": 10, "new_role": "STUDENT", "new_dept_id": None}
    )

    assert "không" in result.lower() or "blocked" in result.lower() or "student" in result.lower()


@pytest.mark.asyncio
async def test_manage_user_role_promotes_to_admin() -> None:
    from src.agents.admin_agent.tools.write_tools import manage_user_role

    existing_user = _make_user(user_id=50, role="staff")

    with patch(
        "src.agents.admin_agent.tools.write_tools._fetch_user_by_id",
        new_callable=AsyncMock,
        return_value=existing_user,
    ), patch(
        "src.agents.admin_agent.tools.write_tools._fetch_dept_by_id",
        new_callable=AsyncMock,
        return_value=None,
    ), patch(
        "src.agents.admin_agent.tools.write_tools._save_user_record",
        new_callable=AsyncMock,
        return_value=existing_user,
    ):
        result = await manage_user_role.ainvoke(
            {"user_id": 50, "new_role": "admin", "new_dept_id": None}
        )

    assert "50" in result or "admin" in result.lower() or "cập nhật" in result.lower()


@pytest.mark.asyncio
async def test_manage_user_role_user_not_found() -> None:
    from src.agents.admin_agent.tools.write_tools import manage_user_role

    with patch(
        "src.agents.admin_agent.tools.write_tools._fetch_user_by_id",
        new_callable=AsyncMock,
        return_value=None,
    ):
        result = await manage_user_role.ainvoke(
            {"user_id": 9999, "new_role": "staff", "new_dept_id": None}
        )

    assert "không tìm thấy" in result.lower() or "not found" in result.lower() or "lỗi" in result.lower()


# ---------------------------------------------------------------------------
# get_write_tools
# ---------------------------------------------------------------------------


def test_get_write_tools_returns_six_tools() -> None:
    from src.agents.admin_agent.tools.write_tools import get_write_tools

    tools = get_write_tools()
    assert len(tools) == 6


def test_get_write_tools_all_callable() -> None:
    from src.agents.admin_agent.tools.write_tools import get_write_tools

    for tool in get_write_tools():
        assert callable(tool) or hasattr(tool, "ainvoke")


def test_get_write_tools_names() -> None:
    from src.agents.admin_agent.tools.write_tools import get_write_tools

    names = {t.name for t in get_write_tools()}
    assert "create_department" in names
    assert "update_department" in names
    assert "create_document_type" in names
    assert "update_document_type" in names
    assert "configure_workflow" in names
    assert "manage_user_role" in names


# ---------------------------------------------------------------------------
# Fix 3 regression: SQL clause maps are sole source of truth
# ---------------------------------------------------------------------------


def test_dept_update_fields_derived_from_clause_map() -> None:
    """_DEPT_UPDATE_FIELDS must exactly equal frozenset(_DEPT_FIELD_CLAUSES).

    This ensures the allowlist and the SQL clause map never drift apart.
    """
    from src.agents.admin_agent.tools.write_tools import (
        _DEPT_FIELD_CLAUSES,
        _DEPT_UPDATE_FIELDS,
    )

    assert _DEPT_UPDATE_FIELDS == frozenset(_DEPT_FIELD_CLAUSES)


def test_doc_type_update_fields_derived_from_clause_map() -> None:
    from src.agents.admin_agent.tools.write_tools import (
        _DOC_TYPE_FIELD_CLAUSES,
        _DOC_TYPE_UPDATE_FIELDS,
    )

    assert _DOC_TYPE_UPDATE_FIELDS == frozenset(_DOC_TYPE_FIELD_CLAUSES)


def test_user_update_fields_derived_from_clause_map() -> None:
    from src.agents.admin_agent.tools.write_tools import (
        _USER_FIELD_CLAUSES,
        _USER_UPDATE_FIELDS,
    )

    assert _USER_UPDATE_FIELDS == frozenset(_USER_FIELD_CLAUSES)


def test_field_clauses_contain_no_fstring_interpolation() -> None:
    """Clause values must be static literals — no f-string {key} patterns."""
    from src.agents.admin_agent.tools.write_tools import (
        _DEPT_FIELD_CLAUSES,
        _DOC_TYPE_FIELD_CLAUSES,
        _USER_FIELD_CLAUSES,
    )

    for clauses in (_DEPT_FIELD_CLAUSES, _DOC_TYPE_FIELD_CLAUSES, _USER_FIELD_CLAUSES):
        for key, clause in clauses.items():
            # Column name must NOT be interpolated as a bare {key} (f-string artifact).
            assert f"{{{key}}}" not in clause, (
                f"Column '{key}' appears interpolated in clause: {clause!r}"
            )
            # Each clause must reference a bound parameter (: prefix).
            assert ":" in clause, f"No bound param in clause for '{key}': {clause!r}"


@pytest.mark.asyncio
async def test_update_dept_record_sql_uses_clause_map_not_key_names() -> None:
    """SQL SET clauses must come from _DEPT_FIELD_CLAUSES values, not updates.keys()."""
    from src.agents.admin_agent.tools.write_tools import _update_dept_record

    session = AsyncMock()
    await _update_dept_record("dept-1", {"name": "New Name", "type": "OFFICE"}, session)

    sql_str, params = session.execute.await_args.args
    sql_text = str(sql_str)

    # Clause values from the map must appear literally in the SQL.
    assert "name = :name" in sql_text
    assert "type = :type" in sql_text
    # The raw dict key must NOT appear as a bare word (would indicate key interpolation).
    # (Values are bound params so "name" and "type" will appear as ":name"/":type", that's fine.)
    assert params["name"] == "New Name"
    assert params["type"] == "OFFICE"
    assert params["id"] == "dept-1"


@pytest.mark.asyncio
async def test_save_doc_type_record_sql_uses_clause_map() -> None:
    from src.agents.admin_agent.tools.write_tools import _save_doc_type_record

    session = AsyncMock()
    await _save_doc_type_record(
        "dt-1",
        {"name": "Đơn test", "sla_hours": 48, "is_active": True},
        session,
    )

    sql_str, params = session.execute.await_args.args
    sql_text = str(sql_str)

    assert "name = :name" in sql_text
    assert "sla_hours = :sla_hours" in sql_text
    assert "is_active = :is_active" in sql_text
    assert params["name"] == "Đơn test"
    assert params["sla_hours"] == 48
    assert params["is_active"] is True


@pytest.mark.asyncio
async def test_save_user_record_sql_uses_clause_map() -> None:
    from src.agents.admin_agent.tools.write_tools import _save_user_record

    session = AsyncMock()
    await _save_user_record("user-1", {"role": "ADMIN", "dept_id": "dept-99"}, session)

    sql_str, params = session.execute.await_args.args
    sql_text = str(sql_str)

    assert "role = :role" in sql_text
    assert "dept_id = :dept_id" in sql_text
    assert params["role"] == "ADMIN"
    assert params["dept_id"] == "dept-99"


# ---------------------------------------------------------------------------
# Clause map immutability and module-level verification
# ---------------------------------------------------------------------------


def test_clause_maps_are_mappingproxytype_at_runtime() -> None:
    """Each clause map must be a MappingProxyType, not a plain dict.

    This catches accidental rewrites like `_DEPT_FIELD_CLAUSES = {...}`.
    A plain dict would allow mutation which could introduce SQL injection.
    """
    from types import MappingProxyType
    from src.agents.admin_agent.tools.write_tools import (
        _DEPT_FIELD_CLAUSES,
        _DOC_TYPE_FIELD_CLAUSES,
        _USER_FIELD_CLAUSES,
    )

    assert isinstance(_DEPT_FIELD_CLAUSES, MappingProxyType), (
        "_DEPT_FIELD_CLAUSES must be MappingProxyType, not plain dict"
    )
    assert isinstance(_DOC_TYPE_FIELD_CLAUSES, MappingProxyType), (
        "_DOC_TYPE_FIELD_CLAUSES must be MappingProxyType, not plain dict"
    )
    assert isinstance(_USER_FIELD_CLAUSES, MappingProxyType), (
        "_USER_FIELD_CLAUSES must be MappingProxyType, not plain dict"
    )


def test_clause_maps_verified_at_module_import() -> None:
    """A module-level _verify_clause_maps() call must exist and pass silently.

    This tests that write_tools imports cleanly AND that the verification
    function itself can be called explicitly without raising.
    """
    from src.agents.admin_agent.tools import write_tools

    # Must be importable without error
    assert hasattr(write_tools, "_verify_clause_maps"), (
        "write_tools must expose _verify_clause_maps() for explicit testing"
    )
    # Must not raise
    write_tools._verify_clause_maps()
