"""Which file sections a product uses.

Empty means none are shown. Existing products stay with no sections turned on.

Revision ID: c3e6a0b95d14
Revises: b1d4e8a73c02
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "c3e6a0b95d14"
down_revision = "b1d4e8a73c02"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "mfg_products",
        sa.Column("enabled_subjects", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
    )


def downgrade() -> None:
    op.drop_column("mfg_products", "enabled_subjects")
