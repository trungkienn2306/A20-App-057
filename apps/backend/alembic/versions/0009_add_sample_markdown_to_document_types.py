"""Add sample markdown fields to document_types

Revision ID: 0009
Revises: 0008
Create Date: 2026-04-22

Adds sample_markdown, sample_markdown_url, sample_status columns
so admins can upload a filled sample form that the AI worker converts
to Markdown for later comparison against student uploads.
"""

from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "document_types",
        sa.Column("sample_markdown", sa.Text(), nullable=True),
    )
    op.add_column(
        "document_types",
        sa.Column("sample_markdown_url", sa.String(500), nullable=True),
    )
    op.add_column(
        "document_types",
        sa.Column("sample_status", sa.String(20), nullable=True, server_default="NONE"),
    )


def downgrade() -> None:
    op.drop_column("document_types", "sample_status")
    op.drop_column("document_types", "sample_markdown_url")
    op.drop_column("document_types", "sample_markdown")
