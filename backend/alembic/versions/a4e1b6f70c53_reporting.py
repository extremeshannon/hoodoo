"""Saved reports and scheduled jobs. External delivery stays off.

Revision ID: a4e1b6f70c53
Revises: f3d0a5e69b42
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a4e1b6f70c53"
down_revision = "f3d0a5e69b42"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mfg_saved_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("filters", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
    )
    op.create_table(
        "mfg_report_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("delivery", sa.String(20), nullable=False, server_default="none"),
        sa.Column("running", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_table("mfg_report_jobs")
    op.drop_table("mfg_saved_reports")
