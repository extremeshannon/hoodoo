"""The buying half of the accountant export: vendor invoices, payments to vendors and what is still owed to them."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.mfg import purchasing, terms
from app.mfg.business_models import MfgPurchaseOrder
from app.mfg.models import MfgSupplier
from app.mfg.purchasing_models import MfgVendorInvoice, MfgVendorPayment

PARTS = ("vendor-invoices", "vendor-payments", "vendor-balances")
ZERO = Decimal("0.00")


def build(db: Session, start: date, end: date, to_csv) -> tuple[dict[str, str], list[list]]:
    """({part: csv text}, summary rows). Vendor invoices go by the date on them, payments by the day paid."""
    lo = datetime.combine(start, time.min, terms.SHOP_TZ)
    hi = datetime.combine(end + timedelta(days=1), time.min, terms.SHOP_TZ)
    vendors = {v.id: v.name for v in db.scalars(select(MfgSupplier)).all()}
    orders = {o.id: o.number for o in db.scalars(select(MfgPurchaseOrder)).all()}
    paid = purchasing.paid_by_invoice(db)
    every = list(db.scalars(select(MfgVendorInvoice).order_by(MfgVendorInvoice.invoice_date, MfgVendorInvoice.number)).all())
    by_id = {b.id: b for b in every}
    chosen = [b for b in every if start <= b.invoice_date <= end]
    rows = [[b.vendor_number, b.invoice_date.isoformat(), b.due_on.isoformat(), vendors.get(b.supplier_id, ""), orders.get(b.purchase_order_id, ""),
             purchasing.CATEGORIES.get(b.category, b.category), terms.label(b.payment_terms), b.subtotal, b.shipping_amount, b.tax_amount, b.total,
             paid.get(b.id, ZERO), purchasing.balance(b, paid.get(b.id)), purchasing.invoice_state(b, paid.get(b.id)), b.number, b.notes] for b in chosen]
    methods = purchasing.pay_methods()
    pay_rows, by_method = [], {}
    for p in db.scalars(select(MfgVendorPayment).where(MfgVendorPayment.paid_at >= lo, MfgVendorPayment.paid_at < hi).order_by(MfgVendorPayment.paid_at)).all():
        b = by_id[p.vendor_invoice_id]
        label = methods.get(p.method, p.method)
        void = p.voided_at is not None
        if not void:
            by_method[label] = by_method.get(label, ZERO) + p.amount
        pay_rows.append([terms.shop_date(p.paid_at).isoformat(), vendors.get(b.supplier_id, ""), b.vendor_number, label, p.amount, p.external_reference,
                         p.bank_name, p.card_brand, p.card_last4, p.note, "Void" if void else "Paid", p.void_reason, b.number])
    open_rows = [[b.vendor_number, b.invoice_date.isoformat(), b.due_on.isoformat(), vendors.get(b.supplier_id, ""), b.total, paid.get(b.id, ZERO),
                  purchasing.balance(b, paid.get(b.id)), purchasing.invoice_state(b, paid.get(b.id)), b.number]
                 for b in every if purchasing.balance(b, paid.get(b.id)) > 0]
    live = [b for b in chosen if b.status != "void"]
    by_category: dict[str, Decimal] = {}
    for b in live:
        label = purchasing.CATEGORIES.get(b.category, b.category)
        by_category[label] = by_category.get(label, ZERO) + b.total
    summary = [
        ["Vendor invoices", len(live)],
        *[[f"Costs: {k}", v] for k, v in sorted(by_category.items())],
        ["Total costs (vendor invoices)", sum((b.total for b in live), ZERO)],
        *[[f"Paid to vendors: {k}", v] for k, v in sorted(by_method.items())],
        ["Total paid to vendors", sum(by_method.values(), ZERO)],
        [f"Still owed to vendors (as of {terms.shop_date().isoformat()})", sum((r[6] for r in open_rows), ZERO)],
    ]
    return {
        "vendor-invoices": to_csv(["Vendor Invoice", "Invoice Date", "Due Date", "Vendor", "Purchase Order", "Category", "Terms", "Subtotal", "Shipping", "Tax",
                                   "Total", "Paid to Date", "Balance", "Status", "Our #", "Notes"], rows),
        "vendor-payments": to_csv(["Date Paid", "Vendor", "Vendor Invoice", "Method", "Amount", "Check # / Reference", "Bank", "Card Type", "Card Last 4", "Note",
                                   "Status", "Void Reason", "Our #"], pay_rows),
        "vendor-balances": to_csv(["Vendor Invoice", "Invoice Date", "Due Date", "Vendor", "Total", "Paid", "Balance", "Status", "Our #"], open_rows),
    }, summary
