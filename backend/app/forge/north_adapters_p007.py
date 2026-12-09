"""Package 007: equipment & quality (live data only)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.forge import north_live as live
from app.mfg.equipment_models import MfgEquipment


def _base(db: Session) -> dict[str, Any]:
    total = int(db.scalar(select(func.count()).select_from(MfgEquipment)) or 0)
    eq_list = []
    from app.mfg.equipment_media import first_photo_thumb

    for row in db.scalars(select(MfgEquipment).order_by(MfgEquipment.code).limit(200)).all():
        eq_list.append(
            (
                first_photo_thumb(row) or "",
                row.name,
                row.code,
                " ".join(x for x in (row.manufacturer, row.model) if x) or live.MISSING,
                row.status.replace("_", " ").title(),
                0,
                live.MISSING,
            )
        )
    return {
        "EQ_STATS": live.stats(
            [("factory", "Equipment", "orange"), ("triangle-alert", "Attention", "red"), ("circle-check", "Online", "green")],
            {
                "Equipment": total,
                "Attention": sum(1 for r in eq_list if r[4].lower() == "out of service"),
                "Online": sum(1 for r in eq_list if r[4].lower() == "in service"),
            },
        ),
        "EQ_LIST": eq_list,
        "EQ_UTIL": [],
        "EQ_ALERTS": [],
        "EQ_PM": [],
        "EQ_HISTORY": [],
        "QC_STATS": live.zero_stats(
            [("clipboard-list", "Inspections", "blue"), ("shield-check", "Passed", "green"), ("triangle-alert", "Defects", "red")]
        ),
        "QC_BARS": [],
        "DEFECTS": [],
        "EQ_EMPTY": total == 0,
    }


def equipment_dashboard_page(db: Session) -> dict[str, Any]:
    return {"title": "Equipment Dashboard", "sub": "dashboard", **_base(db)}


def preventive_maintenance_page(db: Session) -> dict[str, Any]:
    """Maintenance schedules. Next due = last logged service on that machine + the interval."""
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    from app.mfg.equipment_models import MfgMaintenanceEvent, MfgMaintenanceSchedule

    today = datetime.now(ZoneInfo("America/Anchorage")).date()
    rows = []
    for sch, eq in db.execute(
        select(MfgMaintenanceSchedule, MfgEquipment)
        .join(MfgEquipment, MfgEquipment.id == MfgMaintenanceSchedule.equipment_id)
        .order_by(MfgEquipment.code, MfgMaintenanceSchedule.name)
    ).all():
        last = db.scalar(
            select(func.max(MfgMaintenanceEvent.performed_on)).where(MfgMaintenanceEvent.equipment_id == eq.id)
        )
        due = last + timedelta(days=sch.interval_days) if (last and sch.interval_days) else None
        if sch.interval_days is None:
            state = "As needed"
        elif last is None:
            state = "Never logged"
        elif due < today:
            state = "Overdue"
        elif due <= today + timedelta(days=14):
            state = "Due soon"
        else:
            state = "Scheduled"
        rows.append(
            {
                "code": eq.code,
                "equipment": eq.name,
                "task": sch.name,
                "freq": f"Every {sch.interval_days} days" if sch.interval_days else "As needed",
                "last": live.fmt_date(last),
                "due": live.fmt_date(due),
                "state": state,
            }
        )
    return {"title": "Preventive Maintenance", "sub": "pm", **_base(db), "PM_ROWS": rows}


def qc_dashboard_page(db: Session) -> dict[str, Any]:
    from sqlalchemy import func

    from app.mfg.models import MfgProduct
    from app.mfg.work_order_models import MfgWorkOrder

    accepted = db.scalar(select(func.coalesce(func.sum(MfgWorkOrder.accepted_qty), 0))) or 0
    rejected = db.scalar(select(func.coalesce(func.sum(MfgWorkOrder.rejected_qty), 0))) or 0
    inspected = accepted + rejected
    awaiting = int(db.scalar(select(func.count()).select_from(MfgWorkOrder).where(MfgWorkOrder.status == "awaiting_inspection")) or 0)
    rework = int(db.scalar(select(func.count()).select_from(MfgWorkOrder).where(MfgWorkOrder.status == "rework")) or 0)
    recent = []
    for wo, name in db.execute(
        select(MfgWorkOrder, MfgProduct.name)
        .join(MfgProduct, MfgProduct.id == MfgWorkOrder.product_id)
        .where((MfgWorkOrder.accepted_qty > 0) | (MfgWorkOrder.rejected_qty > 0) | MfgWorkOrder.status.in_(("awaiting_inspection", "rework")))
        .order_by(MfgWorkOrder.number.desc())
        .limit(10)
    ).all():
        recent.append((wo.number, name, f"{wo.accepted_qty:g}", f"{wo.rejected_qty:g}", wo.status.replace("_", " ").title()))
    ctx = {"title": "Quality Control Dashboard", "sub": "dashboard", **_base(db)}
    ctx.update(
        {
            "QC_STATS": [
                ("clipboard-list", f"{inspected:g}", "Units Inspected", "blue"),
                ("shield-check", f"{accepted:g}", "Accepted", "green"),
                ("triangle-alert", f"{rejected:g}", "Rejected", "red"),
                ("clock-3", str(awaiting), "Awaiting Inspection", "orange"),
                ("refresh-cw", str(rework), "In Rework", "yellow"),
            ],
            "QC_FPY": f"{accepted / inspected * 100:.1f}%" if inspected else live.MISSING,
            "QC_FPY_PCT": float(accepted / inspected * 100) if inspected else 0,
            "QC_RECENT": recent,
        }
    )
    return ctx


def defects_page(db: Session) -> dict[str, Any]:
    """Nonconformance records (logged by failed inspections) with their disposition."""
    from app.mfg.models import MfgProduct
    from app.mfg.work_order_models import MfgNonconformance, MfgWorkOrder

    rows = []
    for nc, wo, name in db.execute(
        select(MfgNonconformance, MfgWorkOrder, MfgProduct.name)
        .join(MfgWorkOrder, MfgWorkOrder.id == MfgNonconformance.work_order_id)
        .join(MfgProduct, MfgProduct.id == MfgWorkOrder.product_id)
        .order_by(MfgWorkOrder.number.desc())
        .limit(300)
    ).all():
        st = "Open" if nc.disposition == "open" else ("In Rework" if nc.disposition == "rework" else "Resolved")
        rows.append(
            {
                "id": str(nc.id),
                "wo": wo.number,
                "product": name,
                "qty": f"{nc.quantity:g}",
                "disposition": nc.disposition,
                "disposition_label": nc.disposition.replace("_", " ").title(),
                "state": st,
            }
        )
    ctx = {"title": "Defects & Rework", "sub": "defects", **_base(db)}
    ctx["DEFECTS"] = rows
    ctx["DF_COUNTS"] = {k: sum(1 for r in rows if r["state"] == k) for k in ("Open", "In Rework", "Resolved")}
    return ctx


def _equipment_record(db: Session, eid: str) -> dict[str, Any] | None:
    from app.mfg.equipment_models import MfgMaintenanceEvent, MfgMaintenanceSchedule

    row = db.scalar(select(MfgEquipment).where(MfgEquipment.code == eid))
    if row is None:
        return None
    events = db.scalars(
        select(MfgMaintenanceEvent)
        .where(MfgMaintenanceEvent.equipment_id == row.id)
        .order_by(MfgMaintenanceEvent.performed_on.desc())
    ).all()
    schedules = db.scalars(select(MfgMaintenanceSchedule).where(MfgMaintenanceSchedule.equipment_id == row.id)).all()
    make = " ".join(x for x in (row.manufacturer, row.model) if x) or live.MISSING
    from app.mfg.equipment_media import list_media, specs

    spec = specs(db, row)
    media = list_media(row)
    return {
        "photos": media["photos"],
        "manuals": media["manuals"],
        "specs": [(k, spec[k]) for k in ("Machine type", "Needles", "Gauge", "Needle size", "Thread size") if spec.get(k)],
        "form": {
            "name": row.name, "category": row.category, "status": row.status, "manufacturer": row.manufacturer or "",
            "model": row.model or "", "serial_number": row.serial_number or "", "department": row.department or "",
            "notes": row.notes or "", "machine_type": spec.get("Machine type", ""), "needles": spec.get("Needles", ""),
            "gauge": spec.get("Gauge", ""), "needle_size": spec.get("Needle size", ""), "thread_size": spec.get("Thread size", ""),
        },
        "id": row.code,
        "name": row.name,
        "status": row.status.replace("_", " ").title(),
        "category": row.category.replace("_", " ").title(),
        "make": make,
        "serial": row.serial_number or live.MISSING,
        "department": row.department or live.MISSING,
        "install": live.fmt_date(row.purchase_date),
        "cost": live.fmt_money(row.purchase_cost) if row.purchase_cost is not None else live.MISSING,
        "notes": live.fmt_plain(row.notes),
        "last": live.fmt_date(events[0].performed_on) if events else live.MISSING,
        "history": [
            (
                live.fmt_date(e.performed_on),
                e.provider or live.MISSING,
                live.fmt_plain(e.notes),
                f"{e.downtime_hours:g} h" if e.downtime_hours is not None else live.MISSING,
                live.fmt_money(e.cost) if e.cost is not None else live.MISSING,
            )
            for e in events
        ],
        "schedules": [(sc.name, f"Every {sc.interval_days} days" if sc.interval_days else live.MISSING) for sc in schedules],
    }


def equipment_workspace_page(db: Session, eid: str) -> dict[str, Any] | None:
    m = _equipment_record(db, eid)
    if m is None:
        return None
    return {"title": m["name"], "m": m, "e": m, **_base(db)}


def equipment_history_page(db: Session, eid: str) -> dict[str, Any] | None:
    m = _equipment_record(db, eid)
    if m is None:
        return None
    return {"title": f"Maintenance History — {m['name']}", "sub": "history", "m": m, **_base(db)}


def inspection_page(db: Session, wo: str) -> dict[str, Any] | None:
    from app.mfg.models import MfgProduct
    from app.mfg.work_order_models import MfgWorkOrder

    row = db.scalar(select(MfgWorkOrder).where(MfgWorkOrder.number == wo))
    if row is None:
        return None
    product = db.get(MfgProduct, row.product_id)
    q = {
        "wo": row.number,
        "product": product.name if product else live.MISSING,
        "img": live.product_image_url(db, row.product_id),
        "customer": live.MISSING,
        "qty": f"{row.quantity:g}",
        "accepted": f"{row.accepted_qty:g}",
        "rejected": f"{row.rejected_qty:g}",
        "status": row.status.replace("_", " ").title(),
    }
    return {"title": f"Inspection {wo}", "sub": "inspection", "wo": wo, "q": q, **_base(db)}


def api_equipment_list(db: Session):
    b = _base(db)
    return b["EQ_LIST"]


def api_defects_list():
    return []