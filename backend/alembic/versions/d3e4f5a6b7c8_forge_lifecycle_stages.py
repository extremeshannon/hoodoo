"""Forge six-stage product lifecycle and change log.

Revision ID: d3e4f5a6b7c8
Revises: c1b2a3d4e5f6
"""

from alembic import op

revision = "d3e4f5a6b7c8"
down_revision = "c1b2a3d4e5f6"
branch_labels = None
depends_on = None

_OLD_TO_NEW = """
UPDATE mfg_products SET lifecycle_stage = CASE lifecycle_stage
    WHEN 'design' THEN 'in_work'
    WHEN 'prototyping' THEN 'in_work'
    WHEN 'pre_production' THEN 'in_work'
    WHEN 'testing' THEN 'sample'
    WHEN 'approved_for_production' THEN 'production'
    WHEN 'ready_for_sale' THEN 'production'
    WHEN 'active_production' THEN 'production'
    WHEN 'discontinued' THEN 'archived'
    ELSE lifecycle_stage
END
WHERE lifecycle_stage IN (
    'design','prototyping','testing','pre_production',
    'approved_for_production','ready_for_sale','active_production','discontinued'
);
"""


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE mfg_products
            ADD COLUMN IF NOT EXISTS stage_changed_at TIMESTAMPTZ,
            ADD COLUMN IF NOT EXISTS stage_changed_by UUID REFERENCES users(id) ON DELETE SET NULL,
            ADD COLUMN IF NOT EXISTS audience_for VARCHAR(20),
            ADD COLUMN IF NOT EXISTS id_category_mismatch BOOLEAN NOT NULL DEFAULT false;
        """
    )
    op.execute(_OLD_TO_NEW)
    op.execute("ALTER TABLE mfg_products DROP CONSTRAINT IF EXISTS ck_mfg_product_lifecycle")
    op.execute(
        """
        ALTER TABLE mfg_products ADD CONSTRAINT ck_mfg_product_lifecycle CHECK (
            lifecycle_stage IN ('concept','in_work','sample','production','on_hold','archived')
        );
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS mfg_product_change_log (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            product_id UUID NOT NULL REFERENCES mfg_products(id) ON DELETE CASCADE,
            field VARCHAR(80) NOT NULL,
            old_value TEXT,
            new_value TEXT,
            reason TEXT NOT NULL,
            changed_by UUID REFERENCES users(id) ON DELETE SET NULL,
            changed_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS ix_mfg_product_change_log_product_id ON mfg_product_change_log(product_id, changed_at DESC);
        """
    )


def downgrade() -> None:
    pass