"""Sales orders: allow Delivered and Dropped Off as fulfillment. Only widens the allowed values.

Revision ID: b9e2f4c6d8a0
Revises: a8d1f3b5c7e9
"""
from alembic import op

revision = "b9e2f4c6d8a0"
down_revision = "a8d1f3b5c7e9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE mfg_sales_orders DROP CONSTRAINT IF EXISTS ck_mfg_sales_fulfillment")
    op.execute(
        "ALTER TABLE mfg_sales_orders ADD CONSTRAINT ck_mfg_sales_fulfillment "
        "CHECK (fulfillment IN ('pickup', 'ship', 'deposit', 'delivered', 'dropped_off'))"
    )


def downgrade() -> None:
    op.execute("UPDATE mfg_sales_orders SET fulfillment = 'pickup' WHERE fulfillment IN ('delivered', 'dropped_off')")
    op.execute("ALTER TABLE mfg_sales_orders DROP CONSTRAINT IF EXISTS ck_mfg_sales_fulfillment")
    op.execute(
        "ALTER TABLE mfg_sales_orders ADD CONSTRAINT ck_mfg_sales_fulfillment "
        "CHECK (fulfillment IN ('pickup', 'ship', 'deposit'))"
    )
