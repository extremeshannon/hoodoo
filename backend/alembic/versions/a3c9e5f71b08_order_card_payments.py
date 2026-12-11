"""Web orders: card payment through Stripe (payment status, mode, PaymentIntent id, amount, paid time).

Additive only. Existing orders become payment_status 'unpaid'.

Revision ID: a3c9e5f71b08
Revises: d4e2a9c7b1f0
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "a3c9e5f71b08"
down_revision = "d4e2a9c7b1f0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("payment_status", sa.String(20), nullable=False, server_default="unpaid"))
    op.add_column("orders", sa.Column("payment_mode", sa.String(8), nullable=True))
    op.add_column("orders", sa.Column("payment_intent_id", sa.String(80), nullable=True))
    op.add_column("orders", sa.Column("amount_paid", sa.Numeric(12, 2), nullable=True))
    op.add_column("orders", sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_orders_payment_intent_id", "orders", ["payment_intent_id"])


def downgrade() -> None:
    op.drop_index("ix_orders_payment_intent_id", table_name="orders")
    for col in ("paid_at", "amount_paid", "payment_intent_id", "payment_mode", "payment_status"):
        op.drop_column("orders", col)
