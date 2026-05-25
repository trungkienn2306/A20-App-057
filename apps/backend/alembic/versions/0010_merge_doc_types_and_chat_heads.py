"""Merge document_types and chat_sessions migration heads.

Revision ID: 0010_merge_heads
Revises: 0009, 0008_chat_title
Create Date: 2026-04-29
"""

from alembic import op

revision = "0010_merge_heads"
down_revision = ("0009", "0008_chat_title")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
