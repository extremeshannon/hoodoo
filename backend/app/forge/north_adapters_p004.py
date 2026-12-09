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


def _base(db: Session) -> dict[str, Any]:
    total = int(db.scalar(select(func.count()).select_from(MfgInventoryItem)) or 0)
    return {
        "INV_STATS": live.zero_stats(
            [
                ("archive", "SKUs", "orange"),
                ("layers", "Categories", "blue"),
                ("triangle-alert", "Low Stock", "red"),
                ("box", "On Order", "white"),
            ]
        ),
        "INV_TABS": [],
        "INVENTORY": [],
        "INV_EMPTY": total == 0,
        "INV_NOTE": f"{total} inventory items on file." if total else "No inventory items yet.",
        "MOVES": [],
        "POS": [],
        "ROLLS": [],
        "PO_STATS": live.zero_stats([("file-text", "Open POs", "orange")]),
        "PO_STATUS": {},
        "PO_TABS": [],
        "PO_LINES": [],
    }


def inventory_dashboard_page(db: Session) -> dict[str, Any]:
    return {"title": "Inventory & Materials", "sub": "board", **_base(db)}


def inventory_item_page(db: Session, sku: str) -> dict[str, Any] | None:
    row = db.scalar(select(MfgInventoryItem).where(MfgInventoryItem.code == sku))
    if row is None:
        return None
    it = {
        "sku": row.code,
        "name": row.name,
        "on_hand": live.MISSING,
        "allocated": live.MISSING,
        "available": live.MISSING,
        "moves": [],
    }
    return {"title": row.name, "sub": "items", "it": it, **_base(db)}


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