"""Row-level filter injection for student SQL queries.

Students may only access their own documents and the public document_types
catalog. Any other table reference is rejected.
"""
from __future__ import annotations

import re
from typing import Final

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Whitelisted tables a student is permitted to query.
_ALLOWED_TABLES: Final[frozenset[str]] = frozenset({"documents", "document_types"})

# Column on the documents table used to scope rows to a single student.
_STUDENT_COLUMN: Final[str] = "student_id"

_DOCUMENTS_TABLE_RE: Final[re.Pattern[str]] = re.compile(
    r"\bdocuments\b", re.IGNORECASE
)
_DOCUMENT_TYPES_TABLE_RE: Final[re.Pattern[str]] = re.compile(
    r"\bdocument_types\b", re.IGNORECASE
)
_WHERE_RE: Final[re.Pattern[str]] = re.compile(r"\bWHERE\b", re.IGNORECASE)
_TAIL_CLAUSE_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(GROUP\s+BY|ORDER\s+BY|LIMIT|OFFSET|FETCH|FOR)\b", re.IGNORECASE
)
# Matches FROM/JOIN <table> to extract referenced table names.
_TABLE_REF_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:FROM|JOIN)\s+([A-Za-z_][A-Za-z0-9_]*)", re.IGNORECASE
)


class StudentRowFilter:
    """Inject row-level security filters for student queries.

    Rules:
    - ``documents`` table is referenced → inject ``student_id = <user_id>``.
    - ``document_types`` table is referenced → return SQL unchanged
      (public catalog).
    - Any other table is referenced → raise ``ValueError`` (Vietnamese
      message) since students are not permitted to read those tables.
    """

    ALLOWED_TABLES = _ALLOWED_TABLES

    def _inject_student_filter(self, sql: str, user_id: str) -> str:
        """Append a ``student_id = <user_id>`` predicate to *sql*.

        - Adds ``WHERE student_id = <user_id>`` if no WHERE clause exists.
        - Otherwise wraps the existing predicate before appending the filter.
        """
        safe_user_id = str(user_id).replace("'", "''")
        clause = f"{_STUDENT_COLUMN} = '{safe_user_id}'"
        stripped_sql = sql.rstrip()
        where_match = _WHERE_RE.search(stripped_sql)
        if where_match is None:
            return f"{stripped_sql} WHERE {clause}"

        where_end = where_match.end()
        tail_match = _TAIL_CLAUSE_RE.search(stripped_sql, where_end)
        predicate_end = tail_match.start() if tail_match else len(stripped_sql)
        prefix = stripped_sql[:where_end]
        predicate = stripped_sql[where_end:predicate_end].strip()
        suffix = stripped_sql[predicate_end:].strip()
        suffix_part = f" {suffix}" if suffix else ""

        return f"{prefix} ({predicate}) AND {clause}{suffix_part}"

    def apply(self, sql: str, user_id: str) -> str:
        """Apply student row-level filtering to *sql*.

        Args:
            sql: SQL query string.
            user_id: ID of the requesting student; used to scope the
                ``documents`` table.

        Returns:
            SQL string with ``student_id`` predicate applied when the
            ``documents`` table is referenced; unchanged when only
            ``document_types`` is referenced.

        Raises:
            ValueError: If *sql* references any table outside the student
                whitelist (``documents``, ``document_types``).
        """
        referenced = {match.group(1).lower() for match in _TABLE_REF_RE.finditer(sql)}

        # Detect any disallowed tables explicitly referenced via FROM/JOIN.
        disallowed = referenced - _ALLOWED_TABLES
        if disallowed:
            offending = sorted(disallowed)[0]
            raise ValueError(
                f"Bảng '{offending}' không nằm trong danh sách cho phép của "
                "sinh viên. Sinh viên chỉ được truy vấn các bảng: "
                f"{sorted(_ALLOWED_TABLES)}."
            )

        # If FROM/JOIN didn't surface any tables (edge case), fall back to
        # keyword detection to ensure documents queries are still scoped.
        if _DOCUMENTS_TABLE_RE.search(sql):
            return self._inject_student_filter(sql, user_id)

        if _DOCUMENT_TYPES_TABLE_RE.search(sql):
            return sql

        # No recognised table reference — leave SQL untouched; SQL guard and
        # database engine will surface any further issues.
        return sql


__all__ = ["StudentRowFilter"]
