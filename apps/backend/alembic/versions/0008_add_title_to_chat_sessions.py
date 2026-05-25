"""Add title column to chat_sessions for chatbot session metadata.

Revision ID: 0008_chat_title
Revises: 0007
Create Date: 2026-04-25
"""

from alembic import op
import sqlalchemy as sa

revision = "0008_chat_title"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {col["name"] for col in inspector.get_columns("chat_sessions")}
    if "title" not in columns:
        op.add_column(
            "chat_sessions",
            sa.Column("title", sa.String(255), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {col["name"] for col in inspector.get_columns("chat_sessions")}
    if "title" in columns:
        op.drop_column("chat_sessions", "title")
