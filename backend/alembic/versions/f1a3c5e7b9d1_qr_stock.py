"""QR & Stock: QR-labelled machines, storage boxes (Plano 3700 etc.), parts/materials, stock moves, restock list.

One set of tables serves every back end (side = forge | loft | goa) so a side can be split off later.

Revision ID: f1a3c5e7b9d1
Revises: e2a4c6f8b1d3
"""
from alembic import op

revision = "f1a3c5e7b9d1"
down_revision = "e2a4c6f8b1d3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS qrs")
    op.execute("""
    CREATE TABLE IF NOT EXISTS qrs.machines (
        id SERIAL PRIMARY KEY,
        side TEXT NOT NULL,
        code TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        kind TEXT,
        make TEXT, model TEXT, serial TEXT,
        location TEXT,
        status TEXT NOT NULL DEFAULT 'In service',
        manual_url TEXT,
        parts_url TEXT,
        settings TEXT,
        notes TEXT,
        equipment_code TEXT,
        is_active BOOLEAN NOT NULL DEFAULT true,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )""")
    op.execute("""
    CREATE TABLE IF NOT EXISTS qrs.machine_log (
        id SERIAL PRIMARY KEY,
        machine_id INT NOT NULL REFERENCES qrs.machines(id) ON DELETE CASCADE,
        kind TEXT NOT NULL DEFAULT 'note',
        note TEXT NOT NULL,
        user_name TEXT,
        at TIMESTAMPTZ NOT NULL DEFAULT now()
    )""")
    op.execute("""
    CREATE TABLE IF NOT EXISTS qrs.bins (
        id SERIAL PRIMARY KEY,
        side TEXT NOT NULL,
        code TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        bin_type TEXT NOT NULL DEFAULT 'Plano 3700',
        location TEXT,
        compartments INT,
        notes TEXT,
        is_active BOOLEAN NOT NULL DEFAULT true,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )""")
    op.execute("""
    CREATE TABLE IF NOT EXISTS qrs.items (
        id SERIAL PRIMARY KEY,
        side TEXT NOT NULL,
        code TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        category TEXT NOT NULL DEFAULT 'Part',
        part_number TEXT,
        manufacturer TEXT,
        description TEXT,
        specs TEXT,
        unit TEXT NOT NULL DEFAULT 'ea',
        qty NUMERIC(12,3) NOT NULL DEFAULT 0,
        min_qty NUMERIC(12,3),
        reorder_qty NUMERIC(12,3),
        supplier TEXT,
        restock_url TEXT,
        unit_cost_cents INT,
        bin_id INT REFERENCES qrs.bins(id) ON DELETE SET NULL,
        compartment TEXT,
        location TEXT,
        notes TEXT,
        is_active BOOLEAN NOT NULL DEFAULT true,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )""")
    op.execute("CREATE INDEX IF NOT EXISTS qrs_items_side ON qrs.items(side)")
    op.execute("CREATE INDEX IF NOT EXISTS qrs_items_bin ON qrs.items(bin_id)")
    op.execute("""
    CREATE TABLE IF NOT EXISTS qrs.moves (
        id SERIAL PRIMARY KEY,
        item_id INT NOT NULL REFERENCES qrs.items(id) ON DELETE CASCADE,
        delta NUMERIC(12,3) NOT NULL,
        qty_after NUMERIC(12,3) NOT NULL,
        reason TEXT NOT NULL,
        note TEXT,
        user_name TEXT,
        at TIMESTAMPTZ NOT NULL DEFAULT now()
    )""")
    op.execute("""
    CREATE TABLE IF NOT EXISTS qrs.restock (
        id SERIAL PRIMARY KEY,
        item_id INT NOT NULL REFERENCES qrs.items(id) ON DELETE CASCADE,
        qty NUMERIC(12,3),
        status TEXT NOT NULL DEFAULT 'Needed',
        note TEXT,
        requested_by TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )""")
    # Hoodoo Forge machines already on file become QR machines (code HF-<equipment code>), linked back.
    op.execute("""
    INSERT INTO qrs.machines (side, code, name, kind, make, model, serial, status, equipment_code)
    SELECT 'forge', 'HF-' || e.code, e.name, replace(e.category, '_', ' '), e.manufacturer, e.model, e.serial_number,
           'In service', e.code
    FROM public.mfg_equipment e
    WHERE e.code IS NOT NULL
    ON CONFLICT (code) DO NOTHING""")


def downgrade() -> None:
    op.execute("DROP SCHEMA IF EXISTS qrs CASCADE")
