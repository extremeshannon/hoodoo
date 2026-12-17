"""HHIO customer emails: one log of every email the loft sends, reminder dedupe, customer opt-out (Shannon 2026-12-17).

loft.email_log     one row per email sent (or failed / skipped / test): who, what kind, subject, the items in it
loft.email_items   one row per reminder item + due date + stage, and per thank-you / receipt, so nothing goes twice
loft.customers     email_opt_out (+ when): reminders and thank-you notes stop; account and invoice email still go

Revision ID: a7c3e5f9b1d4
Revises: f2b4d6e8a0c1
"""
from alembic import op

revision = "a7c3e5f9b1d4"
down_revision = "f2b4d6e8a0c1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE loft.email_log (
      id SERIAL PRIMARY KEY,
      kind VARCHAR(40) NOT NULL,
      customer_id INTEGER REFERENCES loft.customers(id) ON DELETE SET NULL,
      rig_id INTEGER,
      work_order_id INTEGER,
      to_email VARCHAR(254),
      subject VARCHAR(250),
      status VARCHAR(12) NOT NULL DEFAULT 'sent',   -- sent | failed | test | skipped
      detail JSONB NOT NULL DEFAULT '{}'::jsonb,
      created_by VARCHAR(120),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX email_log_created ON loft.email_log (created_at DESC);
    CREATE INDEX email_log_customer ON loft.email_log (customer_id);

    CREATE TABLE loft.email_items (
      item_key VARCHAR(200) PRIMARY KEY,
      kind VARCHAR(40) NOT NULL,
      rig_id INTEGER,
      customer_id INTEGER,
      due_date DATE,
      stage VARCHAR(20),
      log_id INTEGER REFERENCES loft.email_log(id) ON DELETE SET NULL,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );

    ALTER TABLE loft.customers ADD COLUMN email_opt_out BOOLEAN NOT NULL DEFAULT false;
    ALTER TABLE loft.customers ADD COLUMN email_opt_out_at TIMESTAMPTZ;
    """)


def downgrade() -> None:
    op.execute("""
    ALTER TABLE loft.customers DROP COLUMN IF EXISTS email_opt_out_at;
    ALTER TABLE loft.customers DROP COLUMN IF EXISTS email_opt_out;
    DROP TABLE IF EXISTS loft.email_items;
    DROP TABLE IF EXISTS loft.email_log;
    """)
