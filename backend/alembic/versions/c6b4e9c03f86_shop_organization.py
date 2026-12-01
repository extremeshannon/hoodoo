"""Shop organization fields. No physical locations or inventory are inserted.

Revision ID: c6b4e9c03f86
Revises: b5f2c7a81d64
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "c6b4e9c03f86"
down_revision = "b5f2c7a81d64"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("mfg_storage_locations", sa.Column("inventoried_at", sa.DateTime(timezone=True)))
    op.add_column(
        "mfg_storage_locations",
        sa.Column("inventoried_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
    )
    op.add_column(
        "mfg_physical_units",
        sa.Column("quantity_state", sa.String(20), nullable=False, server_default="measured"),
    )
    op.create_check_constraint("ck_mfg_physical_quantity_state", "mfg_physical_units", "quantity_state IN ('measured', 'estimated')")
    op.add_column("mfg_equipment", sa.Column("purchase_date", sa.Date()))


def downgrade() -> None:
    op.drop_column("mfg_equipment", "purchase_date")
    op.drop_constraint("ck_mfg_physical_quantity_state", "mfg_physical_units", type_="check")
    op.drop_column("mfg_physical_units", "quantity_state")
    op.drop_column("mfg_storage_locations", "inventoried_by")
    op.drop_column("mfg_storage_locations", "inventoried_at")
