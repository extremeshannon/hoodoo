"""Customers can be marked inactive.

Revision ID: f1a2b3c4d5e6
Revises: e6f7a8b9c0d1
"""

from alembic import op

revision = "f1a2b3c4d5e6"
down_revision = "e6f7a8b9c0d1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE mfg_customers ADD COLUMN IF NOT EXISTS active BOOLEAN NOT NULL DEFAULT TRUE")


def downgrade() -> None:
    op.execute("ALTER TABLE mfg_customers DROP COLUMN IF EXISTS active")
