"""Inventory and purchasing records. Shop product rows are not stock records."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import CHAR, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class MfgCustomer(Base):
    __tablename__ = "mfg_customers"
    __table_args__ = (
        UniqueConstraint("branding_customer_id", name="uq_mfg_customer_branding"),
        UniqueConstraint("user_id", name="uq_mfg_customer_user"),
        CheckConstraint("kind IN ('individual', 'business', 'wholesale', 'retail')", name="ck_mfg_customer_kind"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    branding_customer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_branding_customers.id", ondelete="RESTRICT"))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    # The same customer on the shared HHIO + Hoodoo list (loft.customers; see app/shared_customers.py).
    loft_customer_id: Mapped[int | None] = mapped_column(Integer, unique=True)
    notes: Mapped[str | None] = mapped_column(Text)
    payment_terms: Mapped[str] = mapped_column(String(30), nullable=False, default="due_on_receipt", server_default="due_on_receipt")
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgInventoryItem(Base):
    __tablename__ = "mfg_inventory_items"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    item_class: Mapped[str] = mapped_column(String(40), nullable=False)
    stock_policy: Mapped[str] = mapped_column(String(20), nullable=False, default="stocked")
    tracking: Mapped[str] = mapped_column(String(20), nullable=False, default="none")
    material_variant_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_material_variants.id", ondelete="RESTRICT"))
    thread_variant_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_thread_variants.id", ondelete="RESTRICT"))
    mfg_variant_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_product_variants.id", ondelete="RESTRICT"))
    stock_unit_id: Mapped[int] = mapped_column(ForeignKey("mfg_units.id", ondelete="RESTRICT"), nullable=False)
    owner_customer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_customers.id", ondelete="RESTRICT"))
    avg_unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    avg_cost_known: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_purchase_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str | None] = mapped_column(Text)


class MfgItemConversion(Base):
    __tablename__ = "mfg_item_conversions"
    __table_args__ = (UniqueConstraint("item_id", "from_unit_id", "to_unit_id", name="uq_mfg_item_conversion"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_inventory_items.id", ondelete="CASCADE"), nullable=False)
    from_unit_id: Mapped[int] = mapped_column(ForeignKey("mfg_units.id", ondelete="RESTRICT"), nullable=False)
    to_unit_id: Mapped[int] = mapped_column(ForeignKey("mfg_units.id", ondelete="RESTRICT"), nullable=False)
    factor: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)


class MfgPurchaseOrder(Base):
    __tablename__ = "mfg_purchase_orders"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    supplier_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_suppliers.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft")
    order_date: Mapped[date | None] = mapped_column(Date)
    expected_on: Mapped[date | None] = mapped_column(Date)
    payment_terms: Mapped[str | None] = mapped_column(String(120))
    shipping_method: Mapped[str | None] = mapped_column(String(120))
    tracking: Mapped[str | None] = mapped_column(String(120))
    supplier_reference: Mapped[str | None] = mapped_column(String(120))
    ship_to: Mapped[str | None] = mapped_column(Text)
    shipping_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"), server_default="0")
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"), server_default="0")
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_to: Mapped[str | None] = mapped_column(String(320))
    ordered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    division: Mapped[str] = mapped_column(String(20), nullable=False, default="forge", server_default="forge")  # forge or loft
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False, default="USD")
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgPurchaseOrderLine(Base):
    __tablename__ = "mfg_purchase_order_lines"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    purchase_order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_purchase_orders.id", ondelete="CASCADE"), nullable=False)
    item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_inventory_items.id", ondelete="RESTRICT"))  # None = not a stock item
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    supplier_part_number: Mapped[str | None] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    unit_id: Mapped[int] = mapped_column(ForeignKey("mfg_units.id", ondelete="RESTRICT"), nullable=False)
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False, default=Decimal("0"))
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False, default=Decimal("0"))
    qty_received: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False, default=Decimal("0"))
    notes: Mapped[str | None] = mapped_column(Text)


class MfgReceipt(Base):
    __tablename__ = "mfg_receipts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    purchase_order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_purchase_orders.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    received_on: Mapped[date | None] = mapped_column(Date)
    packing_slip: Mapped[str | None] = mapped_column(String(120))
    supplier_invoice: Mapped[str | None] = mapped_column(String(120))
    freight_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    freight_method: Mapped[str | None] = mapped_column(String(20))
    notes: Mapped[str | None] = mapped_column(Text)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    posted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class MfgReceiptLine(Base):
    __tablename__ = "mfg_receipt_lines"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    receipt_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_receipts.id", ondelete="CASCADE"), nullable=False)
    purchase_order_line_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_purchase_order_lines.id", ondelete="RESTRICT"), nullable=False)
    location_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_storage_locations.id", ondelete="RESTRICT"), nullable=False)
    accepted_qty: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False, default=Decimal("0"))
    damaged_qty: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False, default=Decimal("0"))
    rejected_qty: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False, default=Decimal("0"))
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    freight_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    landed_unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    weight: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    lot_code: Mapped[str | None] = mapped_column(String(80))
    physical_code: Mapped[str | None] = mapped_column(String(80))
    allow_over: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class MfgInventoryLot(Base):
    __tablename__ = "mfg_inventory_lots"
    __table_args__ = (UniqueConstraint("item_id", "lot_number", name="uq_mfg_lot_number"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_inventory_items.id", ondelete="RESTRICT"), nullable=False)
    lot_number: Mapped[str] = mapped_column(String(80), nullable=False)
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_suppliers.id", ondelete="SET NULL"))
    receipt_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_receipts.id", ondelete="SET NULL"))
    location_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_storage_locations.id", ondelete="SET NULL"))
    original_qty: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    inspection_status: Mapped[str] = mapped_column(String(20), nullable=False, default="accepted")
    expires_on: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)


class MfgPhysicalUnit(Base):
    __tablename__ = "mfg_physical_units"
    __table_args__ = (UniqueConstraint("item_id", "code", name="uq_mfg_physical_code"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_inventory_items.id", ondelete="RESTRICT"), nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_physical_units.id", ondelete="RESTRICT"))
    lot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_inventory_lots.id", ondelete="SET NULL"))
    code: Mapped[str] = mapped_column(String(80), nullable=False)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    location_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_storage_locations.id", ondelete="SET NULL"))
    original_qty: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    remaining_qty: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    condition: Mapped[str] = mapped_column(String(20), nullable=False, default="available")
    inspection_status: Mapped[str] = mapped_column(String(20), nullable=False, default="accepted")
    expires_on: Mapped[date | None] = mapped_column(Date)
    quantity_state: Mapped[str] = mapped_column(String(20), nullable=False, default="measured")


class MfgInventoryLedger(Base):
    __tablename__ = "mfg_inventory_ledger"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_inventory_items.id", ondelete="RESTRICT"), nullable=False, index=True)
    txn_type: Mapped[str] = mapped_column(String(40), nullable=False)
    on_hand_delta: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False, default=Decimal("0"))
    reserved_delta: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False, default=Decimal("0"))
    incoming_delta: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False, default=Decimal("0"))
    damaged_delta: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False, default=Decimal("0"))
    quarantine_delta: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False, default=Decimal("0"))
    unit_id: Mapped[int] = mapped_column(ForeignKey("mfg_units.id", ondelete="RESTRICT"), nullable=False)
    input_qty: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    conversion_factor: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    location_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_storage_locations.id", ondelete="RESTRICT"))
    lot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_inventory_lots.id", ondelete="RESTRICT"))
    physical_unit_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_physical_units.id", ondelete="RESTRICT"))
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False, default="USD")
    source_type: Mapped[str | None] = mapped_column(String(40))
    source_id: Mapped[str | None] = mapped_column(String(80))
    reason: Mapped[str | None] = mapped_column(String(255))
    notes: Mapped[str | None] = mapped_column(Text)
    idempotency_key: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    reverses_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_inventory_ledger.id", ondelete="RESTRICT"))
    group_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    posted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    posted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgReorderRule(Base):
    __tablename__ = "mfg_reorder_rules"

    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_inventory_items.id", ondelete="CASCADE"), primary_key=True)
    minimum_qty: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    preferred_qty: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    maximum_qty: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    reorder_qty: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    supplier_minimum: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    lead_days: Mapped[int | None] = mapped_column(Integer)
    safety_qty: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    preferred_supplier_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_suppliers.id", ondelete="SET NULL"))


class MfgStockCount(Base):
    __tablename__ = "mfg_stock_counts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    blind: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    location_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_storage_locations.id", ondelete="SET NULL"))
    item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_inventory_items.id", ondelete="SET NULL"))
    reason: Mapped[str | None] = mapped_column(String(255))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MfgStockCountLine(Base):
    __tablename__ = "mfg_stock_count_lines"
    __table_args__ = (UniqueConstraint("count_id", "item_id", "location_id", name="uq_mfg_count_line"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    count_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_stock_counts.id", ondelete="CASCADE"), nullable=False)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_inventory_items.id", ondelete="RESTRICT"), nullable=False)
    location_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_storage_locations.id", ondelete="RESTRICT"), nullable=False)
    expected_qty: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    counted_qty: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    variance_qty: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))


class MfgRetailStockPolicy(Base):
    __tablename__ = "mfg_retail_stock_policies"

    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), primary_key=True)
    source: Mapped[str] = mapped_column(String(30), nullable=False, default="retail")


# Imported for metadata registration.
_KEEP = text("gen_random_uuid()")

from app.mfg import commerce_models as commerce_models  # noqa: E402,F401
from app.mfg import fulfillment_models as fulfillment_models  # noqa: E402,F401
from app.mfg import report_models as report_models  # noqa: E402,F401
from app.mfg import scan_models as scan_models  # noqa: E402,F401
from app.mfg import work_order_models as work_order_models  # noqa: E402,F401
from app.mfg import configurator_models as configurator_models  # noqa: E402,F401
from app.mfg import costing_models as costing_models  # noqa: E402,F401
from app.mfg import equipment_models as equipment_models  # noqa: E402,F401
from app.mfg import sales_models as sales_models  # noqa: E402,F401
