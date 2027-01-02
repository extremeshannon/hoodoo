"""Package 002: orders, approvals, portal (live data only)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.forge import north_live as live
from app.mfg.models import MfgFileVersion
from app.mfg.business_models import MfgCustomer
from app.mfg.models import MfgProduct
from app.mfg.sales import ORDER_FULFILLMENTS
from app.mfg.order_status import OPEN, ORDER_STATUSES, invoice_state, order_payment, paid_by_invoice
from app.mfg.sales_models import MfgInvoice, MfgQuoteProofRevision, MfgSalesOrder, MfgSalesOrderLine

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
    return ORDER_STATUSES.get(raw or "", (raw or "ordered").replace("_", " ").title())


def _customer_name(db: Session, customer_id) -> str:
    row = db.get(MfgCustomer, customer_id)
    return row.name if row else live.MISSING


def _order_row_from_sales(db: Session, order: MfgSalesOrder, lines: list[MfgSalesOrderLine]) -> dict[str, Any]:
    qty = sum(int(line.quantity) for line in lines) if lines else 0
    total = sum(line.quantity * line.unit_price for line in lines) if lines else Decimal(0)
    prod = lines[0].description if lines else live.MISSING
    payment = order_payment(db, order)
    return {
        "no": order.number,
        "cust": _customer_name(db, order.customer_id),
        "type": "Sales",
        "img": live.PLACEHOLDER_IMG,
        "img_is_url": True,
        "prod": prod[:80],
        "qty": qty,
        "status": _display_status(order.status),
        "status_key": order.status,
        "pay": payment["state"],
        "owed": str(payment["owed"]),  # text: the page also gets these rows as JSON
        "due": live.MISSING,
        "total": live.fmt_money(total),
        "invoices": _order_invoices(db, order.id),
    }


def _orders_from_db(db: Session) -> list[dict[str, Any]]:
    rows = db.scalars(select(MfgSalesOrder).order_by(MfgSalesOrder.created_at.desc()).limit(300)).all()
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
    def count(*statuses: str) -> str:
        return str(sum(1 for o in orders if o["status_key"] in statuses))

    owed = sum((Decimal(o["owed"]) for o in orders), Decimal(0))
    return [
        ("shopping-cart", count(*OPEN), "Open Orders", None),
        ("clock-3", count("waiting_approval"), "Waiting on Approval", None),
        ("factory", count("building"), "Building", None),
        ("circle-check-big", count("ready"), "Ready", None),
        ("triangle-alert", str(sum(1 for o in orders if o["pay"] == "Overdue")), "Overdue", None),
        ("dollar-sign", live.fmt_money(owed), "Owed to You", None),
    ]


def _blank_order_detail() -> dict[str, Any]:
    return {
        "no": live.MISSING,
        "img": live.PLACEHOLDER_IMG,
        "img_is_url": True,
        "cust": live.MISSING,
        "kind": live.MISSING,
        "status": "Ordered",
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
    payment = order_payment(db, row)
    merged = _blank_order_detail()
    merged.update(
        {
            "no": row.number,
            "cust": _customer_name(db, row.customer_id),
            "kind": "Sales Order",
            "status": _display_status(row.status),
            "status_key": row.status,
            "status_options": list(ORDER_STATUSES.items()),
            "status_since": live.fmt_date(row.status_at) if row.status_at else "",
            "pay": payment["state"],
            "owed": live.fmt_money(payment["owed"]) if payment["owed"] else "",
            "product": lines[0].description if lines else live.MISSING,
            "img": live.PLACEHOLDER_IMG,
            "img_is_url": True,
            "qty": qty,
            "ordered": live.fmt_dt(row.created_at),
            "value": live.fmt_money(total),
            "fulfillment": row.fulfillment.replace("_", " ").title(),
            "fulfillment_key": row.fulfillment,
            "fulfillment_options": list(ORDER_FULFILLMENTS.items()),
            "lines": [
                {
                    "description": line.description,
                    "qty": f"{line.quantity:g}",
                    "price": live.fmt_money(line.unit_price),
                    "total": live.fmt_money(line.quantity * line.unit_price),
                    "invoiced": f"{line.qty_invoiced:g}",
                    "product_code": _product_code(db, line.product_id),
                }
                for line in lines
            ],
            "work_orders": _order_work_orders(db, row.id),
            "invoices": _order_invoices(db, row.id),
            "to_invoice": not lines or any(line.quantity > line.qty_invoiced for line in lines),
        }
    )
    if lines and lines[0].product_id:
        merged["img"] = live.product_image_url(db, lines[0].product_id)
    return merged


def _product_code(db: Session, product_id) -> str:
    if product_id is None:
        return ""
    product = db.get(MfgProduct, product_id)
    return product.code if product else ""


def _order_work_orders(db: Session, order_id) -> list[tuple[str, str]]:
    from app.mfg.work_order_models import MfgWorkOrder

    return [
        (wo.number, wo.status.replace("_", " ").title())
        for wo in db.scalars(select(MfgWorkOrder).where(MfgWorkOrder.sales_order_id == order_id).order_by(MfgWorkOrder.number)).all()
    ]


def _order_invoices(db: Session, order_id) -> list[dict[str, Any]]:
    """The order's invoices, drafts (waiting for approval) first. Voided ones are left out."""
    rows = db.scalars(
        select(MfgInvoice).where(MfgInvoice.sales_order_id == order_id, MfgInvoice.status != "void").order_by(MfgInvoice.number)
    ).all()
    paid = paid_by_invoice(db, [i.id for i in rows]) if rows else {}
    return [
        {"no": i.number, "draft": i.status == "draft", "status": invoice_state(i, paid.get(i.id)), "total": live.fmt_money(i.total)}
        for i in sorted(rows, key=lambda i: i.status != "draft")
    ]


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
            select(MfgProduct)
            .where(MfgProduct.status != "archived", MfgProduct.organization_stage.is_distinct_from("in_work"))
            .order_by(MfgProduct.name)
            .limit(24)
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
    """Staff preview of one proof revision as the customer sees it. Real record only."""
    from uuid import UUID

    from app.mfg.sales_models import MfgQuote, MfgQuoteLine

    try:
        row = db.get(MfgQuoteProofRevision, UUID(approval_id))
    except ValueError:
        row = None
    if row is None:
        return None
    line = db.get(MfgQuoteLine, row.quote_line_id)
    quote = db.get(MfgQuote, line.quote_id) if line else None
    proof = {
        "id": str(row.id),
        "revision": row.revision,
        "quote": quote.number if quote else live.MISSING,
        "customer": _customer_name(db, quote.customer_id) if quote else live.MISSING,
        "item": line.description if line else live.MISSING,
        "qty": f"{line.quantity:g}" if line else live.MISSING,
        "created": live.fmt_dt(row.created_at),
        "decision": (row.decision or "pending").replace("_", " ").title(),
        "decided": live.fmt_dt(row.decided_at),
        "comment": live.fmt_plain(row.comment),
        "preview": (
            f"/api/mfg/file-versions/{row.preview_version_id}/content"
            if live.version_servable(db, db.get(MfgFileVersion, row.preview_version_id))
            else live.PLACEHOLDER_IMG
        ),
        "artwork": f"/api/mfg/file-versions/{row.artwork_version_id}/content",
    }
    return {"title": "Customer approval", "proof": proof, "ap": str(row.id)}


def api_orders_list(db: Session) -> list[dict[str, Any]]:
    return _orders_from_db(db)


def api_approvals_list(db: Session) -> list[dict[str, Any]]:
    return []


def api_order_detail(db: Session, order_no: str) -> dict[str, Any] | None:
    return order_detail_page(db, order_no)