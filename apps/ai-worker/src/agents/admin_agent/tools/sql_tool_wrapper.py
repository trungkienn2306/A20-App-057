"""Guarded wrappers for LangChain SQL toolkit tools."""
from __future__ import annotations

import inspect
import re
from typing import Any

from langchain_core.tools import BaseTool
from pydantic import ConfigDict

from src.agents.admin_agent.security.row_filter import RowFilter
from src.agents.admin_agent.security.sql_guard import SQLGuard
from src.agents.admin_agent.security.sql_schema_contract import sanitize_schema_text

_SQL_TOOL_NAMES = frozenset({"sql_db_query", "query_sql_db"})
_SQL_SCHEMA_TOOL_NAMES = frozenset({"sql_db_schema", "schema_sql_db"})
_LITERAL_RE = re.compile(r"'[^']*'|\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.IGNORECASE)
_SQL_KEY_RE = ("query", "sql", "command")
_WRITE_RE = re.compile(r"\b(?:INSERT|UPDATE|DELETE|CALL|COPY|MERGE)\b", re.IGNORECASE)
_READ_RE = re.compile(r"^\s*(?:SELECT|WITH)\b", re.IGNORECASE)


def is_sql_query_tool(tool: Any) -> bool:
    return getattr(tool, "name", "") in _SQL_TOOL_NAMES


def is_sql_schema_tool(tool: Any) -> bool:
    return getattr(tool, "name", "") in _SQL_SCHEMA_TOOL_NAMES


def _sanitize_sql(sql: str) -> str:
    return _LITERAL_RE.sub("?", sql)


def _extract_sql(tool_input: Any) -> str | None:
    if isinstance(tool_input, str):
        return tool_input
    if isinstance(tool_input, dict):
        for key in _SQL_KEY_RE:
            value = tool_input.get(key)
            if isinstance(value, str):
                return value
    return None


def _format_tool_failure(
    *,
    failed_tool: str,
    failed_sql: str | None,
    error_type: str,
    error_summary: str,
    correction_hint: str = "",
    allowed_schema_excerpt: str = "",
) -> str:
    lines = [
        "TOOL_STEP_FAILED",
        "recoverable: true",
        f"failed_tool: {failed_tool}",
        f"error_type: {error_type}",
        f"error_summary: {error_summary}",
    ]
    if failed_sql:
        lines.append(f"failed_sql: {_sanitize_sql(failed_sql)}")
    if correction_hint:
        lines.append(f"correction_hint: {correction_hint}")
    if allowed_schema_excerpt:
        lines.append(f"allowed_schema_excerpt: {allowed_schema_excerpt}")
    lines.append("retry_instruction: Revise the SQL using the correction hint and retry once.")
    return "\n".join(lines)


class GuardedSchemaTool(BaseTool):
    wrapped_tool: Any

    model_config = ConfigDict(arbitrary_types_allowed=True)

    def _run(self, *args: Any, **kwargs: Any) -> str:
        tool_input: Any = kwargs if kwargs else (args[0] if args else "")
        try:
            invoke = getattr(self.wrapped_tool, "invoke", None)
            if callable(invoke):
                return sanitize_schema_text(str(invoke(tool_input)))
            run = getattr(self.wrapped_tool, "run", None)
            if callable(run):
                return sanitize_schema_text(str(run(tool_input)))
            return sanitize_schema_text(str(self.wrapped_tool(tool_input)))
        except Exception as exc:
            return _format_tool_failure(
                failed_tool=self.name,
                failed_sql=None,
                error_type="schema_tool_error",
                error_summary=exc.__class__.__name__,
            )

    async def _arun(self, *args: Any, **kwargs: Any) -> str:
        tool_input: Any = kwargs if kwargs else (args[0] if args else "")
        try:
            ainvoke = getattr(self.wrapped_tool, "ainvoke", None)
            if callable(ainvoke):
                return sanitize_schema_text(str(await ainvoke(tool_input)))
            invoke = getattr(self.wrapped_tool, "invoke", None)
            if callable(invoke):
                result = invoke(tool_input)
                if inspect.isawaitable(result):
                    result = await result
                return sanitize_schema_text(str(result))
            return self._run(tool_input)
        except Exception as exc:
            return _format_tool_failure(
                failed_tool=self.name,
                failed_sql=None,
                error_type="schema_tool_error",
                error_summary=exc.__class__.__name__,
            )


class GuardedSQLTool(BaseTool):
    wrapped_tool: Any
    role: str
    user_id: str
    dept_id: str | None = None
    guard: SQLGuard
    row_filter: RowFilter

    model_config = ConfigDict(arbitrary_types_allowed=True)

    def _prepare_input(self, tool_input: Any) -> tuple[Any | None, str | None]:
        sql = _extract_sql(tool_input)
        if sql is None:
            return tool_input, None

        if not _READ_RE.search(sql) or _WRITE_RE.search(sql):
            return None, _format_tool_failure(
                failed_tool=self.name,
                failed_sql=sql,
                error_type="write_sql_not_allowed",
                error_summary="Generic SQL tools are read-only. Use a named write tool with confirmation for allowed create/update actions.",
            )

        allowed, reason = self.guard.validate(sql, role=self.role)
        if not allowed:
            schema_error = self.guard.validate_schema(sql)
            if schema_error is not None:
                return None, _format_tool_failure(
                    failed_tool=self.name,
                    failed_sql=sql,
                    error_type="SCHEMA_ERROR",
                    error_summary=schema_error.reason,
                    correction_hint=schema_error.correction_hint,
                    allowed_schema_excerpt=schema_error.allowed_schema_excerpt,
                )
            return None, _format_tool_failure(
                failed_tool=self.name,
                failed_sql=sql,
                error_type="sql_guard_error",
                error_summary=reason,
            )

        filtered_sql = self.row_filter.apply(sql, self.role, self.user_id, self.dept_id)
        if isinstance(tool_input, str):
            return filtered_sql, None
        if isinstance(tool_input, dict):
            for key in _SQL_KEY_RE:
                if key in tool_input:
                    return {**tool_input, key: filtered_sql}, None
        return tool_input, None

    def _run(self, *args: Any, **kwargs: Any) -> str:
        tool_input: Any = kwargs if kwargs else (args[0] if args else "")
        prepared_input, failure = self._prepare_input(tool_input)
        if failure is not None:
            return failure
        try:
            invoke = getattr(self.wrapped_tool, "invoke", None)
            if callable(invoke):
                return str(invoke(prepared_input))
            run = getattr(self.wrapped_tool, "run", None)
            if callable(run):
                return str(run(prepared_input))
            return str(self.wrapped_tool(prepared_input))
        except Exception as exc:
            sql = _extract_sql(prepared_input)
            schema_error = self.guard.validate_schema(str(exc))
            return _format_tool_failure(
                failed_tool=self.name,
                failed_sql=sql,
                error_type="tool_execution_error",
                error_summary=exc.__class__.__name__,
                correction_hint=schema_error.correction_hint if schema_error else "",
                allowed_schema_excerpt=schema_error.allowed_schema_excerpt if schema_error else "",
            )

    async def _arun(self, *args: Any, **kwargs: Any) -> str:
        tool_input: Any = kwargs if kwargs else (args[0] if args else "")
        prepared_input, failure = self._prepare_input(tool_input)
        if failure is not None:
            return failure
        try:
            ainvoke = getattr(self.wrapped_tool, "ainvoke", None)
            if callable(ainvoke):
                return str(await ainvoke(prepared_input))
            invoke = getattr(self.wrapped_tool, "invoke", None)
            if callable(invoke):
                result = invoke(prepared_input)
                if inspect.isawaitable(result):
                    result = await result
                return str(result)
            return self._run(prepared_input)
        except Exception as exc:
            sql = _extract_sql(prepared_input)
            schema_error = self.guard.validate_schema(str(exc))
            return _format_tool_failure(
                failed_tool=self.name,
                failed_sql=sql,
                error_type="tool_execution_error",
                error_summary=exc.__class__.__name__,
                correction_hint=schema_error.correction_hint if schema_error else "",
                allowed_schema_excerpt=schema_error.allowed_schema_excerpt if schema_error else "",
            )


def create_guarded_sql_tool(
    wrapped_tool: Any,
    *,
    role: str,
    user_id: str,
    dept_id: str | None,
) -> GuardedSQLTool:
    return GuardedSQLTool(
        name=getattr(wrapped_tool, "name", "sql_db_query"),
        description=getattr(wrapped_tool, "description", "Execute a SQL query."),
        args_schema=getattr(wrapped_tool, "args_schema", None),
        wrapped_tool=wrapped_tool,
        role=role,
        user_id=user_id,
        dept_id=dept_id,
        guard=SQLGuard(),
        row_filter=RowFilter(),
    )


def create_guarded_schema_tool(wrapped_tool: Any) -> GuardedSchemaTool:
    return GuardedSchemaTool(
        name=getattr(wrapped_tool, "name", "sql_db_schema"),
        description=getattr(wrapped_tool, "description", "Inspect SQL table schemas."),
        args_schema=getattr(wrapped_tool, "args_schema", None),
        wrapped_tool=wrapped_tool,
    )


__all__ = [
    "GuardedSQLTool",
    "GuardedSchemaTool",
    "create_guarded_schema_tool",
    "create_guarded_sql_tool",
    "is_sql_query_tool",
    "is_sql_schema_tool",
]
