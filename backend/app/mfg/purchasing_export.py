"""The buying half of the accountant export: vendor invoices, payments to vendors and what is still owed to them."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.mfg import books, terms
from app.mfg.books import ZERO

PARTS = ("vendor-invoices", "vendor-payments", "vendor-balances")


def _totals(chosen, payments, every, side: str) -> dict[str, Decimal | int]:
    ours = lambda s: not side or s == side  # noqa: E731
    live = [b for b in chosen if b.row.status != "void" and ours(b.side)]
    out: dict[str, Decimal | int] = {"Vendor invoices": len(live)}
    for b in sorted((b for b in live if b.is_cost), key=lambda b: b.category):
        out[f"Costs: {b.category}"] = out.get(f"Costs: {b.category}", ZERO) + b.row.total
    out["Total costs (vendor invoices)"] = sum((b.row.total for b in live if b.is_cost), ZERO)
    loans = sum((b.row.total for b in live if not b.is_cost), ZERO)
    if loans:
        out["Loan payments billed (not in costs; split interest from principal)"] = loans
    good = [p for p in payments if not p.void and ours(p.bill.side)]
    for p in sorted(good, key=lambda p: p.method):
        out[f"Paid to vendors: {p.method}"] = out.get(f"Paid to vendors: {p.method}", ZERO) + p.row.amount
    out["Total paid to vendors"] = sum((p.row.amount for p in good), ZERO)
    out[f"Still owed to vendors (as of {terms.shop_date().isoformat()})"] = sum((b.balance for b in every if ours(b.side)), ZERO)
    return out


def build(db: Session, start: date, end: date, to_csv, side: str = "") -> tuple[dict[str, str], dict[str, dict]]:
    """({part: csv text}, totals for the company ('') and each division). Vendor invoices go by the date on them, payments by the day paid."""
    every = books.bills(db, side)[::-1]
    chosen = [b for b in every if start <= b.row.invoice_date <= end]
    payments = [p for p in books.bill_payments(db, every)[::-1] if start <= p.day <= end]
    day = lambda d: d.isoformat()  # noqa: E731
    return {
        "vendor-invoices": to_csv(
            ["Vendor Invoice", "Division", "Invoice Date", "Due Date", "Vendor", "Purchase Order", "Category", "Terms", "Subtotal", "Shipping", "Tax", "Total",
             "Paid to Date", "Balance", "Status", "Our #", "Notes"],
            [[b.row.vendor_number, books.name(b.side), day(b.row.invoice_date), day(b.row.due_on), b.vendor, b.order, b.category, terms.label(b.row.payment_terms),
              b.row.subtotal, b.row.shipping_amount, b.row.tax_amount, b.row.total, b.paid, b.balance, b.state, b.row.number, b.row.notes] for b in chosen]),
        "vendor-payments": to_csv(
            ["Date Paid", "Division", "Vendor", "Vendor Invoice", "Method", "Amount", "Check # / Reference", "Bank", "Card Type", "Card Last 4", "Note", "Status",
             "Void Reason", "Our #"],
            [[day(p.day), books.name(p.bill.side), p.bill.vendor, p.bill.row.vendor_number, p.method, p.row.amount, p.row.external_reference, p.row.bank_name,
              p.row.card_brand, p.row.card_last4, p.row.note, "Void" if p.void else "Paid", p.row.void_reason, p.bill.row.number] for p in payments]),
        "vendor-balances": to_csv(
            ["Vendor Invoice", "Division", "Invoice Date", "Due Date", "Vendor", "Total", "Paid", "Balance", "Status", "Our #"],
            [[b.row.vendor_number, books.name(b.side), day(b.row.invoice_date), day(b.row.due_on), b.vendor, b.row.total, b.paid, b.balance, b.state, b.row.number]
             for b in every if b.balance > 0]),
    }, {s: _totals(chosen, payments, every, s) for s in ("", *books.DIVISIONS)}
