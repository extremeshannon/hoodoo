"""Configurator records. Public publishing stays off. No garment files are inserted.

Revision ID: c0a7e4f16b91
Revises: b9f6d4e25a80
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "c0a7e4f16b91"
down_revision = "b9f6d4e25a80"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mfg_config_products",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_products.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("mode", sa.String(20), nullable=False),
        sa.Column("published", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("base_price", sa.Numeric(12, 2)),
        sa.CheckConstraint("mode IN ('full_3d', 'flat_2d', 'options', 'quote_only')", name="ck_mfg_config_mode"),
    )
    op.create_table(
        "mfg_config_assets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("config_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_config_products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("uri", sa.Text()),
        sa.Column("status", sa.String(20), nullable=False, server_default="missing"),
        sa.CheckConstraint("kind IN ('glb', 'gltf', 'texture', 'preview')", name="ck_mfg_config_asset_kind"),
        sa.CheckConstraint("status IN ('missing', 'draft', 'approved')", name="ck_mfg_config_asset_status"),
    )
    op.create_table(
        "mfg_config_panels",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("config_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_config_products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("material_slot", sa.String(120)),
        sa.Column("locked", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "mfg_config_options",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("config_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_config_products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("price_delta", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("config_id", "code", name="uq_mfg_config_option"),
    )
    op.create_table(
        "mfg_config_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("config_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_config_products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("left_option_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_config_options.id", ondelete="CASCADE"), nullable=False),
        sa.Column("right_option_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_config_options.id", ondelete="CASCADE"), nullable=False),
        sa.Column("relation", sa.String(20), nullable=False, server_default="incompatible"),
    )
    op.create_table(
        "mfg_saved_designs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("config_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_config_products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_customers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="draft"),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("selections", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("price_total", sa.Numeric(12, 2)),
        sa.Column("price_state", sa.String(20), nullable=False, server_default="quote_required"),
        sa.CheckConstraint("status IN ('draft', 'submitted', 'changes_requested', 'approved', 'converted', 'archived')", name="ck_mfg_design_status"),
    )
    op.create_table(
        "mfg_measurements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
    )


def downgrade() -> None:
    for name in (
        "mfg_measurements",
        "mfg_saved_designs",
        "mfg_config_rules",
        "mfg_config_options",
        "mfg_config_panels",
        "mfg_config_assets",
        "mfg_config_products",
    ):
        op.drop_table(name)
