"""Unit tests for student_agent row filtering."""
from __future__ import annotations

import pytest

from src.agents.student_agent.security.row_filter import StudentRowFilter


def test_student_row_filter_injects_student_id_uuid() -> None:
    filtered = StudentRowFilter().apply(
        "SELECT id FROM documents WHERE status = 'SUBMITTED'",
        "e666b111-956e-4e3b-a493-497693fecfe9",
    )

    assert "student_id = 'e666b111-956e-4e3b-a493-497693fecfe9'" in filtered
    assert "submitter_id" not in filtered


def test_student_row_filter_wraps_existing_or_predicate() -> None:
    filtered = StudentRowFilter().apply(
        "SELECT id FROM documents WHERE status = 'SUBMITTED' OR status = 'APPROVED' ORDER BY created_at DESC",
        "student-1",
    )

    assert "WHERE (status = 'SUBMITTED' OR status = 'APPROVED')" in filtered
    assert "AND student_id = 'student-1' ORDER BY created_at DESC" in filtered


def test_student_row_filter_always_adds_top_level_student_scope() -> None:
    filtered = StudentRowFilter().apply(
        "SELECT id FROM documents WHERE note = 'student_id = anything' LIMIT 10",
        "student-1",
    )

    assert "WHERE (note = 'student_id = anything')" in filtered
    assert "AND student_id = 'student-1' LIMIT 10" in filtered


def test_student_row_filter_rejects_disallowed_tables() -> None:
    with pytest.raises(ValueError):
        StudentRowFilter().apply("SELECT id FROM users", "student-1")
