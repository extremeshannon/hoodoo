"""Quotes, sales orders, invoices, and recorded payments.

No card numbers are stored. Live payment capture is disabled.
Tax is calculated only from an owner-configured rule or an exemption.
"""

from __future__ import annotations

import csv
import hmac
import io
import re
from datetime import datetime, time, timezone
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.mfg.configurator_models import MfgConfigAsset
from app.mfg.business_models import MfgCustomer, MfgInventoryItem
from app.mfg.inventory import InventoryError, post_transaction
from app.mfg.models import MfgProduct, MfgProductRelease, MfgProductRevision, MfgProductVariant
from app.mfg.proofs import ProofError, approved_revisions
from app.mfg.terms import TERMS, due_date, shop_date
from app.mfg.sales_models import (
    MfgCustomerAddress,
    MfgCustomerContact,
    MfgInvoice,
    MfgInvoiceLine,
    MfgPayment,
    MfgPaymentAllocation,
    MfgQuote,
    MfgQuoteLine,
    MfgQuoteProofRevision,
    MfgSalesOrder,
    MfgSalesOrderLine,
    MfgSalesSettings,
    MfgTaxExemption,
    MfgTaxRule,
)

CENT = Decimal("0.01")
LINE_KINDS = {
    "product", "custom", "embroidery", "screen_print", "dye_sublimation", "laser", "engraving",
    "embossing", "artwork", "digitizing", "setup", "labor", "material", "shipping", "discount", "custom_charge",
}
METHOD_LABELS = {
    "cash": "Cash", "check": "Check", "card": "Credit Card", "debit": "Debit Card", "ach": "Bank Transfer (ACH)",
    "external": "Venmo / PayPal / Zelle", "store_credit": "Store Credit", "other": "Other",
}
METHODS = set(METHOD_LABELS)
CARD_BRANDS = ("Visa", "Mastercard", "American Express", "Discover", "Other")
_CARD_NUMBER_RE = re.compile(r"(?:\d[ -]?){13,}")


class SalesError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _money(value) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def _number(db: Session, model, prefix: str, start: int = 1) -> str:
    from app.mfg.numbering import next_number

    return next_number(db, model.number, prefix, start)


def _settings(db: Session) -> MfgSalesSettings:
    row = db.get(MfgSalesSettings, 1)
    if row is None:
        row = MfgSalesSettings(id=1, portal_enabled=False, live_payments_enabled=False)
        db.add(row)
        db.commit()
    return row


def add_contact(db: Session, customer_id, payload: dict) -> MfgCustomerContact:
    if db.get(MfgCustomer, customer_id) is None:
        raise SalesError("Customer not found", 404)
    row = MfgCustomerContact(customer_id=customer_id, name=(payload.get("name") or "").strip(), email=payload.get("email"), phone=payload.get("phone"), user_id=payload.get("user_id"), can_access_portal=bool(payload.get("can_access_portal")))
    if not row.name:
        raise SalesError("A contact needs a name")
    db.add(row)
    db.commit()
    return row


def add_address(db: Session, customer_id, payload: dict) -> MfgCustomerAddress:
    if payload.get("kind") not in {"billing", "shipping"}:
        raise SalesError("Address kind must be billing or shipping")
    row = MfgCustomerAddress(customer_id=customer_id, kind=payload["kind"], lines=(payload.get("lines") or "").strip(), region=payload.get("region"), postal_code=payload.get("postal_code"), country=payload.get("country"))
    if not row.lines:
        raise SalesError("An address needs lines")
    db.add(row)
    db.commit()
    return row


def add_tax_rule(db: Session, payload: dict) -> MfgTaxRule:
    row = MfgTaxRule(jurisdiction=(payload.get("jurisdiction") or "").strip(), category=payload.get("category") or "general", rate=_money(payload.get("rate")) if False else Decimal(str(payload.get("rate"))), shipping_taxable=bool(payload.get("shipping_taxable")))
    if not row.jurisdiction or row.rate < 0:
        raise SalesError("A tax rule needs a jurisdiction and a rate")
    db.add(row)
    db.commit()
    return row


def add_exemption(db: Session, customer_id, payload: dict) -> MfgTaxExemption:
    row = MfgTaxExemption(customer_id=customer_id, jurisdiction=(payload.get("jurisdiction") or "").strip(), certificate=payload.get("certificate"), active=True)
    db.add(row)
    db.commit()
    return row


def _price(line_payload: dict) -> Decimal:
    quantity = _money(line_payload.get("quantity"))
    price = _money(line_payload.get("unit_price"))
    break_qty = line_payload.get("price_break_qty")
    break_price = line_payload.get("price_break_price")
    if break_qty not in (None, "") and break_price not in (None, "") and quantity >= _money(break_qty):
        price = _money(break_price)
    return price


def create_quote(db: Session, payload: dict) -> MfgQuote:
    if db.get(MfgCustomer, payload.get("customer_id")) is None:
        raise SalesError("Customer not found", 404)
    row = MfgQuote(number=_number(db, MfgQuote, "Q"), customer_id=payload["customer_id"], jurisdiction=payload.get("jurisdiction"), expires_on=payload.get("expires_on"), notes=payload.get("notes"))
    db.add(row)
    db.commit()
    return row


def add_quote_line(db: Session, quote_id, payload: dict) -> MfgQuoteLine:
    quote = db.get(MfgQuote, quote_id, with_for_update=True, populate_existing=True)
    if quote is None:
        raise SalesError("Quote not found", 404)
    if quote.status != "draft":
        raise SalesError("Only a draft quote can be edited")
    kind = payload.get("kind") or "custom"
    if kind not in LINE_KINDS:
        raise SalesError("Line kind is not configured")
    product_id = payload.get("product_id")
    variant_id = payload.get("variant_id")
    if product_id is not None:
        product = db.get(MfgProduct, product_id)
        if product is None or product.status == "archived":
            raise SalesError("Selected product is unavailable")
    if variant_id is not None:
        variant = db.get(MfgProductVariant, variant_id)
        if variant is None or variant.product_id != product_id or not variant.active:
            raise SalesError("Selected variant is unavailable for this product")
    if payload.get("unit_price") in (None, ""):
        from app.mfg.customer_prices import find

        special = find(db, quote.customer_id, payload.get("description"), product_id)
        if special is None:
            raise SalesError("Enter the unit price. This customer has no special price for that item")
        payload = {**payload, "unit_price": special.unit_price}
    row = MfgQuoteLine(
        quote_id=quote.id,
        revision=quote.revision,
        kind=kind,
        description=(payload.get("description") or "").strip(),
        quantity=_money(payload.get("quantity")),
        unit_price=_price(payload),
        taxable=bool(payload.get("taxable", True)),
        inventory_item_id=payload.get("inventory_item_id"),
        product_id=product_id,
        variant_id=variant_id,
        price_break_qty=None if payload.get("price_break_qty") in (None, "") else _money(payload.get("price_break_qty")),
        price_break_price=None if payload.get("price_break_price") in (None, "") else _money(payload.get("price_break_price")),
    )
    if not row.description:
        raise SalesError("A line needs a description")
    db.add(row)
    db.commit()
    return row


def revise_quote(db: Session, quote_id) -> MfgQuote:
    quote = db.get(MfgQuote, quote_id, with_for_update=True, populate_existing=True)
    if quote is None:
        raise SalesError("Quote not found", 404)
    if quote.status != "draft":
        raise SalesError("Only a draft quote can be revised")
    current = list(db.scalars(select(MfgQuoteLine).where(MfgQuoteLine.quote_id == quote.id, MfgQuoteLine.revision == quote.revision)).all())
    quote.revision += 1
    for line in current:
        db.add(MfgQuoteLine(quote_id=quote.id, revision=quote.revision, kind=line.kind, description=line.description, quantity=line.quantity, unit_price=line.unit_price, taxable=line.taxable, inventory_item_id=line.inventory_item_id, product_id=line.product_id, variant_id=line.variant_id, price_break_qty=line.price_break_qty, price_break_price=line.price_break_price))
    db.commit()
    return quote


def update_quote_line(db: Session, line_id, payload: dict) -> MfgQuoteLine:
    line = db.get(MfgQuoteLine, line_id)
    if line is None:
        raise SalesError("Quote line not found", 404)
    quote = db.get(MfgQuote, line.quote_id, with_for_update=True, populate_existing=True)
    if quote.status != "draft" or line.revision != quote.revision:
        raise SalesError("Only the current draft revision can be edited")
    if "unit_price" in payload:
        line.unit_price = _money(payload["unit_price"])
    db.commit()
    return line


def quote_detail(db: Session, quote_id) -> dict:
    quote = db.get(MfgQuote, quote_id)
    if quote is None:
        raise SalesError("Quote not found", 404)
    lines = list(db.scalars(select(MfgQuoteLine).where(MfgQuoteLine.quote_id == quote.id).order_by(MfgQuoteLine.revision)).all())
    return {
        "id": quote.id,
        "number": quote.number,
        "status": quote.status,
        "revision": quote.revision,
        "lines": [{"id": line.id, "revision": line.revision, "product_id": line.product_id, "variant_id": line.variant_id, "description": line.description, "quantity": str(line.quantity), "unit_price": str(line.unit_price)} for line in lines],
    }


def set_quote_status(db: Session, quote_id, status: str) -> MfgQuote:
    quote = db.get(MfgQuote, quote_id, with_for_update=True, populate_existing=True)
    if quote is None:
        raise SalesError("Quote not found", 404)
    if status not in {"sent", "viewed", "accepted", "rejected", "expired"}:
        raise SalesError("Quote status is not configured")
    if quote.status == "converted":
        raise SalesError("A converted quote cannot change status")
    quote.status = status
    db.commit()
    return quote


def _current_lines(db: Session, quote: MfgQuote) -> list[MfgQuoteLine]:
    return list(db.scalars(select(MfgQuoteLine).where(MfgQuoteLine.quote_id == quote.id, MfgQuoteLine.revision == quote.revision)).all())


def convert_quote(db: Session, quote_id, user_id, *, accept_draft: bool = False) -> MfgSalesOrder:
    quote = db.get(MfgQuote, quote_id, with_for_update=True, populate_existing=True)
    if quote is None:
        raise SalesError("Quote not found", 404)
    if quote.status == "converted":
        if accept_draft:
            order = db.scalar(select(MfgSalesOrder).where(
                MfgSalesOrder.quote_id == quote.id,
                MfgSalesOrder.quote_revision == quote.revision,
            ))
            if order is not None:
                return order
        raise SalesError("This quote was already converted", 409)
    allowed = {"draft", "accepted"} if accept_draft else {"accepted"}
    if quote.status not in allowed:
        raise SalesError("Only an accepted quote can become an order")
    lines = _current_lines(db, quote)
    if not lines:
        raise SalesError("Add a line before converting this quote")
    try:
        proofs = approved_revisions(db, quote, lines)
        order = MfgSalesOrder(number=_number(db, MfgSalesOrder, "SO"), customer_id=quote.customer_id, quote_id=quote.id, quote_revision=quote.revision, fulfillment="pickup")
        db.add(order)
        db.flush()
        for line in lines:
            row = MfgSalesOrderLine(sales_order_id=order.id, description=line.description, quantity=line.quantity, unit_price=line.unit_price, taxable=line.taxable, inventory_item_id=line.inventory_item_id, product_id=line.product_id, variant_id=line.variant_id, proof_revision_id=proofs.get(line.id))
            db.add(row)
            db.flush()
            if line.inventory_item_id and line.id not in proofs:
                item = db.get(MfgInventoryItem, line.inventory_item_id)
                if item and item.stock_policy == "stocked":
                    post_transaction(db, {
                        "item_id": item.id,
                        "txn_type": "sales_reservation",
                        "quantity": str(line.quantity),
                        "unit": "ea",
                        "for_customer_id": item.owner_customer_id,
                        "idempotency_key": f"sales-reserve:{row.id}",
                        "source_type": "sales_order",
                        "source_id": order.id,
                        "reason": order.number,
                    }, user_id, commit=False)
                    row.reserved = True
        quote.status = "converted"
    except (InventoryError, ProofError) as exc:
        db.rollback()
        raise SalesError(str(exc), exc.status_code) from exc
    db.commit()
    return order


def _tax(db: Session, customer_id, jurisdiction: str | None, taxable: Decimal, shipping: Decimal) -> tuple[str, Decimal]:
    if not jurisdiction:
        return "not_configured", Decimal("0.00")
    exempt = db.scalar(select(MfgTaxExemption).where(MfgTaxExemption.customer_id == customer_id, MfgTaxExemption.jurisdiction == jurisdiction, MfgTaxExemption.active.is_(True)))
    if exempt is not None:
        return "exempt", Decimal("0.00")
    rule = db.scalar(select(MfgTaxRule).where(MfgTaxRule.jurisdiction == jurisdiction, MfgTaxRule.active.is_(True)))
    if rule is None:
        return "not_configured", Decimal("0.00")
    base = taxable + (shipping if rule.shipping_taxable else Decimal("0.00"))
    amount = (base * Decimal(rule.rate)).quantize(CENT, rounding=ROUND_HALF_UP)
    return "configured", amount


def release_order_line(db: Session, line_id, release_id, actor_id) -> MfgSalesOrderLine:
    line = db.get(MfgSalesOrderLine, line_id, with_for_update=True, populate_existing=True)
    if line is None:
        raise SalesError("Sales order line not found", 404)
    if line.product_release_id is not None:
        if line.product_release_id == release_id:
            return line
        raise SalesError("This sales line already has a manufacturing release", 409)
    if line.proof_revision_id is None:
        raise SalesError("A customer-approved proof is required", 409)
    proof = db.get(MfgQuoteProofRevision, line.proof_revision_id)
    asset_id = proof.configuration.get("asset_revision_id") if proof else None
    if asset_id:
        from uuid import UUID

        asset = db.get(MfgConfigAsset, UUID(asset_id))
        if asset is None or not asset.model_contract or asset.model_contract["test"]:
            raise SalesError("A TEST or unavailable model cannot be released for production", 409)
    release = db.get(MfgProductRelease, release_id)
    current = db.scalar(select(MfgProductRevision).where(
        MfgProductRevision.product_id == line.product_id
    ).order_by(MfgProductRevision.revision_number.desc()).limit(1))
    if release is None or release.product_id != line.product_id or current is None or current.id != release.revision_id or current.status != "approved":
        raise SalesError("A manufacturing release for the current approved product revision is required", 409)

    line.product_release_id = release.id
    line.released_by = actor_id
    line.released_at = datetime.now(timezone.utc)
    db.commit()
    return line


# How an order reaches the customer, as staff pick it on the order page.
ORDER_FULFILLMENTS = {"pickup": "Pickup", "ship": "Ship", "delivered": "Delivered", "dropped_off": "Dropped Off"}


def set_order_fulfillment(db: Session, number: str, fulfillment: str) -> MfgSalesOrder:
    if fulfillment not in ORDER_FULFILLMENTS:
        raise SalesError("Pick Pickup, Ship, Delivered or Dropped Off")
    order = db.scalar(select(MfgSalesOrder).where(MfgSalesOrder.number == number).with_for_update())
    if order is None:
        raise SalesError("Sales order not found", 404)
    order.fulfillment = fulfillment
    db.commit()
    return order


def set_order_status(db: Session, number: str, status: str) -> MfgSalesOrder:
    from app.mfg.order_status import HANDED_OVER, ORDER_STATUSES

    if status not in ORDER_STATUSES:
        raise SalesError("Pick a status from the list")
    order = db.scalar(select(MfgSalesOrder).where(MfgSalesOrder.number == number).with_for_update())
    if order is None:
        raise SalesError("Sales order not found", 404)
    if order.status == status:
        return order
    if status == "cancelled":
        if db.scalar(select(func.count()).select_from(MfgInvoice).where(MfgInvoice.sales_order_id == order.id, MfgInvoice.status == "issued")):
            raise SalesError("Void this order's invoice before cancelling it", 409)
        if db.scalar(select(func.count()).select_from(MfgSalesOrderLine).where(MfgSalesOrderLine.sales_order_id == order.id, MfgSalesOrderLine.reserved.is_(True))):
            raise SalesError("This order has stock set aside for it. Release the stock before cancelling", 409)
    order.status = status
    order.status_at = datetime.now(timezone.utc)
    if status in HANDED_OVER:
        order.fulfillment = HANDED_OVER[status]
    db.commit()
    return order


def order_detail(db: Session, order_id) -> dict:
    order = db.get(MfgSalesOrder, order_id)
    if order is None:
        raise SalesError("Sales order not found", 404)
    lines = list(db.scalars(select(MfgSalesOrderLine).where(MfgSalesOrderLine.sales_order_id == order.id)).all())
    return {
        "id": order.id,
        "number": order.number,
        "status": order.status,
        "fulfillment": order.fulfillment,
        "lines": [
            {
                "id": line.id,
                "product_id": line.product_id,
                "variant_id": line.variant_id,
                "proof_revision_id": line.proof_revision_id,
                "product_release_id": line.product_release_id,
                "description": line.description,
                "quantity": str(line.quantity),
                "unit_price": str(line.unit_price),
                "reserved": line.reserved,
                "qty_invoiced": str(line.qty_invoiced),
            }
            for line in lines
        ],
    }


def create_invoice(db: Session, payload: dict) -> MfgInvoice:
    order = db.get(MfgSalesOrder, payload.get("sales_order_id")) if payload.get("sales_order_id") else None
    customer_id = payload.get("customer_id") or (order.customer_id if order else None)
    if customer_id is None or db.get(MfgCustomer, customer_id) is None:
        raise SalesError("Customer not found", 404)
    kind = payload.get("kind") or "standard"
    if kind not in {"standard", "deposit", "progress", "partial", "final", "credit", "refund"}:
        raise SalesError("Invoice kind is not configured")
    invoice = MfgInvoice(number=_number(db, MfgInvoice, "HO", 100001), customer_id=customer_id, sales_order_id=None if order is None else order.id, kind=kind, jurisdiction=payload.get("jurisdiction") or (None if order is None else db.get(MfgQuote, order.quote_id).jurisdiction if order.quote_id else None), shipping_amount=_money(payload.get("shipping_amount") or 0), notes=payload.get("notes"), payment_terms=db.get(MfgCustomer, customer_id).payment_terms)
    db.add(invoice)
    db.flush()
    taxable = Decimal("0.00")
    subtotal = Decimal("0.00")
    if kind == "deposit":
        amount = _money(payload.get("amount") or 0)
        if amount <= 0:
            raise SalesError("A deposit needs an amount")
        db.add(MfgInvoiceLine(invoice_id=invoice.id, description="Deposit request", quantity=Decimal("1.00"), unit_price=amount, taxable=False))
        subtotal = amount
    else:
        requested = payload.get("lines") or []
        if order is None:
            raise SalesError("A product invoice needs a sales order")
        order_lines = {str(line.id): line for line in db.scalars(select(MfgSalesOrderLine).where(MfgSalesOrderLine.sales_order_id == order.id)).all()}
        for raw in requested:
            source = order_lines.get(str(raw.get("sales_order_line_id")))
            if source is None:
                raise SalesError("Sales order line not found", 404)
            quantity = _money(raw.get("quantity"))
            remaining = _money(source.quantity) - _money(source.qty_invoiced)
            if quantity <= 0 or quantity > remaining:
                raise SalesError("That quantity is already invoiced or is larger than the order", 409)
            db.add(MfgInvoiceLine(invoice_id=invoice.id, sales_order_line_id=source.id, description=source.description, quantity=quantity, unit_price=source.unit_price, taxable=source.taxable))
            extension = (quantity * _money(source.unit_price)).quantize(CENT, rounding=ROUND_HALF_UP)
            subtotal += extension
            if source.taxable:
                taxable += extension
            source.qty_invoiced = _money(source.qty_invoiced) + quantity
    state, tax = _tax(db, customer_id, invoice.jurisdiction, taxable, _money(invoice.shipping_amount))
    invoice.subtotal = subtotal
    invoice.tax_state = state
    invoice.tax_amount = tax
    invoice.total = (subtotal + _money(invoice.shipping_amount) + tax).quantize(CENT, rounding=ROUND_HALF_UP)
    db.commit()
    return invoice


def issue_invoice(db: Session, invoice_id) -> MfgInvoice:
    invoice = db.get(MfgInvoice, invoice_id)
    if invoice is None:
        raise SalesError("Invoice not found", 404)
    if invoice.status != "draft":
        raise SalesError("Only a draft invoice can be issued")
    if invoice.tax_state == "not_configured":
        raise SalesError("Tax is not configured for this invoice. Add a tax rule or an exemption before issuing.")
    now = datetime.now(timezone.utc)
    if invoice.due_on is None:
        invoice.due_on = due_date(invoice.payment_terms, shop_date(now))
    invoice.status = "issued"
    invoice.issued_at = now
    db.commit()
    return invoice


def set_invoice_terms(db: Session, invoice_id, terms: str) -> MfgInvoice:
    if terms not in TERMS:
        raise SalesError("Payment terms are not on the list")
    invoice = db.get(MfgInvoice, invoice_id, with_for_update=True)
    if invoice is None:
        raise SalesError("Invoice not found", 404)
    if invoice.status != "draft":
        raise SalesError("Terms can only be changed while the invoice is a draft")
    invoice.payment_terms = terms
    invoice.due_on = None  # set from the terms when it is issued
    db.commit()
    return invoice


def void_invoice(db: Session, invoice_id) -> MfgInvoice:
    invoice = db.get(MfgInvoice, invoice_id)
    if invoice is None:
        raise SalesError("Invoice not found", 404)
    if invoice.status != "issued":
        raise SalesError("Only an issued invoice can be voided")
    if db.scalar(select(func.count()).select_from(MfgPaymentAllocation).where(MfgPaymentAllocation.invoice_id == invoice.id)):
        raise SalesError("This invoice has a payment on it. Void the payment first", 409)
    invoice.status = "void"
    db.commit()
    return invoice


def invoice_balance(db: Session, invoice: MfgInvoice) -> Decimal:
    paid = db.scalar(select(func.coalesce(func.sum(MfgPaymentAllocation.amount), 0)).where(MfgPaymentAllocation.invoice_id == invoice.id))
    return (_money(invoice.total) - _money(paid)).quantize(CENT, rounding=ROUND_HALF_UP)


def _payment_details(method: str, payload: dict) -> dict:
    """What goes with each way of paying. A full card number is refused wherever it is typed."""
    from app.mfg.terms import SHOP_TZ, shop_date

    def clean(key: str, size: int) -> str | None:
        return " ".join(str(payload.get(key) or "").split())[:size] or None

    for key in ("external_reference", "note", "bank_name", "card_last4"):
        if _CARD_NUMBER_RE.search(str(payload.get(key) or "")):
            raise SalesError("That looks like a full card number. Enter the last 4 digits only")
    out: dict = {"note": clean("note", 1000)}
    if method in ("card", "debit"):
        last4 = clean("card_last4", 20)
        if last4 and not re.fullmatch(r"\d{4}", last4):
            raise SalesError("Card last 4 must be 4 digits")
        brand = clean("card_brand", 20)
        if brand and brand not in CARD_BRANDS:
            raise SalesError("Pick the card type from the list")
        out.update(card_last4=last4, card_brand=brand)
    if method in ("check", "ach"):
        out["bank_name"] = clean("bank_name", 80)
    if method == "check" and payload.get("need_check_number") and not payload.get("external_reference"):
        raise SalesError("Enter the check number")
    received = payload.get("received_on")
    if received:
        if received > shop_date():
            raise SalesError("The payment date can't be in the future")
        if received != shop_date():
            out["posted_at"] = datetime.combine(received, time(12), SHOP_TZ)
    return out


def void_payment(db: Session, payment_id, reason: str | None) -> MfgPayment:
    """Undo a payment entered wrong or a check that bounced. It stays on the list as Void; its invoice is owed again."""
    payment = db.get(MfgPayment, payment_id, with_for_update=True)
    if payment is None:
        raise SalesError("Payment not found", 404)
    if payment.voided_at is not None:
        raise SalesError("That payment is already void")
    reason = " ".join((reason or "").split())[:200]
    if not reason:
        raise SalesError("Say why the payment is being voided")
    numbers = list(db.scalars(select(MfgInvoice.number).join(MfgPaymentAllocation, MfgPaymentAllocation.invoice_id == MfgInvoice.id).where(MfgPaymentAllocation.payment_id == payment.id)).all())
    if numbers:
        reason = f"{reason} (was on {', '.join(numbers)})"[:200]
    for row in db.scalars(select(MfgPaymentAllocation).where(MfgPaymentAllocation.payment_id == payment.id)).all():
        db.delete(row)
    payment.voided_at = datetime.now(timezone.utc)
    payment.void_reason = reason
    db.commit()
    return payment


def record_payment(db: Session, payload: dict) -> MfgPayment:
    if _settings(db).live_payments_enabled:
        raise SalesError("Live payments are not enabled")
    method = payload.get("method")
    if method not in METHODS:
        raise SalesError("Payment method is not configured")
    if payload.get("card_number") or payload.get("security_code"):
        raise SalesError("Card numbers and security codes are not stored")
    details = _payment_details(method, payload)
    event_id = payload.get("event_id")
    if event_id:
        existing = db.scalar(select(MfgPayment).where(MfgPayment.event_id == event_id))
        if existing is not None:
            return existing
    payment = MfgPayment(customer_id=payload["customer_id"], method=method, amount=_money(payload.get("amount")), external_reference=payload.get("external_reference"), event_id=event_id, recorded_by=payload.get("recorded_by"), **details)
    if payment.amount <= 0:
        raise SalesError("A payment needs an amount")
    db.add(payment)
    db.flush()
    if payload.get("invoice_id"):
        allocate_payment(db, payment.id, payload["invoice_id"], payload.get("allocate") or payment.amount)
    else:
        db.commit()
    return payment


def allocate_payment(db: Session, payment_id, invoice_id, amount) -> MfgPaymentAllocation:
    payment = db.get(MfgPayment, payment_id)
    invoice = db.get(MfgInvoice, invoice_id)
    if payment is None or invoice is None:
        raise SalesError("Payment or invoice not found", 404)
    if payment.voided_at is not None:
        raise SalesError("That payment is void")
    if invoice.status != "issued":
        raise SalesError("Only an issued invoice can accept a payment")
    if payment.customer_id != invoice.customer_id:
        raise SalesError("That payment belongs to a different customer", 409)
    amount = _money(amount)
    allocated = _money(db.scalar(select(func.coalesce(func.sum(MfgPaymentAllocation.amount), 0)).where(MfgPaymentAllocation.payment_id == payment.id)) or 0)
    if allocated + amount > _money(payment.amount):
        raise SalesError("That allocation is larger than the payment", 409)
    balance = invoice_balance(db, invoice)
    if amount > balance:
        raise SalesError("That allocation is larger than the invoice balance", 409)
    row = MfgPaymentAllocation(payment_id=payment.id, invoice_id=invoice.id, amount=amount)
    db.add(row)
    db.commit()
    return row


def verify_webhook(secret: str, body: bytes, signature: str) -> bool:
    expected = hmac.new(secret.encode(), body, sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")


def accept_mock_webhook(db: Session, secret: str, body: bytes, signature: str, payload: dict) -> MfgPayment:
    if _settings(db).live_payments_enabled:
        raise SalesError("Live payment webhooks are not enabled")
    if not verify_webhook(secret, body, signature):
        raise SalesError("Webhook signature did not match", 400)
    return record_payment(db, payload)


def list_customers(db: Session) -> list[dict]:
    rows = db.scalars(select(MfgCustomer).order_by(MfgCustomer.name)).all()
    return [{"id": str(row.id), "name": row.name, "kind": row.kind} for row in rows]


def customer_summary(db: Session, customer_id) -> dict:
    customer = db.get(MfgCustomer, customer_id)
    if customer is None:
        raise SalesError("Customer not found", 404)
    quotes = int(db.scalar(select(func.count()).select_from(MfgQuote).where(MfgQuote.customer_id == customer.id)) or 0)
    orders = int(db.scalar(select(func.count()).select_from(MfgSalesOrder).where(MfgSalesOrder.customer_id == customer.id)) or 0)
    invoices = list(db.scalars(select(MfgInvoice).where(MfgInvoice.customer_id == customer.id, MfgInvoice.status == "issued")).all())
    outstanding = sum((invoice_balance(db, row) for row in invoices), Decimal("0.00"))
    payments = _money(db.scalar(select(func.coalesce(func.sum(MfgPayment.amount), 0)).where(MfgPayment.customer_id == customer.id)) or 0)
    allocated = _money(db.scalar(select(func.coalesce(func.sum(MfgPaymentAllocation.amount), 0)).join(MfgPayment, MfgPayment.id == MfgPaymentAllocation.payment_id).where(MfgPayment.customer_id == customer.id)) or 0)
    return {
        "id": customer.id,
        "name": customer.name,
        "kind": customer.kind,
        "quotes": quotes,
        "sales_orders": orders,
        "outstanding": str(outstanding),
        "collected": str(allocated),
        "unallocated": str((payments - allocated).quantize(CENT)),
    }


def portal_quotes(db: Session, user_id) -> list[dict]:
    settings = _settings(db)
    if not settings.portal_enabled:
        raise SalesError("The customer portal is disabled", 403)
    customer_ids = list(db.scalars(select(MfgCustomerContact.customer_id).where(MfgCustomerContact.user_id == user_id, MfgCustomerContact.can_access_portal.is_(True))).all())
    rows = list(db.scalars(select(MfgQuote).where(MfgQuote.customer_id.in_(customer_ids or []))).all()) if customer_ids else []
    return [{"id": row.id, "number": row.number, "status": row.status} for row in rows]


def invoices_csv(db: Session) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["number", "kind", "status", "subtotal", "tax_state", "tax_amount", "total"])
    for row in db.scalars(select(MfgInvoice).order_by(MfgInvoice.number)).all():
        writer.writerow([row.number, row.kind, row.status, row.subtotal, row.tax_state, row.tax_amount, row.total])
    return buffer.getvalue()


def financial_dashboard(db: Session) -> dict:
    issued = list(db.scalars(select(MfgInvoice).where(MfgInvoice.status == "issued")).all())
    invoiced = sum((_money(row.total) for row in issued), Decimal("0.00"))
    outstanding = sum((invoice_balance(db, row) for row in issued), Decimal("0.00"))
    collected = _money(db.scalar(select(func.coalesce(func.sum(MfgPaymentAllocation.amount), 0))) or 0)
    return {
        "invoiced": str(invoiced),
        "collected": str(collected),
        "outstanding": str(outstanding),
        "accounting_system": False,
        "live_payments": False,
    }


def invoice_pdf(db: Session, invoice_id) -> bytes:
    invoice = db.get(MfgInvoice, invoice_id)
    if invoice is None:
        raise SalesError("Invoice not found", 404)
    try:
        from app.mfg.invoice_doc import invoice_pdf as branded

        return branded(db, invoice)
    except ImportError:
        pass
    from app.mfg.inventory import _pdf

    customer = db.get(MfgCustomer, invoice.customer_id)
    lines = [
        "Hoodoo invoice",
        invoice.number,
        f"Customer: {customer.name if customer else ''}",
        f"Status: {invoice.status}",
        f"Subtotal: {invoice.subtotal}",
        f"Tax ({invoice.tax_state}): {invoice.tax_amount}",
        f"Total: {invoice.total}",
        f"Balance: {invoice_balance(db, invoice)}",
        "This is not a general-ledger posting.",
    ]
    return _pdf(lines)
