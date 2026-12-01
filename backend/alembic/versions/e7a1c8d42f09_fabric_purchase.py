"""Fabric denier, purchase cost, and buyer part number. No rows are inserted.

Revision ID: e7a1c8d42f09
Revises: c6b4e9c03f86
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "e7a1c8d42f09"
down_revision = "c6b4e9c03f86"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("mfg_fabric_specs", sa.Column("denier", sa.Integer()))
    op.add_column("mfg_fabric_specs", sa.Column("purchase_cost", sa.Numeric(12, 2)))
    op.add_column("mfg_fabric_specs", sa.Column("buyer_part_number", sa.String(80)))


def downgrade() -> None:
    op.drop_column("mfg_fabric_specs", "buyer_part_number")
    op.drop_column("mfg_fabric_specs", "purchase_cost")
    op.drop_column("mfg_fabric_specs", "denier")
