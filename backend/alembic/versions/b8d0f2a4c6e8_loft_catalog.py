"""Loft Parts & Services catalog; work order / invoice lines know part vs service and taxable.

- loft.catalog_items: what the loft sells. Each item has a part price and/or a service charge (labor/install),
  optional cost, part number, manufacturer, and whether the part / the service is taxable.
  Adding an item to a work order makes a part line and a service line (either can be zero and is skipped).
- loft.work_order_lines / loft.invoice_lines: kind ('part' | 'service'), taxable, item_id.
Seeded from the loft price list that was in code (billing.CATALOG). Purely additive.

Revision ID: b8d0f2a4c6e8
Revises: a7c9e1f3b5d7
"""
from __future__ import annotations

from alembic import op

revision = "b8d0f2a4c6e8"
down_revision = "a7c9e1f3b5d7"
branch_labels = None
depends_on = None

SEED = [
    # code, name, category, service, part_cents, service_cents
    ("res_sport", "Reserve I&R (Inspect & Repack), Sport/Student", "Reserve", "reserve", 0, 10000),
    ("res_tandem", "Reserve I&R (Inspect & Repack), Tandem", "Reserve", "reserve", 0, 13000),
    ("ar_sport", "Reserve A&R (Assemble & Repack), Sport/Student", "Reserve", "reserve", 0, 13000),
    ("ar_tandem", "Reserve A&R (Assemble & Repack), Tandem", "Reserve", "reserve", 0, 17000),
    ("asm_sport", "Assemble Main or Reserve, Sport", "Assembly", "assemble", 0, 3000),
    ("asm_tandem", "Assemble Main or Reserve, Tandem", "Assembly", "assemble", 0, 4000),
    ("insp_main", "Inspection, Main Canopy", "Inspection", "inspection", 0, 3000),
    ("insp_hc", "Inspection, Harness/Container", "Inspection", "inspection", 0, 3000),
    ("insp_other", "Inspection, Other", "Inspection", "inspection", 0, 3000),
    ("pack_sport", "Pack Main, Sport/Student", "Packing", "pack_job", 0, 1500),
    ("pack_tandem", "Pack Main, Tandem", "Packing", "pack_job", 0, 3000),
    ("untangle", "Untangle Main/Reserve", "Packing", "pack_job", 0, 1500),
    ("aad_open", "AAD: Open/Close Reserve Container + Install AAD", "AAD", "aad", 0, 5500),
    ("aad_swap", "AAD: Install/Remove", "AAD", "aad", 0, 1000),
    ("aad_service", "AAD Service (battery / maintenance / send-out)", "AAD", "aad", 0, 0),
    ("lines_sport", "Install Line Set, Sport", "Lines", "lines", 0, 15000),
    ("lines_tandem", "Install Line Set, Tandem", "Lines", "lines", 0, 18000),
    ("line_set", "Line Set", "Lines", "lines", 0, 0),
    ("wash", "Wash Container (excl. reserve & AAD work)", "Other Services", "other", 0, 10000),
    ("repair_hc", "Harness/Container Repair", "Repairs", "repair", 0, 0),
    ("canopy_repair", "Canopy Repair", "Repairs", "canopy", 0, 0),
]


def upgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF to_regclass('loft.work_order_lines') IS NULL THEN RETURN; END IF;
      CREATE TABLE IF NOT EXISTS loft.catalog_items (
        id serial PRIMARY KEY,
        code varchar(40) NOT NULL UNIQUE,
        name text NOT NULL,
        category varchar(60) NOT NULL DEFAULT 'Other',
        service varchar(20) NOT NULL DEFAULT 'other',
        part_cents integer NOT NULL DEFAULT 0,
        service_cents integer NOT NULL DEFAULT 0,
        cost_cents integer,
        part_no varchar(80),
        manufacturer varchar(120),
        part_taxable boolean NOT NULL DEFAULT true,
        service_taxable boolean NOT NULL DEFAULT false,
        is_active boolean NOT NULL DEFAULT true,
        sort_order integer NOT NULL DEFAULT 0,
        notes text,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now());
      ALTER TABLE loft.work_order_lines ADD COLUMN IF NOT EXISTS kind varchar(10) NOT NULL DEFAULT 'service';
      ALTER TABLE loft.work_order_lines ADD COLUMN IF NOT EXISTS taxable boolean NOT NULL DEFAULT false;
      ALTER TABLE loft.work_order_lines ADD COLUMN IF NOT EXISTS item_id integer REFERENCES loft.catalog_items(id) ON DELETE SET NULL;
      ALTER TABLE loft.invoice_lines ADD COLUMN IF NOT EXISTS kind varchar(10) NOT NULL DEFAULT 'service';
      ALTER TABLE loft.invoice_lines ADD COLUMN IF NOT EXISTS taxable boolean NOT NULL DEFAULT false;
    END $$;
    """)
    for n, (code, name, cat, svc, pc, sc) in enumerate(SEED):
        op.execute(
            "INSERT INTO loft.catalog_items (code, name, category, service, part_cents, service_cents, sort_order) "
            f"SELECT '{code}', $q${name}$q$, '{cat}', '{svc}', {pc}, {sc}, {n * 10} "
            "WHERE to_regclass('loft.catalog_items') IS NOT NULL ON CONFLICT (code) DO NOTHING")
    op.execute("""
    DO $$ BEGIN
      IF to_regclass('loft.catalog_items') IS NULL THEN RETURN; END IF;
      UPDATE loft.work_order_lines l SET item_id = c.id FROM loft.catalog_items c WHERE c.code = l.code AND l.item_id IS NULL;
      UPDATE loft.work_order_lines SET kind = 'part', taxable = true WHERE code IN ('line_set', 'parts');
    END $$;
    """)


def downgrade() -> None:
    op.execute("""
    ALTER TABLE IF EXISTS loft.invoice_lines DROP COLUMN IF EXISTS kind, DROP COLUMN IF EXISTS taxable;
    ALTER TABLE IF EXISTS loft.work_order_lines DROP COLUMN IF EXISTS kind, DROP COLUMN IF EXISTS taxable, DROP COLUMN IF EXISTS item_id;
    DROP TABLE IF EXISTS loft.catalog_items;
    """)
