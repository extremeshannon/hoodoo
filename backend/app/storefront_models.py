"""Public storefront records: contact messages, quote requests and project submissions."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class StoreInquiry(Base):
    __tablename__ = "store_inquiries"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    reference: Mapped[str] = mapped_column(String(24), unique=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # contact | quote | project
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="new")  # new | reviewing | replied | closed
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(40))
    organization: Mapped[str | None] = mapped_column(String(160))
    topic: Mapped[str | None] = mapped_column(String(80))
    message: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    attachments: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    submission_key: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), unique=True)
    submission_hash: Mapped[str | None] = mapped_column(String(64))
    staff_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class StoreListing(Base):
    """How a Forge product appears in the hoodooak.com store. Nothing shows until in_store is checked."""

    __tablename__ = "store_listings"

    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_products.id", ondelete="CASCADE"), primary_key=True)
    in_store: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    summary: Mapped[str | None] = mapped_column(Text)
    section: Mapped[str] = mapped_column(String(20), nullable=False, default="apparel")  # apparel | snowmachine | skydiving | other
    requires_measurements: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    option_prices: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)  # {option_code: {value_code: adj}}
    addons: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)  # [{code, label, price}]
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    page_slot: Mapped[str | None] = mapped_column(String(30))  # studio-jersey | paw-covers | skydiving-suit
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class CustomerProfile(Base):
    """Storefront customer details kept with the login: contact, address, verified email and body measurements."""

    __tablename__ = "customer_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    phone: Mapped[str | None] = mapped_column(String(40))
    company: Mapped[str | None] = mapped_column(String(160))
    address: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    marketing_opt_in: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verify_token_sha256: Mapped[str | None] = mapped_column(String(64))
    verify_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    measurements: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    measurements_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class StoreSetting(Base):
    """Staff-edited storefront settings (for example decoration pricing). Value is JSON."""

    __tablename__ = "store_settings"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
