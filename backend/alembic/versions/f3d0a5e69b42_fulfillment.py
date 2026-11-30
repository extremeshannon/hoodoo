"""Fulfillment, manual shipping rates, and returns. No carrier is billed.

Revision ID: f3d0a5e69b42
Revises: e2c9f4d58a31
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "f3d0a5e69b42"
down_revision = "e2c9f4d58a31"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mfg_ship_rates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("zone", sa.String(40), nullable=False, unique=True),
        sa.Column("amount", sa.Numeric(12, 2)),
        sa.Column("source", sa.String(20), nullable=False, server_default="manual"),
    )
    op.create_table(
        "mfg_fulfillments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("idempotency_key", sa.String(80), nullable=False, unique=True),
        sa.Column("sales_order_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_sales_orders.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("sales_order_line_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_sales_order_lines.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("quantity", sa.Numeric(12, 2), nullable=False),
        sa.Column("method", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("posted", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "mfg_shipments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("fulfillment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_fulfillments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(20), nullable=False, server_default="mock"),
        sa.Column("tracking_number", sa.String(80)),
        sa.Column("carrier_billed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "mfg_tracking_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("shipment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_shipments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(40), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("event_key", sa.String(80), nullable=False, unique=True),
    )
    op.create_table(
        "mfg_returns",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("sales_order_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_sales_orders.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("item_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_inventory_items.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("quantity", sa.Numeric(12, 2), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="requested"),
        sa.Column("refund_processed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    for name in ("mfg_returns", "mfg_tracking_events", "mfg_shipments", "mfg_fulfillments", "mfg_ship_rates"):
        op.drop_table(name)
