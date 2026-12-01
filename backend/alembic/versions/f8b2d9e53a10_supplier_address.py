"""Supplier address. Existing address text is moved out of notes.

Revision ID: f8b2d9e53a10
Revises: e7a1c8d42f09
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "f8b2d9e53a10"
down_revision = "e7a1c8d42f09"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("mfg_suppliers", sa.Column("address", sa.Text()))
    op.execute(
        """
        UPDATE mfg_suppliers
        SET address = notes, notes = NULL
        WHERE notes IS NOT NULL AND address IS NULL
        """
    )


def downgrade() -> None:
    op.execute(
        """
        UPDATE mfg_suppliers
        SET notes = address
        WHERE address IS NOT NULL AND notes IS NULL
        """
    )
    op.drop_column("mfg_suppliers", "address")
