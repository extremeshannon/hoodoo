"""The company's books: Hoodoo (Forge) and Parachute Loft records read as one list.

One legal company, two divisions. Each side keeps its own invoice tables, numbers and design. This module only reads
them and turns them into the same shape, so dashboards, reports and the accountant export can show the company total
or one division. Amounts are Decimal dollars; credits are negative. Get Out Aviation is a separate company and is not here.

A hoodooak.com store order counts as a Hoodoo sale, and as its own payment, once the customer has paid online with a real
card. Test-mode payments never count, and neither do unpaid orders: money taken for those another way goes on a Forge invoice.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.mfg import purchasing, terms
from app.mfg.business_models import MfgCustomer, MfgPurchaseOrder
from app.mfg.models import MfgSupplier
from app.mfg.order_status import invoice_state, paid_by_invoice
from app.mfg.purchasing_models import MfgVendorInvoice, MfgVendorPayment
from app.mfg.sales import METHOD_LABELS
from app.mfg.sales_models import MfgInvoice, MfgInvoiceLine, MfgPayment, MfgPaymentAllocation, MfgSalesOrder

COMPANY = "Here's Hopin It Opens LLC"
COMPANY_SHORT = "HHIO"
DIVISIONS = {"forge": "Hoodoo", "loft": "Parachute Loft"}  # the value saved in the division columns, and its name
ZERO, CENT = Decimal("0.00"), Decimal("0.01")


def clean(side: str | None) -> str:
    """'forge', 'loft', or '' for the whole company."""
    return side if side in DIVISIONS else ""


def name(side: str | None) -> str:
    return DIVISIONS.get(side or "", f"{COMPANY_SHORT} (all)")


@dataclass
class Sale:
    side: str
    id: Any
    number: str
    customer_id: Any  # the Hoodoo-side id, the same for both divisions because customers are shared
    customer: str
    at: datetime | None
    day: date | None
    due: date
    due_text: str
    terms: str
    order: str
    kind: str
    status: str  # draft, issued or void
    state: str
    subtotal: Decimal
    shipping: Decimal
    tax: Decimal
    total: Decimal
    paid: Decimal
    jurisdiction: str
    href: str
    source: str = "invoice"  # or store: a hoodooak.com order paid online

    @property
    def issued(self) -> bool:
        return self.status == "issued"

    @property
    def balance(self) -> Decimal:
        return max(self.total - self.paid, ZERO) if self.issued and self.total > 0 else ZERO

    @property
    def late(self) -> bool:
        return self.balance > 0 and self.due < terms.shop_date()


@dataclass
class Line:
    description: str
    quantity: Decimal
    unit_price: Decimal
    amount: Decimal
    taxable: bool


@dataclass
class Receipt:
    side: str
    id: Any
    customer_id: Any
    customer: str
    at: datetime
    day: date
    method: str
    amount: Decimal
    reference: str
    bank: str
    card_brand: str
    card_last4: str
    note: str
    void: bool
    void_reason: str
    href: str
    applied: list[tuple[str, Decimal]] = field(default_factory=list)  # (invoice number, amount)
    source: str = "invoice"  # or store: paid online on hoodooak.com, so it can't be voided here


@dataclass
class Bill:
    side: str
    row: MfgVendorInvoice
    vendor: str
    order: str
    category: str
    paid: Decimal
    balance: Decimal
    state: str
    href: str

    @property
    def is_cost(self) -> bool:
        """Not void, and not paying back a loan."""
        return self.row.status != "void" and self.row.category not in purchasing.NOT_COSTS


@dataclass
class BillPayment:
    bill: Bill
    row: MfgVendorPayment
    day: date
    method: str
    void: bool


def _usd(cents) -> Decimal:
    return (Decimal(int(cents or 0)) / 100).quantize(CENT)


def _noon(day: date) -> datetime:
    return datetime.combine(day, time(12), terms.SHOP_TZ)


def _loft(db: Session) -> bool:
    from app.loft import billing

    return billing.available(db)


# ---------------------------------------------------------------- customer invoices


def _forge_sales(db: Session) -> list[Sale]:
    names = dict(db.execute(select(MfgCustomer.id, MfgCustomer.name)).all())
    orders = dict(db.execute(select(MfgSalesOrder.id, MfgSalesOrder.number)).all())
    paid = paid_by_invoice(db)
    out = []
    for i in db.scalars(select(MfgInvoice)).all():
        s = -1 if i.kind in ("credit", "refund") else 1
        got = paid.get(i.id, ZERO)
        out.append(Sale(
            "forge", i.id, i.number, i.customer_id, names.get(i.customer_id, ""), i.issued_at, terms.shop_date(i.issued_at) if i.issued_at else None,
            terms.invoice_due(i), terms.due_text(i), terms.label(i.payment_terms), orders.get(i.sales_order_id, ""), i.kind.title(), i.status,
            invoice_state(i, got), s * i.subtotal, s * i.shipping_amount, s * i.tax_amount, s * i.total, got, i.jurisdiction or "",
            f"/forge/financials/invoices/{i.number}"))
    return out


def _loft_sales(db: Session) -> list[Sale]:
    from app.loft import billing

    shared = {k: (cid, who) for k, cid, who in db.execute(
        select(MfgCustomer.loft_customer_id, MfgCustomer.id, MfgCustomer.name).where(MfgCustomer.loft_customer_id.is_not(None))).all()}
    today, out = terms.shop_date(), []
    for i in billing.invoices(db):
        cid, who = shared.get(i["customer_id"], (None, i["cust_name"] or ""))
        status = i["status"] if i["status"] in ("draft", "void") else "issued"
        day = None if status == "draft" else i["issued_on"] or terms.shop_date(i["created_at"])
        due = i["due_date"] or day or today
        total, got = _usd(i["amount_cents"]), _usd(i["paid_cents"])
        if status != "issued":
            state = status.title()
        elif got >= total:
            state = "Paid"
        else:
            state = "Overdue" if due < today else "Partly Paid" if got > 0 else "Unpaid"
        words = (i["terms"] or "").strip()
        tax = _usd(i["tax_cents"])
        out.append(Sale(
            "loft", i["id"], i["invoice_number"], cid, who, _noon(day) if day else None, day, due,
            "On Receipt" if words.lower() == "due on receipt" else due.strftime("%b %-d, %Y"), words,
            f"{i['n_wo']} work order{'' if i['n_wo'] == 1 else 's'}" if i["n_wo"] else "", "Standard", status, state,
            total - tax, ZERO, tax, total, got, "", f"/loft/invoices/{i['id']}"))
    return out


def _store_orders(db: Session) -> list[tuple[Any, Any, str, date]]:
    """(order, shared customer id or None, customer name, the day it was paid) for store orders paid with a real card."""
    from app.models import Order, User

    shared = {k: (cid, who) for k, cid, who in db.execute(text(
        "SELECT l.portal_user_id::text, m.id, m.name FROM loft.customers l JOIN public.mfg_customers m ON m.loft_customer_id = l.id "
        "WHERE l.portal_user_id IS NOT NULL AND l.portal_status = 'linked'")).all()} if _loft(db) else {}
    out = []
    for o, full_name, email in db.execute(select(Order, User.full_name, User.email).join(User, User.id == Order.user_id).where(
            Order.payment_status == "paid", Order.payment_mode == "live", Order.paid_at.is_not(None))).all():
        cid, who = shared.get(str(o.user_id), (None, full_name or email or "Store customer"))
        out.append((o, cid, who, terms.shop_date(o.paid_at)))
    return out


def _store_sales(db: Session) -> list[Sale]:
    from app.store_emails import order_number

    out = []
    for o, cid, who, day in _store_orders(db):
        gone = o.status == "cancelled"
        total, shipping = Decimal(o.total), Decimal(o.shipping_amount or 0)
        out.append(Sale(
            "forge", o.id, order_number(o.id), cid, who, o.paid_at, day, day, "Paid online", "Paid online", "Website order", "Store Order",
            "void" if gone else "issued", "Void" if gone else "Paid", Decimal(o.subtotal), shipping, total - Decimal(o.subtotal) - shipping, total,
            ZERO if gone else total, "", "/forge/orders/web", "store"))
    return out


def sales(db: Session, side: str = "") -> list[Sale]:
    """Every customer invoice and paid store order, drafts and void ones too, newest first with drafts on top."""
    rows = (_forge_sales(db) + _store_sales(db) if side != "loft" else []) + (_loft_sales(db) if side != "forge" and _loft(db) else [])
    rows.sort(key=lambda r: r.number, reverse=True)
    rows.sort(key=lambda r: r.day or date.max, reverse=True)
    return rows


def sale_lines(db: Session, rows: list[Sale]) -> dict[str, list[Line]]:
    """Invoice number to its lines."""
    out: dict[str, list[Line]] = {r.number: [] for r in rows}
    store = {r.id: r for r in rows if r.source == "store"}
    forge = {r.id: r for r in rows if r.side == "forge" and r.source != "store"}
    loft = {r.id: r for r in rows if r.side == "loft"}
    if forge:
        for ln in db.scalars(select(MfgInvoiceLine).where(MfgInvoiceLine.invoice_id.in_(list(forge)))).all():
            r = forge[ln.invoice_id]
            amount = (ln.quantity * ln.unit_price).quantize(CENT)
            out[r.number].append(Line(ln.description, ln.quantity, ln.unit_price, -amount if r.kind in ("Credit", "Refund") else amount, bool(ln.taxable)))
    if store:
        from app.models import OrderLine

        for ln in db.scalars(select(OrderLine).where(OrderLine.order_id.in_(list(store))).order_by(OrderLine.id)).all():
            out[store[ln.order_id].number].append(Line(ln.label_snapshot or ln.product_name_snapshot, Decimal(ln.quantity), ln.unit_price, ln.line_total, False))
    if loft:
        for ln in db.execute(text("SELECT * FROM loft.invoice_lines WHERE invoice_id = ANY(:ids) ORDER BY invoice_id, sort_order, id"), {"ids": list(loft)}).mappings():
            qty, amount = Decimal(ln["qty"] or 1), _usd(ln["amount_cents"])
            unit = _usd(ln["unit_cents"]) if ln["unit_cents"] is not None else amount
            if (qty * unit).quantize(CENT) != amount:  # a line priced as a whole
                qty, unit = Decimal(1), amount
            out[loft[ln["invoice_id"]].number].append(Line(ln["description"] or "Loft service", qty, unit, amount, bool(ln["taxable"])))
    return out


# ---------------------------------------------------------------- payments received


def _forge_receipts(db: Session) -> list[Receipt]:
    names = dict(db.execute(select(MfgCustomer.id, MfgCustomer.name)).all())
    numbers = dict(db.execute(select(MfgInvoice.id, MfgInvoice.number)).all())
    applied: dict = {}
    for a in db.scalars(select(MfgPaymentAllocation)).all():
        applied.setdefault(a.payment_id, []).append((numbers.get(a.invoice_id, ""), a.amount))
    return [Receipt(
        "forge", str(p.id), p.customer_id, names.get(p.customer_id, ""), p.posted_at, terms.shop_date(p.posted_at), METHOD_LABELS.get(p.method, p.method),
        p.amount, p.external_reference or "", p.bank_name or "", p.card_brand or "", p.card_last4 or "", p.note or "", p.voided_at is not None,
        p.void_reason or "", "/forge/financials/payments", applied.get(p.id, [])) for p in db.scalars(select(MfgPayment)).all()]


def _loft_receipts(db: Session) -> list[Receipt]:
    from app.loft import billing

    words = {**dict(billing.PAY_METHODS), "transfer": METHOD_LABELS["ach"], "card": METHOD_LABELS["card"]}  # the same word on both sides
    invoices = {r.id: r for r in _loft_sales(db)}
    out = []
    for p in db.execute(text("SELECT * FROM loft.payments ORDER BY id")).mappings():
        inv = invoices.get(p["invoice_id"])
        if inv is None:
            continue
        out.append(Receipt(
            "loft", p["id"], inv.customer_id, inv.customer, _noon(p["received_on"]), p["received_on"], words.get(p["method"], p["method"]),
            _usd(p["amount_cents"]), p["reference"] or "", "", "", "", p["notes"] or "", p["voided_at"] is not None, "", inv.href,
            [] if p["voided_at"] else [(inv.number, _usd(p["amount_cents"]))]))
    return out


def _store_receipts(db: Session) -> list[Receipt]:
    from app.store_emails import order_number

    out = []
    for o, cid, who, day in _store_orders(db):
        gone, number, amount = o.status == "cancelled", order_number(o.id), Decimal(o.amount_paid if o.amount_paid is not None else o.total)
        out.append(Receipt(
            "forge", str(o.id), cid, who, o.paid_at, day, "Card (online)", amount, o.payment_intent_id or "", "", "", "", "Website order", gone,
            "Order cancelled" if gone else "", "/forge/orders/web", [] if gone else [(number, amount)], "store"))
    return out


def receipts(db: Session, side: str = "") -> list[Receipt]:
    """Payments from customers, void ones too, newest first."""
    rows = (_forge_receipts(db) + _store_receipts(db) if side != "loft" else []) + (_loft_receipts(db) if side != "forge" and _loft(db) else [])
    return sorted(rows, key=lambda r: r.at, reverse=True)


# ---------------------------------------------------------------- vendor invoices and payments to vendors


def bills(db: Session, side: str = "") -> list[Bill]:
    """Vendor invoices, void ones too, newest first."""
    vendors = dict(db.execute(select(MfgSupplier.id, MfgSupplier.name)).all())
    orders = dict(db.execute(select(MfgPurchaseOrder.id, MfgPurchaseOrder.number)).all())
    paid = purchasing.paid_by_invoice(db)
    query = select(MfgVendorInvoice).order_by(MfgVendorInvoice.invoice_date.desc(), MfgVendorInvoice.number.desc())
    if side:
        query = query.where(MfgVendorInvoice.division == side)
    return [Bill(b.division, b, vendors.get(b.supplier_id, ""), orders.get(b.purchase_order_id, ""), purchasing.CATEGORIES.get(b.category, b.category),
                 paid.get(b.id, ZERO), purchasing.balance(b, paid.get(b.id)), purchasing.invoice_state(b, paid.get(b.id)),
                 f"/forge/purchasing/invoices/{b.number}") for b in db.scalars(query).all()]


def bill_payments(db: Session, rows: list[Bill]) -> list[BillPayment]:
    """Payments to vendors on these invoices, void ones too, newest first."""
    by_id, methods = {b.row.id: b for b in rows}, purchasing.pay_methods()
    return [BillPayment(by_id[p.vendor_invoice_id], p, terms.shop_date(p.paid_at), methods.get(p.method, p.method), p.voided_at is not None)
            for p in db.scalars(select(MfgVendorPayment).order_by(MfgVendorPayment.paid_at.desc())).all() if p.vendor_invoice_id in by_id]
