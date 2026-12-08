"""Batch-01 sizing preview_images and sizing_meta on mfg_product_sizing.

Revision ID: c1b2a3d4e5f6
Revises: a8f1c2d3e4b5
"""

from alembic import op

revision = "c1b2a3d4e5f6"
down_revision = "a8f1c2d3e4b5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE mfg_product_sizing
            ADD COLUMN IF NOT EXISTS preview_images JSONB NOT NULL DEFAULT '[]'::jsonb,
            ADD COLUMN IF NOT EXISTS sizing_meta JSONB NOT NULL DEFAULT '{}'::jsonb;
        """
    )


def downgrade() -> None:
    pass