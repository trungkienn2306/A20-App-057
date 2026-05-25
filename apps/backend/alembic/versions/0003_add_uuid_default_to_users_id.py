"""Add UUID default to users.id column

Revision ID: 0003
Revises: 0002
Create Date: 2026-04-17

Fixes bug where users.id column had no server_default UUID, causing
raw SQL INSERT statements to fail with NULL constraint violations.
The seed script and other raw SQL operations rely on the database
to auto-generate UUIDs.
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create uuid-ossp extension if not exists (provides uuid_generate_v4)
    op.execute("CREATE EXTENSION IF NOT EXISTS \"uuid-ossp\"")

    # Add uuid_generate_v4() as server_default for users.id
    op.alter_column(
        "users",
        "id",
        existing_type=postgresql.UUID(as_uuid=True),
        server_default=sa.text("uuid_generate_v4()"),
    )


def downgrade() -> None:
    # Remove the server_default (revert to null)
    op.alter_column(
        "users",
        "id",
        existing_type=postgresql.UUID(as_uuid=True),
        server_default=None,
    )

    # Optionally drop the extension (commented out to avoid breaking other code)
    # op.execute("DROP EXTENSION IF EXISTS \"uuid-ossp\"")

