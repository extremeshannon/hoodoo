"""Thread cones: how many are sealed, and how many sit on each needle. Additive only.

Revision ID: a8d1f3b5c7e9
Revises: f5b7d9a1c3e6
"""
from alembic import op

revision = "a8d1f3b5c7e9"
down_revision = "f5b7d9a1c3e6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE mfg_needle_threads ADD COLUMN IF NOT EXISTS cones SMALLINT NOT NULL DEFAULT 4 CHECK (cones >= 0)")
    op.execute("""
    CREATE TABLE IF NOT EXISTS mfg_thread_sealed (
        item_id UUID PRIMARY KEY REFERENCES mfg_inventory_items(id) ON DELETE CASCADE,
        cones INT NOT NULL DEFAULT 0 CHECK (cones >= 0),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )""")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS mfg_thread_sealed")
    op.execute("ALTER TABLE mfg_needle_threads DROP COLUMN IF EXISTS cones")
