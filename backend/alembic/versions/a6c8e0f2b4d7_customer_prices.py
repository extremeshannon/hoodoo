"""Special prices for a customer, filled in on that customer's quotes.

Revision ID: a6c8e0f2b4d7
Revises: b7d2f4a9c6e1
"""
from alembic import op

revision = "a6c8e0f2b4d7"
down_revision = "b7d2f4a9c6e1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS mfg_customer_prices (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            customer_id UUID NOT NULL REFERENCES mfg_customers(id) ON DELETE CASCADE,
            product_id UUID REFERENCES mfg_products(id) ON DELETE CASCADE,
            item VARCHAR(255) NOT NULL,
            unit_price NUMERIC(12,2) NOT NULL CONSTRAINT ck_mfg_customer_price CHECK (unit_price >= 0),
            unit VARCHAR(20) NOT NULL DEFAULT 'each',
            updated_by UUID REFERENCES users(id) ON DELETE SET NULL,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )""")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_mfg_customer_price_item ON mfg_customer_prices (customer_id, lower(item))")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS mfg_customer_prices")
