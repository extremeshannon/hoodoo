"""Package 003: production (live data only)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.forge import north_live as live
from app.mfg.models import MfgProduct
from app.mfg.work_order_models import MfgWorkOrder

PROD_TABS_STATIC = [
    ("board", "Production Board", "clipboard-list", "/forge/production"),
    ("work-orders", "Work Orders", "file-text", "/forge/production"),
    ("scheduling", "Scheduling", "calendar-days", "/forge/production/scheduling"),
    ("shop-floor", "Shop Floor", "network", "/forge/production/shop-floor"),
    ("finished-goods", "Finished Goods", "box", "/forge/production/finished-goods"),
]


def _prod_tabs(db: Session) -> list[tuple[str, str, str, str]]:
    wo = live.first_work_order_no(db)
    tabs = []
    for key, label, ic, href in PROD_TABS_STATIC:
        if key == "work-orders" and wo:
            href = f"/forge/production/work-orders/{wo}"
        tabs.append((key, label, ic, href))
    return tabs


def _wo_counts(db: Session) -> dict[str, int]:
    counts: dict[str, int] = {}
    for status, n in db.execute(select(MfgWorkOrder.status, func.count()).group_by(MfgWorkOrder.status)).all():
        counts[str(status)] = int(n)
    return counts


def _base(db: Session) -> dict[str, Any]:
    c = _wo_counts(db)
    total = sum(c.values())
    in_prog = c.get("in_progress", 0) + c.get("released", 0)
    return {
        "PROD_TABS": _prod_tabs(db),
        "PROD_STATS": live.zero_stats(
            [
                ("file-text", "Work Orders", "orange"),
                ("cog", "In Production", "blue"),
                ("shield-check", "In QC", "green"),
                ("box", "Ready to Ship", "white"),
                ("triangle-alert", "On Hold", "red"),
            ]
        ),
        "KANBAN": [],
        "GANTT_DAYS": [],
        "GANTT": [],
        "SHOP_STATS": live.zero_stats(
            [
                ("circle-play", "Active WOs", "green"),
                ("list", "In Queue", "blue"),
                ("circle-check", "Completing", "yellow"),
                ("triangle-alert", "Blocked", "red"),
                ("box", "Units Today", "white"),
                ("calendar-days", "Shift Efficiency", "orange"),
            ]
        ),
        "SHOP_TABS": [],
        "SHOP_WOS": [],
        "SHOP_SUMMARY": [],
        "SCHED_STATS": live.zero_stats(
            [
                ("file-text", "Scheduled", "orange"),
                ("play", "In Production", "green"),
                ("shield-check", "On Track", "green"),
                ("triangle-alert", "At Risk", "red"),
                ("calendar-days", "Overdue", "red"),
                ("chart-no-axes-column-increasing", "Capacity", "orange"),
            ]
        ),
        "SCHED_TABS": [],
        "SCHED_DAYS": [],
        "SCHED_GROUPS": [],
        "SCHED_LOAD": [],
        "SCHED_ALERTS": [],
        "FG_STATS": live.zero_stats(
            [
                ("circle-check", "In Stock", "green"),
                ("truck", "Ready to Ship", "blue"),
                ("box", "On Hold", "orange"),
                ("truck", "Scheduled", "white"),
                ("chart-no-axes-column-increasing", "This Month", "orange"),
            ]
        ),
        "FG": [],
        "FG_BREAKDOWN": [],
        "FG_TRACK": [],
        "BOARD_EMPTY": total == 0,
        "BOARD_NOTE": f"{total} work orders on file, {in_prog} in progress." if total else "No work orders yet.",
        "WO": {
            "no": live.MISSING,
            "product": live.MISSING,
            "customer": live.MISSING,
            "qty": 0,
            "progress": 0,
        },
    }


def production_board_page(db: Session) -> dict[str, Any]:
    return {"title": "Production & Manufacturing", "tab": "board", "sub": "board", **_base(db)}


def shop_floor_page(db: Session) -> dict[str, Any]:
    return {"title": "Shop Floor", "sub": "shop-floor", **_base(db)}


def scheduling_page(db: Session) -> dict[str, Any]:
    wo = db.scalar(select(MfgWorkOrder).order_by(MfgWorkOrder.number.desc()))
    product = db.get(MfgProduct, wo.product_id) if wo else None
    sel = {
        "no": wo.number if wo else live.MISSING,
        "label": product.name if product else live.MISSING,
        "customer": live.MISSING,
        "empty": wo is None,
    }
    return {"title": "Production Scheduling", "sub": "scheduling", "SCHED_SELECTED": sel, **_base(db)}


def finished_goods_page(db: Session) -> dict[str, Any]:
    return {"title": "Finished Goods", "tab": "finished-goods", "sub": "finished-goods", **_base(db)}


def routing_page(db: Session, routing_id: str) -> dict[str, Any] | None:
    return {
        "title": "Manufacturing Instructions & Routing",
        "sub": "work-orders",
        "r": {"id": routing_id, "product": live.MISSING, "ops": [], "materials": [], "files": []},
        "ROUTING_TABS": [],
        "ROUTING_EMPTY": True,
        **_base(db),
    }


def work_order_page(db: Session, wo_no: str) -> dict[str, Any] | None:
    row = db.scalar(select(MfgWorkOrder).where(MfgWorkOrder.number == wo_no))
    if row is None:
        return None
    product = db.get(MfgProduct, row.product_id)
    w = {
        "no": row.number,
        "order": live.MISSING,
        "customer": live.MISSING,
        "product": product.name if product else live.MISSING,
        "qty": int(row.quantity),
        "sizes": live.MISSING,
        "due": live.MISSING,
        "priority": live.MISSING,
        "progress": 0,
        "phases": [],
        "ops_short": [],
        "ops": [],
        "instructions": [],
        "refs": [],
        "bom": [],
        "equipment": [],
        "people": [],
        "checks": [],
        "history": [],
    }
    return {"title": f"Work Order {wo_no}", "sub": "work-orders", "w": w, **_base(db)}


def api_board(db: Session):
    b = _base(db)
    return {"stats": b["PROD_STATS"], "kanban": [], "gantt": []}


def api_work_order(wo_no: str, db: Session):
    page = work_order_page(db, wo_no)
    return page["w"] if page else {}


def api_finished_goods():
    return []