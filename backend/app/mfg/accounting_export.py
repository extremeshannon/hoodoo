"""Invoices, vendor invoices and payments for the accountant: CSV files for a date range (Alaska dates), one zip or one at a time.

Invoices are picked by issue date, payments by the date received. Voided ones are listed and marked, and left out of
the totals. Drafts are not included.
"""
from __future__ import annotations

import csv
import io
import zipfile
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.mfg import purchasing_export, terms
from app.mfg.business_models import MfgCustomer
from app.mfg.order_status import invoice_state, paid_by_invoice
from app.mfg.sales import METHOD_LABELS
from app.mfg.sales_models import MfgInvoice, MfgInvoiceLine, MfgPayment, MfgPaymentAllocation, MfgSalesOrder

PARTS = ("summary", "invoices", "invoice-lines", "payments", "open-balances", *purchasing_export.PARTS)


def _cell(value):
    """Text typed by people must not run as a formula when the file is opened in Excel."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return "" if value is None else value


def _csv(header: list[str], rows: list[list]) -> str:
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(header)
    w.writerows([[_cell(v) for v in row] for row in rows])
    return out.getvalue()


def build(db: Session, start: date, end: date) -> dict[str, str]:
    if end < start:
        raise ValueError("the end date is before the start date")
    lo = datetime.combine(start, time.min, terms.SHOP_TZ)
    hi = datetime.combine(end + timedelta(days=1), time.min, terms.SHOP_TZ)
    names = {c.id: c.name for c in db.scalars(select(MfgCustomer)).all()}
    orders = {o.id: o.number for o in db.scalars(select(MfgSalesOrder)).all()}
    paid = paid_by_invoice(db)
    zero = Decimal("0.00")

    def sign(i) -> int:
        return -1 if i.kind in ("credit", "refund") else 1

    every = list(db.scalars(select(MfgInvoice).where(MfgInvoice.status.in_(("issued", "void"))).order_by(MfgInvoice.number)).all())
    invoices = [i for i in every if i.issued_at and lo <= i.issued_at < hi]
    inv_rows, line_rows = [], []
    for i in invoices:
        day = terms.shop_date(i.issued_at).isoformat()
        got = paid.get(i.id, zero)
        void = i.status == "void"
        s = sign(i)
        inv_rows.append([i.number, day, terms.invoice_due(i).isoformat(), names.get(i.customer_id, ""), orders.get(i.sales_order_id, ""), i.kind.title(),
                         terms.label(i.payment_terms), s * i.subtotal, s * i.shipping_amount, s * i.tax_amount, i.jurisdiction or "", s * i.total, got,
                         zero if void or s < 0 else i.total - got, invoice_state(i, got)])
        for ln in db.scalars(select(MfgInvoiceLine).where(MfgInvoiceLine.invoice_id == i.id)).all():
            line_rows.append([i.number, day, names.get(i.customer_id, ""), ln.description, ln.quantity, ln.unit_price,
                              (s * ln.quantity * ln.unit_price).quantize(Decimal("0.01")), "Yes" if ln.taxable else "No", "Void" if void else "Issued"])
    numbers = {i.id: i.number for i in every}
    applied: dict = {}
    for a in db.scalars(select(MfgPaymentAllocation)).all():
        applied.setdefault(a.payment_id, []).append((numbers.get(a.invoice_id, ""), a.amount))
    payments = list(db.scalars(select(MfgPayment).where(MfgPayment.posted_at >= lo, MfgPayment.posted_at < hi).order_by(MfgPayment.posted_at)).all())
    pay_rows, by_method = [], {}
    for p in payments:
        label = METHOD_LABELS.get(p.method, p.method)
        used = applied.get(p.id, [])
        void = p.voided_at is not None
        if not void:
            by_method[label] = by_method.get(label, zero) + p.amount
        pay_rows.append([terms.shop_date(p.posted_at).isoformat(), names.get(p.customer_id, ""), label, p.amount, "; ".join(n for n, _ in used),
                         sum((a for _, a in used), zero), p.external_reference, p.bank_name, p.card_brand, p.card_last4, p.note,
                         "Void" if void else "Received", p.void_reason])
    open_rows = [
        [i.number, terms.shop_date(i.issued_at).isoformat(), terms.invoice_due(i).isoformat(), names.get(i.customer_id, ""), i.total,
         paid.get(i.id, zero), i.total - paid.get(i.id, zero), invoice_state(i, paid.get(i.id))]
        for i in every
        if i.status == "issued" and i.issued_at and sign(i) > 0 and i.total - paid.get(i.id, zero) > 0
    ]
    live = [i for i in invoices if i.status == "issued"]
    total = lambda f: sum((sign(i) * f(i) for i in live), zero)  # noqa: E731
    summary = [
        ["Period", f"{start.isoformat()} to {end.isoformat()}"],
        ["Invoices issued", len(live)],
        ["Sales (before tax and shipping)", total(lambda i: i.subtotal)],
        ["Shipping charged", total(lambda i: i.shipping_amount)],
        ["Sales tax charged", total(lambda i: i.tax_amount)],
        ["Total invoiced", total(lambda i: i.total)],
        *[[f"Received: {m}", v] for m, v in sorted(by_method.items())],
        ["Total received", sum(by_method.values(), zero)],
        [f"Still owed on all invoices (as of {terms.shop_date().isoformat()})", sum((r[6] for r in open_rows), zero)],
    ]
    buying, buying_summary = purchasing_export.build(db, start, end, _csv)
    summary += [["", ""], *buying_summary]
    return {
        "summary": _csv(["Item", "Amount"], summary),
        "invoices": _csv(["Invoice", "Invoice Date", "Due Date", "Customer", "Order", "Type", "Terms", "Subtotal", "Shipping", "Sales Tax", "Tax Rule",
                          "Total", "Paid to Date", "Balance", "Status"], inv_rows),
        "invoice-lines": _csv(["Invoice", "Invoice Date", "Customer", "Description", "Qty", "Unit Price", "Amount", "Taxable", "Status"], line_rows),
        "payments": _csv(["Date Received", "Customer", "Method", "Amount", "Invoices", "Applied", "Check # / Reference", "Bank", "Card Type", "Card Last 4",
                          "Note", "Status", "Void Reason"], pay_rows),
        "open-balances": _csv(["Invoice", "Invoice Date", "Due Date", "Customer", "Total", "Paid", "Balance", "Status"], open_rows),
        **buying,
    }


def as_zip(files: dict[str, str]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(f"{name}.csv", "\ufeff" + text)  # BOM so Excel reads names with accents
    return out.getvalue()
