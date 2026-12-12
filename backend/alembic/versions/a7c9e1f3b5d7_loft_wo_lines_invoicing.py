"""Loft work order line items, edit log, invoicing and payments (Loft Financials).

- loft.work_order_lines: priced lines on a work order (from the HHIO price list, editable).
- loft.work_order_events: who changed what on a work order (edit mode log).
- loft.work_orders.invoice_id: the invoice that bills it (one invoice can bill several work orders).
- loft.invoices: tax/terms/sent_to/void columns; statuses draft, open (sent, unpaid), partial, paid, void.
- loft.invoice_lines: work_order_id, qty, unit_cents.
- loft.payments: money received (cash/check/card/other), recorded by staff. No online payments.
- loft.settings: key/value (invoice terms, tax rate).
Existing work orders with a price get one line carrying that price. Purely additive.

Revision ID: a7c9e1f3b5d7
Revises: f3c5e7a9b1d2
"""
from __future__ import annotations

from alembic import op

revision = "a7c9e1f3b5d7"
down_revision = "f3c5e7a9b1d2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF to_regclass('loft.work_orders') IS NULL THEN RETURN; END IF;

      CREATE TABLE IF NOT EXISTS loft.work_order_lines (
        id serial PRIMARY KEY,
        work_order_id integer NOT NULL REFERENCES loft.work_orders(id) ON DELETE CASCADE,
        code varchar(32) NOT NULL DEFAULT 'custom',
        service varchar(20) NOT NULL DEFAULT 'other',
        description text NOT NULL DEFAULT '',
        qty numeric(8,2) NOT NULL DEFAULT 1,
        unit_cents integer NOT NULL DEFAULT 0,
        sort_order integer NOT NULL DEFAULT 0,
        created_at timestamptz NOT NULL DEFAULT now());
      CREATE INDEX IF NOT EXISTS ix_loft_wol_wo ON loft.work_order_lines(work_order_id);

      CREATE TABLE IF NOT EXISTS loft.work_order_events (
        id serial PRIMARY KEY,
        work_order_id integer NOT NULL REFERENCES loft.work_orders(id) ON DELETE CASCADE,
        at timestamptz NOT NULL DEFAULT now(),
        by_name varchar(160),
        action varchar(40) NOT NULL,
        detail text);
      CREATE INDEX IF NOT EXISTS ix_loft_woe_wo ON loft.work_order_events(work_order_id);

      ALTER TABLE loft.work_orders ADD COLUMN IF NOT EXISTS invoice_id integer REFERENCES loft.invoices(id) ON DELETE SET NULL;

      ALTER TABLE loft.invoices ADD COLUMN IF NOT EXISTS subtotal_cents integer NOT NULL DEFAULT 0;
      ALTER TABLE loft.invoices ADD COLUMN IF NOT EXISTS tax_cents integer NOT NULL DEFAULT 0;
      ALTER TABLE loft.invoices ADD COLUMN IF NOT EXISTS tax_label varchar(60);
      ALTER TABLE loft.invoices ADD COLUMN IF NOT EXISTS terms varchar(60);
      ALTER TABLE loft.invoices ADD COLUMN IF NOT EXISTS sent_to varchar(254);
      ALTER TABLE loft.invoices ADD COLUMN IF NOT EXISTS issued_on date;
      ALTER TABLE loft.invoices ADD COLUMN IF NOT EXISTS voided_at timestamptz;
      ALTER TABLE loft.invoices ADD COLUMN IF NOT EXISTS created_by varchar(160);
      UPDATE loft.invoices SET subtotal_cents = amount_cents WHERE subtotal_cents = 0 AND amount_cents <> 0;
      UPDATE loft.invoices SET issued_on = created_at::date WHERE issued_on IS NULL;

      ALTER TABLE loft.invoice_lines ADD COLUMN IF NOT EXISTS work_order_id integer REFERENCES loft.work_orders(id) ON DELETE SET NULL;
      ALTER TABLE loft.invoice_lines ADD COLUMN IF NOT EXISTS qty numeric(8,2) NOT NULL DEFAULT 1;
      ALTER TABLE loft.invoice_lines ADD COLUMN IF NOT EXISTS unit_cents integer;
      UPDATE loft.invoice_lines SET unit_cents = amount_cents WHERE unit_cents IS NULL;

      CREATE TABLE IF NOT EXISTS loft.payments (
        id serial PRIMARY KEY,
        invoice_id integer NOT NULL REFERENCES loft.invoices(id) ON DELETE RESTRICT,
        amount_cents integer NOT NULL,
        method varchar(20) NOT NULL DEFAULT 'other',
        received_on date NOT NULL,
        reference varchar(120),
        notes text,
        recorded_by varchar(160),
        voided_at timestamptz,
        created_at timestamptz NOT NULL DEFAULT now());
      CREATE INDEX IF NOT EXISTS ix_loft_pay_inv ON loft.payments(invoice_id);

      CREATE TABLE IF NOT EXISTS loft.settings (key varchar(60) PRIMARY KEY, value text, updated_at timestamptz NOT NULL DEFAULT now());

      INSERT INTO loft.work_order_lines (work_order_id, code, service, description, qty, unit_cents)
        SELECT w.id, 'custom', split_part(w.services, ',', 1), 'Work order price (entered before line items)', 1, w.price_cents
        FROM loft.work_orders w
        WHERE w.price_cents IS NOT NULL AND NOT EXISTS (SELECT 1 FROM loft.work_order_lines l WHERE l.work_order_id = w.id);
      -- a work order made from one price-list rate gets that rate's line
      UPDATE loft.work_order_lines l SET code = 'res_tandem', description = 'Reserve I&R (Inspect & Repack), Tandem'
        FROM loft.work_orders w WHERE w.id = l.work_order_id AND l.code = 'custom' AND l.unit_cents = 13000
        AND w.notes = 'Rates: Reserve Inspection & Repack, Tandem';
      UPDATE loft.work_order_lines l SET code = 'res_sport', description = 'Reserve I&R (Inspect & Repack), Sport/Student'
        FROM loft.work_orders w WHERE w.id = l.work_order_id AND l.code = 'custom' AND l.unit_cents = 10000
        AND w.notes = 'Rates: Reserve Inspection & Repack, Sport/Student';
    END $$;
    """)


def downgrade() -> None:
    op.execute("""
    DROP TABLE IF EXISTS loft.settings; DROP TABLE IF EXISTS loft.payments;
    ALTER TABLE IF EXISTS loft.invoice_lines DROP COLUMN IF EXISTS work_order_id, DROP COLUMN IF EXISTS qty, DROP COLUMN IF EXISTS unit_cents;
    ALTER TABLE IF EXISTS loft.invoices DROP COLUMN IF EXISTS subtotal_cents, DROP COLUMN IF EXISTS tax_cents, DROP COLUMN IF EXISTS tax_label,
      DROP COLUMN IF EXISTS terms, DROP COLUMN IF EXISTS sent_to, DROP COLUMN IF EXISTS issued_on, DROP COLUMN IF EXISTS voided_at, DROP COLUMN IF EXISTS created_by;
    ALTER TABLE IF EXISTS loft.work_orders DROP COLUMN IF EXISTS invoice_id;
    DROP TABLE IF EXISTS loft.work_order_events; DROP TABLE IF EXISTS loft.work_order_lines;
    """)
