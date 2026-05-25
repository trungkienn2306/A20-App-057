"""Row-level filter injection for admin/staff SQL queries.

Staff users are scoped to their department; admin users see everything.
"""
from __future__ import annotations

import re

_DOCUMENTS_TABLE_RE = re.compile(r"\bdocuments\b", re.IGNORECASE)
_WHERE_RE = re.compile(r"\bWHERE\b", re.IGNORECASE)
_DEPT_FILTER_RE = re.compile(r"\bcurrent_dept_id\s*=", re.IGNORECASE)

# Actual column name in the documents table
_DEPT_COLUMN = "current_dept_id"


def _quote_literal(value: str) -> str:
    return "'" + str(value).replace("'", "''") + "'"


class RowFilter:
    """Inject row-level security filters based on user role and department."""

    def inject_dept_filter(self, sql: str, dept_id: str) -> str:
        """Inject a ``dept_id = <dept_id>`` predicate into *sql*.

        - If no WHERE clause exists, adds ``WHERE dept_id = <dept_id>``.
        - If a WHERE clause already exists, appends ``AND dept_id = <dept_id>``.
        - If ``dept_id`` predicate is already present, returns *sql* unchanged
          (idempotent).

        Args:
            sql: SQL query string to modify.
            dept_id: Department ID to filter by.

        Returns:
            Modified SQL string with the dept_id filter applied.
        """
        if _DEPT_FILTER_RE.search(sql):
            return sql  # already filtered — idempotent

        dept_literal = _quote_literal(dept_id)
        if _WHERE_RE.search(sql):
            return f"{sql.rstrip()} AND {_DEPT_COLUMN} = {dept_literal}"

        return f"{sql.rstrip()} WHERE {_DEPT_COLUMN} = {dept_literal}"

    def apply(
        self,
        sql: str,
        role: str,
        user_id: str,
        dept_id: str | None,
    ) -> str:
        """Apply role-appropriate row-level filtering to *sql*.

        Rules:
        - ``admin``: no filter — sees all rows.
        - ``staff`` + ``documents`` table reference: inject ``dept_id`` filter.
        - ``staff`` querying non-documents tables: no filter.

        Args:
            sql: SQL query string.
            role: ``"admin"`` or ``"staff"``.
            user_id: ID of the requesting user (reserved for future user-scoped
                filtering).
            dept_id: Department ID of the requesting user; required for staff
                when querying the documents table.

        Returns:
            SQL string with appropriate filters applied.

        Raises:
            ValueError: If ``role`` is ``"staff"`` and ``dept_id`` is ``None``
                when the documents table is referenced.
        """
        role_lower = role.lower()

        if role_lower == "admin":
            return sql

        # staff path
        if _DOCUMENTS_TABLE_RE.search(sql):
            if dept_id is None:
                raise ValueError(
                    "dept_id is required for staff queries on the documents table"
                )
            return self.inject_dept_filter(sql, dept_id)

        return sql


__all__ = ["RowFilter"]
