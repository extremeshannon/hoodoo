"""Configurator configuration. Public publishing defaults off."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class MfgConfigProduct(Base):
    __tablename__ = "mfg_config_products"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_products.id", ondelete="CASCADE"), nullable=False, unique=True)
    mode: Mapped[str] = mapped_column(String(20), nullable=False)
    published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    base_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    draft_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgConfigAsset(Base):
    __tablename__ = "mfg_config_assets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    config_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_config_products.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    uri: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="missing")

    file_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("mfg_file_versions.id", name="fk_mfg_config_assets_file_version_id", ondelete="RESTRICT")
    )
    model_contract: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


class MfgConfigPanel(Base):
    __tablename__ = "mfg_config_panels"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    config_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_config_products.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    material_slot: Mapped[str | None] = mapped_column(String(120))
    locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    zone_code: Mapped[str | None] = mapped_column(String(40))
    customer_label: Mapped[str | None] = mapped_column(String(120))
    mesh_names: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class MfgConfigPublication(Base):
    __tablename__ = "mfg_config_publications"
    __table_args__ = (UniqueConstraint("config_id", "revision", name="uq_mfg_config_publication_rev"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    config_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_config_products.id", ondelete="CASCADE"), nullable=False, index=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    storefront_visible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="published")
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    published_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class MfgConfigOption(Base):
    __tablename__ = "mfg_config_options"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    config_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_config_products.id", ondelete="CASCADE"), nullable=False)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    price_delta: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class MfgConfigRule(Base):
    __tablename__ = "mfg_config_rules"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    config_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_config_products.id", ondelete="CASCADE"), nullable=False)
    left_option_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_config_options.id", ondelete="CASCADE"), nullable=False)
    right_option_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_config_options.id", ondelete="CASCADE"), nullable=False)
    relation: Mapped[str] = mapped_column(String(20), nullable=False, default="incompatible")


class MfgSavedDesign(Base):
    __tablename__ = "mfg_saved_designs"
    __table_args__ = (UniqueConstraint("prior_design_id", name="uq_mfg_saved_design_prior"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    config_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_config_products.id", ondelete="RESTRICT"), nullable=False)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_customers.id", ondelete="RESTRICT"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft")
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    selections: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    price_total: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    price_state: Mapped[str] = mapped_column(String(20), nullable=False, default="quote_required")

    asset_revision_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("mfg_config_assets.id", name="fk_mfg_saved_designs_asset_revision_id", ondelete="RESTRICT")
    )
    prior_design_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("mfg_saved_designs.id", name="fk_mfg_saved_designs_prior_design_id", ondelete="RESTRICT")
    )


class MfgMeasurement(Base):
    __tablename__ = "mfg_measurements"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_customers.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
