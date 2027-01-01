"""Invoices, vendor invoices and payments for the accountant: CSV files for a date range (Alaska dates), one zip or one at a time.

Hoodoo and Parachute Loft together (one company), with a Division column, or one division on its own. Get Out Aviation is
a separate company and isn't here. Invoices are picked by issue date, payments by the date received. Voided ones are listed and marked, and left out of
the totals. Drafts are not included.
"""
from __future__ import annotations

import csv
import io
import zipfile
from datetime import date

from sqlalchemy.orm import Session

from app.mfg import books, purchasing_export, terms
from app.mfg.books import ZERO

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


def _totals(invoices, payments, every, side: str) -> dict:
    ours = lambda s: not side or s == side  # noqa: E731
    live = [i for i in invoices if i.issued and ours(i.side)]
    total = lambda f: sum((f(i) for i in live), ZERO)  # noqa: E731
    out = {"Invoices issued": len(live), "Sales (before tax and shipping)": total(lambda i: i.subtotal), "Shipping charged": total(lambda i: i.shipping),
           "Sales tax charged": total(lambda i: i.tax), "Total invoiced": total(lambda i: i.total)}
    good = [p for p in payments if not p.void and ours(p.side)]
    for p in sorted(good, key=lambda p: p.method):
        out[f"Received: {p.method}"] = out.get(f"Received: {p.method}", ZERO) + p.amount
    out["Total received"] = sum((p.amount for p in good), ZERO)
    out[f"Still owed on all invoices (as of {terms.shop_date().isoformat()})"] = sum((i.balance for i in every if ours(i.side)), ZERO)
    return out


def _table(selling: dict, buying: dict, columns: list[str]) -> list[list]:
    """Summary rows with a column for each of these ('' is the company). A line one division doesn't have is 0."""
    rows = []
    for part in (selling, buying):
        rows += [[""] * (len(columns) + 1)] if rows else []
        rows += [[label, *(part[c].get(label, ZERO) for c in columns)] for label in part[""]]
    return rows


def build(db: Session, start: date, end: date, side: str = "") -> dict[str, str]:
    """File name to CSV text, for the whole company or one division."""
    if end < start:
        raise ValueError("the end date is before the start date")
    side = books.clean(side)
    every = sorted((s for s in books.sales(db, side) if s.status != "draft" and s.day), key=lambda s: s.number)
    invoices = [s for s in every if start <= s.day <= end]
    lines = books.sale_lines(db, invoices)
    payments = [r for r in books.receipts(db, side)[::-1] if start <= r.day <= end]
    day = lambda d: d.isoformat()  # noqa: E731
    div = books.name
    buying, buying_totals = purchasing_export.build(db, start, end, _csv, side)
    columns = [side] if side else ["", *books.DIVISIONS]
    selling = {s: _totals(invoices, payments, every, s) for s in ("", *books.DIVISIONS)}
    if side:  # everything read is already this division's
        selling[""], buying_totals[""] = selling[side], buying_totals[side]
    return {
        "summary": _csv(
            ["Item", *([div(side)] if side else [f"{books.COMPANY_SHORT} total", *books.DIVISIONS.values()])],
            [["Company", books.COMPANY], ["Period", f"{day(start)} to {day(end)}"], *_table(selling, buying_totals, columns)]),
        "invoices": _csv(
            ["Invoice", "Division", "Invoice Date", "Due Date", "Customer", "Order", "Type", "Terms", "Subtotal", "Shipping", "Sales Tax", "Tax Rule", "Total",
             "Paid to Date", "Balance", "Status"],
            [[i.number, div(i.side), day(i.day), day(i.due), i.customer, i.order, i.kind, i.terms, i.subtotal, i.shipping, i.tax, i.jurisdiction, i.total, i.paid,
              i.balance, i.state] for i in invoices]),
        "invoice-lines": _csv(
            ["Invoice", "Division", "Invoice Date", "Customer", "Description", "Qty", "Unit Price", "Amount", "Taxable", "Status"],
            [[i.number, div(i.side), day(i.day), i.customer, ln.description, ln.quantity, ln.unit_price, ln.amount, "Yes" if ln.taxable else "No",
              "Issued" if i.issued else "Void"] for i in invoices for ln in lines[i.number]]),
        "payments": _csv(
            ["Date Received", "Division", "Customer", "Method", "Amount", "Invoices", "Applied", "Check # / Reference", "Bank", "Card Type", "Card Last 4", "Note",
             "Status", "Void Reason"],
            [[day(p.day), div(p.side), p.customer, p.method, p.amount, "; ".join(n for n, _ in p.applied), sum((a for _, a in p.applied), ZERO), p.reference, p.bank,
              p.card_brand, p.card_last4, p.note, "Void" if p.void else "Received", p.void_reason] for p in payments]),
        "open-balances": _csv(
            ["Invoice", "Division", "Invoice Date", "Due Date", "Customer", "Total", "Paid", "Balance", "Status"],
            [[i.number, div(i.side), day(i.day), day(i.due), i.customer, i.total, i.paid, i.balance, i.state] for i in every if i.balance > 0]),
        **buying,
    }


def as_zip(files: dict[str, str]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(f"{name}.csv", "\ufeff" + text)  # BOM so Excel reads names with accents
    return out.getvalue()
