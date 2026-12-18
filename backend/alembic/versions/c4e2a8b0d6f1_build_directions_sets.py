"""Build directions for sets (2026-12-18): bags per set on the instruction, and which bag a cut line is for.

mfg_instructions.units_per_set      e.g. 2 for the UDB Original 2-bag set (NULL = single item)
mfg_instruction_cut_items.applies_to NULL = every bag in the set (per-set quantity = per-bag x units_per_set);
                                     "Bag 1" / "Bag 2" = only that bag (per-set quantity = the quantity)

Revision ID: c4e2a8b0d6f1
Revises: b3d1f7a9c2e5
"""
from alembic import op

revision = "c4e2a8b0d6f1"
down_revision = "b3d1f7a9c2e5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE mfg_instructions ADD COLUMN IF NOT EXISTS units_per_set SMALLINT;
    ALTER TABLE mfg_instruction_cut_items ADD COLUMN IF NOT EXISTS applies_to VARCHAR(40);
    """)


def downgrade() -> None:
    # Additive only (the deploy guard refuses destructive downgrades).
    pass
