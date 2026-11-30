"""Listings, promotions, and checkout. Prices are calculated on the server."""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.mfg.business_models import MfgCustomer, MfgInventoryItem
from app.mfg.commerce_models import (
    MfgCartHold,
    MfgCheckoutSession,
    MfgEmailMessage,
    MfgListing,
    MfgPromotion,
    MfgStoreSettings,
    MfgWholesaleApplication,
)
from app.mfg.inventory import InventoryError, balances, post_transaction
from app.mfg.models import MfgProduct
from app.mfg.sales_models import MfgSalesOrder, MfgSalesOrderLine

CENT = Decimal("0.01")
CHECKLIST = ("name", "description", "photograph", "specifications", "pricing", "inventory_policy", "shipping", "terms")


class CommerceError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _money(value) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def _store(db: Session) -> MfgStoreSettings:
    row = db.get(MfgStoreSettings, 1)
    if row is None:
        row = MfgStoreSettings(id=1, public_storefront=False, live_payments_enabled=False, email_delivery="sink")
        db.add(row)
        db.commit()
    return row


def _number(db: Session, model, prefix: str) -> str:
    count = int(db.scalar(select(func.count()).select_from(model)) or 0)
    return f"{prefix}-{count + 1:06d}"


def create_listing(db: Session, payload: dict) -> MfgListing:
    if db.get(MfgProduct, payload.get("product_id")) is None:
        raise CommerceError("Product not found", 404)
    retail = None if payload.get("retail_price") in (None, "") else _money(payload["retail_price"])
    wholesale = None if payload.get("wholesale_price") in (None, "") else _money(payload["wholesale_price"])
    row = MfgListing(product_id=payload["product_id"], status="draft", retail_price=retail, wholesale_price=wholesale, checklist={})
    db.add(row)
    db.commit()
    return row


def publish_listing(db: Session, listing_id, checklist: dict, approved: bool) -> MfgListing:
    row = db.get(MfgListing, listing_id)
    if row is None:
        raise CommerceError("Listing not found", 404)
    if not approved:
        raise CommerceError("Publication requires explicit approval", 409)
    missing = [key for key in CHECKLIST if not checklist.get(key)]
    if missing:
        raise CommerceError("Publishing checklist is incomplete: " + ", ".join(missing), 409)
    row.status = "published"
    row.checklist = checklist
    db.commit()
    return row


def public_catalog(db: Session) -> dict:
    settings = _store(db)
    if not settings.public_storefront:
        return {"state": "not_activated", "products": []}
    rows = list(db.scalars(select(MfgListing).where(MfgListing.status == "published")).all())
    return {"state": "value", "products": [{"id": row.id, "retail_price": None if row.retail_price is None else str(row.retail_price)} for row in rows]}


def activate_storefront(db: Session) -> None:
    raise CommerceError("Public storefront activation is not authorized", 409)


def create_promotion(db: Session, payload: dict) -> MfgPromotion:
    if payload.get("kind") not in {"percent", "fixed", "free_shipping"}:
        raise CommerceError("Promotion kind is not configured")
    row = MfgPromotion(
        code=(payload.get("code") or "").strip().upper(),
        kind=payload["kind"],
        amount=_money(payload.get("amount") or 0),
        ends_on=date.fromisoformat(payload["ends_on"]) if payload.get("ends_on") else None,
        min_order=None if payload.get("min_order") in (None, "") else _money(payload["min_order"]),
        usage_limit=payload.get("usage_limit"),
        stacks=bool(payload.get("stacks")),
    )
    if not row.code:
        raise CommerceError("A promotion needs a code")
    db.add(row)
    db.commit()
    return row


def _promotions(db: Session, codes: list[str], subtotal: Decimal, consume: bool) -> Decimal:
    if not codes:
        return Decimal("0.00")
    rows = []
    for code in codes:
        row = db.scalar(select(MfgPromotion).where(MfgPromotion.code == code.strip().upper()))
        if row is None or not row.active:
            raise CommerceError("Promotion is not available", 409)
        if row.ends_on is not None and row.ends_on < date.today():
            raise CommerceError("Promotion has expired", 409)
        if row.usage_limit is not None and row.used_count >= row.usage_limit:
            raise CommerceError("Promotion usage limit has been reached", 409)
        if row.min_order is not None and subtotal < Decimal(row.min_order):
            raise CommerceError("Order is below the promotion minimum", 409)
        rows.append(row)
    if len(rows) > 1 and any(not row.stacks for row in rows):
        raise CommerceError("Those promotions cannot be combined", 409)
    discount = Decimal("0.00")
    remaining = subtotal
    for row in rows:
        if row.kind == "percent":
            part = (remaining * Decimal(row.amount) / Decimal("100")).quantize(CENT, rounding=ROUND_HALF_UP)
        elif row.kind == "fixed":
            part = min(Decimal(row.amount), remaining)
        else:
            part = Decimal("0.00")
        discount += part
        remaining -= part
        if consume:
            row.used_count += 1
    return discount


def quote_price(db: Session, payload: dict) -> dict:
    listing = db.get(MfgListing, payload.get("listing_id"))
    customer = db.get(MfgCustomer, payload.get("customer_id"))
    if listing is None or customer is None:
        raise CommerceError("Listing or customer not found", 404)
    channel = payload.get("channel") or "retail"
    if channel == "wholesale" and customer.kind != "wholesale":
        raise CommerceError("Wholesale pricing is not available", 404)
    unit = listing.wholesale_price if channel == "wholesale" else listing.retail_price
    if unit is None:
        return {"price_state": "quote_required", "total": None, "discount": None, "client_price_ignored": payload.get("client_price") is not None}
    quantity = _money(payload.get("quantity") or 1)
    subtotal = (Decimal(unit) * quantity).quantize(CENT, rounding=ROUND_HALF_UP)
    discount = _promotions(db, payload.get("promotion_codes") or [], subtotal, consume=False)
    total = subtotal - discount
    return {"price_state": "fixed", "unit_price": str(unit), "total": str(total), "discount": str(discount), "client_price_ignored": True}


def cart_hold(db: Session, payload: dict) -> MfgCartHold:
    if db.get(MfgListing, payload.get("listing_id")) is None:
        raise CommerceError("Listing not found", 404)
    row = MfgCartHold(customer_id=payload["customer_id"], listing_id=payload["listing_id"], quantity=_money(payload.get("quantity") or 1), reserved=False)
    db.add(row)
    db.commit()
    return row


def enqueue_email(db: Session, template: str, address: str) -> MfgEmailMessage:
    row = MfgEmailMessage(template=template, to_address=address, status="sent_to_sink", external_sent=False, attempts=1)
    db.add(row)
    db.commit()
    return row


def checkout(db: Session, payload: dict, user_id) -> MfgCheckoutSession:
    key = (payload.get("idempotency_key") or "").strip()
    if not key:
        raise CommerceError("Checkout needs an idempotency key")
    existing = db.scalar(select(MfgCheckoutSession).where(MfgCheckoutSession.idempotency_key == key))
    if existing is not None:
        return existing
    if payload.get("method") in {"card", "debit"}:
        raise CommerceError("Live card payments are not enabled", 409)
    priced = quote_price(db, payload)
    if priced["price_state"] != "fixed":
        raise CommerceError("This product requires a quote before checkout", 409)
    listing = db.get(MfgListing, payload["listing_id"])
    quantity = _money(payload.get("quantity") or 1)
    subtotal = (_money(priced["unit_price"]) * quantity).quantize(CENT, rounding=ROUND_HALF_UP)
    discount = _promotions(db, payload.get("promotion_codes") or [], subtotal, consume=True)
    order = MfgSalesOrder(number=_number(db, MfgSalesOrder, "SO"), customer_id=payload["customer_id"], fulfillment=payload.get("fulfillment") or "pickup")
    db.add(order)
    db.flush()
    line = MfgSalesOrderLine(
        sales_order_id=order.id,
        description=payload.get("description") or "Configured product",
        quantity=quantity,
        unit_price=_money(priced["unit_price"]),
        inventory_item_id=payload.get("inventory_item_id"),
    )
    db.add(line)
    session = MfgCheckoutSession(
        idempotency_key=key,
        customer_id=payload["customer_id"],
        sales_order_id=order.id,
        status="open",
        total=subtotal - discount,
        discount=discount,
        client_price_ignored=True,
        external_sent=False,
    )
    db.add(session)
    db.flush()
    item = db.get(MfgInventoryItem, payload.get("inventory_item_id")) if payload.get("inventory_item_id") else None
    if item is not None and item.stock_policy == "stocked":
        try:
            post_transaction(db, {
                "item_id": item.id,
                "txn_type": "sales_reservation",
                "quantity": str(quantity),
                "unit": "ea",
                "for_customer_id": item.owner_customer_id,
                "idempotency_key": f"checkout-reserve:{session.id}",
                "source_type": "checkout",
                "source_id": session.id,
                "reason": order.number,
            }, user_id)
        except InventoryError as exc:
            db.rollback()
            raise CommerceError(str(exc), exc.status_code) from exc
        line.reserved = True
    else:
        db.commit()
    enqueue_email(db, "order_confirmation", payload.get("email") or "sink@hoodoo.test")
    return session


def apply_wholesale(db: Session, customer_id) -> MfgWholesaleApplication:
    if db.get(MfgCustomer, customer_id) is None:
        raise CommerceError("Customer not found", 404)
    row = MfgWholesaleApplication(customer_id=customer_id, status="pending")
    db.add(row)
    db.commit()
    return row


def approve_wholesale(db: Session, application_id) -> MfgWholesaleApplication:
    row = db.get(MfgWholesaleApplication, application_id)
    if row is None:
        raise CommerceError("Application not found", 404)
    customer = db.get(MfgCustomer, row.customer_id)
    customer.kind = "wholesale"
    row.status = "approved"
    db.commit()
    return row


def listing_stock(db: Session, item_id) -> dict:
    if item_id is None:
        return {"state": "not_configured"}
    return balances(db, item_id)
