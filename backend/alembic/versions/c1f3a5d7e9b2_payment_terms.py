"""Payment terms on customers (their usual terms) and on invoices. Additive only.

Revision ID: c1f3a5d7e9b2
Revises: b9e2f4c6d8a0
"""
from alembic import op

revision = "c1f3a5d7e9b2"
down_revision = "b9e2f4c6d8a0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("mfg_customers", "mfg_invoices"):
        op.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS payment_terms VARCHAR(30) NOT NULL DEFAULT 'due_on_receipt'")


def downgrade() -> None:
    for table in ("mfg_customers", "mfg_invoices"):
        op.execute(f"ALTER TABLE {table} DROP COLUMN IF EXISTS payment_terms")
