"""Money in and money out, for the Financial Dashboard, Financial Reports and the accountant export.

Sales count when a customer invoice is issued, costs when a vendor's invoice is dated, whether or not either has been
paid yet. Cash in and cash out count payments on the day they happened. Void records are left out. Dates are Alaska's.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.mfg import purchasing, terms
from app.mfg.business_models import MfgCustomer
from app.mfg.models import MfgSupplier
from app.mfg.order_status import invoice_state, paid_by_invoice
from app.mfg.purchasing_models import MfgVendorInvoice, MfgVendorPayment
from app.mfg.sales_models import MfgInvoice, MfgPayment

ZERO = Decimal("0.00")
COLORS = ("#FF7A00", "#3B82F6", "#22C55E", "#F5C400", "#A855F7", "#38BDF8", "#E5484D", "#9CA3AF", "#14B8A6", "#F472B6", "#84CC16", "#64748B")


def _sign(inv: MfgInvoice) -> int:
    return -1 if inv.kind in ("credit", "refund") else 1


def _start(day: date) -> datetime:
    return datetime.combine(day, time.min, terms.SHOP_TZ)


def _months(today: date, count: int) -> list[date]:
    y, m, out = today.year, today.month, []
    for _ in range(count):
        out.append(date(y, m, 1))
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return out[::-1]


def period(db: Session, start: date, end: date) -> dict[str, Decimal]:
    """Totals from start to end, both days included."""
    lo, hi = _start(start), _start(end + timedelta(days=1))
    sales = sum((_sign(i) * i.total for i in db.scalars(select(MfgInvoice).where(
        MfgInvoice.status == "issued", MfgInvoice.issued_at >= lo, MfgInvoice.issued_at < hi)).all()), ZERO)
    costs = sum((b.total for b in db.scalars(select(MfgVendorInvoice).where(
        MfgVendorInvoice.status != "void", MfgVendorInvoice.invoice_date >= start, MfgVendorInvoice.invoice_date <= end)).all()), ZERO)
    cash_in = sum((p.amount for p in db.scalars(select(MfgPayment).where(
        MfgPayment.voided_at.is_(None), MfgPayment.posted_at >= lo, MfgPayment.posted_at < hi)).all()), ZERO)
    cash_out = sum((p.amount for p in db.scalars(select(MfgVendorPayment).where(
        MfgVendorPayment.voided_at.is_(None), MfgVendorPayment.paid_at >= lo, MfgVendorPayment.paid_at < hi)).all()), ZERO)
    return {"sales": sales, "costs": costs, "profit": sales - costs, "cash_in": cash_in, "cash_out": cash_out, "cash": cash_in - cash_out}


def owed(db: Session) -> dict[str, Any]:
    """What customers owe us and what we owe vendors, today."""
    today = terms.shop_date()
    paid = paid_by_invoice(db)
    to_us, to_us_late, n_us = ZERO, ZERO, 0
    for i in db.scalars(select(MfgInvoice).where(MfgInvoice.status == "issued")).all():
        left = i.total - paid.get(i.id, ZERO)
        if _sign(i) < 0 or left <= 0:
            continue
        to_us += left
        n_us += 1
        if terms.invoice_due(i) < today:
            to_us_late += left
    bills_paid = purchasing.paid_by_invoice(db)
    by_us, by_us_late, n_by = ZERO, ZERO, 0
    for b in db.scalars(select(MfgVendorInvoice).where(MfgVendorInvoice.status != "void")).all():
        left = purchasing.balance(b, bills_paid.get(b.id))
        if left <= 0:
            continue
        by_us += left
        n_by += 1
        if b.due_on < today:
            by_us_late += left
    return {"to_us": to_us, "to_us_late": to_us_late, "to_us_count": n_us, "by_us": by_us, "by_us_late": by_us_late, "by_us_count": n_by}


def costs_by_category(db: Session, start: date, end: date) -> list[tuple[str, Decimal]]:
    out: dict[str, Decimal] = {}
    for b in db.scalars(select(MfgVendorInvoice).where(
            MfgVendorInvoice.status != "void", MfgVendorInvoice.invoice_date >= start, MfgVendorInvoice.invoice_date <= end)).all():
        label = purchasing.CATEGORIES.get(b.category, b.category)
        out[label] = out.get(label, ZERO) + b.total
    return sorted(out.items(), key=lambda kv: -kv[1])


def recent(db: Session, limit: int = 12) -> list[dict[str, Any]]:
    """Newest first: customer invoices, payments received, vendor invoices, payments to vendors."""
    from app.mfg.sales import METHOD_LABELS

    names = {c.id: c.name for c in db.scalars(select(MfgCustomer)).all()}
    vendors = {v.id: v.name for v in db.scalars(select(MfgSupplier)).all()}
    paid, bills_paid = paid_by_invoice(db), purchasing.paid_by_invoice(db)
    rows = []
    for i in db.scalars(select(MfgInvoice).where(MfgInvoice.status == "issued").order_by(MfgInvoice.issued_at.desc()).limit(limit)).all():
        rows.append({"at": i.issued_at, "day": terms.shop_date(i.issued_at), "icon": "file-text", "type": "Invoice", "ref": i.number,
                     "href": f"/forge/financials/invoices/{i.number}", "who": names.get(i.customer_id, ""), "amount": _sign(i) * i.total,
                     "status": invoice_state(i, paid.get(i.id))})
    for p in db.scalars(select(MfgPayment).where(MfgPayment.voided_at.is_(None)).order_by(MfgPayment.posted_at.desc()).limit(limit)).all():
        rows.append({"at": p.posted_at, "day": terms.shop_date(p.posted_at), "icon": "credit-card", "type": "Payment received",
                     "ref": METHOD_LABELS.get(p.method, p.method), "href": "/forge/financials/payments", "who": names.get(p.customer_id, ""),
                     "amount": p.amount, "status": "Received"})
    bills = db.scalars(select(MfgVendorInvoice).where(MfgVendorInvoice.status != "void")
                       .order_by(MfgVendorInvoice.invoice_date.desc(), MfgVendorInvoice.created_at.desc()).limit(limit)).all()
    for b in bills:
        rows.append({"at": datetime.combine(b.invoice_date, time(12), terms.SHOP_TZ), "day": b.invoice_date, "icon": "package", "type": "Vendor invoice",
                     "ref": b.vendor_number, "href": f"/forge/purchasing/invoices/{b.number}", "who": vendors.get(b.supplier_id, ""), "amount": -b.total,
                     "status": purchasing.invoice_state(b, bills_paid.get(b.id))})
    for p, b in db.execute(select(MfgVendorPayment, MfgVendorInvoice).join(MfgVendorInvoice, MfgVendorInvoice.id == MfgVendorPayment.vendor_invoice_id)
                           .where(MfgVendorPayment.voided_at.is_(None)).order_by(MfgVendorPayment.paid_at.desc()).limit(limit)).all():
        rows.append({"at": p.paid_at, "day": terms.shop_date(p.paid_at), "icon": "send", "type": "Paid vendor", "ref": METHOD_LABELS.get(p.method, p.method),
                     "href": f"/forge/purchasing/invoices/{b.number}", "who": vendors.get(b.supplier_id, ""), "amount": -p.amount, "status": "Paid"})
    rows.sort(key=lambda r: r["at"], reverse=True)
    return rows[:limit]


def dashboard(db: Session, fmt) -> dict[str, Any]:
    """Template values for the Financial Dashboard. fmt turns an amount into text."""
    today = terms.shop_date()
    months = _months(today, 6)
    bounds = [(m, (months[i + 1] if i + 1 < len(months) else today + timedelta(days=1)) - timedelta(days=1)) for i, m in enumerate(months)]
    figures = [period(db, a, b) for a, b in bounds]
    sales, costs = [max(float(f["sales"]), 0.0) for f in figures], [float(f["costs"]) for f in figures]
    profit = [float(f["profit"]) for f in figures]
    top = max(sales + costs + [1.0])
    year_ago = _months(today, 12)[0]
    year = period(db, year_ago, today)
    last30 = period(db, today - timedelta(days=29), today)
    due = owed(db)
    cats = costs_by_category(db, year_ago, today)
    spent = sum((v for _, v in cats), ZERO)
    shares = [(COLORS[n % len(COLORS)], name, round(float(v / spent * 100), 1), fmt(v)) for n, (name, v) in enumerate(cats)] if spent else []
    state: dict[str, list] = {k: [0, ZERO] for k in ("Draft", "Unpaid", "Partly Paid", "Overdue", "Paid")}
    paid = paid_by_invoice(db)
    for i in db.scalars(select(MfgInvoice).where(MfgInvoice.status.in_(("draft", "issued")))).all():
        word = invoice_state(i, paid.get(i.id))
        if word in state:
            state[word][0] += 1
            state[word][1] += i.total if word in ("Draft", "Paid") else i.total - paid.get(i.id, ZERO)
    tone = {"Draft": "", "Unpaid": "o", "Partly Paid": "o", "Overdue": "r", "Paid": "g"}
    late = lambda v: f"{fmt(v)} overdue" if v else "Nothing overdue"  # noqa: E731
    return {
        "FIN_KPI": [
            ("trending-up", "Sales", fmt(year["sales"]), "", "Invoiced, last 12 months"),
            ("package", "Costs", fmt(year["costs"]), "", "Vendor invoices, last 12 months"),
            ("scale", "Profit", fmt(year["profit"]), "r" if year["profit"] < 0 else "g", "Sales less costs"),
            ("arrow-down", "Owed to You", fmt(due["to_us"]), "", late(due["to_us_late"])),
            ("arrow-up", "You Owe Vendors", fmt(due["by_us"]), "", late(due["by_us_late"])),
            ("dollar-sign", "Net Cash", fmt(last30["cash"]), "r" if last30["cash"] < 0 else "g", "Received less paid, 30 days"),
        ],
        "FIN_MONTHS": [m.strftime("%b") for m in months],
        "FIN_REV": sales,
        "FIN_COST": costs,
        "FIN_PROFIT": profit if min(profit) >= 0 else None,
        "FIN_BAR_MAX": top,
        "FIN_TICKS": ["$0", fmt(Decimal(str(round(top / 2, 2)))), fmt(Decimal(str(round(top, 2))))],
        "FIN_COSTS": shares,
        "FIN_COST_LABEL": fmt(spent),
        "FIN_INV_STATUS": [(k, fmt(v), f"{n} invoice{'' if n == 1 else 's'}", tone[k]) for k, (n, v) in state.items() if n],
        "FIN_TX": [(f"{r['day']:%b} {r['day'].day}", r["icon"], r["type"], r["ref"], r["who"], fmt(r["amount"]), r["status"], r["href"], r["amount"] < 0) for r in recent(db)],
        "FIN_30": [
            ("file-text", "Invoiced to customers", fmt(last30["sales"]), "", ""),
            ("credit-card", "Received from customers", fmt(last30["cash_in"]), "", "g"),
            ("package", "Invoiced by vendors", fmt(last30["costs"]), "", ""),
            ("send", "Paid to vendors", fmt(last30["cash_out"]), "", ""),
        ],
    }
