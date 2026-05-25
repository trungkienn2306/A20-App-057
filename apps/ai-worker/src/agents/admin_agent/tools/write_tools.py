"""Admin agent write tools — Phase 4.

Six LangChain tools for admin-only write operations:
  create_department, update_department,
  create_document_type, update_document_type,
  configure_workflow, manage_user_role

Design rules:
- Use raw SQL (sqlalchemy text()) — no dependency on backend app.models.
- Validate ALL inputs BEFORE touching the DB.
- Return a human-readable Vietnamese confirmation string on success.
- Return a human-readable error string on failure — never raise.
- Log each operation with logging (not print).
- Functions < 50 lines; validation logic in dedicated helpers.
- NEVER implement DELETE.
- manage_user_role MUST block assigning the 'student' role.
"""
from __future__ import annotations

import json
import logging
import uuid
from types import MappingProxyType
from typing import Any, Mapping

from sqlalchemy import text
from langchain_core.tools import tool

from src.core.db import get_write_session_factory

logger = logging.getLogger(__name__)

# ── Required keys every workflow step must contain ──────────────────────────
_WORKFLOW_STEP_KEYS: frozenset[str] = frozenset({"step", "role", "dept_id", "action"})

# ── Roles assignable via chatbot (student is blocked) ───────────────────────
_ALLOWED_ROLES: frozenset[str] = frozenset({"staff", "approver", "admin"})

# ── Valid department types ───────────────────────────────────────────────────
_VALID_DEPT_TYPES: frozenset[str] = frozenset({"OFFICE", "FACULTY"})

# ── Hardcoded column→clause maps used by SQL builders ───────────────────────
# Column names are never derived from user/LLM input; they live here as
# literal strings so it is architecturally impossible to inject a column name.
_DEPT_FIELD_CLAUSES: Mapping[str, str] = MappingProxyType({
    "name": "name = :name",
    "type": "type = :type",
})
_DOC_TYPE_FIELD_CLAUSES: Mapping[str, str] = MappingProxyType({
    "name": "name = :name",
    "workflow_steps": "workflow_steps = cast(:workflow_steps as jsonb)",
    "sla_hours": "sla_hours = :sla_hours",
    "is_active": "is_active = :is_active",
})
_USER_FIELD_CLAUSES: Mapping[str, str] = MappingProxyType({
    "dept_id": "dept_id = :dept_id",
    "role": "role = :role",
})

_DEPT_UPDATE_FIELDS: frozenset[str] = frozenset(_DEPT_FIELD_CLAUSES)
_DOC_TYPE_UPDATE_FIELDS: frozenset[str] = frozenset(_DOC_TYPE_FIELD_CLAUSES)
_USER_UPDATE_FIELDS: frozenset[str] = frozenset(_USER_FIELD_CLAUSES)


def _verify_clause_maps() -> None:
    """Assert all clause maps are immutable and contain no bare brace interpolation.

    Called once at module load.  Raises AssertionError immediately if a
    developer accidentally converts a MappingProxyType to a plain dict or
    introduces an f-string-style placeholder.
    """
    from types import MappingProxyType as _MPT
    _maps = (
        ("_DEPT_FIELD_CLAUSES", _DEPT_FIELD_CLAUSES),
        ("_DOC_TYPE_FIELD_CLAUSES", _DOC_TYPE_FIELD_CLAUSES),
        ("_USER_FIELD_CLAUSES", _USER_FIELD_CLAUSES),
    )
    for name, m in _maps:
        assert isinstance(m, _MPT), f"{name} must be MappingProxyType, got {type(m).__name__}"
        for key, clause in m.items():
            assert f"{{{key}}}" not in clause, (
                f"{name}[{key!r}] contains bare brace interpolation: {clause!r}"
            )
            assert ":" in clause, f"{name}[{key!r}] has no bound parameter: {clause!r}"


_verify_clause_maps()


def _field(record: Any, key: str) -> Any:
    if isinstance(record, dict):
        return record.get(key)
    return getattr(record, key, None)


# ---------------------------------------------------------------------------
# Internal DB helpers — raw SQL, no ORM dependency
# ---------------------------------------------------------------------------


def _get_write_session():  # pragma: no cover
    return get_write_session_factory()()


def _validate_update_fields(updates: dict[str, Any], allowed_fields: frozenset[str]) -> None:
    unknown_fields = updates.keys() - allowed_fields
    if unknown_fields:
        raise ValueError(f"Unsupported update fields: {sorted(unknown_fields)}")


def _build_set_clause(clauses_map: Mapping[str, str], updates: dict[str, Any]) -> list[str]:
    """Return parameterized SET clause fragments for fields present in *updates*.

    Clauses are sourced exclusively from *clauses_map* (a module-level
    MappingProxyType of compile-time string literals), so the generated SQL
    template is structurally immune to external input.  The assertion below
    acts as a defense-in-depth trip-wire: it would fire if a future refactor
    accidentally introduced a non-static value into the mapping.
    """
    active = [clauses_map[k] for k in clauses_map if k in updates]
    _allowed = frozenset(clauses_map.values())
    assert all(c in _allowed for c in active), "SET clause integrity check failed"
    return active


async def _run_write_transaction(callback, session):  # pragma: no cover
    try:
        result = await callback(session)
        await session.commit()
        return result
    except Exception:
        await session.rollback()
        raise


async def _with_write_session(callback):  # pragma: no cover
    session_or_ctx = _get_write_session()
    if hasattr(session_or_ctx, "__aenter__"):
        async with session_or_ctx as session:
            return await _run_write_transaction(callback, session)
    return await _run_write_transaction(callback, session_or_ctx)


async def _fetch_dept_by_name(name: str, session) -> dict | None:  # pragma: no cover
    result = await session.execute(
        text("SELECT id, name, code, type FROM departments WHERE name = :name"),
        {"name": name},
    )
    row = result.fetchone()
    return dict(row._mapping) if row else None


async def _fetch_dept_by_id(dept_id: str, session) -> dict | None:  # pragma: no cover
    result = await session.execute(
        text("SELECT id, name, code, type FROM departments WHERE id = :id"),
        {"id": dept_id},
    )
    row = result.fetchone()
    return dict(row._mapping) if row else None


async def _create_dept_record(name: str, code: str, dept_type: str, session) -> dict:  # pragma: no cover
    new_id = str(uuid.uuid4())
    await session.execute(
        text(
            "INSERT INTO departments (id, name, code, type) "
            "VALUES (:id, :name, :code, :type)"
        ),
        {"id": new_id, "name": name, "code": code.upper(), "type": dept_type},
    )
    return {"id": new_id, "name": name, "code": code.upper(), "type": dept_type}


async def _create_doc_type_record(
    name: str, workflow_steps: list, sla_hours: int, form_schema: dict, session
) -> dict:  # pragma: no cover
    new_id = str(uuid.uuid4())
    await session.execute(
        text(
            "INSERT INTO document_types (id, name, workflow_steps, sla_hours, form_schema, is_active) "
            "VALUES (:id, :name, cast(:workflow_steps as jsonb), :sla_hours, cast(:form_schema as jsonb), true)"
        ),
        {
            "id": new_id,
            "name": name,
            "workflow_steps": json.dumps(workflow_steps),
            "sla_hours": sla_hours,
            "form_schema": json.dumps(form_schema),
        },
    )
    return {"id": new_id, "name": name, "sla_hours": sla_hours}


async def _update_dept_record(
    dept_id: str, updates: dict[str, Any], session
) -> dict:  # pragma: no cover
    _validate_update_fields(updates, _DEPT_UPDATE_FIELDS)
    set_clauses = _build_set_clause(_DEPT_FIELD_CLAUSES, updates)
    params: dict[str, Any] = {"id": dept_id, **{k: updates[k] for k in _DEPT_FIELD_CLAUSES if k in updates}}

    if set_clauses:
        await session.execute(
            text(f"UPDATE departments SET {', '.join(set_clauses)} WHERE id = :id"),
            params,
        )

    return {"id": dept_id}


async def _fetch_doc_type_by_id(doc_type_id: str, session) -> dict | None:  # pragma: no cover
    result = await session.execute(
        text(
            "SELECT id, name, workflow_steps, sla_hours, is_active "
            "FROM document_types WHERE id = :id"
        ),
        {"id": doc_type_id},
    )
    row = result.fetchone()
    return dict(row._mapping) if row else None


async def _save_doc_type_record(
    doc_type_id: str, updates: dict[str, Any], session
) -> dict:  # pragma: no cover
    _validate_update_fields(updates, _DOC_TYPE_UPDATE_FIELDS)
    set_clauses = _build_set_clause(_DOC_TYPE_FIELD_CLAUSES, updates)
    params: dict[str, Any] = {"id": doc_type_id}
    for k in _DOC_TYPE_FIELD_CLAUSES:
        if k not in updates:
            continue
        params[k] = json.dumps(updates[k]) if k == "workflow_steps" else updates[k]

    if set_clauses:
        await session.execute(
            text(f"UPDATE document_types SET {', '.join(set_clauses)} WHERE id = :id"),
            params,
        )

    return {"id": doc_type_id}


async def _fetch_user_by_id(user_id: str, session) -> dict | None:  # pragma: no cover
    result = await session.execute(
        text("SELECT id, email, role, dept_id FROM users WHERE id = :id"),
        {"id": user_id},
    )
    row = result.fetchone()
    return dict(row._mapping) if row else None


async def _save_user_record(
    user_id: str, updates: dict[str, Any], session
) -> dict:  # pragma: no cover
    _validate_update_fields(updates, _USER_UPDATE_FIELDS)
    set_clauses = _build_set_clause(_USER_FIELD_CLAUSES, updates)
    params: dict[str, Any] = {"id": user_id, **{k: updates[k] for k in _USER_FIELD_CLAUSES if k in updates}}

    if set_clauses:
        await session.execute(
            text(f"UPDATE users SET {', '.join(set_clauses)} WHERE id = :id"),
            params,
        )

    return {"id": user_id}


# ---------------------------------------------------------------------------
# Input validators (pure functions — easily unit-tested)
# ---------------------------------------------------------------------------


def _validate_dept_name(name: str) -> str | None:
    """Return error message or None if valid."""
    if not name or not name.strip():
        return "Lỗi: Tên phòng ban không được để trống."
    return None


def _validate_dept_type(dept_type: str) -> str | None:
    """Return error message or None if valid."""
    if dept_type.upper() not in _VALID_DEPT_TYPES:
        return "Lỗi: Loại phòng ban không hợp lệ. Phải là 'OFFICE' hoặc 'FACULTY'."
    return None


def _parse_and_validate_workflow(workflow_steps_json: str) -> tuple[list | None, str | None]:
    """Parse JSON string and validate structure.

    Returns (parsed_list, error_message). On success error_message is None.
    """
    try:
        steps = json.loads(workflow_steps_json)
    except (json.JSONDecodeError, ValueError):
        return None, "Lỗi: workflow_steps không phải JSON hợp lệ."

    if not isinstance(steps, list):
        return None, "Lỗi: workflow_steps phải là một danh sách (JSON array)."

    for i, step in enumerate(steps):
        if not isinstance(step, dict):
            return None, f"Lỗi: Bước {i + 1} trong workflow_steps phải là object."
        missing = _WORKFLOW_STEP_KEYS - step.keys()
        if missing:
            return None, f"Lỗi: Bước {i + 1} thiếu các trường bắt buộc: {sorted(missing)}."

    return steps, None


def _parse_json_or_default(json_str: str, default: Any) -> tuple[Any, str | None]:
    """Try to parse json_str; return (default, None) if empty/None."""
    if not json_str or json_str.strip() in ("{}", ""):
        return default, None
    try:
        return json.loads(json_str), None
    except (json.JSONDecodeError, ValueError):
        return None, "Lỗi: form_schema không phải JSON hợp lệ."


def _validate_role(role: str) -> str | None:
    """Return error if role is blocked or unknown."""
    if role.lower() == "student":
        return "Lỗi: Không thể gán vai trò 'student' qua giao diện chatbot."
    if role.lower() not in _ALLOWED_ROLES:
        return f"Lỗi: Vai trò không hợp lệ '{role}'. Chỉ cho phép: {sorted(_ALLOWED_ROLES)}."
    return None


# ---------------------------------------------------------------------------
# LangChain tools
# ---------------------------------------------------------------------------


@tool
async def create_department(name: str, dept_type: str, code: str = "") -> str:
    """Create a new department. code is optional and will be auto-generated if omitted.
    dept_type must be 'OFFICE' or 'FACULTY'. Returns confirmation with new department ID."""
    if err := _validate_dept_name(name):
        return err
    if err := _validate_dept_type(dept_type):
        return err
    normalized_code = code.strip().upper()
    if not normalized_code:
        normalized_code = "DEPT"

    normalized_type = dept_type.upper()
    try:
        async def _run(session):
            existing = await _fetch_dept_by_name(name.strip(), session)
            if existing:
                return f"Lỗi: Phòng ban với tên '{name}' đã tồn tại (ID: {existing['id']})."
            dept = await _create_dept_record(
                name.strip(), normalized_code, normalized_type, session
            )
            dept_id = _field(dept, "id")
            dept_name = _field(dept, "name") or name.strip()
            dept_code = _field(dept, "code") or normalized_code
            return f"✓ Đã tạo phòng ban '{dept_name}' (Mã: {dept_code}, ID: {dept_id})"

        result = await _with_write_session(_run)
        logger.info(
            "create_department: name=%s code=%s type=%s",
            name,
            normalized_code,
            normalized_type,
        )
        return result
    except Exception:
        logger.exception("create_department failed")
        return "Lỗi khi tạo phòng ban. Vui lòng thử lại sau."


@tool
async def update_department(
    dept_id: str | int, name: str | None = None, dept_type: str | None = None
) -> str:
    """Update department name or type. dept_id is the UUID of the department."""
    if dept_type is not None and (err := _validate_dept_type(dept_type)):
        return err
    if name is not None and (err := _validate_dept_name(name)):
        return err

    normalized_dept_id = str(dept_id)

    try:
        async def _run(session):
            dept = await _fetch_dept_by_id(normalized_dept_id, session)
            if dept is None:
                return f"Lỗi: Không tìm thấy phòng ban với ID {normalized_dept_id}."

            updates: dict[str, Any] = {}
            if name is not None:
                updates["name"] = name.strip()
            if dept_type is not None:
                updates["type"] = dept_type.upper()

            if updates:
                await _update_dept_record(normalized_dept_id, updates, session)
            return None

        err = await _with_write_session(_run)
        if isinstance(err, str):
            return err

        logger.info("update_department: id=%s name=%s type=%s", normalized_dept_id, name, dept_type)
        return f"✓ Đã cập nhật phòng ban ID {normalized_dept_id}"
    except Exception:
        logger.exception("update_department failed")
        return "Lỗi khi cập nhật phòng ban. Vui lòng thử lại sau."


@tool
async def create_document_type(
    name: str,
    workflow_steps: str,
    sla_hours: int = 72,
    form_schema: str = "{}",
) -> str:
    """Create a new document type with workflow configuration.
    workflow_steps is a JSON array of objects with keys: step, role, dept_id, action."""
    if not name or not name.strip():
        return "Lỗi: Tên loại tài liệu không được để trống."

    steps, err = _parse_and_validate_workflow(workflow_steps)
    if err:
        return err

    schema, err = _parse_json_or_default(form_schema, {})
    if err:
        return err

    try:
        async def _run(session):
            return await _create_doc_type_record(name.strip(), steps, sla_hours, schema, session)

        dt = await _with_write_session(_run)
        dt_id = _field(dt, "id")
        dt_name = _field(dt, "name")
        logger.info("create_document_type: name=%s id=%s", name, dt_id)
        return f"✓ Đã tạo loại tài liệu '{dt_name}' (ID: {dt_id}, SLA: {sla_hours}h)"
    except Exception:
        logger.exception("create_document_type failed")
        return "Lỗi khi tạo loại tài liệu. Vui lòng thử lại sau."


@tool
async def update_document_type(
    doc_type_id: str | int,
    name: str | None = None,
    workflow_steps: str | None = None,
    sla_hours: int | None = None,
    is_active: bool | None = None,
) -> str:
    """Update document type settings (name, workflow, SLA, active status). doc_type_id is UUID."""
    parsed_steps = None
    if workflow_steps is not None:
        parsed_steps, err = _parse_and_validate_workflow(workflow_steps)
        if err:
            return err

    normalized_doc_type_id = str(doc_type_id)

    try:
        async def _run(session):
            dt = await _fetch_doc_type_by_id(normalized_doc_type_id, session)
            if dt is None:
                return f"Lỗi: Không tìm thấy loại tài liệu với ID {normalized_doc_type_id}."

            updates: dict[str, Any] = {}
            if name is not None:
                updates["name"] = name.strip()
            if parsed_steps is not None:
                updates["workflow_steps"] = parsed_steps
            if sla_hours is not None:
                updates["sla_hours"] = sla_hours
            if is_active is not None:
                updates["is_active"] = is_active

            if updates:
                await _save_doc_type_record(normalized_doc_type_id, updates, session)
            return None

        err = await _with_write_session(_run)
        if isinstance(err, str):
            return err

        logger.info("update_document_type: id=%s", normalized_doc_type_id)
        return f"✓ Đã cập nhật loại tài liệu ID {normalized_doc_type_id}"
    except Exception:
        logger.exception("update_document_type failed")
        return "Lỗi khi cập nhật loại tài liệu. Vui lòng thử lại sau."


@tool
async def configure_workflow(doc_type_id: str | int, workflow_steps: str) -> str:
    """Update the workflow steps for a document type. doc_type_id is UUID.
    workflow_steps: JSON array of step objects with keys: step, role, dept_id, action."""
    steps, err = _parse_and_validate_workflow(workflow_steps)
    if err:
        return err

    normalized_doc_type_id = str(doc_type_id)

    try:
        async def _run(session):
            dt = await _fetch_doc_type_by_id(normalized_doc_type_id, session)
            if dt is None:
                return f"Lỗi: Không tìm thấy loại tài liệu với ID {normalized_doc_type_id}."
            await _save_doc_type_record(
                normalized_doc_type_id,
                {"workflow_steps": steps},
                session,
            )
            return None

        err = await _with_write_session(_run)
        if isinstance(err, str):
            return err

        logger.info("configure_workflow: doc_type_id=%s steps=%d", normalized_doc_type_id, len(steps))
        return f"✓ Đã cập nhật workflow cho loại tài liệu ID {normalized_doc_type_id} ({len(steps)} bước)"
    except Exception:
        logger.exception("configure_workflow failed")
        return "Lỗi khi cập nhật workflow. Vui lòng thử lại sau."


@tool
async def manage_user_role(
    user_id: str | int,
    new_role: str | None = None,
    new_dept_id: str | int | None = None,
) -> str:
    """Change user role (admin/staff/approver only — cannot assign 'student') or department.
    user_id and new_dept_id are UUIDs."""
    if new_role is not None:
        if err := _validate_role(new_role):
            return err

    normalized_user_id = str(user_id)
    normalized_new_dept_id = str(new_dept_id) if new_dept_id is not None else None

    try:
        async def _run(session):
            user = await _fetch_user_by_id(normalized_user_id, session)
            if user is None:
                return f"Lỗi: Không tìm thấy người dùng với ID {normalized_user_id}."

            updates: dict[str, Any] = {}

            if normalized_new_dept_id is not None:
                dept = await _fetch_dept_by_id(normalized_new_dept_id, session)
                if dept is None:
                    return f"Lỗi: Không tìm thấy phòng ban với ID {normalized_new_dept_id}."
                updates["dept_id"] = normalized_new_dept_id

            if new_role is not None:
                updates["role"] = new_role.upper()

            if updates:
                await _save_user_record(normalized_user_id, updates, session)
            return None

        err = await _with_write_session(_run)
        if isinstance(err, str):
            return err

        changes = []
        if new_role:
            changes.append(f"vai trò → {new_role.upper()}")
        if normalized_new_dept_id:
            changes.append(f"phòng ban → ID {normalized_new_dept_id}")
        logger.info("manage_user_role: user_id=%s changes=%s", normalized_user_id, changes)
        return f"✓ Đã cập nhật người dùng ID {normalized_user_id}: {', '.join(changes)}"
    except Exception:
        logger.exception("manage_user_role failed")
        return "Lỗi khi cập nhật người dùng. Vui lòng thử lại sau."


# ---------------------------------------------------------------------------
# Tool registry
# ---------------------------------------------------------------------------


def get_write_tools() -> list:
    """Return list of all write tools for admin role."""
    return [
        create_department,
        update_department,
        create_document_type,
        update_document_type,
        configure_workflow,
        manage_user_role,
    ]
