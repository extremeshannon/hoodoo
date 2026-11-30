"""Operational reports. These are not a general ledger."""

from __future__ import annotations

from datetime import datetime, time, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.mfg.business_models import MfgInventoryItem
from app.mfg.inventory import _sum
from app.mfg.report_models import MfgReportJob, MfgSavedReport
from app.mfg.sales_models import MfgInvoice

ANCHORAGE = ZoneInfo("America/Anchorage")
CENT = Decimal("0.01")


class ReportError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _window(start: str, end: str, tz_name: str) -> tuple[datetime, datetime]:
    try:
        zone = ZoneInfo(tz_name or "America/Anchorage")
    except Exception as exc:
        raise ReportError("Reporting timezone is not configured") from exc
    start_day = datetime.combine(datetime.fromisoformat(start).date(), time.min, zone)
    end_day = datetime.combine(datetime.fromisoformat(end).date(), time.max, zone)
    return start_day.astimezone(timezone.utc), end_day.astimezone(timezone.utc)


def sales_report(db: Session, start: str, end: str, customer_id=None, tz_name: str = "America/Anchorage") -> dict:
    begin, finish = _window(start, end, tz_name)
    query = select(MfgInvoice).where(MfgInvoice.status == "issued", MfgInvoice.issued_at >= begin, MfgInvoice.issued_at <= finish)
    if customer_id is not None:
        query = query.where(MfgInvoice.customer_id == customer_id)
    rows = list(db.scalars(query).all())
    invoiced = sum((Decimal(row.total) for row in rows if row.kind != "credit"), Decimal("0"))
    credits = sum((Decimal(row.total) for row in rows if row.kind == "credit"), Decimal("0"))
    return {
        "accounting_system": False,
        "timezone": tz_name or "America/Anchorage",
        "invoice_count": len(rows),
        "invoiced": str(invoiced.quantize(CENT)),
        "credits": str(credits.quantize(CENT)),
        "state": "value",
    }


def sales_csv(db: Session, start: str, end: str, customer_id=None) -> str:
    report = sales_report(db, start, end, customer_id)
    return "invoice_count,invoiced,credits\n" + f"{report['invoice_count']},{report['invoiced']},{report['credits']}\n"


def inventory_report(db: Session) -> dict:
    known = Decimal("0")
    unknown = 0
    excluded = 0
    for item in db.scalars(select(MfgInventoryItem)).all():
        total = _sum(db, item.id)
        if item.owner_customer_id:
            excluded += 1
            continue
        if item.avg_cost_known and item.avg_unit_cost is not None:
            known += Decimal(total["on_hand"]) * Decimal(item.avg_unit_cost)
        elif Decimal(total["on_hand"]) != 0:
            unknown += 1
    state = "unknown" if unknown and known == 0 else "partial" if unknown else "value" if known else "not_configured"
    return {
        "state": state,
        "known_value": None if state in {"unknown", "not_configured"} else str(known.quantize(Decimal("0.000001"))),
        "unknown_items": unknown,
        "customer_owned_items": excluded,
        "customer_owned_included": False,
    }


def save_report(db: Session, name: str, filters: dict) -> MfgSavedReport:
    row = MfgSavedReport(name=name, filters=filters or {})
    db.add(row)
    db.commit()
    return row


def create_job(db: Session, name: str, delivery: str | None) -> MfgReportJob:
    if delivery not in (None, "", "none"):
        raise ReportError("External report delivery is not authorized", 409)
    row = MfgReportJob(name=name, enabled=False, delivery="none", running=False)
    db.add(row)
    db.commit()
    return row


def run_job(db: Session, job_id) -> dict:
    row = db.get(MfgReportJob, job_id, with_for_update=True)
    if row is None:
        raise ReportError("Report job not found", 404)
    if row.running:
        return {"ran": False, "reason": "already_running"}
    if not row.enabled:
        return {"ran": False, "reason": "not_enabled", "delivered": False}
    row.running = True
    db.commit()
    row.running = False
    db.commit()
    return {"ran": True, "delivered": False}
