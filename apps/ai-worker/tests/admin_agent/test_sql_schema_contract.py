"""Tests for admin agent SQL schema contract."""
from __future__ import annotations

from src.agents.admin_agent.security.sql_schema_contract import (
    ALLOWED_SCHEMA,
    find_schema_error,
)


def test_contract_includes_canonical_document_columns() -> None:
    assert "current_dept_id" in ALLOWED_SCHEMA["documents"]
    assert "student_id" in ALLOWED_SCHEMA["documents"]
    assert "created_at" in ALLOWED_SCHEMA["documents"]


def test_contract_maps_documents_dept_id_to_current_dept_id() -> None:
    error = find_schema_error("SELECT dept_id FROM documents")

    assert error is not None
    assert error.error_type == "schema_error"
    assert "documents.dept_id" in error.reason
    assert "documents.current_dept_id" in error.correction_hint


def test_contract_ignores_alias_names_inside_string_literals() -> None:
    error = find_schema_error("SELECT 'dept_id' AS label FROM documents")

    assert error is None


def test_contract_allows_other_table_dept_id_in_joined_query() -> None:
    error = find_schema_error(
        "SELECT u.dept_id FROM users u JOIN documents d ON d.student_id = u.id"
    )

    assert error is None


def test_contract_rejects_documents_alias_dept_id_in_joined_query() -> None:
    error = find_schema_error(
        "SELECT d.dept_id FROM documents d JOIN users u ON d.student_id = u.id"
    )

    assert error is not None
    assert "documents.current_dept_id" in error.correction_hint


def test_contract_maps_requests_table_to_documents() -> None:
    error = find_schema_error("SELECT * FROM requests WHERE user_id = 'u1'")

    assert error is not None
    assert "requests" in error.reason
    assert "documents" in error.correction_hint
    assert "documents.student_id" in error.correction_hint


def test_contract_rejects_select_star_from_users() -> None:
    error = find_schema_error("SELECT * FROM users WHERE email = 'admin@university.edu.vn'")

    assert error is not None
    assert "SELECT * from users is blocked" in error.reason
    assert "email" in error.correction_hint
    assert "password" not in error.allowed_schema_excerpt


def test_contract_rejects_explicit_sensitive_user_columns() -> None:
    error = find_schema_error("SELECT id, email, password_hash FROM users")

    assert error is not None
    assert "password_hash" in error.reason
    assert "credential" in error.reason


def test_contract_rejects_sensitive_user_columns_inside_expressions() -> None:
    for sql in (
        "SELECT COALESCE(password_hash, '') AS p FROM users",
        "SELECT LOWER(u.reset_token) FROM users u",
    ):
        error = find_schema_error(sql)

        assert error is not None
        assert "credential" in error.reason


def test_contract_rejects_unsafe_user_columns_inside_expressions() -> None:
    error = find_schema_error("SELECT COALESCE(last_login_ip, '') FROM users")

    assert error is not None
    assert "safe admin chatbot projection" in error.reason


def test_contract_allows_safe_user_columns_inside_expressions() -> None:
    error = find_schema_error("SELECT COALESCE(email, '') FROM users")

    assert error is None


def test_contract_allows_sensitive_names_from_non_user_joined_tables() -> None:
    error = find_schema_error(
        "SELECT t.secret_label FROM users u JOIN token_reports t ON t.user_id = u.id"
    )

    assert error is None


def test_contract_rejects_compound_sensitive_user_columns() -> None:
    for column in ("auth_token_hash", "password_digest", "api_secret_key"):
        error = find_schema_error(f"SELECT id, email, {column} FROM users")

        assert error is not None
        assert column in error.reason
        assert "credential" in error.reason


def test_contract_rejects_schema_qualified_sensitive_user_columns() -> None:
    error = find_schema_error("SELECT id, email, password_hash FROM public.users")

    assert error is not None
    assert "password_hash" in error.reason


def test_contract_rejects_quoted_sensitive_user_columns() -> None:
    for sql in (
        'SELECT users."password_hash" FROM users',
        'SELECT "users"."secret_token" FROM public."users"',
    ):
        error = find_schema_error(sql)

        assert error is not None
        assert "credential" in error.reason


def test_contract_rejects_unsafe_user_projection() -> None:
    error = find_schema_error("SELECT id, email, last_login_ip FROM users")

    assert error is not None
    assert "safe admin chatbot projection" in error.reason


def test_contract_allows_safe_user_projection() -> None:
    error = find_schema_error(
        "SELECT id, email, role, current_dept_id, is_active, created_at FROM users"
    )

    assert error is None


def test_contract_allows_user_role_text_cast_for_safe_grouping() -> None:
    error = find_schema_error(
        "SELECT role::text AS role, COUNT(*) AS total FROM users GROUP BY role::text"
    )

    assert error is None


def test_contract_rejects_lower_on_user_role_enum() -> None:
    error = find_schema_error(
        "SELECT id::text, email, role FROM users WHERE lower(role) IN ('admin')"
    )

    assert error is not None
    assert "users.role" in error.reason
    assert "role::text" in error.correction_hint
