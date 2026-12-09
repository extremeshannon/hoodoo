"""Package 002: orders, approvals, portal (live data only)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.forge import north_live as live
from app.mfg.business_models import MfgCustomer
from app.mfg.models import MfgProduct
from app.mfg.sales_models import MfgQuoteProofRevision, MfgSalesOrder, MfgSalesOrderLine

ORDER_TABS = [("all", "All Orders")]

TYPE_CLS = {
    "Custom": "ty-orange",
    "Storefront": "ty-blue",
    "Wholesale": "ty-purple",
    "Production": "ty-gray",
    "Sales": "ty-gray",
}

OSTATUS = live.lookup_constants()["OSTATUS"]
CO_STEPS = ["Customer", "Products", "Configuration", "Review"]
CO_PRODUCTS: list[tuple[str, str]] = []
CO_CATS: list[tuple[str, int]] = []
CO_COLORS: list[tuple[str, str, str]] = []
OW_TABS = ["Overview", "Production", "Files", "Activity"]


def _display_status(raw: str | None) -> str:
    if not raw:
        return "Open"
    normalized = raw.replace("_", " ").title()
    return normalized if normalized in OSTATUS else "Open"


def _customer_name(db: Session, customer_id) -> str:
    row = db.get(MfgCustomer, customer_id)
    return row.name if row else live.MISSING


def _order_row_from_sales(db: Session, order: MfgSalesOrder, lines: list[MfgSalesOrderLine]) -> dict[str, Any]:
    qty = sum(int(line.quantity) for line in lines) if lines else 0
    total = sum(line.quantity * line.unit_price for line in lines) if lines else Decimal(0)
    prod = lines[0].description if lines else live.MISSING
    return {
        "no": order.number,
        "cust": _customer_name(db, order.customer_id),
        "type": "Sales",
        "img": live.PLACEHOLDER_IMG,
        "img_is_url": True,
        "prod": prod[:80],
        "qty": qty,
        "status": _display_status(order.status),
        "due": live.MISSING,
        "total": live.fmt_money(total),
    }


def _orders_from_db(db: Session) -> list[dict[str, Any]]:
    rows = db.scalars(select(MfgSalesOrder).order_by(MfgSalesOrder.created_at.desc()).limit(50)).all()
    out: list[dict[str, Any]] = []
    for order in rows:
        lines = list(
            db.scalars(select(MfgSalesOrderLine).where(MfgSalesOrderLine.sales_order_id == order.id)).all()
        )
        out.append(_order_row_from_sales(db, order, lines))
    return out


def _customers_map(orders: list[dict[str, Any]]) -> dict[str, str]:
    return {r["cust"]: "person" for r in orders if r.get("cust") and r["cust"] != live.MISSING}


def _order_stats(db: Session, orders: list[dict[str, Any]]) -> list[tuple[str, str, str, str | None]]:
    total = len(orders)
    return [
        ("shopping-cart", str(total), "Open Orders", None),
        ("cog", "0", "In Production", None),
        ("truck", "0", "Ready to Ship", None),
        ("circle-check-big", "0", "Completed (30d)", None),
        ("dollar-sign", live.MISSING, "Order Value (Open)", None),
        ("chart-no-axes-column-increasing", live.MISSING, "Revenue (30d)", None),
    ]


def _blank_order_detail() -> dict[str, Any]:
    return {
        "no": live.MISSING,
        "img": live.PLACEHOLDER_IMG,
        "img_is_url": True,
        "cust": live.MISSING,
        "kind": live.MISSING,
        "status": "Open",
        "product": live.MISSING,
        "code": live.MISSING,
        "qty": 0,
        "ordered": live.MISSING,
        "due": live.MISSING,
        "value": live.MISSING,
        "notes": live.MISSING,
        "wo": live.MISSING,
        "bom": live.MISSING,
        "contact": live.MISSING,
        "email": live.MISSING,
        "phone": live.MISSING,
        "rep": live.MISSING,
        "sizes": live.MISSING,
        "colorway": live.MISSING,
        "artwork": live.MISSING,
        "steps": [],
    }


def order_detail_page(db: Session, order_no: str) -> dict[str, Any] | None:
    row = db.scalar(select(MfgSalesOrder).where(MfgSalesOrder.number == order_no))
    if row is None:
        return None
    lines = list(db.scalars(select(MfgSalesOrderLine).where(MfgSalesOrderLine.sales_order_id == row.id)).all())
    qty = sum(int(line.quantity) for line in lines) if lines else 0
    total = sum(line.quantity * line.unit_price for line in lines) if lines else Decimal(0)
    merged = _blank_order_detail()
    merged.update(
        {
            "no": row.number,
            "cust": _customer_name(db, row.customer_id),
            "kind": "Sales Order",
            "status": _display_status(row.status),
            "product": lines[0].description if lines else live.MISSING,
            "img": live.PLACEHOLDER_IMG,
            "img_is_url": True,
            "qty": qty,
            "ordered": live.fmt_dt(row.created_at),
            "value": live.fmt_money(total),
        }
    )
    return merged


def orders_list_page(db: Session) -> dict[str, Any]:
    orders = _orders_from_db(db)
    detail = order_detail_page(db, orders[0]["no"]) if orders else _blank_order_detail()
    return {
        "title": "Orders",
        "ORDER_STATS": _order_stats(db, orders),
        "ORDER_TABS": ORDER_TABS,
        "TYPE_CLS": TYPE_CLS,
        "OSTATUS": OSTATUS,
        "ORDERS": orders,
        "ORDERS_EMPTY": not orders,
        "ORDER": detail,
        "CUSTOMERS": _customers_map(orders),
    }


def order_new_page(db: Session) -> dict[str, Any]:
    customers = {
        r.name: "person"
        for r in db.scalars(select(MfgCustomer).order_by(MfgCustomer.name).limit(100)).all()
    }
    products = [
        (live.PLACEHOLDER_IMG, p.name)
        for p in db.scalars(
            select(MfgProduct).where(MfgProduct.status != "archived").order_by(MfgProduct.name).limit(24)
        ).all()
    ]
    return {
        "title": "Create New Order",
        "ORDER": _blank_order_detail(),
        "CO_STEPS": CO_STEPS,
        "CO_PRODUCTS": products,
        "CO_CATS": [],
        "CO_COLORS": [],
        "CUSTOMERS": customers,
        "ORDER_NEW_EMPTY": not products,
    }


def order_workspace_page(db: Session, order_no: str) -> dict[str, Any] | None:
    o = order_detail_page(db, order_no)
    if o is None:
        return None
    return {
        "title": f"Order {order_no}",
        "o": o,
        "OW_TABS": OW_TABS,
        "DESIGN_NOTES": [],
        "APPROVAL": [],
        "CUSTOMERS": {o["cust"]: "person"} if o.get("cust") else {},
    }


def approvals_page(db: Session) -> dict[str, Any]:
    count = int(db.scalar(select(func.count()).select_from(MfgQuoteProofRevision)) or 0)
    return {
        "title": "Customer Approvals",
        "APPROVAL_STATS": [("clipboard-list", str(count), "Stored proofs", None, "orange")],
        "APPROVAL_TABS": [("all", "All")],
        "ATYPE": {},
        "ASTATUS": {},
        "APPROVALS": [],
        "APPROVALS_EMPTY": count == 0,
        "CUSTOMERS": {},
    }


def portal_page(db: Session, approval_id: str) -> dict[str, Any] | None:
    row = db.scalar(select(MfgQuoteProofRevision).where(MfgQuoteProofRevision.id == approval_id))
    if row is None:
        try:
            from uuid import UUID

            row = db.get(MfgQuoteProofRevision, UUID(approval_id))
        except ValueError:
            row = None
    if row is None:
        return None
    return {
        "title": "Customer approval",
        "o": _blank_order_detail(),
        "ap": str(row.id),
    }


def api_orders_list(db: Session) -> list[dict[str, Any]]:
    return _orders_from_db(db)


def api_approvals_list(db: Session) -> list[dict[str, Any]]:
    return []


def api_order_detail(db: Session, order_no: str) -> dict[str, Any] | None:
    return order_detail_page(db, order_no)