"""Tables for Hoodoo AK store emails (migration a7c3e9f1d2b4)."""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class StoreEmailLog(Base):
    __tablename__ = "store_email_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    email_key: Mapped[str] = mapped_column(String(40), nullable=False)
    to_addr: Mapped[str | None] = mapped_column(String(320))  # who it was meant for
    sent_to: Mapped[str | None] = mapped_column(String(320))  # who actually got it (the test mailbox in test mode)
    subject: Mapped[str | None] = mapped_column(String(250))
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # sent | test | failed | off | no_mail | opted_out
    mode: Mapped[str | None] = mapped_column(String(10))
    ref: Mapped[str | None] = mapped_column(String(80))
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class StoreCartSnapshot(Base):
    __tablename__ = "store_cart_snapshots"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    lines: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    item_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    subtotal: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    reminder1_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reminder2_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_reason: Mapped[str | None] = mapped_column(String(20))  # ordered | emptied


class StoreEmailOptout(Base):
    __tablename__ = "store_email_optouts"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
