"""Which division a vendor is usually for (the vendor list itself stays shared).

Revision ID: d9f1b3a5c7e2
Revises: a6c8e0f2b4d7
"""
from alembic import op

revision = "d9f1b3a5c7e2"
down_revision = "a6c8e0f2b4d7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE mfg_suppliers ADD COLUMN IF NOT EXISTS division VARCHAR(20) NOT NULL DEFAULT 'forge'")


def downgrade() -> None:
    op.execute("ALTER TABLE mfg_suppliers DROP COLUMN IF EXISTS division")
