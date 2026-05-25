"""Security guard for admin/staff SQL operations.

Validates SQL statements against role-based allow/deny rules and determines
whether a write operation requires explicit user confirmation.
"""
from __future__ import annotations

import re
from typing import Final

from src.agents.admin_agent.security.sql_schema_contract import (
    SchemaErrorContext,
    find_schema_error,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_BLOCKED_FOR_ALL: Final[frozenset[str]] = frozenset(
    {"DROP", "TRUNCATE", "ALTER", "CREATE", "GRANT", "REVOKE", "DELETE"}
)

_BLOCKED_FOR_NON_ADMIN: Final[frozenset[str]] = frozenset(
    {"INSERT", "UPDATE", "DELETE"}
)

# Only these tables may be written to by admin
_ADMIN_WRITE_TABLES: Final[frozenset[str]] = frozenset(
    {"departments", "document_types", "users"}
)

_VALID_ROLES: Final[frozenset[str]] = frozenset({"admin", "staff"})

_WRITE_OPS: Final[frozenset[str]] = frozenset({"INSERT", "UPDATE", "DELETE"})

# Pre-compiled regex: matches any SQL keyword as a whole word (case-insensitive)
def _kw_re(keywords: frozenset[str]) -> re.Pattern[str]:
    pattern = r"\b(" + "|".join(sorted(keywords)) + r")\b"
    return re.compile(pattern, re.IGNORECASE)


_BLOCKED_ALL_RE = _kw_re(_BLOCKED_FOR_ALL)
_WRITE_RE = _kw_re(_WRITE_OPS)
_TABLE_RE = re.compile(
    r"\b(?:INTO|UPDATE|TABLE)\s+(\w+)", re.IGNORECASE
)


def _extract_target_table(sql: str) -> str | None:
    """Return the first table name targeted by a write operation, if any."""
    match = _TABLE_RE.search(sql)
    return match.group(1).lower() if match else None


class SQLGuard:
    """Validate SQL statements against role-based policies.

    Two-level policy:
    - DDL / DCL keywords (DROP, TRUNCATE, ALTER, CREATE, GRANT, REVOKE) are
      blocked for *all* roles.
    - DML write keywords (INSERT, UPDATE, DELETE) are blocked for ``staff``.
      For ``admin`` they are only allowed on :attr:`ADMIN_WRITE_TABLES`.
    """

    BLOCKED_FOR_ALL = _BLOCKED_FOR_ALL
    BLOCKED_FOR_NON_ADMIN = _BLOCKED_FOR_NON_ADMIN
    ADMIN_WRITE_TABLES = _ADMIN_WRITE_TABLES

    def validate(self, sql: str, role: str) -> tuple[bool, str]:
        """Validate *sql* for the given *role*.

        Args:
            sql: Raw SQL string to validate.
            role: One of ``"admin"`` or ``"staff"``.

        Returns:
            ``(allowed, reason)`` — ``reason`` is empty when allowed.

        Raises:
            ValueError: If *role* is not a recognised role.
        """
        role_lower = role.lower()
        if role_lower not in _VALID_ROLES:
            raise ValueError(f"Unknown role: {role!r}. Must be one of {sorted(_VALID_ROLES)}")

        stripped = sql.strip()

        schema_error = self.validate_schema(stripped)
        if schema_error is not None:
            return False, schema_error.format()

        # 1. Block DDL/DCL for everyone
        match = _BLOCKED_ALL_RE.search(stripped)
        if match:
            kw = match.group(1).upper()
            return False, f"Keyword {kw} is blocked for all roles"

        # 2. Check DML write operations
        write_match = _WRITE_RE.search(stripped)
        if write_match:
            kw = write_match.group(1).upper()

            # Staff: no writes at all
            if role_lower == "staff":
                return False, f"Keyword {kw} is not allowed for role 'staff'"

            # Admin: only whitelisted tables
            table = _extract_target_table(stripped)
            if table not in _ADMIN_WRITE_TABLES:
                return (
                    False,
                    f"Table '{table}' is not in the admin write whitelist: "
                    f"{sorted(_ADMIN_WRITE_TABLES)}",
                )

        return True, ""

    def validate_schema(self, sql: str) -> SchemaErrorContext | None:
        return find_schema_error(sql)

    def requires_confirmation(self, sql: str, role: str) -> bool:
        """Return True if *sql* is an admin write op that needs confirmation.

        Args:
            sql: SQL string to inspect.
            role: Role of the requesting user.

        Returns:
            ``True`` when the query is a write operation allowed for admin on a
            whitelisted table (i.e. must be confirmed before executing).
        """
        if role.lower() != "admin":
            return False
        if not _WRITE_RE.search(sql):
            return False
        table = _extract_target_table(sql)
        return table in _ADMIN_WRITE_TABLES


__all__ = ["SQLGuard"]
