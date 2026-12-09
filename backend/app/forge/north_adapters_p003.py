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


# Board columns by work-order status (see app.mfg.work_orders.TRANSITIONS).
_KANBAN_COLS = [
    ("queue", "Queue", "list", ("draft", "awaiting_approval", "awaiting_materials", "ready")),
    ("production", "In Production", "cog", ("in_progress", "rework")),
    ("qc", "Quality Check", "shield-check", ("awaiting_inspection",)),
    ("ship", "Completed", "box", ("completed",)),
    ("hold", "On Hold", "triangle-alert", ("on_hold",)),
]


def _kanban(db: Session) -> list[tuple[str, str, str, list[tuple[str, str, str, str, str, int]]]]:
    rows = db.execute(
        select(MfgWorkOrder, MfgProduct)
        .join(MfgProduct, MfgProduct.id == MfgWorkOrder.product_id)
        .where(MfgWorkOrder.status.notin_(("closed", "cancelled")))
        .order_by(MfgWorkOrder.number)
        .limit(200)
    ).all()
    cols = []
    for key, title, ic, statuses in _KANBAN_COLS:
        cards = [
            (wo.number, product.name, live.product_image_url(db, product.id), f"Qty {wo.quantity:g}", "", 0)
            for wo, product in rows
            if wo.status in statuses
        ]
        cols.append((key, f"{title} ({len(cards)})", ic, cards))
    return cols


def _latest_wo(db: Session) -> dict[str, Any]:
    wo = db.scalar(
        select(MfgWorkOrder).where(MfgWorkOrder.status.notin_(("closed", "cancelled"))).order_by(MfgWorkOrder.number.desc())
    )
    if wo is None:
        return {"no": live.MISSING, "product": live.MISSING, "customer": live.MISSING, "qty": 0, "progress": 0}
    product = db.get(MfgProduct, wo.product_id)
    return {
        "no": wo.number,
        "product": product.name if product else live.MISSING,
        "img": live.product_image_url(db, wo.product_id),
        "customer": live.MISSING,
        "order": live.MISSING,
        "qty": f"{wo.quantity:g}",
        "due": live.MISSING,
        "priority": live.MISSING,
        "status": wo.status.replace("_", " ").title(),
        "progress": 0,
        "phases": [],
        "ops_short": [],
    }


def _base(db: Session) -> dict[str, Any]:
    c = _wo_counts(db)
    total = sum(c.values())
    in_prog = c.get("in_progress", 0) + c.get("rework", 0)

    def n(*keys: str) -> str:
        return str(sum(c.get(k, 0) for k in keys))

    return {
        "PROD_TABS": _prod_tabs(db),
        "PROD_STATS": [
            ("file-text", str(total), "Work Orders", "orange"),
            ("cog", str(in_prog), "In Production", "blue"),
            ("shield-check", n("awaiting_inspection"), "In QC", "green"),
            ("box", n("completed"), "Completed", "white"),
            ("triangle-alert", n("on_hold"), "On Hold", "red"),
        ],
        "KANBAN": _kanban(db) if total else [],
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
        "WO": _latest_wo(db),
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
        "qty": f"{wo.quantity:g}" if wo else live.MISSING,
        "status": wo.status.replace("_", " ").title() if wo else live.MISSING,
        "empty": wo is None,
    }
    return {"title": "Production Scheduling", "sub": "scheduling", "SCHED_SELECTED": sel, **_base(db)}


def finished_goods_page(db: Session) -> dict[str, Any]:
    return {"title": "Finished Goods", "tab": "finished-goods", "sub": "finished-goods", **_base(db)}


def routing_page(db: Session, routing_id: str) -> dict[str, Any] | None:
    """A product routing: its newest revision and operations. 404 when the route doesn't exist."""
    from uuid import UUID

    from app.mfg.equipment_models import MfgEquipment, MfgRoute, MfgRouteOperation, MfgRouteRevision

    try:
        route = db.get(MfgRoute, UUID(routing_id))
    except ValueError:
        route = None
    if route is None:
        return None
    product = db.get(MfgProduct, route.product_id)
    rev = db.scalar(
        select(MfgRouteRevision).where(MfgRouteRevision.route_id == route.id).order_by(MfgRouteRevision.revision.desc())
    )
    ops = []
    if rev is not None:
        for op in db.scalars(
            select(MfgRouteOperation).where(MfgRouteOperation.revision_id == rev.id).order_by(MfgRouteOperation.position)
        ).all():
            eq = db.get(MfgEquipment, op.equipment_id) if op.equipment_id else None
            ops.append(
                {
                    "pos": op.position,
                    "name": op.name,
                    "equipment": eq.name if eq else live.MISSING,
                    "setup": f"{op.setup_minutes} min" if op.setup_minutes is not None else live.MISSING,
                    "run": f"{op.run_minutes} min" if op.run_minutes is not None else live.MISSING,
                }
            )
    total = sum((op.setup_minutes or 0) + (op.run_minutes or 0) for op in db.scalars(
        select(MfgRouteOperation).where(MfgRouteOperation.revision_id == rev.id)
    ).all()) if rev else 0
    return {
        "title": f"Routing — {route.name}",
        "sub": "work-orders",
        "r": {
            "id": str(route.id),
            "name": route.name,
            "product": product.name if product else live.MISSING,
            "product_code": product.code if product else "",
            "revision": f"Rev {rev.revision}" if rev else live.MISSING,
            "status": rev.status.replace("_", " ").title() if rev else live.MISSING,
            "ops": ops,
            "total": f"{total / 60:.2f} hr" if total else live.MISSING,
        },
        **_base(db),
    }


def work_order_page(db: Session, wo_no: str) -> dict[str, Any] | None:
    from app.mfg.work_order_models import MfgWorkOperation, MfgWorkOrderEvent

    row = db.scalar(select(MfgWorkOrder).where(MfgWorkOrder.number == wo_no))
    if row is None:
        return None
    product = db.get(MfgProduct, row.product_id)
    ops = db.scalars(
        select(MfgWorkOperation).where(MfgWorkOperation.work_order_id == row.id).order_by(MfgWorkOperation.position)
    ).all()
    done = sum(1 for op in ops if op.status in ("completed", "done"))
    events = db.scalars(select(MfgWorkOrderEvent).where(MfgWorkOrderEvent.work_order_id == row.id)).all()
    order_no = live.MISSING
    if row.sales_order_id:
        from app.mfg.sales_models import MfgSalesOrder

        so = db.get(MfgSalesOrder, row.sales_order_id)
        order_no = so.number if so else live.MISSING
    customer = live.MISSING
    if row.customer_id:
        from app.mfg.business_models import MfgCustomer

        cust = db.get(MfgCustomer, row.customer_id)
        customer = cust.name if cust else live.MISSING
    w = {
        "no": row.number,
        "order": order_no,
        "customer": customer,
        "product": product.name if product else live.MISSING,
        "product_code": product.code if product else "",
        "img": live.product_image_url(db, row.product_id),
        "qty": f"{row.quantity:g}",
        "accepted": f"{row.accepted_qty:g}",
        "rejected": f"{row.rejected_qty:g}",
        "status": row.status.replace("_", " ").title(),
        "status_raw": row.status,
        "origin": row.origin.replace("_", " ").title(),
        "progress": int(done / len(ops) * 100) if ops else 0,
        "ops": [
            (op.position, op.name, op.status.replace("_", " ").title(), f"{op.completed_qty:g}", f"{op.rejected_qty:g}")
            for op in ops
        ],
        "history": [
            (e.from_status.replace("_", " ").title(), e.to_status.replace("_", " ").title(), live.fmt_plain(e.reason))
            for e in events
        ],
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