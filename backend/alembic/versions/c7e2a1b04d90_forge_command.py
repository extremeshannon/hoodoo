"""ChatGPT to Cursor assignment mailbox. Existing tables are not altered.

Revision ID: c7e2a1b04d90
Revises: f4c2a8e91b06
"""

from alembic import op

revision = "c7e2a1b04d90"
down_revision = "f4c2a8e91b06"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE forge_command_assignments (
            id UUID PRIMARY KEY,
            key VARCHAR(80) NOT NULL UNIQUE,
            assignment TEXT NOT NULL,
            assignment_sha256 VARCHAR(64) NOT NULL,
            result TEXT,
            result_sha256 VARCHAR(64),
            status VARCHAR(16) NOT NULL DEFAULT 'open',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            created_by UUID REFERENCES users(id)
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE forge_command_assignments")
