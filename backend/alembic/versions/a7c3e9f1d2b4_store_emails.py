"""Hoodoo AK store emails: send log, saved carts for cart reminders, email opt-outs (2026-12-17).

store_email_log        one row per email the store tried to send (sent, test, failed or skipped, and why)
store_cart_snapshots   a signed-in customer's cart as their browser last saved it (for "you left something in
                       your cart" reminders and for restoring the cart on another device). Display only: prices are
                       always worked out again on the server when they order.
store_email_optouts    "don't send me these" (kind = cart for cart reminders)

Revision ID: a7c3e9f1d2b4
Revises: f2b4d6e8a0c1
"""
from alembic import op

revision = "a7c3e9f1d2b4"
down_revision = "f2b4d6e8a0c1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE IF NOT EXISTS store_email_log (
      id BIGSERIAL PRIMARY KEY,
      email_key VARCHAR(40) NOT NULL,
      to_addr VARCHAR(320),
      sent_to VARCHAR(320),
      subject VARCHAR(250),
      status VARCHAR(20) NOT NULL,
      mode VARCHAR(10),
      ref VARCHAR(80),
      error TEXT,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX IF NOT EXISTS ix_store_email_log_created ON store_email_log (created_at DESC);
    CREATE INDEX IF NOT EXISTS ix_store_email_log_key ON store_email_log (email_key, created_at DESC);

    CREATE TABLE IF NOT EXISTS store_cart_snapshots (
      user_id UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
      lines JSONB NOT NULL DEFAULT '[]'::jsonb,
      item_count INTEGER NOT NULL DEFAULT 0,
      subtotal NUMERIC(12,2),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      reminder1_at TIMESTAMPTZ,
      reminder2_at TIMESTAMPTZ,
      closed_at TIMESTAMPTZ,
      closed_reason VARCHAR(20)
    );
    CREATE INDEX IF NOT EXISTS ix_store_cart_snapshots_open ON store_cart_snapshots (updated_at) WHERE closed_at IS NULL;

    CREATE TABLE IF NOT EXISTS store_email_optouts (
      user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      kind VARCHAR(20) NOT NULL,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      PRIMARY KEY (user_id, kind)
    );
    """)


def downgrade() -> None:
    # Additive only (the deploy guard refuses destructive downgrades). Drop the three store_* tables by hand if needed.
    pass
