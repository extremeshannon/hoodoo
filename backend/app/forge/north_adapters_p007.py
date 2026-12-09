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
    for row in db.scalars(select(MfgEquipment).order_by(MfgEquipment.code).limit(50)).all():
        eq_list.append(
            (
                "cog",
                row.name,
                row.code,
                live.MISSING,
                row.status.replace("_", " ").title(),
                0,
                live.MISSING,
            )
        )
    return {
        "EQ_STATS": live.zero_stats(
            [("factory", "Equipment", "orange"), ("triangle-alert", "Attention", "red"), ("circle-check", "Online", "green")]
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
    return {"title": "Preventive Maintenance", "sub": "pm", **_base(db)}


def qc_dashboard_page(db: Session) -> dict[str, Any]:
    return {"title": "Quality Control Dashboard", "sub": "dashboard", **_base(db)}


def defects_page(db: Session) -> dict[str, Any]:
    return {"title": "Defects & Rework", "sub": "defects", **_base(db)}


def equipment_workspace_page(db: Session, eid: str) -> dict[str, Any] | None:
    row = db.scalar(select(MfgEquipment).where(MfgEquipment.code == eid))
    if row is None:
        return None
    return {
        "title": row.name,
        "e": {"id": row.code, "name": row.name, "status": row.status},
        **_base(db),
    }


def equipment_history_page(db: Session, eid: str) -> dict[str, Any] | None:
    if equipment_workspace_page(db, eid) is None:
        return None
    return {"title": "Maintenance History", "sub": "history", **_base(db)}


def inspection_page(db: Session, wo: str) -> dict[str, Any]:
    return {"title": f"Inspection {wo}", "sub": "inspection", "wo": wo, **_base(db)}


def api_equipment_list(db: Session):
    b = _base(db)
    return b["EQ_LIST"]


def api_defects_list():
    return []