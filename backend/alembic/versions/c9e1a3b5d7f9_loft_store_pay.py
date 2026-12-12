"""Loft catalog items can be sold in the Hoodoo AK store and shown on the HHIO price list; loft invoices can be paid online.

Revision ID: c9e1a3b5d7f9
Revises: b8d0f2a4c6e8
"""
from alembic import op

revision = "c9e1a3b5d7f9"
down_revision = "b8d0f2a4c6e8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE loft.catalog_items
        ADD COLUMN IF NOT EXISTS in_store boolean NOT NULL DEFAULT false,
        ADD COLUMN IF NOT EXISTS on_price_list boolean NOT NULL DEFAULT true,
        ADD COLUMN IF NOT EXISTS summary text,
        ADD COLUMN IF NOT EXISTS store_product_id uuid REFERENCES public.mfg_products(id) ON DELETE SET NULL;
    ALTER TABLE loft.invoices
        ADD COLUMN IF NOT EXISTS pay_token varchar(64),
        ADD COLUMN IF NOT EXISTS pay_intent_id varchar(80),
        ADD COLUMN IF NOT EXISTS pay_mode varchar(8);
    UPDATE loft.invoices SET pay_token = replace(gen_random_uuid()::text, '-', '') || replace(gen_random_uuid()::text, '-', '')
        WHERE pay_token IS NULL;
    ALTER TABLE loft.invoices ALTER COLUMN pay_token
        SET DEFAULT replace(gen_random_uuid()::text, '-', '') || replace(gen_random_uuid()::text, '-', '');
    CREATE UNIQUE INDEX IF NOT EXISTS ux_loft_invoices_pay_token ON loft.invoices (pay_token);
    ALTER TABLE loft.payments ADD COLUMN IF NOT EXISTS stripe_intent_id varchar(80);
    CREATE UNIQUE INDEX IF NOT EXISTS ux_loft_payments_stripe_intent ON loft.payments (stripe_intent_id) WHERE stripe_intent_id IS NOT NULL;
    ALTER TABLE loft.service_requests
        ADD COLUMN IF NOT EXISTS store_order_id uuid,
        ADD COLUMN IF NOT EXISTS store_line_id integer;
    CREATE UNIQUE INDEX IF NOT EXISTS ux_loft_requests_store_line ON loft.service_requests (store_line_id) WHERE store_line_id IS NOT NULL;
    """)


def downgrade() -> None:
    op.execute("""
    DROP INDEX IF EXISTS loft.ux_loft_requests_store_line;
    ALTER TABLE loft.service_requests DROP COLUMN IF EXISTS store_line_id, DROP COLUMN IF EXISTS store_order_id;
    DROP INDEX IF EXISTS loft.ux_loft_payments_stripe_intent;
    ALTER TABLE loft.payments DROP COLUMN IF EXISTS stripe_intent_id;
    DROP INDEX IF EXISTS loft.ux_loft_invoices_pay_token;
    ALTER TABLE loft.invoices ALTER COLUMN pay_token DROP DEFAULT;
    ALTER TABLE loft.invoices DROP COLUMN IF EXISTS pay_mode, DROP COLUMN IF EXISTS pay_intent_id, DROP COLUMN IF EXISTS pay_token;
    ALTER TABLE loft.catalog_items DROP COLUMN IF EXISTS store_product_id, DROP COLUMN IF EXISTS summary,
        DROP COLUMN IF EXISTS on_price_list, DROP COLUMN IF EXISTS in_store;
    """)
