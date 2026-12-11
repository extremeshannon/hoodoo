"""Parachute loft back office (Here's Hopin It Opens): customers, work orders, inspections.

The loft schema's base tables (rigs, records, rig_logbook, riggers, invoices, gear and line set catalogs) were
copied from SkyForge on 2026-12-11. This migration only adds to it, and only when that copy is present, so a
fresh database (tests) is left alone.

New tables: loft.customers, loft.work_orders, loft.inspections.
Additive columns: loft.rigs.owner_id (loft customer), loft.riggers.cert_no / rating / email.

Revision ID: c1a7e0f3b2d4
Revises: b8d2e4f6a1c3
"""
from __future__ import annotations

from alembic import op

revision = "c1a7e0f3b2d4"
down_revision = "b8d2e4f6a1c3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    DO $$
    BEGIN
      IF to_regclass('loft.rigs') IS NULL THEN
        RETURN;
      END IF;

      CREATE TABLE IF NOT EXISTS loft.customers (
        id SERIAL PRIMARY KEY,
        name VARCHAR(160) NOT NULL,
        email VARCHAR(200),
        phone VARCHAR(40),
        address TEXT,
        notes TEXT,
        skyforge_user_id INTEGER UNIQUE,
        is_active BOOLEAN NOT NULL DEFAULT true,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
      );
      CREATE INDEX IF NOT EXISTS ix_loft_customers_email ON loft.customers (lower(email));

      ALTER TABLE loft.rigs ADD COLUMN IF NOT EXISTS owner_id INTEGER REFERENCES loft.customers(id) ON DELETE SET NULL;
      ALTER TABLE loft.riggers ADD COLUMN IF NOT EXISTS cert_no VARCHAR(40);
      ALTER TABLE loft.riggers ADD COLUMN IF NOT EXISTS rating VARCHAR(40);
      ALTER TABLE loft.riggers ADD COLUMN IF NOT EXISTS email VARCHAR(200);

      CREATE TABLE IF NOT EXISTS loft.work_orders (
        id SERIAL PRIMARY KEY,
        customer_id INTEGER REFERENCES loft.customers(id) ON DELETE SET NULL,
        rig_id INTEGER REFERENCES loft.rigs(id) ON DELETE SET NULL,
        services TEXT NOT NULL,
        priority VARCHAR(8) NOT NULL DEFAULT 'med' CHECK (priority IN ('low', 'med', 'high')),
        status VARCHAR(12) NOT NULL DEFAULT 'open'
          CHECK (status IN ('open', 'scheduled', 'in_progress', 'completed', 'cancelled')),
        due_date DATE,
        rigger_id INTEGER REFERENCES loft.riggers(id) ON DELETE SET NULL,
        notes TEXT,
        price_cents INTEGER,
        created_by VARCHAR(160),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        completed_at TIMESTAMPTZ
      );
      CREATE INDEX IF NOT EXISTS ix_loft_wo_status ON loft.work_orders (status);

      CREATE TABLE IF NOT EXISTS loft.inspections (
        id SERIAL PRIMARY KEY,
        work_order_id INTEGER REFERENCES loft.work_orders(id) ON DELETE CASCADE,
        rig_id INTEGER NOT NULL REFERENCES loft.rigs(id) ON DELETE CASCADE,
        kind VARCHAR(16) NOT NULL DEFAULT 'reserve' CHECK (kind IN ('reserve', 'pack_job', 'inspection')),
        checklist JSONB NOT NULL DEFAULT '{}'::jsonb,
        main JSONB NOT NULL DEFAULT '{}'::jsonb,
        reserve JSONB NOT NULL DEFAULT '{}'::jsonb,
        harness JSONB NOT NULL DEFAULT '{}'::jsonb,
        aad JSONB NOT NULL DEFAULT '{}'::jsonb,
        findings TEXT,
        status VARCHAR(10) NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'complete')),
        rigger_id INTEGER REFERENCES loft.riggers(id) ON DELETE SET NULL,
        rigger_name VARCHAR(160),
        rigger_cert VARCHAR(60),
        signed_at TIMESTAMPTZ,
        record_id INTEGER REFERENCES loft.records(id) ON DELETE SET NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
      );

      IF to_regclass('loft.skyforge_people') IS NOT NULL THEN
        ALTER TABLE loft.skyforge_people ADD COLUMN IF NOT EXISTS full_name VARCHAR(255);
        ALTER TABLE loft.skyforge_people ADD COLUMN IF NOT EXISTS username VARCHAR(80);
      END IF;

      -- One-time backfill: a loft customer for every SkyForge owner, then for named owners on pack records.
      IF NOT EXISTS (SELECT 1 FROM loft.customers) THEN
        IF to_regclass('loft.skyforge_people') IS NOT NULL THEN
          INSERT INTO loft.customers (name, email, skyforge_user_id)
          SELECT COALESCE(NULLIF(TRIM(full_name), ''), NULLIF(TRIM(COALESCE(first_name, '') || ' ' || COALESCE(last_name, '')), ''),
                          NULLIF(email, ''), NULLIF(username, ''), 'Customer ' || skyforge_user_id),
                 NULLIF(email, ''), skyforge_user_id
          FROM loft.skyforge_people
          WHERE skyforge_user_id IN (SELECT customer_id FROM loft.rigs UNION SELECT customer_id FROM loft.records UNION SELECT customer_id FROM loft.invoices);
        END IF;
        UPDATE loft.rigs r SET owner_id = c.id FROM loft.customers c
          WHERE c.skyforge_user_id = r.customer_id AND r.owner_id IS NULL AND COALESCE(r.is_dz_rig, false) = false;
        INSERT INTO loft.customers (name, phone, address)
        SELECT DISTINCT ON (lower(TRIM(owner_name))) TRIM(owner_name), NULLIF(owner_phone, ''), NULLIF(owner_name_address, '')
        FROM loft.records
        WHERE NULLIF(TRIM(owner_name), '') IS NOT NULL AND customer_id IS NULL
          AND lower(TRIM(owner_name)) NOT IN (SELECT lower(name) FROM loft.customers)
        ORDER BY lower(TRIM(owner_name)), pack_date DESC NULLS LAST;
        UPDATE loft.rigs r SET owner_id = c.id
        FROM (SELECT DISTINCT ON (rig_id) rig_id, TRIM(owner_name) AS n FROM loft.records
              WHERE rig_id IS NOT NULL AND NULLIF(TRIM(owner_name), '') IS NOT NULL ORDER BY rig_id, pack_date DESC NULLS LAST) x
        JOIN loft.customers c ON lower(c.name) = lower(x.n)
        WHERE r.id = x.rig_id AND r.owner_id IS NULL AND COALESCE(r.is_dz_rig, false) = false;
      END IF;
    END $$;
    """)


def downgrade() -> None:
    # Loft records are business records: downgrading leaves these tables and columns in place.
    pass
