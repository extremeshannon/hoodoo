"""Customers, quotes, invoices, and payments. Live charges stay off.

Revision ID: f7d8b2c41e60
Revises: e6c4a1b82d50
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "f7d8b2c41e60"
down_revision = "e6c4a1b82d50"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mfg_sales_settings",
        sa.Column("id", sa.SmallInteger(), primary_key=True),
        sa.Column("portal_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("live_payments_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.CheckConstraint("id = 1", name="ck_mfg_sales_settings_singleton"),
    )
    op.execute("INSERT INTO mfg_sales_settings (id, portal_enabled, live_payments_enabled) VALUES (1, false, false)")
    op.create_table(
        "mfg_customer_contacts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("email", sa.String(320)),
        sa.Column("phone", sa.String(40)),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("can_access_portal", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "mfg_customer_addresses",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("lines", sa.Text(), nullable=False),
        sa.Column("region", sa.String(80)),
        sa.Column("postal_code", sa.String(20)),
        sa.Column("country", sa.String(80)),
        sa.CheckConstraint("kind IN ('billing', 'shipping')", name="ck_mfg_address_kind"),
    )
    op.create_table(
        "mfg_tax_exemptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("jurisdiction", sa.String(80), nullable=False),
        sa.Column("certificate", sa.String(80)),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_table(
        "mfg_tax_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("jurisdiction", sa.String(80), nullable=False),
        sa.Column("category", sa.String(40), nullable=False, server_default="general"),
        sa.Column("rate", sa.Numeric(8, 6), nullable=False),
        sa.Column("shipping_taxable", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("jurisdiction", "category", name="uq_mfg_tax_rule"),
    )
    op.create_table(
        "mfg_quotes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("number", sa.String(40), nullable=False, unique=True),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_customers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("jurisdiction", sa.String(80)),
        sa.Column("expires_on", sa.Date()),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('draft', 'sent', 'viewed', 'accepted', 'rejected', 'expired', 'converted')", name="ck_mfg_quote_status"),
    )
    op.create_table(
        "mfg_quote_lines",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("quote_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_quotes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("description", sa.String(255), nullable=False),
        sa.Column("quantity", sa.Numeric(12, 2), nullable=False),
        sa.Column("unit_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("taxable", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("inventory_item_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_inventory_items.id", ondelete="SET NULL")),
        sa.Column("price_break_qty", sa.Numeric(12, 2)),
        sa.Column("price_break_price", sa.Numeric(12, 2)),
    )
    op.create_table(
        "mfg_sales_orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("number", sa.String(40), nullable=False, unique=True),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_customers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("quote_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_quotes.id", ondelete="RESTRICT")),
        sa.Column("quote_revision", sa.Integer()),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("fulfillment", sa.String(20), nullable=False, server_default="pickup"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('open', 'partial', 'fulfilled', 'cancelled')", name="ck_mfg_sales_order_status"),
        sa.CheckConstraint("fulfillment IN ('pickup', 'ship', 'deposit')", name="ck_mfg_sales_fulfillment"),
    )
    op.create_table(
        "mfg_sales_order_lines",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("sales_order_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_sales_orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("description", sa.String(255), nullable=False),
        sa.Column("quantity", sa.Numeric(12, 2), nullable=False),
        sa.Column("unit_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("taxable", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("inventory_item_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_inventory_items.id", ondelete="SET NULL")),
        sa.Column("qty_invoiced", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("reserved", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "mfg_invoices",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("number", sa.String(40), nullable=False, unique=True),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_customers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("sales_order_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_sales_orders.id", ondelete="RESTRICT")),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("jurisdiction", sa.String(80)),
        sa.Column("subtotal", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("shipping_amount", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("tax_amount", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("tax_state", sa.String(30), nullable=False, server_default="not_configured"),
        sa.Column("total", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("due_on", sa.Date()),
        sa.Column("issued_at", sa.DateTime(timezone=True)),
        sa.Column("notes", sa.Text()),
        sa.CheckConstraint("kind IN ('standard', 'deposit', 'progress', 'partial', 'final', 'credit', 'refund')", name="ck_mfg_invoice_kind"),
        sa.CheckConstraint("status IN ('draft', 'issued', 'void')", name="ck_mfg_invoice_status"),
    )
    op.create_table(
        "mfg_invoice_lines",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("invoice_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_invoices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sales_order_line_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_sales_order_lines.id", ondelete="RESTRICT")),
        sa.Column("description", sa.String(255), nullable=False),
        sa.Column("quantity", sa.Numeric(12, 2), nullable=False),
        sa.Column("unit_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("taxable", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.execute(
        """
        CREATE FUNCTION mfg_guard_invoice() RETURNS trigger AS $$
        BEGIN
            IF OLD.status = 'void' THEN
                RAISE EXCEPTION 'voided invoices cannot be edited';
            END IF;
            IF OLD.status = 'issued' AND NOT (NEW.status = 'void' AND NEW.total = OLD.total AND NEW.subtotal = OLD.subtotal AND NEW.tax_amount = OLD.tax_amount) THEN
                RAISE EXCEPTION 'issued invoices are immutable';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        CREATE TRIGGER mfg_invoices_guard
            BEFORE UPDATE ON mfg_invoices
            FOR EACH ROW EXECUTE FUNCTION mfg_guard_invoice();
        """
    )
    op.create_table(
        "mfg_payments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_customers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("method", sa.String(20), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("external_reference", sa.String(120)),
        sa.Column("event_id", sa.String(120), unique=True),
        sa.Column("posted_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("method IN ('cash', 'check', 'card', 'debit', 'ach', 'external', 'store_credit', 'other')", name="ck_mfg_payment_method"),
        sa.CheckConstraint("amount > 0", name="ck_mfg_payment_amount"),
    )
    op.create_table(
        "mfg_payment_allocations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("payment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_payments.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("invoice_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_invoices.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.UniqueConstraint("payment_id", "invoice_id", name="uq_mfg_payment_invoice"),
        sa.CheckConstraint("amount > 0", name="ck_mfg_allocation_amount"),
    )
    op.execute(
        """
        INSERT INTO mfg_permissions (id, code, description)
        SELECT COALESCE((SELECT MAX(id) FROM mfg_permissions), 0) + 1, 'mfg.sales', 'Manage quotes, orders, and invoices'
        WHERE NOT EXISTS (SELECT 1 FROM mfg_permissions WHERE code = 'mfg.sales');
        """
    )


def downgrade() -> None:
    op.execute("DELETE FROM mfg_permissions WHERE code = 'mfg.sales'")
    op.drop_table("mfg_payment_allocations")
    op.drop_table("mfg_payments")
    op.execute("DROP TRIGGER IF EXISTS mfg_invoices_guard ON mfg_invoices")
    op.execute("DROP FUNCTION IF EXISTS mfg_guard_invoice()")
    op.drop_table("mfg_invoice_lines")
    op.drop_table("mfg_invoices")
    op.drop_table("mfg_sales_order_lines")
    op.drop_table("mfg_sales_orders")
    op.drop_table("mfg_quote_lines")
    op.drop_table("mfg_quotes")
    op.drop_table("mfg_tax_rules")
    op.drop_table("mfg_tax_exemptions")
    op.drop_table("mfg_customer_addresses")
    op.drop_table("mfg_customer_contacts")
    op.drop_table("mfg_sales_settings")
