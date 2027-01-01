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
        ("file-text", n(MfgInvoice), "Invoices", "/forge/financials/invoices"),
        ("factory", n(MfgWorkOrder), "Work Orders", "/forge/production"),
        ("boxes", n(MfgInventoryItem), "Inventory Items", "/forge/inventory"),
    ]


def rpt_analytics_page(db: Session) -> dict[str, Any]:
    return {"title": "Analytics Dashboard", "sub": "analytics", "RA_COUNTS": _counts(db), "REPORTS": REPORTS, **_base(db)}


def rpt_library_page(db: Session) -> dict[str, Any]:
    from urllib.parse import urlencode

    from sqlalchemy import select

    from app.mfg.report_models import MfgSavedReport

    saved = []
    for row in db.scalars(select(MfgSavedReport).order_by(MfgSavedReport.name)).all():
        f = row.filters or {}
        params = {k: f[k] for k in ("start", "end", "customer_id") if f.get(k)}
        saved.append((row.name, f"{f.get('start', '—')} to {f.get('end', '—')}", "/forge/reports/builder?" + urlencode(params)))
    return {"title": "Report Library", "sub": "library", "REPORTS": REPORTS, "SAVED": saved, **_base(db)}


def rpt_builder_page(db: Session, start: str = "", end: str = "", customer_id: str = "") -> dict[str, Any]:
    """Sales report over issued invoices, from both divisions. Runs only when dates are given."""
    from datetime import timedelta
    from uuid import UUID

    from app.mfg import books
    from app.mfg.reports import ReportError, _window

    from datetime import datetime
    from zoneinfo import ZoneInfo

    today = datetime.now(ZoneInfo("America/Anchorage")).date()  # report dates are Alaska days
    form = {"start": start or (today - timedelta(days=30)).isoformat(), "end": end or today.isoformat(), "customer_id": customer_id}
    result = None
    error = None
    rows = []
    if start and end:
        try:
            cid = UUID(customer_id) if customer_id else None
            _window(start, end, "America/Anchorage")
            first, last = datetime.fromisoformat(start).date(), datetime.fromisoformat(end).date()
            found = [x for x in books.sales(db) if x.issued and x.day and first <= x.day <= last and (cid is None or x.customer_id == cid)]
            for x in reversed(found):
                rows.append((x.number, x.customer, live.fmt_date(x.day), x.kind, live.fmt_money(abs(x.total)), x.href, books.name(x.side)))
            result = {
                "count": len(found),
                "invoiced": live.fmt_money(sum((x.total for x in found if x.total > 0), books.ZERO)),
                "credits": live.fmt_money(-sum((x.total for x in found if x.total < 0), books.ZERO)),
            }
        except (ReportError, ValueError) as exc:
            error = str(exc) or "Check the dates"
    return {
        "title": "Report Builder",
        "sub": "builder",
        "REPORTS": REPORTS,
        "RB_FORM": form,
        "RB_RESULT": result,
        "RB_ERROR": error,
        "RB_ROWS": rows,
        **_base(db),
    }


def rpt_financial_page(db: Session, side: str = "") -> dict[str, Any]:
    from decimal import Decimal

    from app.forge.north_adapters_p010 import side_filter
    from app.mfg import books, money, terms

    side = books.clean(side)
    b = money.Books(db, side)
    zero = Decimal(0)
    status: dict[str, list] = {}
    for s in b.sales:
        row = status.setdefault(s.status.title(), [0, zero])
        row[0] += 1
        row[1] += s.total
    issued = sum((s.total for s in b.sales if s.issued), zero)
    costs = sum((x.row.total for x in b.bills if x.row.status != "void"), zero)
    months = []
    for first, last in reversed(money.month_bounds(12)):
        f = b.period(first, last)
        if any(f.values()):
            months.append((f"{first:%B %Y}", *(live.fmt_money(f[k]) for k in ("sales", "costs", "profit", "cash_in", "cash_out"))))
    return {
        "title": "Financial Reports",
        "sub": "financial",
        **side_filter(side),
        "RF_KPIS": [
            ("file-text", live.fmt_money(issued), "Invoiced (issued)"),
            ("credit-card", live.fmt_money(sum((r.amount for r in b.receipts if not r.void), zero)), "Payments Received"),
            ("scale", live.fmt_money(b.owed()["to_us"]), "Owed to You"),
            ("package", live.fmt_money(costs), "Costs"),
            ("send", live.fmt_money(sum((p.row.amount for p in b.bill_payments if not p.void), zero)), "Paid to Vendors"),
            ("dollar-sign", live.fmt_money(issued - costs), "Profit"),
        ],
        "RF_DIVISIONS": [] if side else money.divisions(b, money.year_start(), terms.shop_date(), live.fmt_money),
        "RF_BY_MONTH": months,
        "RF_BY_STATUS": [(k, n, live.fmt_money(v)) for k, (n, v) in sorted(status.items())],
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


