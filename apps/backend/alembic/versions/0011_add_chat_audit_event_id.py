"""Add idempotency key to chat audit logs.

Revision ID: 0011
Revises: 0010_merge_heads
Create Date: 2026-05-15
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0011"
down_revision = "0010_merge_heads"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("chat_audit_logs", sa.Column("event_id", UUID(as_uuid=True), nullable=True))
    op.add_column("chat_audit_logs", sa.Column("metadata_json", JSONB(), nullable=True))
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_chat_audit_logs_event_id "
        "ON chat_audit_logs (event_id) WHERE event_id IS NOT NULL"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_chat_audit_logs_event_id")
    op.drop_column("chat_audit_logs", "metadata_json")
    op.drop_column("chat_audit_logs", "event_id")
