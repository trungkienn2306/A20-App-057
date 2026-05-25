"""Security guard for student SQL operations.

Students are strictly read-only — all DML and DDL operations are blocked.
Error messages are returned in Vietnamese for direct display to end users.
"""
from __future__ import annotations

import re
from typing import Final

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# All write/schema-changing keywords are blocked for students.
_BLOCKED_KEYWORDS: Final[frozenset[str]] = frozenset(
    {
        "INSERT",
        "UPDATE",
        "DELETE",
        "DROP",
        "TRUNCATE",
        "ALTER",
        "CREATE",
        "GRANT",
        "REVOKE",
    }
)


def _build_keyword_regex(keywords: frozenset[str]) -> re.Pattern[str]:
    """Build a case-insensitive regex matching any keyword as a whole word."""
    pattern = r"\b(" + "|".join(sorted(keywords)) + r")\b"
    return re.compile(pattern, re.IGNORECASE)


_BLOCKED_RE: Final[re.Pattern[str]] = _build_keyword_regex(_BLOCKED_KEYWORDS)


class StudentSQLGuard:
    """Validate SQL statements for student (read-only) access.

    Students may only execute read queries (SELECT). Any DML keyword
    (INSERT/UPDATE/DELETE) or DDL/DCL keyword (DROP/TRUNCATE/ALTER/CREATE/
    GRANT/REVOKE) is rejected outright.
    """

    BLOCKED_KEYWORDS = _BLOCKED_KEYWORDS

    def validate(self, sql: str) -> tuple[bool, str]:
        """Validate *sql* for a student user.

        Args:
            sql: Raw SQL string to validate.

        Returns:
            ``(allowed, reason)`` — ``reason`` is empty when allowed and
            contains a Vietnamese error message when blocked.
        """
        match = _BLOCKED_RE.search(sql)
        if match:
            keyword = match.group(1).upper()
            return (
                False,
                (
                    f"Từ khóa {keyword} không được phép sử dụng. "
                    "Sinh viên chỉ có quyền truy vấn dữ liệu (chỉ đọc)."
                ),
            )

        return True, ""


__all__ = ["StudentSQLGuard"]
