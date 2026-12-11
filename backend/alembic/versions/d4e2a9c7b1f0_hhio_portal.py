"""Here's Hopin It Opens customer website: portal accounts, service requests, contact messages.

loft.customers gets portal_user_id (the customer's Hoodoo login) and portal_status:
  linked  - the login sees this customer's gear and history
  pending - someone signed up with this customer's email; staff confirm it in Loft > Website first
New tables: loft.service_requests (gear requests from the website), loft.web_messages (contact form).
Only runs when the loft schema is present.

Revision ID: d4e2a9c7b1f0
Revises: c1a7e0f3b2d4
"""
from __future__ import annotations

from alembic import op

revision = "d4e2a9c7b1f0"
down_revision = "c1a7e0f3b2d4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    DO $$
    BEGIN
      IF to_regclass('loft.customers') IS NULL THEN
        RETURN;
      END IF;
      ALTER TABLE loft.customers ADD COLUMN IF NOT EXISTS portal_user_id uuid REFERENCES public.users(id) ON DELETE SET NULL;
      ALTER TABLE loft.customers ADD COLUMN IF NOT EXISTS portal_status varchar(12);
      CREATE UNIQUE INDEX IF NOT EXISTS customers_portal_user_uq ON loft.customers (portal_user_id) WHERE portal_user_id IS NOT NULL;

      CREATE TABLE IF NOT EXISTS loft.service_requests (
        id serial PRIMARY KEY,
        portal_user_id uuid REFERENCES public.users(id) ON DELETE SET NULL,
        customer_id integer REFERENCES loft.customers(id) ON DELETE SET NULL,
        rig_id integer REFERENCES loft.rigs(id) ON DELETE SET NULL,
        name varchar(160) NOT NULL,
        email varchar(320) NOT NULL,
        phone varchar(40),
        gear text,
        services text NOT NULL DEFAULT '',
        preferred_date date,
        message text,
        status varchar(12) NOT NULL DEFAULT 'new',
        work_order_id integer REFERENCES loft.work_orders(id) ON DELETE SET NULL,
        handled_by varchar(160),
        handled_at timestamptz,
        created_at timestamptz NOT NULL DEFAULT now()
      );
      CREATE INDEX IF NOT EXISTS service_requests_status_ix ON loft.service_requests (status, created_at DESC);

      CREATE TABLE IF NOT EXISTS loft.web_messages (
        id serial PRIMARY KEY,
        name varchar(160) NOT NULL,
        email varchar(320) NOT NULL,
        phone varchar(40),
        subject varchar(60) NOT NULL,
        message text NOT NULL,
        read_at timestamptz,
        created_at timestamptz NOT NULL DEFAULT now()
      );
    END $$;
    """)


def downgrade() -> None:
    pass
