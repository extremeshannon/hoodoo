"""Package 002 view-models: orders, approvals, portal (reference shapes + live sales data)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.mfg.business_models import MfgCustomer
from app.mfg.sales_models import MfgSalesOrder, MfgSalesOrderLine

# --- reference constants (from North data.py) ---

CUSTOMERS_LOGO = {
    "ASC Skydiving": "asc",
    "HHIO": "hhio",
    "Alaska Air Sports": "aas",
    "Shane Johnson": "person",
    "Bob Casserly": "person",
    "Retail Customer": "person",
}

ORDER_STATS = [
    ("shopping-cart", "48", "Open Orders", "+12%"),
    ("cog", "27", "In Production", "+8%"),
    ("truck", "16", "Ready to Ship", None),
    ("circle-check-big", "312", "Completed (30d)", "+14%"),
    ("dollar-sign", "$48,230", "Order Value (Open)", None),
    ("chart-no-axes-column-increasing", "$186,420", "Revenue (30d)", "+11%"),
]

ORDER_TABS = [
    ("all", "All Orders (48)"),
    ("Custom", "Custom (22)"),
    ("Storefront", "Storefront (14)"),
    ("Wholesale", "Wholesale (6)"),
    ("Production", "Production (6)"),
    ("hold", "On Hold (3)"),
]

TYPE_CLS = {
    "Custom": "ty-orange",
    "Storefront": "ty-blue",
    "Wholesale": "ty-purple",
    "Production": "ty-gray",
    "TODO": "ty-gray",
}

OSTATUS = {
    "In Production": ("os-green", "cog"),
    "Ready to Ship": ("os-blue", "truck"),
    "Design Review": ("os-blue2", "pencil"),
    "Material Prep": ("os-purple", "layers"),
    "Customer Approval": ("os-yellow", "check"),
    "Completed": ("os-green", "circle-check"),
    "Shipped": ("os-gray", "truck"),
    "open": ("os-blue", "clipboard-list"),
    "Open": ("os-blue", "clipboard-list"),
    "closed": ("os-gray", "circle-check"),
    "Closed": ("os-gray", "circle-check"),
}

DEMO_ORDERS = [
    {
        "no": "HF-10458",
        "cust": "ASC Skydiving",
        "type": "Custom",
        "img": "ol-1",
        "prod": "Custom Jersey",
        "qty": 12,
        "status": "In Production",
        "due": "Dec 10, 2026",
        "total": "$1,128.00",
    },
    {
        "no": "HF-10457",
        "cust": "Shane Johnson",
        "type": "Storefront",
        "img": "ol-2",
        "prod": "Ultimate Paw Covers (L)",
        "qty": 2,
        "status": "Ready to Ship",
        "due": "Dec 5, 2026",
        "total": "$188.00",
    },
    {
        "no": "HF-10456",
        "cust": "HHIO",
        "type": "Wholesale",
        "img": "ol-3",
        "prod": "Team Hoodie",
        "qty": 24,
        "status": "In Production",
        "due": "Dec 12, 2026",
        "total": "$2,376.00",
    },
    {
        "no": "HF-10455",
        "cust": "Bob Casserly",
        "type": "Custom",
        "img": "ol-4",
        "prod": "Skydive Suit",
        "qty": 1,
        "status": "Design Review",
        "due": "Dec 8, 2026",
        "total": "$980.00",
    },
    {
        "no": "HF-10454",
        "cust": "ASC Skydiving",
        "type": "Production",
        "img": "ol-5",
        "prod": "Paw Covers (Multi)",
        "qty": 20,
        "status": "Material Prep",
        "due": "Dec 15, 2026",
        "total": "$1,880.00",
    },
]

DEMO_ORDER_DETAIL = {
    "no": "HF-10458",
    "cust": "ASC Skydiving",
    "kind": "Custom Order",
    "status": "In Production",
    "product": "Custom Performance Jersey",
    "code": "HF-JER-001",
    "qty": 12,
    "sizes": "S(2)  M(4)  L(4)  XL(2)",
    "colorway": "Black / Orange / White",
    "artwork": "ASC Team v3.ai",
    "contact": "Suzette W.",
    "email": "suzette@ascskydiving.com",
    "phone": "(907) 555-0148",
    "rep": "Shannon Jardine",
    "ordered": "Dec 3, 2026",
    "due": "Dec 10, 2026",
    "ship": "Dec 15, 2026",
    "in_hands": "Dec 17, 2026",
    "value": "$1,128.00",
    "deposit": "$564.00",
    "balance": "$564.00",
    "progress": 65,
    "wo": "WO-7894",
    "bom": "BOM-10458",
    "notes": "Team jersyes for winter season. Confirm sleeve text color and final logo placement.",
    "steps": [
        ("Order", "Dec 3", "done"),
        ("Design", "Dec 3", "done"),
        ("Approval", "Dec 4", "done"),
        ("Production", "(Current)", "cur"),
        ("QC", "", ""),
        ("Ship", "", ""),
    ],
}

OW_TABS = [
    "Overview",
    "Products (1)",
    "Sizing (12)",
    "3D Design",
    "Artwork & Files (8)",
    "Approvals (1)",
    "BOM & Materials",
    "Production (1)",
    "Financials",
    "Shipping",
    "History",
]

CO_STEPS = [
    "Customer",
    "Products",
    "Configure",
    "Artwork & Files",
    "Sizing & Measurements",
    "Review & Create",
]

CO_PRODUCTS = [
    ("tile-1", "Performance Jersey"),
    ("tile-2", "Jumpsuit"),
    ("tile-3", "Team Hoodie"),
    ("tile-4", "Paw Covers"),
    ("tile-5", "Snow Gauntlet"),
    ("tile-6", "Polo Shirt"),
    ("tile-7", "T-Shirt"),
    ("tile-8", "Hat / Cap"),
]

CO_CATS = [("Apparel", 12), ("Gear", 8), ("Accessories", 6), ("Custom", 3)]

CO_COLORS = [
    ("Primary", "#0E0F10", "Black"),
    ("Secondary", "#FF7A00", "Orange"),
    ("Accent", "#FFFFFF", "White"),
    ("Text", "#FFFFFF", "White"),
]

APPROVAL_STATS = [
    ("clipboard-list", "24", "Pending Approval", "clock-3", "orange"),
    ("refresh-cw", "7", "Revisions Requested", "circle-x", "red"),
    ("circle-check-big", "312", "Approved", "circle-check", "green"),
    ("triangle-alert", "5", "Overdue", "clock-3", "red"),
    ("chart-no-axes-column-increasing", "336", "Total This Month", None, "green"),
]

APPROVAL_TABS = [
    ("all", "All Approvals (24)"),
    ("Artwork", "Artwork (9)"),
    ("3D Design", "3D Designs (6)"),
    ("Measurements", "Measurements (4)"),
    ("Revision", "Revisions (7)"),
    ("Approved", "Approved (312)"),
]

ATYPE = {
    "3D Design": ("at-purple", "cube-3d"),
    "Artwork": ("at-blue", "image"),
    "Measurements": ("at-teal", "ruler-dimension-line"),
}

ASTATUS = {
    "Pending": ("as-yellow", "clock-3"),
    "Revision": ("as-red", "clock-3"),
    "Approved": ("as-green", "circle-check"),
}

DEMO_APPROVALS = [
    ("AP-10458", "ASC Skydiving", "3D Design", "ap-1", "Custom Jersey – Team", "Pending", "Dec 5, 2026"),
    ("AP-10457", "Shane Johnson", "Artwork", "ap-2", "Paw Covers Logo v2", "Revision", "Dec 4, 2026"),
    ("AP-10456", "HHIO", "Measurements", "ap-3", "Jumpsuit – Sizing", "Pending", "Dec 6, 2026"),
    ("AP-10455", "Bob Casserly", "3D Design", "ap-4", "Team Hoodie", "Pending", "Dec 5, 2026"),
    ("AP-10454", "ASC Skydiving", "Artwork", "ap-5", "Event Jersey Artwork", "Approved", "Dec 3, 2026"),
]

DESIGN_NOTES = [
    (True, "Team logo: ASC Skydiving"),
    (True, "Colors: Black / Orange / White"),
    (True, "Sleeve text: “ASC SKYDIVING”"),
    (True, "Layout and graphics approved"),
    (True, "Final production file ready"),
]


def _display_status(raw: str | None) -> str:
    if not raw:
        return "Open"
    normalized = raw.replace("_", " ").title()
    if normalized in OSTATUS:
        return normalized
    if raw in OSTATUS:
        return raw
    return "In Production"


def _money(amount: Decimal | float) -> str:
    return f"${float(amount):,.2f}"


def _fmt_date(dt: datetime | None) -> str:
    if dt is None:
        return "TODO"
    local = dt.astimezone(UTC)
    return f"{local.strftime('%b')} {local.day}, {local.year}"


def _customer_name(db: Session, customer_id) -> str:
    row = db.get(MfgCustomer, customer_id)
    return row.name if row else "TODO customer"


def _order_row_from_sales(db: Session, order: MfgSalesOrder, lines: list[MfgSalesOrderLine]) -> dict[str, Any]:
    qty = sum(int(line.quantity) for line in lines) if lines else 0
    total = sum(line.quantity * line.unit_price for line in lines) if lines else Decimal(0)
    prod = lines[0].description if lines else "TODO line description"
    return {
        "no": order.number,
        "cust": _customer_name(db, order.customer_id),
        "type": "TODO",
        "img": "ol-1",
        "prod": prod[:80],
        "qty": qty or "TODO",
        "status": _display_status(order.status),
        "due": "TODO",
        "total": _money(total),
    }


def _merge_orders(db: Session) -> list[dict[str, Any]]:
    rows = db.scalars(select(MfgSalesOrder).order_by(MfgSalesOrder.created_at.desc()).limit(20)).all()
    if not rows:
        return list(DEMO_ORDERS)
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for order in rows:
        lines = list(
            db.scalars(select(MfgSalesOrderLine).where(MfgSalesOrderLine.sales_order_id == order.id)).all()
        )
        row = _order_row_from_sales(db, order, lines)
        out.append(row)
        seen.add(row["no"].upper())
    for demo in DEMO_ORDERS:
        if demo["no"].upper() not in seen:
            out.append(demo)
    return out[:10]


def _customers_map(orders: list[dict[str, Any]]) -> dict[str, str]:
    names = {r["cust"] for r in orders}
    base = dict(CUSTOMERS_LOGO)
    for name in names:
        base.setdefault(name, "person")
    return base


def orders_list_page(db: Session) -> dict[str, Any]:
    orders = _merge_orders(db)
    detail = DEMO_ORDER_DETAIL
    if orders:
        first_no = orders[0]["no"]
        detail = order_detail_page(db, first_no) or DEMO_ORDER_DETAIL
    return {
        "title": "Orders",
        "ORDER_STATS": ORDER_STATS,
        "ORDER_TABS": ORDER_TABS,
        "TYPE_CLS": TYPE_CLS,
        "OSTATUS": OSTATUS,
        "ORDERS": orders,
        "ORDER": detail,
        "CUSTOMERS": _customers_map(orders),
    }


def order_detail_page(db: Session, order_no: str) -> dict[str, Any] | None:
    key = order_no.strip().upper()
    if key == DEMO_ORDER_DETAIL["no"].upper():
        return dict(DEMO_ORDER_DETAIL)
    row = db.scalar(select(MfgSalesOrder).where(MfgSalesOrder.number == order_no))
    if row is None:
        demo = next((o for o in DEMO_ORDERS if o["no"].upper() == key), None)
        if demo:
            merged = dict(DEMO_ORDER_DETAIL)
            merged.update({"no": demo["no"], "cust": demo["cust"], "status": demo["status"], "product": demo["prod"], "qty": demo["qty"], "value": demo["total"]})
            return merged
        return None
    lines = list(db.scalars(select(MfgSalesOrderLine).where(MfgSalesOrderLine.sales_order_id == row.id)).all())
    qty = sum(int(line.quantity) for line in lines) if lines else 0
    total = sum(line.quantity * line.unit_price for line in lines) if lines else Decimal(0)
    merged = dict(DEMO_ORDER_DETAIL)
    merged.update(
        {
            "no": row.number,
            "cust": _customer_name(db, row.customer_id),
            "kind": "Sales Order",
            "status": _display_status(row.status),
            "product": lines[0].description if lines else "TODO",
            "qty": qty or "TODO",
            "ordered": _fmt_date(row.created_at),
            "value": _money(total),
            "notes": "TODO: order notes from sales order",
            "wo": "TODO",
            "bom": "TODO",
            "contact": "TODO",
            "email": "TODO",
            "phone": "TODO",
            "rep": "TODO",
            "sizes": "TODO",
            "colorway": "TODO",
            "artwork": "TODO",
            "code": "TODO",
        }
    )
    return merged


def order_new_page() -> dict[str, Any]:
    return {
        "title": "Create New Order",
        "ORDER": DEMO_ORDER_DETAIL,
        "CO_STEPS": CO_STEPS,
        "CO_PRODUCTS": CO_PRODUCTS,
        "CO_CATS": CO_CATS,
        "CO_COLORS": CO_COLORS,
        "CUSTOMERS": CUSTOMERS_LOGO,
    }


def order_workspace_page(db: Session, order_no: str) -> dict[str, Any] | None:
    o = order_detail_page(db, order_no)
    if o is None:
        return None
    return {
        "title": f"Order {order_no}",
        "o": o,
        "OW_TABS": OW_TABS,
        "DESIGN_NOTES": DESIGN_NOTES,
        "APPROVAL": [(True, "Design Complete", False), (True, "Customer Approval", True), (True, "Production Ready", False), (False, "Released to Production", False)],
        "CUSTOMERS": CUSTOMERS_LOGO,
    }


def approvals_page() -> dict[str, Any]:
    return {
        "title": "Customer Approvals",
        "APPROVAL_STATS": APPROVAL_STATS,
        "APPROVAL_TABS": APPROVAL_TABS,
        "ATYPE": ATYPE,
        "ASTATUS": ASTATUS,
        "APPROVALS": DEMO_APPROVALS,
        "CUSTOMERS": CUSTOMERS_LOGO,
    }


def portal_page(approval_id: str) -> dict[str, Any]:
    o = dict(DEMO_ORDER_DETAIL)
    o["no"] = DEMO_ORDER_DETAIL["no"]
    return {"title": "Your Design Approval", "o": o, "ap": approval_id}


def api_orders_list(db: Session) -> list[dict[str, Any]]:
    return _merge_orders(db)


def api_order_detail(db: Session, order_no: str) -> dict[str, Any] | None:
    return order_detail_page(db, order_no)


def api_approvals_list() -> list[dict[str, Any]]:
    keys = ("id", "customer", "type", "img", "product", "status", "due")
    return [dict(zip(keys, row)) for row in DEMO_APPROVALS]