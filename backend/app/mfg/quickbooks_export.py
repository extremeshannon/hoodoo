"""QuickBooks Online files for the accountant: customers, invoices and vendor bills in the layout its importer takes.

One company, so Hoodoo and Parachute Loft go in the same files; the Memo column says which division.

QuickBooks Online (Intuit help, checked 2027-01-01) takes at most 100 invoices and 1,000 rows a file, no negative
lines or credit memos, and has no import for payments received. So credits and voids are listed in the notes to enter
by hand, and payments come as a list, one row for each invoice paid. Its bill importer (checked 2027-01-01) takes up to
100 bills a file, wants an account on every line, and can add vendors it doesn't know.
"""
from __future__ import annotations

import io
import zipfile
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.mfg import books, purchasing
from app.mfg.accounting_export import _csv
from app.mfg.business_models import MfgCustomer
from app.mfg.sales_models import MfgCustomerAddress, MfgCustomerContact

MAX_INVOICES, MAX_ROWS = 100, 1000
ITEM, SHIPPING, TAX = "Sales", "Shipping", "Sales Tax"
CUSTOMER_HEAD = ["Name", "Company", "Email", "Phone", "Street", "City", "State", "ZIP", "Country"]
INVOICE_HEAD = ["Invoice No", "Customer", "Invoice Date", "Due Date", "Terms", "Memo", "Item", "Item Description", "Item Quantity", "Item Rate", "Item Amount"]
PAYMENT_HEAD = ["Date", "Customer", "Invoice No", "Amount", "Payment Method", "Reference No", "Memo"]
SHIPPING_COST, TAX_COST = "Shipping paid", "Sales tax paid"  # accounts for those parts of a vendor's bill
BILL_HEAD = ["Bill No", "Supplier", "Bill Date", "Due Date", "Account", "Line Description", "Line Amount", "Memo"]
PAID_HEAD = ["Date", "Vendor", "Bill No", "Amount", "Payment Method", "Reference No", "Memo"]


def _day(d: date) -> str:
    return d.strftime("%m/%d/%Y")


def _place(lines: str) -> tuple[str, str]:
    """Street and city from the address text: the city is the last line (or the only one, when it has no number)."""
    parts = [p.strip() for p in (lines or "").splitlines() if p.strip()]
    if len(parts) == 1:
        return (parts[0], "") if any(c.isdigit() for c in parts[0]) else ("", parts[0])
    return ", ".join(parts[:-1]), parts[-1] if parts else ""


def _chunks(groups: list[list[list]]) -> list[list[list]]:
    """Documents (each a list of rows) packed into files QuickBooks will take."""
    files, count = [[]], 0
    for rows in groups:
        if files[-1] and (count == MAX_INVOICES or len(files[-1]) + len(rows) > MAX_ROWS - 1):
            files.append([])
            count = 0
        files[-1].extend(rows)
        count += 1
    return files


def _named(stem: str, head: list[str], groups: list[list[list]]) -> dict[str, str]:
    files = _chunks(groups)
    return {f"{stem}{'' if len(files) == 1 else f'-{n}'}.csv": _csv(head, rows) for n, rows in enumerate(files, 1)}


def _details(*bits) -> str:
    return " · ".join(b for b in bits if b)


def _card(brand: str | None, last4: str | None) -> str:
    return f"{brand or 'Card'} ending {last4}" if last4 else (brand or "")


def build(db: Session, start: date, end: date, side: str = "") -> dict[str, str]:
    """File name to text, for the whole company or one division."""
    if end < start:
        raise ValueError("the end date is before the start date")
    side = books.clean(side)
    chosen = sorted((s for s in books.sales(db, side) if s.status != "draft" and s.day and start <= s.day <= end), key=lambda s: s.number)
    lines = books.sale_lines(db, chosen)
    by_hand, invoices, used = [], [], {}
    for i in chosen:
        if not i.issued or i.total < 0:
            by_hand.append(f"{i.number}  {i.customer}  ${abs(i.total):,.2f}  {'void, leave out' if not i.issued else i.kind.lower() + ', enter as a credit memo'}")
            continue
        base = [i.number, i.customer, _day(i.day), _day(i.due), i.terms, books.name(i.side)]
        rows = [[*base, ITEM, ln.description, ln.quantity, ln.unit_price, ln.amount] for ln in lines[i.number]]
        for label, amount in ((SHIPPING, i.shipping), (TAX, i.tax)):
            if amount:
                rows.append([*base, label, label, 1, amount, amount])
        if sum(r[-1] for r in rows) != i.total or any(r[-1] < 0 for r in rows):
            by_hand.append(f"{i.number}  {i.customer}  ${i.total:,.2f}  has a discount or adjustment, enter by hand")
            continue
        invoices.append(rows)
        used[i.customer] = i.customer_id
    pay_rows = []
    for p in books.receipts(db, side)[::-1]:
        if p.void or not start <= p.day <= end:
            continue
        used[p.customer] = p.customer_id
        left = p.amount - sum((a for _, a in p.applied), books.ZERO)
        for number, amount in [*p.applied, *([("(not applied to an invoice)", left)] if left > 0 else [])]:
            pay_rows.append([_day(p.day), p.customer, number, amount, p.method, p.reference,
                             _details(books.name(p.side), _card(p.card_brand, p.card_last4), p.bank, p.note)])
    cust_rows = []
    for who_name, cid in sorted((k, v) for k, v in used.items() if k):
        c = db.get(MfgCustomer, cid) if cid else None
        who = db.scalars(select(MfgCustomerContact).where(MfgCustomerContact.customer_id == c.id)).first() if c else None
        at = db.scalars(select(MfgCustomerAddress).where(MfgCustomerAddress.customer_id == c.id).order_by(MfgCustomerAddress.kind)).first() if c else None
        street, city = _place(at.lines) if at else ("", "")
        cust_rows.append([who_name, who_name if c and c.kind != "individual" else "", who.email if who else "", who.phone if who else "", street, city,
                          at.region if at else "", at.postal_code if at else "", at.country if at else ""])
    every_bill = books.bills(db, side)[::-1]
    bills, void_bills = [], []
    for b in (b for b in every_bill if start <= b.row.invoice_date <= end):
        if b.row.status == "void":
            void_bills.append(f"{b.row.vendor_number}  {b.vendor}  ${b.row.total:,.2f}  vendor invoice, void, leave out")
            continue
        base = [b.row.vendor_number, b.vendor, _day(b.row.invoice_date), _day(b.row.due_on)]
        memo = _details(books.name(b.side), b.order, b.row.number)
        bills.append([[*base, account, text, amount, memo] for account, text, amount in (
            (b.category, b.category, b.row.subtotal), (SHIPPING_COST, "Shipping", b.row.shipping_amount), (TAX_COST, "Sales tax paid", b.row.tax_amount)) if amount])
    paid_rows = [[_day(p.day), p.bill.vendor, p.bill.row.vendor_number, p.row.amount, p.method, p.row.external_reference,
                  _details(books.name(p.bill.side), _card(p.row.card_brand, p.row.card_last4), p.row.bank_name, p.row.note)]
                 for p in books.bill_payments(db, every_bill)[::-1] if not p.void and start <= p.day <= end]
    files = {
        "1-quickbooks-customers.csv": _csv(CUSTOMER_HEAD, cust_rows),
        **_named("2-quickbooks-invoices", INVOICE_HEAD, invoices),
        "3-payments-to-enter.csv": _csv(PAYMENT_HEAD, pay_rows),
        **_named("4-quickbooks-bills", BILL_HEAD, bills),
        "5-vendor-payments-to-enter.csv": _csv(PAID_HEAD, paid_rows),
    }
    accounts = sorted({r[4] for rows in bills for r in rows})
    by_hand += void_bills
    files["READ ME.txt"] = "\r\n".join([
        f"{books.COMPANY} for QuickBooks Online, {_day(start)} to {_day(end)}",
        f"Division: {books.name(side)}" if side else "Hoodoo and Parachute Loft are divisions of one company. The Memo column says which.",
        "",
        "1. Settings > Import data > Customers: upload 1-quickbooks-customers.csv.",
        "2. Settings > Import data > Invoices: upload 2-quickbooks-invoices.csv. Date format is MM/DD/YYYY.",
        "3. QuickBooks Online has no import for payments received. Enter the ones in 3-payments-to-enter.csv",
        "   with + New > Receive payment.",
        "4. Settings > Import data > Bills: upload 4-quickbooks-bills.csv and tick the box that adds new vendors.",
        "   The accounts named in the file must be in QuickBooks first, or change them to yours.",
        *([f"   Accounts used: {', '.join(accounts)}."] if accounts else []),
        *(["   Loan Payments is not an expense: point it at the loan's account, and have your accountant split out the interest."]
          if purchasing.CATEGORIES["loans"] in accounts else []),
        "5. Enter the payments in 5-vendor-payments-to-enter.csv with + New > Pay bills.",
        "",
        "Import each date range once. Importing it again can make duplicates.",
        "QuickBooks will not import invoices when its sales tax feature is turned on.",
        "Items used on invoices: Sales, Shipping and Sales Tax. Match them to your own items and accounts.",
        *(["", "Not in the import files:", *by_hand] if by_hand else []),
        "",
    ])
    return files


def as_zip(files: dict[str, str]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(name, text)
    return out.getvalue()
