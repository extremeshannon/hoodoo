"""Store listings, promotions, and checkout sessions. The public storefront stays off.

Revision ID: d1b8e3c47f20
Revises: c0a7e4f16b91
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "d1b8e3c47f20"
down_revision = "c0a7e4f16b91"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mfg_store_settings",
        sa.Column("id", sa.SmallInteger(), primary_key=True),
        sa.Column("public_storefront", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("live_payments_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("email_delivery", sa.String(20), nullable=False, server_default="sink"),
    )
    op.execute("INSERT INTO mfg_store_settings (id, public_storefront, live_payments_enabled, email_delivery) VALUES (1, false, false, 'sink')")
    op.create_table(
        "mfg_listings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_products.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("retail_price", sa.Numeric(12, 2)),
        sa.Column("wholesale_price", sa.Numeric(12, 2)),
        sa.Column("checklist", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.CheckConstraint("status IN ('draft', 'preview', 'scheduled', 'published', 'unpublished', 'archived')", name="ck_mfg_listing_status"),
    )
    op.create_table(
        "mfg_promotions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(40), nullable=False, unique=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("ends_on", sa.Date()),
        sa.Column("min_order", sa.Numeric(12, 2)),
        sa.Column("usage_limit", sa.Integer()),
        sa.Column("used_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("stacks", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.CheckConstraint("kind IN ('percent', 'fixed', 'free_shipping')", name="ck_mfg_promotion_kind"),
    )
    op.create_table(
        "mfg_wholesale_applications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.CheckConstraint("status IN ('pending', 'approved', 'rejected')", name="ck_mfg_wholesale_status"),
    )
    op.create_table(
        "mfg_checkout_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("idempotency_key", sa.String(80), nullable=False, unique=True),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_customers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("sales_order_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_sales_orders.id", ondelete="RESTRICT")),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("total", sa.Numeric(12, 2)),
        sa.Column("discount", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("client_price_ignored", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("external_sent", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "mfg_cart_holds",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("listing_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_listings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("quantity", sa.Numeric(12, 2), nullable=False),
        sa.Column("reserved", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "mfg_email_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("template", sa.String(40), nullable=False),
        sa.Column("to_address", sa.String(320), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("external_sent", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="1"),
    )


def downgrade() -> None:
    op.drop_table("mfg_email_messages")
    op.drop_table("mfg_cart_holds")
    op.drop_table("mfg_checkout_sessions")
    op.drop_table("mfg_wholesale_applications")
    op.drop_table("mfg_promotions")
    op.drop_table("mfg_listings")
    op.drop_table("mfg_store_settings")
