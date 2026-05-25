"""Canonical SQL schema contract for admin agent generated queries."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Final
import re

SAFE_USER_COLUMNS: Final[frozenset[str]] = frozenset(
    {"id", "email", "role", "current_dept_id", "dept_id", "student_id", "is_active", "created_at"}
)

SENSITIVE_FIELD_NAMES: Final[frozenset[str]] = frozenset(
    {
        "password",
        "password_hash",
        "hashed_password",
        "salt",
        "token",
        "access_token",
        "refresh_token",
        "reset_token",
        "secret",
        "api_key",
    }
)

ALLOWED_SCHEMA: Final[dict[str, frozenset[str]]] = {
    "documents": frozenset(
        {
            "id",
            "student_id",
            "doc_type_id",
            "current_step_index",
            "current_dept_id",
            "status",
            "locked_by_id",
            "sla_deadline",
            "file_url",
            "file_name",
            "file_size",
            "content_type",
            "submission_type",
            "form_data",
            "extracted_data",
            "created_at",
            "updated_at",
        }
    ),
    "departments": frozenset({"id", "name", "code", "type"}),
    "document_types": frozenset(
        {"id", "name", "workflow_steps", "sla_hours", "is_active"}
    ),
    "users": SAFE_USER_COLUMNS,
    "approvals": frozenset(
        {
            "id",
            "document_id",
            "actor_id",
            "action",
            "step_index",
            "dept_id",
            "comment",
            "previous_status",
            "new_status",
            "created_at",
        }
    ),
}

_DOCUMENT_ALIASES: Final[dict[str, str]] = {
    "dept_id": "documents.current_dept_id",
    "department_id": "documents.current_dept_id",
    "user_id": "documents.student_id",
    "submitter_id": "documents.student_id",
    "submitted_at": "documents.created_at",
    "title": "documents.file_name or document_types.name",
}

_TABLE_ALIAS_HINTS: Final[dict[str, str]] = {
    "requests": "Use documents. For owner scope use documents.student_id; for department scope use documents.current_dept_id.",
}

_DOCUMENTS_RE = re.compile(r"\bdocuments\b", re.IGNORECASE)
_DOCUMENT_ALIAS_RE = re.compile(
    r"\b(?:from|join)\s+documents(?:\s+(?:as\s+)?(\w+))?",
    re.IGNORECASE,
)
_SQL_KEYWORDS = frozenset(
    {"where", "join", "left", "right", "inner", "outer", "full", "on", "group", "order", "limit"}
)
_SQL_PROJECTION_KEYWORDS = frozenset(
    {
        "as",
        "case",
        "when",
        "then",
        "else",
        "end",
        "distinct",
        "cast",
        "null",
        "true",
        "false",
    }
)
_SQL_FUNCTION_NAMES = frozenset(
    {
        "avg",
        "coalesce",
        "concat",
        "count",
        "date_trunc",
        "extract",
        "lower",
        "max",
        "min",
        "nullif",
        "sum",
        "upper",
    }
)
_LITERAL_RE = re.compile(r"'[^']*'")
_LINE_COMMENT_RE = re.compile(r"--.*?(?=\n|$)")
_BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_POSTGRES_CAST_RE = re.compile(r"::\s*\w+", re.IGNORECASE)
_SENSITIVE_FIELD_RE = re.compile(
    r"\b[a-z0-9_]*(?:password|token|secret|salt|api_?key)[a-z0-9_]*\b",
    re.IGNORECASE,
)
_USERS_TABLE_RE = re.compile(
    r"\b(?:from|join)\s+(?:(?:\w+|\"\w+\")\.)?(?:users|\"users\")(?:\s+(?:as\s+)?(\w+))?",
    re.IGNORECASE,
)
_SELECT_STAR_RE = re.compile(r"\bselect\s+\*(?:\s*,|\s+from)\b", re.IGNORECASE | re.DOTALL)
_LOWER_USER_ROLE_RE = re.compile(r"\blower\s*\(\s*(?:(\w+)\.)?role\s*\)", re.IGNORECASE)


@dataclass(frozen=True)
class SchemaErrorContext:
    error_type: str
    reason: str
    correction_hint: str
    allowed_schema_excerpt: str

    def format(self) -> str:
        return (
            "SCHEMA_ERROR\n"
            f"Reason: {self.reason}\n"
            f"Correction: {self.correction_hint}\n"
            f"Allowed schema: {self.allowed_schema_excerpt}"
        )


def allowed_schema_excerpt(table: str) -> str:
    columns = ALLOWED_SCHEMA.get(table, frozenset())
    if not columns:
        return ""
    return f"{table}: {', '.join(sorted(columns))}"


def _strip_sql_noise(sql: str) -> str:
    without_comments = _BLOCK_COMMENT_RE.sub(" ", _LINE_COMMENT_RE.sub(" ", sql))
    return _LITERAL_RE.sub("''", without_comments)


def _document_aliases(sql: str) -> frozenset[str]:
    aliases = {"documents"}
    for match in _DOCUMENT_ALIAS_RE.finditer(sql):
        alias = match.group(1)
        if alias and alias.lower() not in _SQL_KEYWORDS:
            aliases.add(alias.lower())
    return frozenset(aliases)


def _user_aliases(sql: str) -> frozenset[str]:
    aliases = {"users"}
    for match in _USERS_TABLE_RE.finditer(sql):
        alias = match.group(1)
        if alias and alias.lower() not in _SQL_KEYWORDS:
            aliases.add(alias.lower())
    return frozenset(aliases)


def _safe_user_hint() -> str:
    return "Use explicit safe user fields only: " + ", ".join(sorted(SAFE_USER_COLUMNS)) + "."


def _selected_user_expressions(lower_sql: str) -> list[str]:
    select_match = re.search(r"\bselect\s+(.*?)\s+from\b", lower_sql, re.DOTALL)
    if select_match is None:
        return []

    expressions: list[str] = []
    for raw_expression in select_match.group(1).split(","):
        expression = re.sub(r"\s+as\s+\"?\w+\"?$", "", raw_expression.strip())
        expression = expression.replace('"', "")
        if expression:
            expressions.append(expression)
    return expressions


def _selected_user_columns(lower_sql: str, aliases: frozenset[str]) -> list[str]:
    columns: list[str] = []
    for expression in _selected_user_expressions(lower_sql):
        if "(" in expression or expression in {"*", ""}:
            continue
        qualified_match = re.fullmatch(r"(\w+)\.(\w+)", expression)
        if qualified_match:
            alias, column = qualified_match.groups()
            if alias in aliases:
                columns.append(column)
            continue
        bare_match = re.fullmatch(r"\w+", expression)
        if bare_match:
            columns.append(expression)
    return columns


def _blocked_user_projection_column(
    expressions: list[str], aliases: frozenset[str]
) -> tuple[str, bool] | None:
    ignored_identifiers = _SQL_PROJECTION_KEYWORDS | _SQL_FUNCTION_NAMES
    for expression in expressions:
        qualified_matches = list(re.finditer(r"\b(\w+)\.(\w+)\b", expression))
        for match in qualified_matches:
            alias, column = match.groups()
            if alias in aliases and column not in SAFE_USER_COLUMNS:
                return column, bool(_SENSITIVE_FIELD_RE.fullmatch(column))

        expression_without_qualified = re.sub(r"\b\w+\.\w+\b", " ", expression)
        expression_without_casts = _POSTGRES_CAST_RE.sub(" ", expression_without_qualified)
        for token_match in re.finditer(r"\b\w+\b", expression_without_casts):
            token = token_match.group(0)
            if token.isdigit() or token in ignored_identifiers or token in SAFE_USER_COLUMNS:
                continue
            return token, bool(_SENSITIVE_FIELD_RE.fullmatch(token))
    return None


def _find_sensitive_user_schema_error(sql: str, lower_sql: str) -> SchemaErrorContext | None:
    if not _USERS_TABLE_RE.search(sql):
        return None

    aliases = _user_aliases(sql)
    for match in _LOWER_USER_ROLE_RE.finditer(sql):
        alias = match.group(1)
        if alias is None or alias.lower() in aliases:
            return SchemaErrorContext(
                error_type="schema_error",
                reason="users.role is a PostgreSQL enum and lower(users.role) is invalid",
                correction_hint="Use role::text for comparisons, for example role::text IN ('ADMIN','STAFF','APPROVER') or lower(role::text).",
                allowed_schema_excerpt=allowed_schema_excerpt("users"),
            )

    if _SELECT_STAR_RE.search(sql):
        return SchemaErrorContext(
            error_type="schema_error",
            reason="SELECT * from users is blocked because credential columns must never be exposed",
            correction_hint=_safe_user_hint(),
            allowed_schema_excerpt=allowed_schema_excerpt("users"),
        )

    for match in re.finditer(r"\b(\w+)\.\*", lower_sql):
        if match.group(1) in aliases:
            return SchemaErrorContext(
                error_type="schema_error",
                reason="SELECT users.* is blocked because credential columns must never be exposed",
                correction_hint=_safe_user_hint(),
                allowed_schema_excerpt=allowed_schema_excerpt("users"),
            )

    blocked_projection = _blocked_user_projection_column(
        _selected_user_expressions(lower_sql), aliases
    )
    if blocked_projection is not None:
        column, is_sensitive = blocked_projection
        reason = (
            f"column users.{column} is blocked as sensitive credential material"
            if is_sensitive
            else f"column users.{column} is outside the safe admin chatbot projection"
        )
        return SchemaErrorContext(
            error_type="schema_error",
            reason=reason,
            correction_hint=_safe_user_hint(),
            allowed_schema_excerpt=allowed_schema_excerpt("users"),
        )

    for column in _selected_user_columns(lower_sql, aliases):
        if _SENSITIVE_FIELD_RE.fullmatch(column):
            return SchemaErrorContext(
                error_type="schema_error",
                reason=f"column users.{column} is blocked as sensitive credential material",
                correction_hint=_safe_user_hint(),
                allowed_schema_excerpt=allowed_schema_excerpt("users"),
            )
        if column not in SAFE_USER_COLUMNS:
            return SchemaErrorContext(
                error_type="schema_error",
                reason=f"column users.{column} is outside the safe admin chatbot projection",
                correction_hint=_safe_user_hint(),
                allowed_schema_excerpt=allowed_schema_excerpt("users"),
            )

    return None


def sanitize_schema_text(text: str) -> str:
    """Remove credential-like fields from schema inspection output."""
    safe_lines = [line for line in text.splitlines() if _SENSITIVE_FIELD_RE.search(line) is None]
    return "\n".join(safe_lines)


def find_schema_error(sql: str) -> SchemaErrorContext | None:
    normalized = sql.strip()
    searchable = _strip_sql_noise(normalized)
    lower_sql = searchable.lower()

    for table, hint in _TABLE_ALIAS_HINTS.items():
        if re.search(rf"\b(?:from|join|update|into)\s+{re.escape(table)}\b", lower_sql):
            return SchemaErrorContext(
                error_type="schema_error",
                reason=f"table {table} does not exist in the admin query contract",
                correction_hint=hint,
                allowed_schema_excerpt=allowed_schema_excerpt("documents"),
            )

    sensitive_user_error = _find_sensitive_user_schema_error(searchable, lower_sql)
    if sensitive_user_error is not None:
        return sensitive_user_error

    if not _DOCUMENTS_RE.search(searchable):
        return None

    document_aliases = _document_aliases(searchable)
    for alias, target in _DOCUMENT_ALIASES.items():
        qualified_match = re.search(rf"\b(\w+)\.{re.escape(alias)}\b", lower_sql)
        bare_match = re.search(rf"(?<!\.)\b{re.escape(alias)}\b", lower_sql)
        qualified_documents_column = (
            qualified_match is not None and qualified_match.group(1) in document_aliases
        )
        if qualified_documents_column or bare_match:
            return SchemaErrorContext(
                error_type="schema_error",
                reason=f"column documents.{alias} does not exist",
                correction_hint=f"Use {target} instead.",
                allowed_schema_excerpt=allowed_schema_excerpt("documents"),
            )

    return None


__all__ = [
    "ALLOWED_SCHEMA",
    "SAFE_USER_COLUMNS",
    "SENSITIVE_FIELD_NAMES",
    "SchemaErrorContext",
    "allowed_schema_excerpt",
    "find_schema_error",
    "sanitize_schema_text",
]
