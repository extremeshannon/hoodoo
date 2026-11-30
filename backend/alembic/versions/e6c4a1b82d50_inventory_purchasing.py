"""Inventory ledger, purchasing, and receiving. Shop stock is not copied.

Revision ID: e6c4a1b82d50
Revises: d5a1e8c04b27
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "e6c4a1b82d50"
down_revision = "d5a1e8c04b27"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mfg_customers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("branding_customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_branding_customers.id", ondelete="RESTRICT")),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("kind IN ('individual', 'business', 'wholesale', 'retail')", name="ck_mfg_customer_kind"),
        sa.UniqueConstraint("branding_customer_id", name="uq_mfg_customer_branding"),
        sa.UniqueConstraint("user_id", name="uq_mfg_customer_user"),
    )
    op.add_column("mfg_storage_locations", sa.Column("barcode", sa.String(80)))
    op.add_column("mfg_storage_locations", sa.Column("photo_file_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_files.id", ondelete="SET NULL")))
    op.create_index("uq_mfg_location_barcode", "mfg_storage_locations", ["barcode"], unique=True, postgresql_where=sa.text("barcode IS NOT NULL"))
    op.create_table(
        "mfg_inventory_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(40), nullable=False, unique=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("item_class", sa.String(40), nullable=False),
        sa.Column("stock_policy", sa.String(20), nullable=False, server_default="stocked"),
        sa.Column("tracking", sa.String(20), nullable=False, server_default="none"),
        sa.Column("material_variant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_material_variants.id", ondelete="RESTRICT")),
        sa.Column("thread_variant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_thread_variants.id", ondelete="RESTRICT")),
        sa.Column("mfg_variant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_product_variants.id", ondelete="RESTRICT")),
        sa.Column("stock_unit_id", sa.SmallInteger(), sa.ForeignKey("mfg_units.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("owner_customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_customers.id", ondelete="RESTRICT")),
        sa.Column("avg_unit_cost", sa.Numeric(18, 6)),
        sa.Column("avg_cost_known", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("last_purchase_cost", sa.Numeric(18, 6)),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("notes", sa.Text()),
        sa.CheckConstraint("stock_policy IN ('stocked', 'non_stocked', 'made_to_order', 'quote_required')", name="ck_mfg_item_policy"),
        sa.CheckConstraint("tracking IN ('none', 'lot', 'physical')", name="ck_mfg_item_tracking"),
        sa.CheckConstraint(
            "(material_variant_id IS NOT NULL)::int + (thread_variant_id IS NOT NULL)::int + (mfg_variant_id IS NOT NULL)::int <= 1",
            name="ck_mfg_item_one_master",
        ),
    )
    op.create_table(
        "mfg_item_conversions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("item_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_inventory_items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("from_unit_id", sa.SmallInteger(), sa.ForeignKey("mfg_units.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("to_unit_id", sa.SmallInteger(), sa.ForeignKey("mfg_units.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("factor", sa.Numeric(18, 8), nullable=False),
        sa.Column("notes", sa.Text()),
        sa.UniqueConstraint("item_id", "from_unit_id", "to_unit_id", name="uq_mfg_item_conversion"),
        sa.CheckConstraint("factor > 0", name="ck_mfg_conversion_factor"),
    )
    op.create_table(
        "mfg_purchase_orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("number", sa.String(40), nullable=False, unique=True),
        sa.Column("supplier_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_suppliers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="draft"),
        sa.Column("order_date", sa.Date()),
        sa.Column("expected_on", sa.Date()),
        sa.Column("payment_terms", sa.String(120)),
        sa.Column("shipping_method", sa.String(120)),
        sa.Column("tracking", sa.String(120)),
        sa.Column("supplier_reference", sa.String(120)),
        sa.Column("currency", sa.CHAR(3), nullable=False, server_default="USD"),
        sa.Column("notes", sa.Text()),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "status IN ('draft', 'awaiting_approval', 'approved', 'ordered', 'partially_received', 'received', 'closed', 'cancelled')",
            name="ck_mfg_po_status",
        ),
    )
    op.create_table(
        "mfg_purchase_order_lines",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("purchase_order_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_purchase_orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("item_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_inventory_items.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("description", sa.String(255), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("unit_id", sa.SmallInteger(), sa.ForeignKey("mfg_units.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("unit_price", sa.Numeric(18, 6)),
        sa.Column("discount_amount", sa.Numeric(18, 6), nullable=False, server_default="0"),
        sa.Column("tax_amount", sa.Numeric(18, 6), nullable=False, server_default="0"),
        sa.Column("qty_received", sa.Numeric(18, 6), nullable=False, server_default="0"),
        sa.Column("notes", sa.Text()),
        sa.CheckConstraint("quantity > 0", name="ck_mfg_po_line_qty"),
    )
    op.create_table(
        "mfg_receipts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("purchase_order_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_purchase_orders.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("received_on", sa.Date()),
        sa.Column("packing_slip", sa.String(120)),
        sa.Column("supplier_invoice", sa.String(120)),
        sa.Column("freight_amount", sa.Numeric(18, 6)),
        sa.Column("freight_method", sa.String(20)),
        sa.Column("notes", sa.Text()),
        sa.Column("posted_at", sa.DateTime(timezone=True)),
        sa.Column("posted_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.CheckConstraint("status IN ('draft', 'posted', 'reversed')", name="ck_mfg_receipt_status"),
        sa.CheckConstraint("freight_method IS NULL OR freight_method IN ('quantity', 'value', 'weight', 'manual')", name="ck_mfg_freight_method"),
    )
    op.create_table(
        "mfg_receipt_lines",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("receipt_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_receipts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("purchase_order_line_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_purchase_order_lines.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("location_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_storage_locations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("accepted_qty", sa.Numeric(18, 6), nullable=False, server_default="0"),
        sa.Column("damaged_qty", sa.Numeric(18, 6), nullable=False, server_default="0"),
        sa.Column("rejected_qty", sa.Numeric(18, 6), nullable=False, server_default="0"),
        sa.Column("unit_cost", sa.Numeric(18, 6)),
        sa.Column("freight_amount", sa.Numeric(18, 6)),
        sa.Column("landed_unit_cost", sa.Numeric(18, 6)),
        sa.Column("weight", sa.Numeric(18, 6)),
        sa.Column("lot_code", sa.String(80)),
        sa.Column("physical_code", sa.String(80)),
        sa.Column("allow_over", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.CheckConstraint("accepted_qty >= 0 AND damaged_qty >= 0 AND rejected_qty >= 0", name="ck_mfg_receipt_qty"),
    )
    op.create_table(
        "mfg_inventory_lots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("item_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_inventory_items.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("lot_number", sa.String(80), nullable=False),
        sa.Column("supplier_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_suppliers.id", ondelete="SET NULL")),
        sa.Column("receipt_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_receipts.id", ondelete="SET NULL")),
        sa.Column("location_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_storage_locations.id", ondelete="SET NULL")),
        sa.Column("original_qty", sa.Numeric(18, 6)),
        sa.Column("inspection_status", sa.String(20), nullable=False, server_default="accepted"),
        sa.Column("expires_on", sa.Date()),
        sa.Column("notes", sa.Text()),
        sa.UniqueConstraint("item_id", "lot_number", name="uq_mfg_lot_number"),
        sa.CheckConstraint("inspection_status IN ('pending', 'accepted', 'rejected', 'quarantine')", name="ck_mfg_lot_inspection"),
    )
    op.create_table(
        "mfg_physical_units",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("item_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_inventory_items.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("parent_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_physical_units.id", ondelete="RESTRICT")),
        sa.Column("lot_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_inventory_lots.id", ondelete="SET NULL")),
        sa.Column("code", sa.String(80), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("location_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_storage_locations.id", ondelete="SET NULL")),
        sa.Column("original_qty", sa.Numeric(18, 6), nullable=False),
        sa.Column("remaining_qty", sa.Numeric(18, 6), nullable=False),
        sa.Column("unit_cost", sa.Numeric(18, 6)),
        sa.Column("condition", sa.String(20), nullable=False, server_default="available"),
        sa.Column("inspection_status", sa.String(20), nullable=False, server_default="accepted"),
        sa.Column("expires_on", sa.Date()),
        sa.UniqueConstraint("item_id", "code", name="uq_mfg_physical_code"),
        sa.CheckConstraint("kind IN ('roll', 'partial_roll', 'remnant', 'cone', 'spool', 'webbing_roll', 'serialized', 'container', 'other')", name="ck_mfg_physical_kind"),
        sa.CheckConstraint("condition IN ('available', 'damaged', 'quarantine', 'rejected', 'expired')", name="ck_mfg_physical_condition"),
        sa.CheckConstraint("original_qty >= 0 AND remaining_qty >= 0 AND remaining_qty <= original_qty", name="ck_mfg_physical_qty"),
    )
    op.create_table(
        "mfg_inventory_ledger",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("item_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_inventory_items.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("txn_type", sa.String(40), nullable=False),
        sa.Column("on_hand_delta", sa.Numeric(18, 6), nullable=False, server_default="0"),
        sa.Column("reserved_delta", sa.Numeric(18, 6), nullable=False, server_default="0"),
        sa.Column("incoming_delta", sa.Numeric(18, 6), nullable=False, server_default="0"),
        sa.Column("damaged_delta", sa.Numeric(18, 6), nullable=False, server_default="0"),
        sa.Column("quarantine_delta", sa.Numeric(18, 6), nullable=False, server_default="0"),
        sa.Column("unit_id", sa.SmallInteger(), sa.ForeignKey("mfg_units.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("input_qty", sa.Numeric(18, 6), nullable=False),
        sa.Column("conversion_factor", sa.Numeric(18, 8), nullable=False),
        sa.Column("location_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_storage_locations.id", ondelete="RESTRICT")),
        sa.Column("lot_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_inventory_lots.id", ondelete="RESTRICT")),
        sa.Column("physical_unit_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_physical_units.id", ondelete="RESTRICT")),
        sa.Column("unit_cost", sa.Numeric(18, 6)),
        sa.Column("currency", sa.CHAR(3), nullable=False, server_default="USD"),
        sa.Column("source_type", sa.String(40)),
        sa.Column("source_id", sa.String(80)),
        sa.Column("reason", sa.String(255)),
        sa.Column("notes", sa.Text()),
        sa.Column("idempotency_key", sa.String(120), nullable=False, unique=True),
        sa.Column("reverses_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_inventory_ledger.id", ondelete="RESTRICT")),
        sa.Column("group_id", postgresql.UUID(as_uuid=True)),
        sa.Column("posted_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("posted_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "txn_type IN ('opening_balance', 'purchase_receipt', 'purchase_return', 'inventory_transfer', 'production_reservation', 'reservation_release', 'production_consumption', 'production_output', 'sales_reservation', 'sales_fulfillment', 'customer_return', 'inventory_adjustment', 'damage', 'scrap', 'waste', 'cycle_count_correction', 'incoming')",
            name="ck_mfg_ledger_type",
        ),
    )
    op.create_index("ix_mfg_ledger_item", "mfg_inventory_ledger", ["item_id"])
    op.execute(
        """
        CREATE FUNCTION mfg_guard_ledger() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'posted inventory transactions cannot be edited or deleted';
        END;
        $$ LANGUAGE plpgsql;
        CREATE TRIGGER mfg_inventory_ledger_guard
            BEFORE UPDATE OR DELETE ON mfg_inventory_ledger
            FOR EACH ROW EXECUTE FUNCTION mfg_guard_ledger();
        """
    )
    op.create_table(
        "mfg_reorder_rules",
        sa.Column("item_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_inventory_items.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("minimum_qty", sa.Numeric(18, 6)),
        sa.Column("preferred_qty", sa.Numeric(18, 6)),
        sa.Column("maximum_qty", sa.Numeric(18, 6)),
        sa.Column("reorder_qty", sa.Numeric(18, 6)),
        sa.Column("supplier_minimum", sa.Numeric(18, 6)),
        sa.Column("lead_days", sa.Integer()),
        sa.Column("safety_qty", sa.Numeric(18, 6)),
        sa.Column("preferred_supplier_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_suppliers.id", ondelete="SET NULL")),
    )
    op.create_table(
        "mfg_stock_counts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("blind", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("location_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_storage_locations.id", ondelete="SET NULL")),
        sa.Column("item_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_inventory_items.id", ondelete="SET NULL")),
        sa.Column("reason", sa.String(255)),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("approved_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("kind IN ('full', 'cycle', 'location', 'item')", name="ck_mfg_count_kind"),
        sa.CheckConstraint("status IN ('draft', 'submitted', 'approved')", name="ck_mfg_count_status"),
    )
    op.create_table(
        "mfg_stock_count_lines",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("count_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_stock_counts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("item_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_inventory_items.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("location_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_storage_locations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("expected_qty", sa.Numeric(18, 6)),
        sa.Column("counted_qty", sa.Numeric(18, 6), nullable=False),
        sa.Column("variance_qty", sa.Numeric(18, 6)),
        sa.UniqueConstraint("count_id", "item_id", "location_id", name="uq_mfg_count_line"),
    )
    op.create_table(
        "mfg_retail_stock_policies",
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("source", sa.String(30), nullable=False, server_default="retail"),
        sa.CheckConstraint("source IN ('retail', 'manufacturing', 'made_to_order', 'non_stocked', 'quote_required')", name="ck_mfg_retail_source"),
    )
    op.execute(
        """
        ALTER TABLE mfg_units DROP CONSTRAINT IF EXISTS mfg_units_dimension_check;
        ALTER TABLE mfg_units ADD CONSTRAINT mfg_units_dimension_check
            CHECK (dimension IN ('length', 'area', 'mass', 'count', 'time', 'volume'));
        INSERT INTO mfg_retail_stock_policies (product_id, source)
        SELECT id, 'retail' FROM products;
        INSERT INTO mfg_units (id, code, name, system, dimension, to_base_factor)
        SELECT COALESCE((SELECT MAX(id) FROM mfg_units), 0) + row_number() OVER (ORDER BY code), code, name, system, dimension, factor
        FROM (VALUES
            ('roll', 'Roll', 'independent', 'count', 1),
            ('box', 'Box', 'independent', 'count', 1),
            ('ml', 'Millilitre', 'metric', 'volume', 1),
            ('floz', 'Fluid ounce', 'imperial', 'volume', 29.57352956),
            ('gal', 'Gallon', 'imperial', 'volume', 3785.411784)
        ) AS extra(code, name, system, dimension, factor)
        WHERE NOT EXISTS (SELECT 1 FROM mfg_units WHERE mfg_units.code = extra.code);
        INSERT INTO mfg_permissions (id, code, description)
        SELECT COALESCE((SELECT MAX(id) FROM mfg_permissions), 0) + 1, 'mfg.purchasing', 'Create purchase orders'
        WHERE NOT EXISTS (SELECT 1 FROM mfg_permissions WHERE code = 'mfg.purchasing');
        """
    )


def downgrade() -> None:
    op.execute("DELETE FROM mfg_permissions WHERE code = 'mfg.purchasing'")
    op.execute("DROP TRIGGER IF EXISTS mfg_inventory_ledger_guard ON mfg_inventory_ledger")
    op.execute("DROP FUNCTION IF EXISTS mfg_guard_ledger()")
    op.drop_table("mfg_retail_stock_policies")
    op.drop_table("mfg_stock_count_lines")
    op.drop_table("mfg_stock_counts")
    op.drop_table("mfg_reorder_rules")
    op.drop_table("mfg_inventory_ledger")
    op.drop_table("mfg_physical_units")
    op.drop_table("mfg_inventory_lots")
    op.drop_table("mfg_receipt_lines")
    op.drop_table("mfg_receipts")
    op.drop_table("mfg_purchase_order_lines")
    op.drop_table("mfg_purchase_orders")
    op.drop_table("mfg_item_conversions")
    op.drop_table("mfg_inventory_items")
    op.drop_index("uq_mfg_location_barcode", table_name="mfg_storage_locations")
    op.drop_column("mfg_storage_locations", "photo_file_id")
    op.drop_column("mfg_storage_locations", "barcode")
    op.drop_table("mfg_customers")
