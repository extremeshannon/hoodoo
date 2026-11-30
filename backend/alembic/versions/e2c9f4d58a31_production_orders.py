"""Production orders, labor, and inspection. No shop work centers are seeded.

Revision ID: e2c9f4d58a31
Revises: d1b8e3c47f20
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "e2c9f4d58a31"
down_revision = "d1b8e3c47f20"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mfg_work_centers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(40), nullable=False, unique=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="not_configured"),
    )
    op.create_table(
        "mfg_work_orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("number", sa.String(40), nullable=False, unique=True),
        sa.Column("origin", sa.String(30), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("sales_order_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_sales_orders.id", ondelete="SET NULL")),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_customers.id", ondelete="SET NULL")),
        sa.Column("quantity", sa.Numeric(12, 2), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="draft"),
        sa.Column("accepted_qty", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("rejected_qty", sa.Numeric(12, 2), nullable=False, server_default="0"),
    )
    op.create_table(
        "mfg_work_order_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("work_order_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_work_orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("from_status", sa.String(30), nullable=False),
        sa.Column("to_status", sa.String(30), nullable=False),
        sa.Column("reason", sa.Text()),
    )
    op.create_table(
        "mfg_work_operations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("work_order_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_work_orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="ready"),
        sa.Column("completed_qty", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("rejected_qty", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("work_center_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_work_centers.id", ondelete="SET NULL")),
    )
    op.create_table(
        "mfg_labor_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("operation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_work_operations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("minutes", sa.Numeric(12, 2), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("hourly_rate", sa.Numeric(12, 2)),
        sa.Column("cost", sa.Numeric(12, 2)),
        sa.Column("cost_state", sa.String(20), nullable=False),
    )
    op.create_table(
        "mfg_inspections",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("work_order_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_work_orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("result", sa.String(20), nullable=False),
        sa.Column("tolerance", sa.String(80)),
        sa.Column("seq", sa.Integer(), nullable=False, server_default="1"),
    )
    op.create_table(
        "mfg_nonconformances",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("work_order_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_work_orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("quantity", sa.Numeric(12, 2), nullable=False),
        sa.Column("disposition", sa.String(20), nullable=False, server_default="open"),
    )


def downgrade() -> None:
    for name in ("mfg_nonconformances", "mfg_inspections", "mfg_labor_entries", "mfg_work_operations", "mfg_work_order_events", "mfg_work_orders", "mfg_work_centers"):
        op.drop_table(name)
