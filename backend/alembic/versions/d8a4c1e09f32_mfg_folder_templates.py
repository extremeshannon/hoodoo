"""Versioned manufacturing folder templates.

Revision ID: d8a4c1e09f32
Revises: c4e2b8a17d30
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "d8a4c1e09f32"
down_revision = "c4e2b8a17d30"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mfg_folder_templates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.UniqueConstraint("code", "version", name="uq_mfg_folder_template_version"),
    )
    op.create_table(
        "mfg_folder_template_dirs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("template_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_folder_templates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("parent_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_folder_template_dirs.id", ondelete="CASCADE")),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("required", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("cost_restricted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("protected_release", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("template_id", "parent_id", "name", name="uq_mfg_folder_template_dir_name"),
    )
    from app.mfg.folder_catalog import seed_templates

    seed_templates(op.get_bind())


def downgrade() -> None:
    op.drop_table("mfg_folder_template_dirs")
    op.drop_table("mfg_folder_templates")
