"""Bills of materials and saved cost calculations."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class MfgBom(Base):
    __tablename__ = "mfg_boms"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_products.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)


class MfgBomRevision(Base):
    __tablename__ = "mfg_bom_revisions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    bom_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_boms.id", ondelete="CASCADE"), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")


class MfgBomLine(Base):
    __tablename__ = "mfg_bom_lines"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    revision_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_bom_revisions.id", ondelete="CASCADE"), nullable=False)
    component_product_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_products.id", ondelete="RESTRICT"))
    inventory_item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_inventory_items.id", ondelete="RESTRICT"))
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    unit_id: Mapped[int] = mapped_column(ForeignKey("mfg_units.id", ondelete="RESTRICT"), nullable=False)
    waste_rate: Mapped[Decimal] = mapped_column(Numeric(8, 6), nullable=False, default=Decimal("0"))
    optional: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    role: Mapped[str] = mapped_column(String(40), nullable=False, default="material")


class MfgLaborRate(Base):
    __tablename__ = "mfg_labor_rates"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    hourly_rate: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class MfgCostSnapshot(Base):
    __tablename__ = "mfg_cost_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_products.id", ondelete="CASCADE"), nullable=False)
    bom_revision_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_bom_revisions.id", ondelete="RESTRICT"), nullable=False)
    batch_qty: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    material_cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    labor_cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    setup_cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    cost_state: Mapped[str] = mapped_column(String(20), nullable=False)
    missing: Mapped[str | None] = mapped_column(Text)
    calculated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
