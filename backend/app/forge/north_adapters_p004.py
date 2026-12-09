"""Package 004: inventory & purchasing (live data only)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.forge import north_live as live
from app.mfg.business_models import MfgInventoryItem

SUBNAV = [
    ("board", "Inventory Dashboard", "/forge/inventory"),
    ("items", "Inventory Items", "/forge/inventory"),
    ("rolls", "Material Rolls / Lots", "/forge/inventory/rolls"),
    ("movements", "Stock Movements", "/forge/inventory/movements"),
    ("orders", "Purchase Orders", "/forge/purchasing"),
]


def _on_hand(db: Session) -> dict:
    """On-hand and reserved per item, summed from the inventory ledger."""
    from app.mfg.business_models import MfgInventoryLedger

    out = {}
    for item_id, oh, rs in db.execute(
        select(MfgInventoryLedger.item_id, func.sum(MfgInventoryLedger.on_hand_delta), func.sum(MfgInventoryLedger.reserved_delta))
        .group_by(MfgInventoryLedger.item_id)
    ).all():
        out[item_id] = (oh or 0, rs or 0)
    return out


def _qty(v) -> str:
    return f"{v:g}" if v is not None else live.MISSING


def _moves(db: Session) -> list[tuple]:
    from app.mfg.business_models import MfgInventoryLedger, MfgInventoryLot

    out = []
    for led, item in db.execute(
        select(MfgInventoryLedger, MfgInventoryItem)
        .join(MfgInventoryItem, MfgInventoryItem.id == MfgInventoryLedger.item_id)
        .where(MfgInventoryItem.active.is_(True))
        .order_by(MfgInventoryLedger.posted_at.desc())
        .limit(200)
    ).all():
        lot = db.get(MfgInventoryLot, led.lot_id) if led.lot_id else None
        delta = led.on_hand_delta or led.reserved_delta
        out.append(
            (
                live.fmt_dt(led.posted_at),
                led.txn_type.replace("_", " ").title(),
                item.code,
                item.name,
                "",
                lot.lot_number if lot else live.MISSING,
                f"{delta:+g}",
                "",
                live.MISSING,
                live.MISSING,
                f"{led.source_type or ''} {led.source_id or ''}".strip() or live.MISSING,
                live.MISSING,
                led.reason or live.fmt_plain(led.notes),
            )
        )
    return out


def _rolls(db: Session) -> list[tuple]:
    from app.mfg.business_models import MfgInventoryLedger, MfgInventoryLot

    per_lot = dict(
        db.execute(
            select(MfgInventoryLedger.lot_id, func.sum(MfgInventoryLedger.on_hand_delta))
            .where(MfgInventoryLedger.lot_id.is_not(None))
            .group_by(MfgInventoryLedger.lot_id)
        ).all()
    )
    out = []
    for lot, item in db.execute(
        select(MfgInventoryLot, MfgInventoryItem)
        .join(MfgInventoryItem, MfgInventoryItem.id == MfgInventoryLot.item_id)
        .where(MfgInventoryItem.active.is_(True))
        .order_by(MfgInventoryLot.lot_number)
        .limit(300)
    ).all():
        oh = per_lot.get(lot.id)
        out.append(
            (
                lot.lot_number,
                item.name,
                item.code,
                "",
                live.MISSING,
                live.MISSING,
                _qty(lot.original_qty),
                _qty(oh),
                live.MISSING,
                _qty(oh),
                live.MISSING,
            )
        )
    return out


def _inventory_rows(db: Session) -> list[dict[str, Any]]:
    rows = []
    stock = _on_hand(db)
    # Deactivated items are retired; they stay reachable by their own page but leave the lists.
    for item in db.scalars(
        select(MfgInventoryItem).where(MfgInventoryItem.active.is_(True)).order_by(MfgInventoryItem.code).limit(500)
    ).all():
        cat = item.item_class.replace("_", " ").title()
        rows.append(
            {
                "sku": item.code,
                "name": item.name,
                "sub": item.stock_policy.replace("_", " ").title(),
                "cat": cat,
                "img": "",
                "oh": _qty(stock[item.id][0]) if item.id in stock else "0",
                "al": _qty(stock[item.id][1]) if item.id in stock else "0",
                "av": _qty(stock[item.id][0] - stock[item.id][1]) if item.id in stock else "0",
                "ro": live.MISSING,
                "st": "Active" if item.active else "Inactive",
                "cost": live.fmt_money(item.avg_unit_cost) if item.avg_cost_known and item.avg_unit_cost is not None else live.MISSING,
            }
        )
    return rows


def _purchase_orders(db: Session) -> list[tuple]:
    from app.mfg.business_models import MfgPurchaseOrder, MfgPurchaseOrderLine
    from app.mfg.models import MfgSupplier

    out = []
    for po, sup in db.execute(
        select(MfgPurchaseOrder, MfgSupplier)
        .join(MfgSupplier, MfgSupplier.id == MfgPurchaseOrder.supplier_id)
        .order_by(MfgPurchaseOrder.created_at.desc())
        .limit(200)
    ).all():
        lines = db.scalars(select(MfgPurchaseOrderLine).where(MfgPurchaseOrderLine.purchase_order_id == po.id)).all()
        total = sum((ln.quantity * (ln.unit_price or 0)) - ln.discount_amount + ln.tax_amount for ln in lines)
        ordered = sum(ln.quantity for ln in lines)
        received = sum(ln.qty_received for ln in lines)
        pct = int(received / ordered * 100) if ordered else 0
        desc = lines[0].description if lines else live.MISSING
        if len(lines) > 1:
            desc = f"{desc} (+{len(lines) - 1} more)"
        out.append(
            (
                po.number,
                sup.name,
                desc,
                live.MISSING,
                live.fmt_money(total) if lines else live.MISSING,
                po.status.replace("_", " ").title(),
                live.fmt_date(po.order_date),
                live.fmt_date(po.expected_on),
                f"{received:g} of {ordered:g}" if lines else live.MISSING,
                pct,
            )
        )
    return out


def _base(db: Session) -> dict[str, Any]:
    total = int(db.scalar(select(func.count()).select_from(MfgInventoryItem).where(MfgInventoryItem.active.is_(True))) or 0)
    inventory = _inventory_rows(db)
    pos = _purchase_orders(db)
    open_pos = sum(1 for p in pos if p[5].lower() not in ("closed", "cancelled", "received"))
    return {
        "INV_STATS": live.stats(
            [
                ("archive", "SKUs", "orange"),
                ("layers", "Categories", "blue"),
                ("triangle-alert", "Low Stock", "red"),
                ("box", "On Order", "white"),
            ],
            {"SKUs": total, "Categories": len({r["cat"] for r in inventory})},
        ),
        "INV_TABS": [],
        "INVENTORY": inventory,
        "INV_TOTAL": total,
        "INV_EMPTY": total == 0,
        "INV_NOTE": f"{total} inventory items on file." if total else "No inventory items yet.",
        "MOVES": _moves(db),
        "POS": pos,
        "ROLLS": _rolls(db),
        "PO_STATS": live.stats([("file-text", "Open POs", "orange")], {"Open POs": open_pos}),
        "PO_STATUS": {p[5]: ("", "file-text") for p in pos},
        "PO_TABS": [],
        "PO_LINES": [],
    }


def inventory_dashboard_page(db: Session) -> dict[str, Any]:
    return {"title": "Inventory & Materials", "sub": "board", **_base(db)}


def inventory_item_page(db: Session, sku: str) -> dict[str, Any] | None:
    from app.mfg.models import MfgUnit

    row = db.scalar(select(MfgInventoryItem).where(MfgInventoryItem.code == sku))
    if row is None:
        return None
    unit = db.get(MfgUnit, row.stock_unit_id)
    oh, rs = _on_hand(db).get(row.id, (0, 0))
    it = {
        "sku": row.code,
        "name": row.name,
        "active": row.active,
        "kv": [
            ("Item class", row.item_class.replace("_", " ").title()),
            ("Stock policy", row.stock_policy.title()),
            ("Tracking", row.tracking.title()),
            ("Unit", unit.name if unit else live.MISSING),
            ("Average cost", live.fmt_money(row.avg_unit_cost) if row.avg_cost_known and row.avg_unit_cost is not None else live.MISSING),
            ("Last purchase cost", live.fmt_money(row.last_purchase_cost) if row.last_purchase_cost is not None else live.MISSING),
            ("Notes", live.fmt_plain(row.notes) or live.MISSING),
        ],
        "on_hand": _qty(oh),
        "allocated": _qty(rs),
        "available": _qty(oh - rs),
        "lots": [r for r in _rolls(db) if r[2] == row.code],
        "moves": [m for m in _moves(db) if m[2] == row.code][:20],
    }
    stats = [
        ("boxes", it["on_hand"], "On Hand", "orange"),
        ("lock", it["allocated"], "Reserved", "blue"),
        ("circle-check", it["available"], "Available", "green"),
    ]
    return {**_base(db), "title": row.name, "sub": "items", "it": it, "ITEM_STATS": stats}


def rolls_page(db: Session) -> dict[str, Any]:
    return {"title": "Material Roll, Lot & Color Tracking", "sub": "rolls", **_base(db)}


def movements_page(db: Session) -> dict[str, Any]:
    return {"title": "Stock Movements & Adjustments", "sub": "movements", **_base(db)}


def purchase_orders_page(db: Session) -> dict[str, Any]:
    return {"title": "Purchase Orders", "sub": "orders", **_base(db)}


def api_inventory(db: Session):
    return []


def api_inventory_item(sku: str, db: Session):
    page = inventory_item_page(db, sku)
    return page["it"] if page else {}


def api_purchase_orders():
    return []


def api_rolls():
    return []


def api_stock_movements():
    return []