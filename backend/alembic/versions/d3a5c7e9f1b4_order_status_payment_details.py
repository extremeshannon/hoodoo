"""Order statuses that follow the job, and the details of each payment received.

Revision ID: d3a5c7e9f1b4
Revises: c1f3a5d7e9b2
"""
from alembic import op

revision = "d3a5c7e9f1b4"
down_revision = "c1f3a5d7e9b2"
branch_labels = None
depends_on = None

NEW = ("ordered", "waiting_approval", "building", "ready", "shipped", "picked_up", "delivered", "dropped_off", "cancelled")


def upgrade() -> None:
    op.execute("ALTER TABLE mfg_sales_orders DROP CONSTRAINT IF EXISTS ck_mfg_sales_order_status")
    op.execute("UPDATE mfg_sales_orders SET status = 'ordered' WHERE status IN ('open', 'partial')")
    op.execute("UPDATE mfg_sales_orders SET status = 'picked_up' WHERE status = 'fulfilled'")
    op.execute("ALTER TABLE mfg_sales_orders ALTER COLUMN status SET DEFAULT 'ordered'")
    op.execute("ALTER TABLE mfg_sales_orders ADD CONSTRAINT ck_mfg_sales_order_status CHECK (status IN (%s))" % ", ".join(f"'{s}'" for s in NEW))
    op.execute("ALTER TABLE mfg_sales_orders ADD COLUMN IF NOT EXISTS status_at TIMESTAMPTZ")
    for col in ("card_brand VARCHAR(20)", "card_last4 VARCHAR(4)", "bank_name VARCHAR(80)", "note TEXT",
                "recorded_by UUID REFERENCES users(id) ON DELETE SET NULL", "voided_at TIMESTAMPTZ", "void_reason VARCHAR(200)"):
        op.execute(f"ALTER TABLE mfg_payments ADD COLUMN IF NOT EXISTS {col}")


def downgrade() -> None:
    for col in ("card_brand", "card_last4", "bank_name", "note", "recorded_by", "voided_at", "void_reason"):
        op.execute(f"ALTER TABLE mfg_payments DROP COLUMN IF EXISTS {col}")
    op.execute("ALTER TABLE mfg_sales_orders DROP COLUMN IF EXISTS status_at")
    op.execute("ALTER TABLE mfg_sales_orders DROP CONSTRAINT IF EXISTS ck_mfg_sales_order_status")
    op.execute("UPDATE mfg_sales_orders SET status = CASE WHEN status = 'cancelled' THEN 'cancelled' "
               "WHEN status IN ('shipped', 'picked_up', 'delivered', 'dropped_off') THEN 'fulfilled' ELSE 'open' END")
    op.execute("ALTER TABLE mfg_sales_orders ALTER COLUMN status SET DEFAULT 'open'")
    op.execute("ALTER TABLE mfg_sales_orders ADD CONSTRAINT ck_mfg_sales_order_status CHECK (status IN ('open', 'partial', 'fulfilled', 'cancelled'))")
