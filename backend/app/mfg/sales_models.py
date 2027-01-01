"""Sales documents. Issued invoices are immutable except for a void."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, Numeric, SmallInteger, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class MfgSalesSettings(Base):
    __tablename__ = "mfg_sales_settings"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    portal_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    live_payments_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class MfgCustomerContact(Base):
    __tablename__ = "mfg_customer_contacts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_customers.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str | None] = mapped_column(String(320))
    phone: Mapped[str | None] = mapped_column(String(40))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    can_access_portal: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class MfgCustomerAddress(Base):
    __tablename__ = "mfg_customer_addresses"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_customers.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    lines: Mapped[str] = mapped_column(Text, nullable=False)
    region: Mapped[str | None] = mapped_column(String(80))
    postal_code: Mapped[str | None] = mapped_column(String(20))
    country: Mapped[str | None] = mapped_column(String(80))


class MfgTaxExemption(Base):
    __tablename__ = "mfg_tax_exemptions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_customers.id", ondelete="CASCADE"), nullable=False)
    jurisdiction: Mapped[str] = mapped_column(String(80), nullable=False)
    certificate: Mapped[str | None] = mapped_column(String(80))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class MfgTaxRule(Base):
    __tablename__ = "mfg_tax_rules"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    jurisdiction: Mapped[str] = mapped_column(String(80), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False, default="general")
    rate: Mapped[Decimal] = mapped_column(Numeric(8, 6), nullable=False)
    shipping_taxable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class MfgQuote(Base):
    __tablename__ = "mfg_quotes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_customers.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    jurisdiction: Mapped[str | None] = mapped_column(String(80))
    expires_on: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgQuoteLine(Base):
    __tablename__ = "mfg_quote_lines"
    __table_args__ = (
        CheckConstraint("variant_id IS NULL OR product_id IS NOT NULL", name="ck_mfg_quote_lines_variant_product"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    quote_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_quotes.id", ondelete="CASCADE"), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    taxable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    product_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_products.id", name="fk_mfg_quote_lines_product_id", ondelete="RESTRICT"))
    variant_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_product_variants.id", name="fk_mfg_quote_lines_variant_id", ondelete="RESTRICT"))
    inventory_item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_inventory_items.id", ondelete="SET NULL"))
    price_break_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    price_break_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))


class MfgQuoteProofRevision(Base):
    __tablename__ = "mfg_quote_proof_revisions"
    __table_args__ = (
        UniqueConstraint("quote_line_id", "revision", name="uq_mfg_quote_proof_revision"),
        CheckConstraint("decision IN ('approved', 'changes_requested')", name="ck_mfg_quote_proof_decision"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    quote_line_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_quote_lines.id", ondelete="RESTRICT"), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    design_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_saved_designs.id", ondelete="RESTRICT"), nullable=False)
    configuration: Mapped[dict] = mapped_column(JSONB, nullable=False)
    artwork_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_file_versions.id", ondelete="RESTRICT"), nullable=False)
    preview_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_file_versions.id", ondelete="RESTRICT"), nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    decision: Mapped[str | None] = mapped_column(String(20))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    comment: Mapped[str | None] = mapped_column(Text)


class MfgSalesOrder(Base):
    __tablename__ = "mfg_sales_orders"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_customers.id", ondelete="RESTRICT"), nullable=False)
    quote_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_quotes.id", ondelete="RESTRICT"))
    quote_revision: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ordered")
    status_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fulfillment: Mapped[str] = mapped_column(String(20), nullable=False, default="pickup")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgSalesOrderLine(Base):
    __tablename__ = "mfg_sales_order_lines"
    __table_args__ = (
        CheckConstraint("variant_id IS NULL OR product_id IS NOT NULL", name="ck_mfg_sales_order_lines_variant_product"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sales_order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_sales_orders.id", ondelete="CASCADE"), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    taxable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    product_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_products.id", name="fk_mfg_sales_order_lines_product_id", ondelete="RESTRICT"))
    variant_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_product_variants.id", name="fk_mfg_sales_order_lines_variant_id", ondelete="RESTRICT"))
    inventory_item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_inventory_items.id", ondelete="SET NULL"))
    proof_revision_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("mfg_quote_proof_revisions.id", name="fk_mfg_sales_order_line_proof", ondelete="RESTRICT")
    )
    product_release_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("mfg_product_releases.id", name="fk_mfg_sales_order_lines_product_release_id", ondelete="RESTRICT")
    )
    released_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", name="fk_mfg_sales_order_lines_released_by", ondelete="SET NULL")
    )
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    qty_invoiced: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    reserved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    size_chart_revision: Mapped[str | None] = mapped_column(String(40))


class MfgInvoice(Base):
    __tablename__ = "mfg_invoices"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_customers.id", ondelete="RESTRICT"), nullable=False)
    sales_order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_sales_orders.id", ondelete="RESTRICT"))
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    jurisdiction: Mapped[str | None] = mapped_column(String(80))
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    shipping_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    tax_state: Mapped[str] = mapped_column(String(30), nullable=False, default="not_configured")
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    payment_terms: Mapped[str] = mapped_column(String(30), nullable=False, default="due_on_receipt", server_default="due_on_receipt")
    due_on: Mapped[date | None] = mapped_column(Date)
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)


class MfgInvoiceLine(Base):
    __tablename__ = "mfg_invoice_lines"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_invoices.id", ondelete="CASCADE"), nullable=False)
    sales_order_line_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_sales_order_lines.id", ondelete="RESTRICT"))
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    taxable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class MfgPayment(Base):
    __tablename__ = "mfg_payments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_customers.id", ondelete="RESTRICT"), nullable=False)
    method: Mapped[str] = mapped_column(String(20), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    external_reference: Mapped[str | None] = mapped_column(String(120))
    event_id: Mapped[str | None] = mapped_column(String(120), unique=True)
    posted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    card_brand: Mapped[str | None] = mapped_column(String(20))
    card_last4: Mapped[str | None] = mapped_column(String(4))
    bank_name: Mapped[str | None] = mapped_column(String(80))
    note: Mapped[str | None] = mapped_column(Text)
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    void_reason: Mapped[str | None] = mapped_column(String(200))


class MfgPaymentAllocation(Base):
    __tablename__ = "mfg_payment_allocations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    payment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_payments.id", ondelete="RESTRICT"), nullable=False)
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_invoices.id", ondelete="RESTRICT"), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
