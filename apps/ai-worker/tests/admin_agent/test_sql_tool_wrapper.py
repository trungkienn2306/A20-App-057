"""Tests for guarded SQL tool wrapper feedback."""
from __future__ import annotations

from unittest.mock import MagicMock

from src.agents.admin_agent.tools.sql_tool_wrapper import (
    create_guarded_schema_tool,
    create_guarded_sql_tool,
)


class _FakeTool:
    name = "sql_db_query"
    description = "Execute SQL"
    args_schema = None

    def __init__(self) -> None:
        self.invoke = MagicMock(return_value="ok")


def test_wrapper_returns_schema_error_without_executing_db_tool() -> None:
    raw_tool = _FakeTool()
    tool = create_guarded_sql_tool(
        raw_tool,
        role="admin",
        user_id="user-1",
        dept_id=None,
    )

    result = tool.invoke({"query": "SELECT dept_id FROM documents"})

    assert "TOOL_STEP_FAILED" in result
    assert "SCHEMA_ERROR" in result
    assert "documents.current_dept_id" in result
    raw_tool.invoke.assert_not_called()


def test_wrapper_rejects_write_sql_without_executing_db_tool() -> None:
    raw_tool = _FakeTool()
    tool = create_guarded_sql_tool(
        raw_tool,
        role="admin",
        user_id="user-1",
        dept_id=None,
    )

    result = tool.invoke({"query": "UPDATE users SET role = 'admin' WHERE id = 'u1'"})

    assert "TOOL_STEP_FAILED" in result
    assert "write_sql_not_allowed" in result
    raw_tool.invoke.assert_not_called()


def test_wrapper_rejects_non_select_sql_without_executing_db_tool() -> None:
    raw_tool = _FakeTool()
    tool = create_guarded_sql_tool(
        raw_tool,
        role="admin",
        user_id="user-1",
        dept_id=None,
    )

    result = tool.invoke({"query": "CALL refresh_document_stats()"})

    assert "TOOL_STEP_FAILED" in result
    assert "write_sql_not_allowed" in result
    raw_tool.invoke.assert_not_called()


def test_wrapper_executes_canonical_sql() -> None:
    raw_tool = _FakeTool()
    tool = create_guarded_sql_tool(
        raw_tool,
        role="admin",
        user_id="user-1",
        dept_id=None,
    )

    result = tool.invoke(
        {"query": "SELECT current_dept_id FROM documents GROUP BY current_dept_id"}
    )

    assert result == "ok"
    raw_tool.invoke.assert_called_once()


def test_wrapper_rejects_select_star_from_users_without_executing_db_tool() -> None:
    raw_tool = _FakeTool()
    tool = create_guarded_sql_tool(
        raw_tool,
        role="admin",
        user_id="user-1",
        dept_id=None,
    )

    result = tool.invoke({"query": "SELECT * FROM users WHERE email = 'admin@example.com'"})

    assert "TOOL_STEP_FAILED" in result
    assert "SELECT * from users is blocked" in result
    assert "correction_hint" in result
    assert "email" in result
    raw_tool.invoke.assert_not_called()


def test_wrapper_rejects_sensitive_user_column_without_executing_db_tool() -> None:
    raw_tool = _FakeTool()
    tool = create_guarded_sql_tool(
        raw_tool,
        role="admin",
        user_id="user-1",
        dept_id=None,
    )

    result = tool.invoke({"query": "SELECT email, password_hash FROM users"})

    assert "TOOL_STEP_FAILED" in result
    assert "password_hash" in result
    raw_tool.invoke.assert_not_called()


def test_wrapper_allows_safe_user_projection() -> None:
    raw_tool = _FakeTool()
    tool = create_guarded_sql_tool(
        raw_tool,
        role="admin",
        user_id="user-1",
        dept_id=None,
    )

    result = tool.invoke({"query": "SELECT id, email, role, is_active FROM users"})

    assert result == "ok"
    raw_tool.invoke.assert_called_once()


def test_schema_wrapper_sanitizes_sensitive_user_columns() -> None:
    raw_tool = _FakeTool()
    raw_tool.name = "sql_db_schema"
    raw_tool.invoke = MagicMock(
        return_value="\n".join(
            [
                "CREATE TABLE users (",
                "id UUID,",
                "email TEXT,",
                "password_hash TEXT,",
                "reset_token TEXT",
                ");",
            ]
        )
    )
    tool = create_guarded_schema_tool(raw_tool)

    result = tool.invoke("users")

    assert "email" in result
    assert "password_hash" not in result
    assert "reset_token" not in result
