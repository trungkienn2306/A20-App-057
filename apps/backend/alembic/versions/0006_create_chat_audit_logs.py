"""Phase 7.3 — chat_audit_logs full audit trail.

Revision ID: 0006
Revises: 0005
Create Date: 2026-04-20

Adds the durable, admin-queryable audit log for every chatbot turn, including
the generated SQL, retry count, latency, and token usage. Indexed on user,
session, intent, and (created_at, intent|role) for the admin dashboard.
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chat_audit_logs",
        sa.Column(
            "id",
            UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "session_id",
            UUID(as_uuid=True),
            sa.ForeignKey("chat_sessions.id"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column(
            "locale",
            sa.String(5),
            nullable=False,
            server_default=sa.text("'vi'"),
        ),
        sa.Column("raw_question", sa.Text(), nullable=False),
        sa.Column("intent", sa.String(30), nullable=False),
        sa.Column("generated_sql", sa.Text(), nullable=True),
        sa.Column("sql_validated", sa.Boolean(), nullable=True),
        sa.Column("sql_error", sa.Text(), nullable=True),
        sa.Column(
            "retry_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("query_row_count", sa.Integer(), nullable=True),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("langfuse_trace_id", sa.String(100), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("tokens_input", sa.Integer(), nullable=True),
        sa.Column("tokens_output", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_chat_audit_user", "chat_audit_logs", ["user_id"])
    op.create_index("ix_chat_audit_session", "chat_audit_logs", ["session_id"])
    op.create_index("ix_chat_audit_created", "chat_audit_logs", ["created_at"])
    op.create_index("ix_chat_audit_intent", "chat_audit_logs", ["intent"])
    op.create_index(
        "ix_chat_audit_created_intent",
        "chat_audit_logs",
        ["created_at", "intent"],
    )
    op.create_index(
        "ix_chat_audit_created_role",
        "chat_audit_logs",
        ["created_at", "role"],
    )
    # Partial index for failed queries (DBA dashboard)
    op.execute(
        "CREATE INDEX ix_chat_audit_failed ON chat_audit_logs (created_at) "
        "WHERE sql_validated = false OR sql_error IS NOT NULL"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_chat_audit_failed")
    op.drop_index("ix_chat_audit_created_role", table_name="chat_audit_logs")
    op.drop_index("ix_chat_audit_created_intent", table_name="chat_audit_logs")
    op.drop_index("ix_chat_audit_intent", table_name="chat_audit_logs")
    op.drop_index("ix_chat_audit_created", table_name="chat_audit_logs")
    op.drop_index("ix_chat_audit_session", table_name="chat_audit_logs")
    op.drop_index("ix_chat_audit_user", table_name="chat_audit_logs")
    op.drop_table("chat_audit_logs")
