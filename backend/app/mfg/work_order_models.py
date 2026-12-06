"""Production orders. Work centers are not seeded."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class MfgWorkCenter(Base):
    __tablename__ = "mfg_work_centers"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="not_configured")


class MfgWorkOrder(Base):
    __tablename__ = "mfg_work_orders"
    __table_args__ = (UniqueConstraint("sales_order_line_id", name="uq_mfg_work_order_sales_line"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    origin: Mapped[str] = mapped_column(String(30), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_products.id", ondelete="RESTRICT"), nullable=False)
    sales_order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_sales_orders.id", ondelete="SET NULL"))
    sales_order_line_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("mfg_sales_order_lines.id", name="fk_mfg_work_orders_sales_order_line_id", ondelete="RESTRICT")
    )
    route_revision_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("mfg_route_revisions.id", name="fk_mfg_work_orders_route_revision_id", ondelete="RESTRICT")
    )
    customer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_customers.id", ondelete="SET NULL"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft")
    accepted_qty: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    rejected_qty: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))


class MfgWorkOrderEvent(Base):
    __tablename__ = "mfg_work_order_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    work_order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_work_orders.id", ondelete="CASCADE"), nullable=False)
    from_status: Mapped[str] = mapped_column(String(30), nullable=False)
    to_status: Mapped[str] = mapped_column(String(30), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)


class MfgWorkOperation(Base):
    __tablename__ = "mfg_work_operations"
    __table_args__ = (
        CheckConstraint(
            "(scheduled_start IS NULL AND scheduled_end IS NULL) OR "
            "(scheduled_start IS NOT NULL AND scheduled_end IS NOT NULL AND scheduled_start < scheduled_end)",
            name="ck_mfg_work_operation_schedule_window",
        ),
    )


    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    work_order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_work_orders.id", ondelete="CASCADE"), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ready")
    completed_qty: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    rejected_qty: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    work_center_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_work_centers.id", ondelete="SET NULL"))

    assigned_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", name="fk_mfg_work_operations_assigned_user", ondelete="SET NULL")
    )
    scheduled_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scheduled_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MfgLaborEntry(Base):
    __tablename__ = "mfg_labor_entries"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    operation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_work_operations.id", ondelete="CASCADE"), nullable=False)
    minutes: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    hourly_rate: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    cost_state: Mapped[str] = mapped_column(String(20), nullable=False)


class MfgInspection(Base):
    __tablename__ = "mfg_inspections"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    work_order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_work_orders.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    result: Mapped[str] = mapped_column(String(20), nullable=False)
    tolerance: Mapped[str | None] = mapped_column(String(80))
    seq: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class MfgNonconformance(Base):
    __tablename__ = "mfg_nonconformances"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    work_order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_work_orders.id", ondelete="CASCADE"), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    disposition: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
