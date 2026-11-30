"""Fulfillment records. Carrier billing stays off."""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import Boolean, ForeignKey, Numeric, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class MfgShipRate(Base):
    __tablename__ = "mfg_ship_rates"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    zone: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="manual")


class MfgFulfillment(Base):
    __tablename__ = "mfg_fulfillments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    idempotency_key: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    sales_order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_sales_orders.id", ondelete="RESTRICT"), nullable=False)
    sales_order_line_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_sales_order_lines.id", ondelete="RESTRICT"), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    method: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    posted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class MfgShipment(Base):
    __tablename__ = "mfg_shipments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    fulfillment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_fulfillments.id", ondelete="CASCADE"), nullable=False)
    provider: Mapped[str] = mapped_column(String(20), nullable=False, default="mock")
    tracking_number: Mapped[str | None] = mapped_column(String(80))
    carrier_billed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class MfgTrackingEvent(Base):
    __tablename__ = "mfg_tracking_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    shipment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_shipments.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    event_key: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)


class MfgReturn(Base):
    __tablename__ = "mfg_returns"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sales_order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_sales_orders.id", ondelete="RESTRICT"), nullable=False)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_inventory_items.id", ondelete="RESTRICT"), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="requested")
    refund_processed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
