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
    """Sales report over issued invoices, using the reports service. Runs only when dates are given."""
    from datetime import timedelta
    from uuid import UUID

    from sqlalchemy import select

    from app.mfg.reports import ReportError, _window, sales_report
    from app.mfg.sales_models import MfgInvoice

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
            rep = sales_report(db, start, end, cid)
            begin, finish = _window(start, end, "America/Anchorage")
            q = select(MfgInvoice).where(MfgInvoice.status == "issued", MfgInvoice.issued_at >= begin, MfgInvoice.issued_at <= finish)
            if cid:
                q = q.where(MfgInvoice.customer_id == cid)
            from app.forge.north_adapters_p010 import _cust_name

            for inv in db.scalars(q.order_by(MfgInvoice.issued_at)).all():
                rows.append((inv.number, _cust_name(db, inv.customer_id), live.fmt_date(inv.issued_at), inv.kind.title(), live.fmt_money(inv.total)))
            result = {
                "count": rep["invoice_count"],
                "invoiced": live.fmt_money(rep["invoiced"]),
                "credits": live.fmt_money(rep["credits"]),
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


def rpt_financial_page(db: Session) -> dict[str, Any]:
    from datetime import date, timedelta
    from decimal import Decimal

    from sqlalchemy import func, select

    from app.mfg import money, terms
    from app.mfg.purchasing_models import MfgVendorInvoice, MfgVendorPayment
    from app.mfg.sales_models import MfgInvoice, MfgPayment

    by_status = []
    total_issued = Decimal(0)
    for status, cnt, amt in db.execute(
        select(MfgInvoice.status, func.count(), func.coalesce(func.sum(MfgInvoice.total), 0)).group_by(MfgInvoice.status)
    ).all():
        by_status.append((status.title(), int(cnt), live.fmt_money(amt)))
        if status == "issued":
            total_issued = amt
    received = db.scalar(select(func.coalesce(func.sum(MfgPayment.amount), 0)).where(MfgPayment.voided_at.is_(None))) or Decimal(0)
    costs = db.scalar(select(func.coalesce(func.sum(MfgVendorInvoice.total), 0)).where(MfgVendorInvoice.status != "void")) or Decimal(0)
    paid_out = db.scalar(select(func.coalesce(func.sum(MfgVendorPayment.amount), 0)).where(MfgVendorPayment.voided_at.is_(None))) or Decimal(0)
    today = terms.shop_date()
    months = []
    y, m = today.year, today.month
    for _ in range(12):
        first = date(y, m, 1)
        last = (date(y + (m == 12), m % 12 + 1, 1)) - timedelta(days=1)
        f = money.period(db, first, last)
        if any(f.values()):
            months.append((f"{first:%B %Y}", *(live.fmt_money(f[k]) for k in ("sales", "costs", "profit", "cash_in", "cash_out"))))
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return {
        "title": "Financial Reports",
        "sub": "financial",
        "RF_KPIS": [
            ("file-text", live.fmt_money(total_issued), "Invoiced (issued)"),
            ("credit-card", live.fmt_money(received), "Payments Received"),
            ("scale", live.fmt_money(total_issued - received), "Outstanding"),
            ("package", live.fmt_money(costs), "Costs (vendor invoices)"),
            ("send", live.fmt_money(paid_out), "Paid to Vendors"),
            ("dollar-sign", live.fmt_money(total_issued - costs), "Profit (invoiced less costs)"),
        ],
        "RF_MONTHS": months,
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


