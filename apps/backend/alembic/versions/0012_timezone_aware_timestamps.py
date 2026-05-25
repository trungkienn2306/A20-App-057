"""Convert persisted timestamps to timezone-aware columns.

Revision ID: 0012
Revises: 0011
Create Date: 2026-05-16
"""

from alembic import op
import sqlalchemy as sa

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

_COLUMNS = {
    "documents": ["created_at", "updated_at", "sla_deadline", "locked_at"],
    "notifications": ["created_at"],
    "approvals": ["created_at"],
    "users": ["created_at", "updated_at", "last_login_at"],
    "departments": ["created_at"],
    "document_types": ["created_at", "updated_at"],
    "chat_sessions": ["created_at", "updated_at"],
    "chat_messages": ["created_at"],
    "chat_audit_logs": ["created_at"],
}


def _is_postgresql() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def _alter_columns(timezone: bool) -> None:
    existing_type = sa.DateTime(timezone=not timezone)
    target_type = sa.DateTime(timezone=timezone)
    suffix = "AT TIME ZONE 'UTC'" if timezone else "AT TIME ZONE 'UTC'"

    for table, columns in _COLUMNS.items():
        for column in columns:
            op.alter_column(
                table,
                column,
                type_=target_type,
                existing_type=existing_type,
                postgresql_using=f"{column} {suffix}",
            )


def upgrade() -> None:
    if not _is_postgresql():
        return
    _alter_columns(timezone=True)


def downgrade() -> None:
    if not _is_postgresql():
        return
    _alter_columns(timezone=False)
