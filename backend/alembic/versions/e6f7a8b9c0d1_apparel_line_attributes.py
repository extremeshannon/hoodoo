"""Apparel product line attributes (fit, sleeves, collar options).

Revision ID: e6f7a8b9c0d1
Revises: d3e4f5a6b7c8
"""

from alembic import op

revision = "e6f7a8b9c0d1"
down_revision = "d3e4f5a6b7c8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE mfg_products
            ADD COLUMN IF NOT EXISTS apparel_fit VARCHAR(40),
            ADD COLUMN IF NOT EXISTS sleeve_construction VARCHAR(40),
            ADD COLUMN IF NOT EXISTS sleeve_length VARCHAR(20),
            ADD COLUMN IF NOT EXISTS apparel_hem VARCHAR(40),
            ADD COLUMN IF NOT EXISTS pocket VARCHAR(40),
            ADD COLUMN IF NOT EXISTS collar_options JSONB NOT NULL DEFAULT '[]'::jsonb,
            ADD COLUMN IF NOT EXISTS default_collar VARCHAR(20);
        """
    )


def downgrade() -> None:
    pass