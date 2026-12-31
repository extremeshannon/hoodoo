"""Which thread color is on each needle of the embroidery machine. Adds one table; changes nothing else.

Revision ID: f5b7d9a1c3e6
Revises: e7b3c5d9f1a4
"""
from alembic import op

revision = "f5b7d9a1c3e6"
down_revision = "e7b3c5d9f1a4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE IF NOT EXISTS mfg_needle_threads (
        machine TEXT NOT NULL,
        needle SMALLINT NOT NULL CHECK (needle > 0),
        item_id UUID NOT NULL REFERENCES mfg_inventory_items(id) ON DELETE CASCADE,
        updated_by TEXT,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        PRIMARY KEY (machine, needle)
    )""")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS mfg_needle_threads")
