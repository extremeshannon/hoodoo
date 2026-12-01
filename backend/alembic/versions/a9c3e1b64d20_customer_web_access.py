"""Customer web-access flag. No logins are created.

Revision ID: a9c3e1b64d20
Revises: f8b2d9e53a10
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "a9c3e1b64d20"
down_revision = "f8b2d9e53a10"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "mfg_branding_customers",
        sa.Column("web_access", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("mfg_branding_customers", "web_access")
