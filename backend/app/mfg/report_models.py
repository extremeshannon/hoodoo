"""Saved report filters. Jobs do not send mail unless delivery is later authorized."""

from __future__ import annotations

import uuid

from sqlalchemy import Boolean, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class MfgSavedReport(Base):
    __tablename__ = "mfg_saved_reports"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    filters: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)


class MfgReportJob(Base):
    __tablename__ = "mfg_report_jobs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    delivery: Mapped[str] = mapped_column(String(20), nullable=False, default="none")
    running: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
