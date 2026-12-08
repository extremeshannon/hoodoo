"""Configurator published revisions and panel zone metadata.

Revision ID: a8f1c2d3e4b5
Revises: f5b6c7d8e9f0
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a8f1c2d3e4b5"
down_revision = "f5b6c7d8e9f0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mfg_config_publications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("config_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_config_products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(), nullable=False),
        sa.Column("storefront_visible", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(20), nullable=False, server_default="published"),
        sa.Column("published_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("published_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.UniqueConstraint("config_id", "revision", name="uq_mfg_config_publication_rev"),
    )
    op.create_index("ix_mfg_config_publications_config", "mfg_config_publications", ["config_id"])
    op.add_column(
        "mfg_config_products",
        sa.Column("draft_updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.add_column("mfg_config_panels", sa.Column("zone_code", sa.String(40)))
    op.add_column("mfg_config_panels", sa.Column("customer_label", sa.String(120)))
    op.add_column("mfg_config_panels", sa.Column("mesh_names", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False))
    op.add_column("mfg_config_panels", sa.Column("settings", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False))


def downgrade() -> None:
    op.drop_column("mfg_config_panels", "settings")
    op.drop_column("mfg_config_panels", "mesh_names")
    op.drop_column("mfg_config_panels", "customer_label")
    op.drop_column("mfg_config_panels", "zone_code")
    op.drop_column("mfg_config_products", "draft_updated_at")
    op.drop_index("ix_mfg_config_publications_config", table_name="mfg_config_publications")
    op.drop_table("mfg_config_publications")