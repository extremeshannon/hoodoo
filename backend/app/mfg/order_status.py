"""Where an order is, and separately whether it is paid.

Staff pick the order status. Payment is never picked: it comes from the order's invoices and the payments recorded
on them, because goods are often dropped off first and paid for later.
"""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.mfg.sales_models import MfgInvoice, MfgPaymentAllocation, MfgSalesOrder, MfgSalesOrderLine
from app.mfg.terms import invoice_due, shop_date

ORDER_STATUSES = {
    "ordered": "Ordered",
    "waiting_approval": "Waiting on Approval",
    "building": "Building",
    "ready": "Ready",
    "shipped": "Shipped",
    "picked_up": "Picked Up",
    "delivered": "Delivered",
    "dropped_off": "Dropped Off",
    "cancelled": "Cancelled",
}
HANDED_OVER = {"shipped": "ship", "picked_up": "pickup", "delivered": "delivered", "dropped_off": "dropped_off"}
OPEN = ("ordered", "waiting_approval", "building", "ready")

# Badge colors (forge.css .fqs-*) for order, invoice and payment words.
BADGES = {
    "Ordered": "fqs-b", "Waiting on Approval": "fqs-y", "Building": "fqs-p", "Ready": "fqs-c", "Shipped": "fqs-g", "Picked Up": "fqs-g",
    "Delivered": "fqs-g", "Dropped Off": "fqs-g", "Cancelled": "fqs-x2",
    "Draft": "fqs-x", "Unpaid": "fqs-y", "Partly Paid": "fqs-y", "Overdue": "fqs-r", "Paid": "fqs-g", "Void": "fqs-x2", "Issued": "fqs-c",
    "Not Invoiced": "fqs-x", "Invoice Draft": "fqs-x", "Payment Due": "fqs-y", "Payment Received": "fqs-g",
}


def paid_by_invoice(db: Session, invoice_ids=None) -> dict:
    query = select(MfgPaymentAllocation.invoice_id, func.sum(MfgPaymentAllocation.amount)).group_by(MfgPaymentAllocation.invoice_id)
    if invoice_ids is not None:
        query = query.where(MfgPaymentAllocation.invoice_id.in_(list(invoice_ids)))
    return {k: Decimal(v) for k, v in db.execute(query).all()}


def invoice_state(invoice: MfgInvoice, paid) -> str:
    """Draft, Void, Paid, Overdue (past the due date from its terms), Partly Paid or Unpaid."""
    if invoice.status != "issued":
        return invoice.status.title()
    if invoice.kind in ("credit", "refund"):
        return "Issued"
    paid = Decimal(paid or 0)
    if Decimal(invoice.total) - paid <= 0:
        return "Paid"
    if invoice_due(invoice) < shop_date():
        return "Overdue"
    return "Partly Paid" if paid > 0 else "Unpaid"


def order_payment(db: Session, order: MfgSalesOrder) -> dict:
    """{"state", "owed"}: the order's payment in one word, and what is still owed on its issued invoices."""
    invoices = [
        i for i in db.scalars(select(MfgInvoice).where(MfgInvoice.sales_order_id == order.id, MfgInvoice.status != "void")).all()
        if i.kind not in ("credit", "refund")
    ]
    if not invoices:
        return {"state": "Not Invoiced", "owed": Decimal(0)}
    paid = paid_by_invoice(db, [i.id for i in invoices])
    issued = [i for i in invoices if i.status == "issued"]
    if not issued:
        return {"state": "Invoice Draft", "owed": Decimal(0)}
    states = {invoice_state(i, paid.get(i.id)) for i in issued}
    owed = sum((max(Decimal(i.total) - paid.get(i.id, Decimal(0)), Decimal(0)) for i in issued), Decimal(0))
    if "Overdue" in states:
        return {"state": "Overdue", "owed": owed}
    if owed > 0:
        return {"state": "Partly Paid" if any(paid.values()) else "Payment Due", "owed": owed}
    left = db.scalar(select(func.count()).select_from(MfgSalesOrderLine).where(
        MfgSalesOrderLine.sales_order_id == order.id, MfgSalesOrderLine.quantity > MfgSalesOrderLine.qty_invoiced))
    done = len(issued) == len(invoices) and not left
    return {"state": "Payment Received" if done else "Partly Paid", "owed": owed}
