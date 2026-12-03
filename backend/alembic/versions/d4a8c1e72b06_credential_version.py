"""Credential generation so a new password invalidates older logins.

Revision ID: d4a8c1e72b06
Revises: c3e6a0b95d14
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "d4a8c1e72b06"
down_revision = "c3e6a0b95d14"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("credential_version", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("users", "credential_version")
