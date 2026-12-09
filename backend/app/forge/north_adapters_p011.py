"""Package 011: reports (live aggregates only)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.forge import north_live as live


def _wo_total(db: Session) -> int:
    from sqlalchemy import func, select

    from app.mfg.work_order_models import MfgWorkOrder

    return int(db.scalar(select(func.count()).select_from(MfgWorkOrder)) or 0)


def _base(db: Session) -> dict[str, Any]:
    counts = live.financial_counts(db)
    wo = live.sales_order_counts(db)
    return {
        "RPT_STATS": live.stats(
            [
                ("shopping-cart", "Orders", "orange"),
                ("file-text", "Quotes", "blue"),
                ("factory", "Production", "green"),
            ],
            {"Orders": wo["total"], "Quotes": counts["quotes"], "Production": _wo_total(db)},
        ),
        "RPT_SERIES": {},
        "RPT_TABLE": [],
        "RPT_LIBRARY": [],
        "RPT_SCHEDULES": [],
        "RI_ITEMS": [],
        "RI_STOCK": [],
        "RP_QUAL": [],
        "RP_WO": [],
        "RP_KPI": [],
        "RF_SERIES": [],
        "FIN_EMPTY": True,
        "RPT_NOTE": "No data for this period" if wo["total"] == 0 and sum(counts.values()) == 0 else "",
        **live.reports_shell(),
    }


# Reports that exist and read live data. The library lists only these.
REPORTS = [
    ("chart-no-axes-column-increasing", "Production Performance", "Work orders, accepted and rejected units", "/forge/reports/production"),
    ("boxes", "Inventory & Purchasing", "Inventory items and costs", "/forge/reports/inventory"),
    ("dollar-sign", "Financial Reports", "Invoices, payments and balances", "/forge/reports/financial"),
    ("layout-grid", "Analytics Dashboard", "Counts across sales, production and catalogue", "/forge/reports"),
]


def _counts(db: Session) -> list[tuple[str, str, str, str]]:
    from sqlalchemy import func, select

    from app.mfg.business_models import MfgCustomer, MfgInventoryItem
    from app.mfg.models import MfgProduct
    from app.mfg.sales_models import MfgInvoice, MfgQuote, MfgSalesOrder
    from app.mfg.work_order_models import MfgWorkOrder

    def n(model) -> str:
        return str(int(db.scalar(select(func.count()).select_from(model)) or 0))

    return [
        ("box", n(MfgProduct), "Products", "/forge/products"),
        ("users", n(MfgCustomer), "Customers", "/forge/customers"),
        ("file-text", n(MfgQuote), "Quotes", "/forge/financials/quotes"),
        ("shopping-cart", n(MfgSalesOrder), "Sales Orders", "/forge/orders"),
        ("receipt", n(MfgInvoice), "Invoices", "/forge/financials/invoices"),
        ("factory", n(MfgWorkOrder), "Work Orders", "/forge/production"),
        ("boxes", n(MfgInventoryItem), "Inventory Items", "/forge/inventory"),
    ]


def rpt_analytics_page(db: Session) -> dict[str, Any]:
    return {"title": "Analytics Dashboard", "sub": "analytics", "RA_COUNTS": _counts(db), "REPORTS": REPORTS, **_base(db)}


def rpt_library_page(db: Session) -> dict[str, Any]:
    return {"title": "Report Library", "sub": "library", "REPORTS": REPORTS, **_base(db)}


def rpt_builder_page(db: Session) -> dict[str, Any]:
    return {"title": "Report Builder", "sub": "builder", "REPORTS": REPORTS, **_base(db)}


def rpt_financial_page(db: Session) -> dict[str, Any]:
    from decimal import Decimal

    from sqlalchemy import func, select

    from app.mfg.sales_models import MfgInvoice, MfgPayment

    by_status = []
    total_issued = Decimal(0)
    for status, cnt, amt in db.execute(
        select(MfgInvoice.status, func.count(), func.coalesce(func.sum(MfgInvoice.total), 0)).group_by(MfgInvoice.status)
    ).all():
        by_status.append((status.title(), int(cnt), live.fmt_money(amt)))
        if status == "issued":
            total_issued = amt
    received = db.scalar(select(func.coalesce(func.sum(MfgPayment.amount), 0))) or Decimal(0)
    return {
        "title": "Financial Reports",
        "sub": "financial",
        "RF_KPIS": [
            ("file-text", live.fmt_money(total_issued), "Invoiced (issued)"),
            ("credit-card", live.fmt_money(received), "Payments Received"),
            ("scale", live.fmt_money(total_issued - received), "Outstanding"),
        ],
        "RF_BY_STATUS": by_status,
        **_base(db),
    }


def rpt_inventory_page(db: Session) -> dict[str, Any]:
    from sqlalchemy import func, select

    from app.mfg.business_models import MfgInventoryItem

    items = db.scalars(select(MfgInventoryItem).order_by(MfgInventoryItem.code).limit(200)).all()
    total = int(db.scalar(select(func.count()).select_from(MfgInventoryItem)) or 0)
    active = sum(1 for i in items if i.active)
    costed = sum(1 for i in items if i.avg_cost_known)
    rows = [
        {
            "code": i.code,
            "name": i.name,
            "cls": i.item_class.replace("_", " ").title(),
            "policy": i.stock_policy.replace("_", " ").title(),
            "cost": live.fmt_money(i.avg_unit_cost) if i.avg_cost_known and i.avg_unit_cost is not None else live.MISSING,
            "status": "Active" if i.active else "Inactive",
        }
        for i in items
    ]
    return {
        "title": "Inventory Reports",
        "sub": "inventory",
        **_base(db),
        "RI_KPIS": [
            ("boxes", str(total), "Inventory Items"),
            ("circle-check", str(active), "Active Items"),
            ("dollar-sign", str(costed), "Items With Known Cost"),
        ],
        "RI_ROWS": rows,
        "RI_TOTAL": total,
    }


def rpt_production_page(db: Session) -> dict[str, Any]:
    from sqlalchemy import func, select

    from app.mfg.models import MfgProduct
    from app.mfg.work_order_models import MfgWorkOrder

    total = int(db.scalar(select(func.count()).select_from(MfgWorkOrder)) or 0)
    by_status: dict[str, int] = {}
    for status, n in db.execute(select(MfgWorkOrder.status, func.count()).group_by(MfgWorkOrder.status)).all():
        by_status[str(status)] = int(n)
    done = sum(n for st, n in by_status.items() if st in ("completed", "closed", "done"))
    accepted = db.scalar(select(func.coalesce(func.sum(MfgWorkOrder.accepted_qty), 0))) or 0
    rejected = db.scalar(select(func.coalesce(func.sum(MfgWorkOrder.rejected_qty), 0))) or 0
    inspected = (accepted or 0) + (rejected or 0)
    first_pass = f"{(accepted / inspected * 100):.1f}%" if inspected else live.MISSING
    rows = []
    for wo, name in db.execute(
        select(MfgWorkOrder, MfgProduct.name)
        .join(MfgProduct, MfgProduct.id == MfgWorkOrder.product_id)
        .order_by(MfgWorkOrder.number.desc())
        .limit(25)
    ).all():
        rows.append(
            {
                "no": wo.number,
                "product": name,
                "qty": f"{wo.quantity:g}",
                "accepted": f"{wo.accepted_qty:g}",
                "rejected": f"{wo.rejected_qty:g}",
                "status": wo.status.replace("_", " ").title(),
            }
        )
    return {
        "title": "Production Reports",
        "sub": "production",
        **_base(db),
        "RP_KPIS": [
            ("clipboard-list", str(total), "Work Orders"),
            ("circle-check", str(done), "Completed"),
            ("layers", f"{accepted:g}", "Units Accepted"),
            ("circle-x", f"{rejected:g}", "Units Rejected"),
            ("award", first_pass, "First-Pass Quality"),
        ],
        "RP_STATUS": sorted(by_status.items()),
        "RP_ROWS": rows,
    }


