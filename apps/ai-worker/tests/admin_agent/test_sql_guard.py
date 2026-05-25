"""Tests for SQLGuard — 8+ test cases covering all guard rules."""
from __future__ import annotations

import pytest

from src.agents.admin_agent.security.sql_guard import SQLGuard


@pytest.fixture()
def guard() -> SQLGuard:
    return SQLGuard()


# ---------------------------------------------------------------------------
# Blocked-for-all (DDL / DCL)
# ---------------------------------------------------------------------------


def test_drop_blocked_for_admin(guard: SQLGuard) -> None:
    """DROP is always blocked, even for admin."""
    allowed, reason = guard.validate("DROP TABLE users", role="admin")
    assert not allowed
    assert "DROP" in reason.upper()


def test_truncate_blocked_for_admin(guard: SQLGuard) -> None:
    """TRUNCATE is always blocked regardless of role."""
    allowed, reason = guard.validate("TRUNCATE documents", role="admin")
    assert not allowed
    assert "TRUNCATE" in reason.upper()


def test_alter_blocked_for_staff(guard: SQLGuard) -> None:
    """ALTER is blocked for staff."""
    allowed, reason = guard.validate("ALTER TABLE users ADD COLUMN foo INT", role="staff")
    assert not allowed
    assert "ALTER" in reason.upper()


def test_grant_blocked_for_admin(guard: SQLGuard) -> None:
    """GRANT is always blocked."""
    allowed, reason = guard.validate("GRANT SELECT ON users TO public", role="admin")
    assert not allowed


def test_revoke_blocked_for_admin(guard: SQLGuard) -> None:
    """REVOKE is always blocked."""
    allowed, reason = guard.validate("REVOKE SELECT ON users FROM public", role="admin")
    assert not allowed


# ---------------------------------------------------------------------------
# Write ops blocked for non-admin
# ---------------------------------------------------------------------------


def test_insert_blocked_for_staff(guard: SQLGuard) -> None:
    """INSERT is blocked for staff role."""
    allowed, reason = guard.validate(
        "INSERT INTO departments (name) VALUES ('Test')", role="staff"
    )
    assert not allowed
    assert "INSERT" in reason.upper()


def test_update_blocked_for_staff(guard: SQLGuard) -> None:
    """UPDATE is blocked for staff role."""
    allowed, reason = guard.validate(
        "UPDATE documents SET status='approved' WHERE id=1", role="staff"
    )
    assert not allowed
    assert "UPDATE" in reason.upper()


def test_delete_blocked_for_staff(guard: SQLGuard) -> None:
    """DELETE is blocked for staff role."""
    allowed, reason = guard.validate(
        "DELETE FROM documents WHERE id=1", role="staff"
    )
    assert not allowed
    assert "DELETE" in reason.upper()


def test_delete_blocked_for_admin(guard: SQLGuard) -> None:
    """DELETE is blocked even for admin."""
    allowed, reason = guard.validate("DELETE FROM users WHERE id=1", role="admin")

    assert not allowed
    assert "DELETE" in reason.upper()


# ---------------------------------------------------------------------------
# Admin write allowed on whitelisted tables
# ---------------------------------------------------------------------------


def test_insert_allowed_for_admin_on_whitelisted_table(guard: SQLGuard) -> None:
    """Admin can INSERT into whitelisted tables."""
    allowed, reason = guard.validate(
        "INSERT INTO departments (name, type) VALUES ('CNTT', 'FACULTY')",
        role="admin",
    )
    assert allowed, reason


def test_update_allowed_for_admin_on_whitelisted_table(guard: SQLGuard) -> None:
    """Admin can UPDATE whitelisted tables."""
    allowed, reason = guard.validate(
        "UPDATE document_types SET is_active=true WHERE id=1", role="admin"
    )
    assert allowed, reason


def test_insert_blocked_for_admin_on_non_whitelisted_table(guard: SQLGuard) -> None:
    """Admin cannot INSERT into non-whitelisted tables (e.g. approvals)."""
    allowed, reason = guard.validate(
        "INSERT INTO approvals (document_id) VALUES (1)", role="admin"
    )
    assert not allowed
    assert "whitelist" in reason.lower() or "not allowed" in reason.lower()


# ---------------------------------------------------------------------------
# SELECT always allowed (both roles)
# ---------------------------------------------------------------------------


def test_select_allowed_for_staff(guard: SQLGuard) -> None:
    """Staff can SELECT with canonical schema."""
    allowed, reason = guard.validate(
        "SELECT id, file_name FROM documents WHERE current_dept_id=3", role="staff"
    )
    assert allowed, reason


def test_select_rejects_documents_dept_id_with_hint(guard: SQLGuard) -> None:
    allowed, reason = guard.validate("SELECT dept_id FROM documents", role="admin")

    assert not allowed
    assert "SCHEMA_ERROR" in reason
    assert "documents.current_dept_id" in reason


def test_select_rejects_requests_table_with_student_id_hint(guard: SQLGuard) -> None:
    allowed, reason = guard.validate(
        "SELECT * FROM requests WHERE user_id = 'u1'", role="admin"
    )

    assert not allowed
    assert "SCHEMA_ERROR" in reason
    assert "documents" in reason
    assert "documents.student_id" in reason


def test_select_allows_canonical_department_grouping(guard: SQLGuard) -> None:
    allowed, reason = guard.validate(
        "SELECT current_dept_id, COUNT(*) FROM documents GROUP BY current_dept_id",
        role="admin",
    )

    assert allowed, reason


def test_select_allowed_for_admin(guard: SQLGuard) -> None:
    """Admin can SELECT safe user profile fields."""
    allowed, reason = guard.validate(
        "SELECT id, email, role FROM users WHERE role='student'", role="admin"
    )
    assert allowed, reason


# ---------------------------------------------------------------------------
# requires_confirmation
# ---------------------------------------------------------------------------


def test_requires_confirmation_for_admin_insert(guard: SQLGuard) -> None:
    """Admin write ops on whitelisted tables require confirmation."""
    assert guard.requires_confirmation(
        "INSERT INTO departments (name) VALUES ('IT')", role="admin"
    )


def test_no_confirmation_for_select(guard: SQLGuard) -> None:
    """SELECT never requires confirmation."""
    assert not guard.requires_confirmation(
        "SELECT * FROM departments", role="admin"
    )


def test_no_confirmation_for_staff_select(guard: SQLGuard) -> None:
    """Staff SELECT never requires confirmation."""
    assert not guard.requires_confirmation(
        "SELECT * FROM documents", role="staff"
    )


# ---------------------------------------------------------------------------
# Case-insensitive detection
# ---------------------------------------------------------------------------


def test_blocked_keyword_is_case_insensitive(guard: SQLGuard) -> None:
    """Keyword detection works regardless of case."""
    allowed, _ = guard.validate("drop table users", role="admin")
    assert not allowed


# ---------------------------------------------------------------------------
# Unknown role raises ValueError
# ---------------------------------------------------------------------------


def test_unknown_role_raises(guard: SQLGuard) -> None:
    """Unknown role should raise ValueError."""
    with pytest.raises(ValueError, match="role"):
        guard.validate("SELECT 1", role="superuser")
