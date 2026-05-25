"""Tests for RowFilter — dept_id injection and role-based filtering."""
from __future__ import annotations

import pytest

from src.agents.admin_agent.security.row_filter import RowFilter


@pytest.fixture()
def rf() -> RowFilter:
    return RowFilter()


# ---------------------------------------------------------------------------
# inject_dept_filter
# ---------------------------------------------------------------------------


def test_inject_adds_where_clause_when_no_where(rf: RowFilter) -> None:
    """inject_dept_filter adds WHERE current_dept_id = 'X when no existing WHERE."""
    sql = "SELECT * FROM documents"
    result = rf.inject_dept_filter(sql, dept_id=5)
    assert "current_dept_id = '5'" in result
    assert "WHERE" in result.upper()


def test_inject_adds_and_clause_when_where_exists(rf: RowFilter) -> None:
    """inject_dept_filter appends AND when WHERE already present."""
    sql = "SELECT * FROM documents WHERE status = 'pending'"
    result = rf.inject_dept_filter(sql, dept_id=3)
    assert "current_dept_id = '3'" in result
    assert result.upper().count("WHERE") == 1  # no duplicate WHERE
    assert "AND" in result.upper()


def test_inject_is_idempotent_on_existing_filter(rf: RowFilter) -> None:
    """inject_dept_filter does not double-inject if dept_id already present."""
    sql = "SELECT * FROM documents WHERE current_dept_id = '5'"
    result = rf.inject_dept_filter(sql, dept_id=5)
    # Should not add a second current_dept_id filter
    assert result.count("current_dept_id = '5'") == 1


# ---------------------------------------------------------------------------
# apply — role-based behaviour
# ---------------------------------------------------------------------------


def test_apply_injects_filter_for_staff(rf: RowFilter) -> None:
    """Staff queries on documents get dept_id filter injected."""
    sql = "SELECT * FROM documents"
    result = rf.apply(sql, role="staff", user_id=10, dept_id=7)
    assert "current_dept_id = '7'" in result


def test_apply_no_filter_for_admin(rf: RowFilter) -> None:
    """Admin queries are returned unchanged (no row-level filter)."""
    sql = "SELECT * FROM documents"
    result = rf.apply(sql, role="admin", user_id=1, dept_id=None)
    assert result == sql


def test_apply_no_filter_on_non_documents_table(rf: RowFilter) -> None:
    """Staff queries on non-documents tables are NOT filtered."""
    sql = "SELECT * FROM departments"
    result = rf.apply(sql, role="staff", user_id=10, dept_id=7)
    assert result == sql


def test_apply_staff_without_dept_id_raises(rf: RowFilter) -> None:
    """Staff role without dept_id raises ValueError when documents queried."""
    sql = "SELECT * FROM documents"
    with pytest.raises(ValueError, match="dept_id"):
        rf.apply(sql, role="staff", user_id=10, dept_id=None)
