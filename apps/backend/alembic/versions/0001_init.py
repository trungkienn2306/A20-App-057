"""init

Revision ID: 0001
Revises:
Create Date: 2026-04-13

Unified migration for the entire system — Dev 1 + Dev 2.
Creates all tables with UUID PKs, correct columns, and all enums.
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

# Reusable enum references — create_type=False because we CREATE them
# explicitly below before the tables that reference them.
_userrole = postgresql.ENUM(
    "STUDENT", "STAFF", "APPROVER", "ADMIN",
    name="userrole", create_type=False,
)
_userstatus = postgresql.ENUM(
    "ACTIVE", "INACTIVE", "LOCKED",
    name="userstatus", create_type=False,
)
_departmenttype = postgresql.ENUM(
    "OFFICE", "FACULTY",
    name="departmenttype", create_type=False,
)
_documentstatus = postgresql.ENUM(
    "SUBMITTED", "PENDING_AI",
    "ROUTED_STEP_0", "ROUTED_STEP_1", "ROUTED_STEP_2", "ROUTED_STEP_3",
    "ROUTED_STEP_4", "ROUTED_STEP_5", "ROUTED_STEP_6", "ROUTED_STEP_7",
    "ROUTED_STEP_8", "ROUTED_STEP_9",
    "PROCESSING", "NEEDS_UPDATE", "REJECTED", "APPROVED_FINAL",
    "INVALID_IMAGE_REJECTED", "PENDING_REVIEW_MANUAL",
    name="documentstatus", create_type=False,
)
_approvalaction = postgresql.ENUM(
    "VERIFIED", "REJECTED", "APPROVED", "REQUEST_REVISION", "TRANSFERRED",
    name="approvalaction", create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()

    # ── PostgreSQL enums — create first, tables reference them ───────────────
    postgresql.ENUM("OFFICE", "FACULTY", name="departmenttype").create(bind, checkfirst=True)
    postgresql.ENUM(
        "SUBMITTED", "PENDING_AI",
        "ROUTED_STEP_0", "ROUTED_STEP_1", "ROUTED_STEP_2", "ROUTED_STEP_3",
        "ROUTED_STEP_4", "ROUTED_STEP_5", "ROUTED_STEP_6", "ROUTED_STEP_7",
        "ROUTED_STEP_8", "ROUTED_STEP_9",
        "PROCESSING", "NEEDS_UPDATE", "REJECTED", "APPROVED_FINAL",
        "INVALID_IMAGE_REJECTED", "PENDING_REVIEW_MANUAL",
        name="documentstatus",
    ).create(bind, checkfirst=True)
    postgresql.ENUM(
        "VERIFIED", "REJECTED", "APPROVED", "REQUEST_REVISION", "TRANSFERRED",
        name="approvalaction",
    ).create(bind, checkfirst=True)
    postgresql.ENUM(
        "STUDENT", "STAFF", "APPROVER", "ADMIN",
        name="userrole",
    ).create(bind, checkfirst=True)
    postgresql.ENUM(
        "ACTIVE", "INACTIVE", "LOCKED",
        name="userstatus",
    ).create(bind, checkfirst=True)

    # ── users ─────────────────────────────────────────────────────────────────
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("email", sa.String(255), unique=True, nullable=False, index=True),
        sa.Column("hashed_password", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.Column("role", _userrole, nullable=False, server_default="STUDENT"),
        sa.Column("status", _userstatus, nullable=False, server_default="ACTIVE"),
        sa.Column("student_id", sa.String(50), unique=True, nullable=True),
        sa.Column("dept_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("current_dept_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("last_login_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_users_email", "users", ["email"], if_not_exists=True)
    op.create_index("ix_users_student_id", "users", ["student_id"], if_not_exists=True)

    # ── departments ───────────────────────────────────────────────────────────
    op.create_table(
        "departments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("name", sa.String(100), unique=True, nullable=False),
        sa.Column("code", sa.String(20), unique=True, nullable=False),
        sa.Column("type", _departmenttype, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_departments_name", "departments", ["name"])
    op.create_index("ix_departments_code", "departments", ["code"])

    # Add FK from users.dept_id → departments.id (deferred — departments table now exists)
    op.create_foreign_key(
        "fk_users_dept_id", "users", "departments", ["dept_id"], ["id"]
    )
    op.create_foreign_key(
        "fk_users_current_dept_id", "users", "departments", ["current_dept_id"], ["id"]
    )

    # ── document_types ────────────────────────────────────────────────────────
    op.create_table(
        "document_types",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("name", sa.String(100), unique=True, nullable=False),
        sa.Column("sla_hours", sa.Integer(), nullable=False, server_default="48"),
        sa.Column("workflow_steps", postgresql.JSONB(), nullable=False),
        sa.Column("required_fields", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )

    # ── documents ─────────────────────────────────────────────────────────────
    op.create_table(
        "documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "student_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column(
            "doc_type_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("document_types.id"),
            nullable=False,
        ),
        sa.Column("current_step_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "current_dept_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("departments.id"),
            nullable=True,
        ),
        sa.Column("status", _documentstatus, nullable=False, server_default="SUBMITTED"),
        sa.Column(
            "locked_by_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=True,
        ),
        sa.Column("locked_at", sa.DateTime(), nullable=True),
        sa.Column("sla_deadline", sa.DateTime(), nullable=False),
        sa.Column("ai_confidence", sa.Float(), nullable=True),
        sa.Column("ocr_raw_text", sa.Text(), nullable=True),
        sa.Column("extracted_data", postgresql.JSONB(), nullable=True),
        sa.Column("external_context", postgresql.JSONB(), nullable=True),
        sa.Column("file_url", sa.String(2000), nullable=False),
        # File metadata (Dev 1)
        sa.Column("file_name", sa.String(500), nullable=True),
        sa.Column("file_size", sa.Integer(), nullable=True),
        sa.Column("content_type", sa.String(100), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_documents_student_id", "documents", ["student_id"])
    op.create_index("ix_documents_doc_type_id", "documents", ["doc_type_id"])
    op.create_index("ix_documents_current_dept_id", "documents", ["current_dept_id"])
    op.create_index("ix_documents_status", "documents", ["status"])
    op.create_index("ix_documents_sla_deadline", "documents", ["sla_deadline"])
    op.create_index("ix_documents_created_at", "documents", ["created_at"])
    # Composite B-Tree for staff dashboard queries (SRS requirement)
    op.create_index(
        "ix_documents_dept_status_sla",
        "documents",
        ["current_dept_id", "status", "sla_deadline"],
    )

    # ── approvals ─────────────────────────────────────────────────────────────
    op.create_table(
        "approvals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("documents.id"),
            nullable=False,
        ),
        sa.Column(
            "actor_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column("action", _approvalaction, nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_approvals_document_id", "approvals", ["document_id"])
    op.create_index("ix_approvals_created_at", "approvals", ["created_at"])


def downgrade() -> None:
    op.drop_table("approvals")
    op.drop_table("documents")
    op.drop_table("document_types")
    op.drop_constraint("fk_users_current_dept_id", "users", type_="foreignkey")
    op.drop_constraint("fk_users_dept_id", "users", type_="foreignkey")
    op.drop_table("departments")
    op.drop_table("users")

    op.execute("DROP TYPE IF EXISTS approvalaction")
    op.execute("DROP TYPE IF EXISTS documentstatus")
    op.execute("DROP TYPE IF EXISTS departmenttype")
    op.execute("DROP TYPE IF EXISTS userrole")
    op.execute("DROP TYPE IF EXISTS userstatus")
