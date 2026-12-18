"""Equipment and manufacturing instruction records."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, Date, ForeignKey, Integer, Numeric, SmallInteger, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class MfgEquipment(Base):
    __tablename__ = "mfg_equipment"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    manufacturer: Mapped[str | None] = mapped_column(String(255))
    model: Mapped[str | None] = mapped_column(String(255))
    serial_number: Mapped[str | None] = mapped_column(String(120))
    department: Mapped[str | None] = mapped_column(String(120))
    location_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_storage_locations.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="unknown")
    purchase_cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    purchase_date: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)


class MfgEquipmentCapability(Base):
    __tablename__ = "mfg_equipment_capabilities"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    equipment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_equipment.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    stated_value: Mapped[str | None] = mapped_column(String(255))
    verified_value: Mapped[str | None] = mapped_column(String(255))


class MfgSettingRevision(Base):
    __tablename__ = "mfg_setting_revisions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    equipment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_equipment.id", ondelete="CASCADE"), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")


class MfgSettingValue(Base):
    __tablename__ = "mfg_setting_values"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    revision_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_setting_revisions.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    value: Mapped[str | None] = mapped_column(String(255))


class MfgMaintenanceSchedule(Base):
    __tablename__ = "mfg_maintenance_schedules"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    equipment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_equipment.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    interval_days: Mapped[int | None] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(Text)


class MfgMaintenanceEvent(Base):
    __tablename__ = "mfg_maintenance_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    equipment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_equipment.id", ondelete="RESTRICT"), nullable=False)
    schedule_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_maintenance_schedules.id", ondelete="SET NULL"))
    performed_on: Mapped[date] = mapped_column(Date, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    downtime_hours: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    provider: Mapped[str | None] = mapped_column(String(255))


class MfgInstruction(Base):
    __tablename__ = "mfg_instructions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    product_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_products.id", ondelete="SET NULL"))
    # Build directions for one variant of the product (None = the whole product).
    variant_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_product_variants.id", ondelete="SET NULL"))
    notes: Mapped[str | None] = mapped_column(Text)
    # A set of identical items built together (UDB Original = 2 bags). None = one item.
    units_per_set: Mapped[int | None] = mapped_column(SmallInteger)


class MfgInstructionRevision(Base):
    __tablename__ = "mfg_instruction_revisions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    instruction_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_instructions.id", ondelete="CASCADE"), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")


class MfgInstructionStep(Base):
    __tablename__ = "mfg_instruction_steps"
    __table_args__ = (UniqueConstraint("revision_id", "position", name="uq_mfg_step_position"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    revision_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_instruction_revisions.id", ondelete="CASCADE"), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    equipment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_equipment.id", ondelete="SET NULL"))
    setup_minutes: Mapped[int | None] = mapped_column(Integer)
    run_minutes: Mapped[int | None] = mapped_column(Integer)
    section: Mapped[str | None] = mapped_column(String(80))
    group_label: Mapped[str | None] = mapped_column(String(120))
    depth: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    pending: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class MfgInstructionCutItem(Base):
    """One line of a cut list. Quantity and size stay text, exactly as the directions give them."""

    __tablename__ = "mfg_instruction_cut_items"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    revision_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_instruction_revisions.id", ondelete="CASCADE"), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    quantity: Mapped[str | None] = mapped_column(String(20))
    size: Mapped[str | None] = mapped_column(String(60))
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    pending: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # None = every item of the set; "Bag 1" / "Bag 2" = only that one.
    applies_to: Mapped[str | None] = mapped_column(String(40))


class MfgInstructionImage(Base):
    """A diagram for one section of the directions."""

    __tablename__ = "mfg_instruction_images"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    revision_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_instruction_revisions.id", ondelete="CASCADE"), nullable=False)
    section: Mapped[str] = mapped_column(String(80), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    file_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_file_versions.id", ondelete="RESTRICT"), nullable=False)
    caption: Mapped[str | None] = mapped_column(String(255))


class MfgRoute(Base):
    __tablename__ = "mfg_routes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_products.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)


class MfgRouteRevision(Base):
    __tablename__ = "mfg_route_revisions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    route_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_routes.id", ondelete="CASCADE"), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")


class MfgRouteOperation(Base):
    __tablename__ = "mfg_route_operations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    revision_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_route_revisions.id", ondelete="CASCADE"), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    instruction_revision_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_instruction_revisions.id", ondelete="SET NULL"))
    equipment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_equipment.id", ondelete="SET NULL"))
    setup_minutes: Mapped[int | None] = mapped_column(Integer)
    run_minutes: Mapped[int | None] = mapped_column(Integer)
    parallel_group: Mapped[str | None] = mapped_column(String(40))
