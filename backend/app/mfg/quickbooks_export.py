"""QuickBooks Online files for the accountant: customers and invoices in the layout its importer takes.

QuickBooks Online (Intuit help, checked 2027-01-01) takes at most 100 invoices and 1,000 rows a file, no negative
lines or credit memos, and has no import for payments received. So credits and voids are listed in the notes to enter
by hand, and payments come as a list, one row for each invoice paid.
"""
from __future__ import annotations

import io
import zipfile
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.mfg import terms
from app.mfg.accounting_export import _csv
from app.mfg.business_models import MfgCustomer
from app.mfg.sales import METHOD_LABELS
from app.mfg.sales_models import MfgCustomerAddress, MfgCustomerContact, MfgInvoice, MfgInvoiceLine, MfgPayment, MfgPaymentAllocation

MAX_INVOICES, MAX_ROWS = 100, 1000
ITEM, SHIPPING, TAX = "Sales", "Shipping", "Sales Tax"
CUSTOMER_HEAD = ["Name", "Company", "Email", "Phone", "Street", "City", "State", "ZIP", "Country"]
INVOICE_HEAD = ["Invoice No", "Customer", "Invoice Date", "Due Date", "Terms", "Memo", "Item", "Item Description", "Item Quantity", "Item Rate", "Item Amount"]
PAYMENT_HEAD = ["Date", "Customer", "Invoice No", "Amount", "Payment Method", "Reference No", "Memo"]


def _day(d: date) -> str:
    return d.strftime("%m/%d/%Y")


def _place(lines: str) -> tuple[str, str]:
    """Street and city from the address text: the city is the last line (or the only one, when it has no number)."""
    parts = [p.strip() for p in (lines or "").splitlines() if p.strip()]
    if len(parts) == 1:
        return (parts[0], "") if any(c.isdigit() for c in parts[0]) else ("", parts[0])
    return ", ".join(parts[:-1]), parts[-1] if parts else ""


def build(db: Session, start: date, end: date) -> dict[str, str]:
    """File name to text."""
    if end < start:
        raise ValueError("the end date is before the start date")
    lo = datetime.combine(start, time.min, terms.SHOP_TZ)
    hi = datetime.combine(end + timedelta(days=1), time.min, terms.SHOP_TZ)
    customers = {c.id: c for c in db.scalars(select(MfgCustomer)).all()}
    name = lambda cid: customers[cid].name if cid in customers else ""  # noqa: E731
    every = list(db.scalars(select(MfgInvoice).where(MfgInvoice.status.in_(("issued", "void"))).order_by(MfgInvoice.number)).all())
    numbers = {i.id: i.number for i in every}
    by_hand, chunks, count, used = [], [[]], 0, set()
    for i in (i for i in every if i.issued_at and lo <= i.issued_at < hi):
        if i.status == "void" or i.kind in ("credit", "refund"):
            by_hand.append(f"{i.number}  {name(i.customer_id)}  ${i.total:,.2f}  {'void, leave out' if i.status == 'void' else i.kind + ', enter as a credit memo'}")
            continue
        base = [i.number, name(i.customer_id), _day(terms.shop_date(i.issued_at)), _day(terms.invoice_due(i)), terms.label(i.payment_terms), "Hoodoo"]
        rows = [[*base, ITEM, ln.description, ln.quantity, ln.unit_price, (ln.quantity * ln.unit_price).quantize(Decimal("0.01"))]
                for ln in db.scalars(select(MfgInvoiceLine).where(MfgInvoiceLine.invoice_id == i.id)).all()]
        for label, amount in ((SHIPPING, i.shipping_amount), (TAX, i.tax_amount)):
            if amount:
                rows.append([*base, label, label, 1, amount, amount])
        if sum(r[-1] for r in rows) != i.total or any(r[-1] < 0 for r in rows):
            by_hand.append(f"{i.number}  {name(i.customer_id)}  ${i.total:,.2f}  has a discount or adjustment, enter by hand")
            continue
        if chunks[-1] and (count == MAX_INVOICES or len(chunks[-1]) + len(rows) > MAX_ROWS - 1):
            chunks.append([])
            count = 0
        chunks[-1].extend(rows)
        count += 1
        used.add(i.customer_id)
    pay_rows = []
    for p in db.scalars(select(MfgPayment).where(MfgPayment.posted_at >= lo, MfgPayment.posted_at < hi, MfgPayment.voided_at.is_(None)).order_by(MfgPayment.posted_at)).all():
        used.add(p.customer_id)
        card = f"{p.card_brand or 'Card'} ending {p.card_last4}" if p.card_last4 else (p.card_brand or "")
        base = lambda number, amount: [_day(terms.shop_date(p.posted_at)), name(p.customer_id), number, amount,  # noqa: E731
                                       METHOD_LABELS.get(p.method, p.method), p.external_reference, " · ".join(x for x in (card, p.bank_name, p.note) if x)]
        left = p.amount
        for a in db.scalars(select(MfgPaymentAllocation).where(MfgPaymentAllocation.payment_id == p.id)).all():
            pay_rows.append(base(numbers.get(a.invoice_id, ""), a.amount))
            left -= a.amount
        if left > 0:
            pay_rows.append(base("(not applied to an invoice)", left))
    cust_rows = []
    for c in sorted((customers[k] for k in used if k in customers), key=lambda c: c.name):
        who = db.scalars(select(MfgCustomerContact).where(MfgCustomerContact.customer_id == c.id)).first()
        at = db.scalars(select(MfgCustomerAddress).where(MfgCustomerAddress.customer_id == c.id).order_by(MfgCustomerAddress.kind)).first()
        street, city = _place(at.lines) if at else ("", "")
        cust_rows.append([c.name, c.name if c.kind != "individual" else "", who.email if who else "", who.phone if who else "", street, city,
                          at.region if at else "", at.postal_code if at else "", at.country if at else ""])
    files = {"1-quickbooks-customers.csv": _csv(CUSTOMER_HEAD, cust_rows)}
    for n, rows in enumerate(chunks, 1):
        files[f"2-quickbooks-invoices{'' if len(chunks) == 1 else f'-{n}'}.csv"] = _csv(INVOICE_HEAD, rows)
    files["3-payments-to-enter.csv"] = _csv(PAYMENT_HEAD, pay_rows)
    files["READ ME.txt"] = "\r\n".join([
        f"Hoodoo sales for QuickBooks Online, {_day(start)} to {_day(end)}",
        "",
        "1. Settings > Import data > Customers: upload 1-quickbooks-customers.csv.",
        "2. Settings > Import data > Invoices: upload 2-quickbooks-invoices.csv. Date format is MM/DD/YYYY.",
        "3. QuickBooks Online has no import for payments received. Enter the ones in 3-payments-to-enter.csv",
        "   with + New > Receive payment.",
        "",
        "Import each date range once. Importing it again can make duplicates.",
        "QuickBooks will not import invoices when its sales tax feature is turned on.",
        "Items used: Sales, Shipping and Sales Tax. Match them to your own items and accounts.",
        *(["", "Not in the invoice file:", *by_hand] if by_hand else []),
        "",
    ])
    return files


def as_zip(files: dict[str, str]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(name, text)
    return out.getvalue()
