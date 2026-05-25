"""add_missing_columns_ground_truth

Revision ID: 0002
Revises: 0001
Create Date: 2026-04-16

Adds columns required by Ground Truth schema:
- documents: submission_type, form_data; file_url → nullable
- document_types: description, is_active, allow_scan, allow_eform, form_schema, updated_at
- approvals: step_index, dept_id, previous_status, new_status
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()

    # ── Create submissiontype enum ────────────────────────────────────────────
    postgresql.ENUM(
        "SCAN", "EFORM", "FULL",
        name="submissiontype",
    ).create(bind, checkfirst=True)

    # ── documents: add submission_type + form_data ────────────────────────────
    op.add_column(
        "documents",
        sa.Column(
            "submission_type",
            postgresql.ENUM("SCAN", "EFORM", "FULL", name="submissiontype", create_type=False),
            nullable=False,
            server_default="SCAN",
        ),
    )
    op.add_column(
        "documents",
        sa.Column("form_data", postgresql.JSONB(), nullable=True),
    )
    # Make file_url nullable (EFORM submissions have no file)
    op.alter_column("documents", "file_url", nullable=True)

    op.create_index("ix_documents_submission_type", "documents", ["submission_type"])

    # ── document_types: add description, is_active, allow_scan, allow_eform, form_schema, updated_at
    op.add_column(
        "document_types",
        sa.Column("description", sa.Text(), nullable=True),
    )
    op.add_column(
        "document_types",
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
    )
    op.add_column(
        "document_types",
        sa.Column("allow_scan", sa.Boolean(), nullable=False, server_default="true"),
    )
    op.add_column(
        "document_types",
        sa.Column("allow_eform", sa.Boolean(), nullable=False, server_default="true"),
    )
    op.add_column(
        "document_types",
        sa.Column("form_schema", postgresql.JSONB(), nullable=True),
    )
    op.add_column(
        "document_types",
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_document_types_is_active", "document_types", ["is_active"])

    # ── approvals: add step_index, dept_id, previous_status, new_status ──────
    op.add_column(
        "approvals",
        sa.Column("step_index", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "approvals",
        sa.Column(
            "dept_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
    )
    op.add_column(
        "approvals",
        sa.Column("previous_status", sa.String(30), nullable=False, server_default=""),
    )
    op.add_column(
        "approvals",
        sa.Column("new_status", sa.String(30), nullable=False, server_default=""),
    )
    op.create_foreign_key(
        "fk_approvals_dept_id", "approvals", "departments", ["dept_id"], ["id"]
    )


def downgrade() -> None:
    # ── approvals ─────────────────────────────────────────────────────────────
    op.drop_constraint("fk_approvals_dept_id", "approvals", type_="foreignkey")
    op.drop_column("approvals", "new_status")
    op.drop_column("approvals", "previous_status")
    op.drop_column("approvals", "dept_id")
    op.drop_column("approvals", "step_index")

    # ── document_types ────────────────────────────────────────────────────────
    op.drop_index("ix_document_types_is_active", table_name="document_types")
    op.drop_column("document_types", "updated_at")
    op.drop_column("document_types", "form_schema")
    op.drop_column("document_types", "allow_eform")
    op.drop_column("document_types", "allow_scan")
    op.drop_column("document_types", "is_active")
    op.drop_column("document_types", "description")

    # ── documents ─────────────────────────────────────────────────────────────
    op.drop_index("ix_documents_submission_type", table_name="documents")
    op.alter_column("documents", "file_url", nullable=False)
    op.drop_column("documents", "form_data")
    op.drop_column("documents", "submission_type")

    op.execute("DROP TYPE IF EXISTS submissiontype")
