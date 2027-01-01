"""Vendors (terms, account number), purchase orders that can be emailed, vendor invoices and payments to vendors.

Revision ID: b7d2f4a9c6e1
Revises: e4b6d8f0a2c5
"""
from alembic import op

revision = "b7d2f4a9c6e1"
down_revision = "e4b6d8f0a2c5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for col in ("payment_terms VARCHAR(30) NOT NULL DEFAULT 'due_on_receipt'", "account_number VARCHAR(80)", "website VARCHAR(255)", "category VARCHAR(30)"):
        op.execute(f"ALTER TABLE mfg_suppliers ADD COLUMN IF NOT EXISTS {col}")
    for col in ("ship_to TEXT", "shipping_amount NUMERIC(12,2) NOT NULL DEFAULT 0", "tax_amount NUMERIC(12,2) NOT NULL DEFAULT 0",
                "sent_at TIMESTAMPTZ", "sent_to VARCHAR(320)", "ordered_at TIMESTAMPTZ",
                # Which side of the company it is for (one company, one vendor list): forge = Hoodoo, loft = Parachute Loft.
                "division VARCHAR(20) NOT NULL DEFAULT 'forge'"):
        op.execute(f"ALTER TABLE mfg_purchase_orders ADD COLUMN IF NOT EXISTS {col}")
    op.execute("ALTER TABLE mfg_purchase_order_lines ADD COLUMN IF NOT EXISTS supplier_part_number VARCHAR(80)")
    op.execute("ALTER TABLE mfg_purchase_order_lines ADD COLUMN IF NOT EXISTS position INTEGER NOT NULL DEFAULT 0")
    # A line may be something that isn't kept in stock (a tool, a service).
    op.execute("ALTER TABLE mfg_purchase_order_lines ALTER COLUMN item_id DROP NOT NULL")
    op.execute("""
        CREATE TABLE IF NOT EXISTS mfg_vendor_invoices (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            number VARCHAR(40) NOT NULL UNIQUE,
            supplier_id UUID NOT NULL REFERENCES mfg_suppliers(id) ON DELETE RESTRICT,
            purchase_order_id UUID REFERENCES mfg_purchase_orders(id) ON DELETE RESTRICT,
            division VARCHAR(20) NOT NULL DEFAULT 'forge',
            vendor_number VARCHAR(80) NOT NULL,
            status VARCHAR(20) NOT NULL DEFAULT 'open' CONSTRAINT ck_mfg_vendor_invoice_status CHECK (status IN ('open', 'void')),
            invoice_date DATE NOT NULL,
            payment_terms VARCHAR(30) NOT NULL DEFAULT 'due_on_receipt',
            due_on DATE NOT NULL,
            category VARCHAR(30) NOT NULL DEFAULT 'materials',
            subtotal NUMERIC(12,2) NOT NULL,
            shipping_amount NUMERIC(12,2) NOT NULL DEFAULT 0,
            tax_amount NUMERIC(12,2) NOT NULL DEFAULT 0,
            total NUMERIC(12,2) NOT NULL CONSTRAINT ck_mfg_vendor_invoice_total CHECK (total > 0),
            notes TEXT,
            void_reason VARCHAR(200),
            voided_at TIMESTAMPTZ,
            created_by UUID REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )""")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_mfg_vendor_invoice_number ON mfg_vendor_invoices (supplier_id, lower(vendor_number)) WHERE status <> 'void'")
    op.execute("CREATE INDEX IF NOT EXISTS ix_mfg_vendor_invoice_date ON mfg_vendor_invoices (invoice_date)")
    op.execute("""
        CREATE TABLE IF NOT EXISTS mfg_vendor_payments (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            vendor_invoice_id UUID NOT NULL REFERENCES mfg_vendor_invoices(id) ON DELETE RESTRICT,
            method VARCHAR(20) NOT NULL,
            amount NUMERIC(12,2) NOT NULL CONSTRAINT ck_mfg_vendor_payment_amount CHECK (amount > 0),
            paid_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            external_reference VARCHAR(120),
            card_brand VARCHAR(20),
            card_last4 VARCHAR(4),
            bank_name VARCHAR(80),
            note TEXT,
            recorded_by UUID REFERENCES users(id) ON DELETE SET NULL,
            voided_at TIMESTAMPTZ,
            void_reason VARCHAR(200)
        )""")
    op.execute("CREATE INDEX IF NOT EXISTS ix_mfg_vendor_payment_invoice ON mfg_vendor_payments (vendor_invoice_id)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS mfg_vendor_payments")
    op.execute("DROP TABLE IF EXISTS mfg_vendor_invoices")
    op.execute("ALTER TABLE mfg_purchase_order_lines DROP COLUMN IF EXISTS supplier_part_number, DROP COLUMN IF EXISTS position")
    for col in ("ship_to", "shipping_amount", "tax_amount", "sent_at", "sent_to", "ordered_at", "division"):
        op.execute(f"ALTER TABLE mfg_purchase_orders DROP COLUMN IF EXISTS {col}")
    for col in ("payment_terms", "account_number", "website", "category"):
        op.execute(f"ALTER TABLE mfg_suppliers DROP COLUMN IF EXISTS {col}")
