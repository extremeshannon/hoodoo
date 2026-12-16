"""Loft: parachute intake form (heres-hopin-it-opens.com/intake, opened from the manifest QR code).

loft.intakes   one row per submitted intake: contact, rig photo + data card photo paths, and the
               customer / rig / work order it created (spam is kept, flagged, and creates nothing)

Revision ID: e1a3c5f7b9d2
Revises: d6b8f0a2c4e6
"""
from alembic import op

revision = "e1a3c5f7b9d2"
down_revision = "d6b8f0a2c4e6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE loft.intakes (
      id SERIAL PRIMARY KEY,
      name VARCHAR(160) NOT NULL,
      email VARCHAR(320) NOT NULL,
      phone VARCHAR(40),
      services VARCHAR(400),
      message TEXT,
      rig_info JSONB NOT NULL DEFAULT '{}'::jsonb,
      rig_photo VARCHAR(200),
      card_photo VARCHAR(200),
      customer_id INTEGER REFERENCES loft.customers(id) ON DELETE SET NULL,
      rig_id INTEGER,
      work_order_id INTEGER,
      portal_user_id UUID REFERENCES public.users(id) ON DELETE SET NULL,
      new_account BOOLEAN NOT NULL DEFAULT false,
      source VARCHAR(40),
      spam_reason VARCHAR(300),
      ip VARCHAR(64),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX ix_loft_intakes_wo ON loft.intakes (work_order_id);
    CREATE INDEX ix_loft_intakes_created ON loft.intakes (created_at DESC);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS loft.intakes")
