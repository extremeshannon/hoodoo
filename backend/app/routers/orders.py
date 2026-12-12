from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from uuid import UUID

from fastapi import BackgroundTasks, APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.deps import get_current_user
from app.models import Order, OrderLine, User
from app.orders_format import order_to_out
from app.mfg.configurator_storefront import freeze_forge_configuration
from app.pricing import PricingError, compute_line, load_product_for_pricing
from app.schemas import OrderCreateIn, OrderOut
from app.shipping import quote

router = APIRouter(prefix="/orders", tags=["orders"], dependencies=[Depends(get_current_user)])


@router.get("", response_model=list[OrderOut])
def list_my_orders(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (
        select(Order)
        .where(Order.user_id == user.id)
        .options(selectinload(Order.lines))
        .order_by(Order.created_at.desc())
    )
    orders = db.scalars(q).unique().all()
    return [order_to_out(o) for o in orders]


@router.get("/{order_id}", response_model=OrderOut)
def get_order(
    order_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    o = db.scalar(select(Order).where(Order.id == order_id).options(selectinload(Order.lines)))
    if not o:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    if o.user_id != user.id and user.role not in ("staff", "admin"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    return order_to_out(o)


@router.post("", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def create_order(
    body: OrderCreateIn,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    idempotency_key: UUID | None = Header(default=None),
):
    """
    Persist a configured quote / order for history and reorders.
    (Later: checkout can call this after payment; for now it is the submission record.)
    """
    from app.storefront_accounts import email_confirmed

    if not email_confirmed(db, user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Confirm your email address before placing an order. Check your inbox, or send a new link from your account.")
    submission_hash = None
    if idempotency_key is not None:
        payload = json.dumps(body.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        submission_hash = hashlib.sha256(payload.encode()).hexdigest()
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:submission, 0))"),
            {"submission": f"hoodoo-order:{user.id}:{idempotency_key}"},
        )
        existing = db.scalar(
            select(Order)
            .where(Order.user_id == user.id, Order.submission_key == idempotency_key)
            .options(selectinload(Order.lines))
        )
        if existing is not None:
            if existing.submission_hash != submission_hash:
                raise HTTPException(status_code=409, detail="This order submission key was already used for different details.")
            return order_to_out(existing)

    subtotal = Decimal("0")
    pending: list[tuple] = []
    from app.storefront import StorePricingError, price_store_line
    from app.storefront_accounts import measurements_complete

    for line in body.lines:
        # Storefront products come from Forge (store listings). The legacy catalog stays for old saved orders.
        try:
            listing, mfg_product, unit, label = price_store_line(db, line.product_slug, line.configuration)
        except StorePricingError as store_err:
            product = load_product_for_pricing(db, line.product_slug)
            if not product:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(store_err)) from store_err
            try:
                unit, label, _ = compute_line(db, product, line.configuration)
            except PricingError as e:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
            line_total = unit * line.quantity
            subtotal += line_total
            cfg = freeze_forge_configuration(db, line.configuration)
            pending.append((product.id, product.slug, product.name, line.quantity, cfg, unit, line_total, label))
            continue
        if listing.requires_measurements and not measurements_complete(db, user.id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"{mfg_product.name} is made to your measurements. Add your body measurements in your account before ordering.",
            )
        line_total = unit * line.quantity
        subtotal += line_total
        cfg = dict(line.configuration or {})
        pending.append((None, mfg_product.code, mfg_product.name, line.quantity, cfg, unit, line_total, label))

    item_count = sum(p[3] for p in pending)
    dest = None
    method = "pickup"
    if body.fulfillment:
        method = body.fulfillment.method
        dest = {
            "name": body.fulfillment.name or "",
            "line1": body.fulfillment.line1 or "",
            "line2": body.fulfillment.line2 or "",
            "city": body.fulfillment.city or "",
            "region": body.fulfillment.region or "",
            "postal": body.fulfillment.postal or "",
            "country": body.fulfillment.country or "US",
            "phone": body.fulfillment.phone or "",
        }
    ful = quote(method, dest, item_count or 1)
    ship = Decimal(ful.get("shipping_amount") or "0")
    total = subtotal + ship

    order = Order(
        user_id=user.id,
        status="submitted",
        submission_key=idempotency_key,
        submission_hash=submission_hash,
        subtotal=subtotal,
        shipping_amount=ship,
        total=total,
        fulfillment=ful,
        customer_note=body.customer_note,
    )
    db.add(order)
    db.flush()

    for product_id, slug, name, qty, cfg, unit, lt, label in pending:
        db.add(
            OrderLine(
                order_id=order.id,
                product_id=product_id,
                product_slug_snapshot=slug,
                product_name_snapshot=name,
                quantity=qty,
                configuration=cfg,
                unit_price=unit,
                line_total=lt,
                label_snapshot=label,
            )
        )
    db.commit()
    o = db.scalar(select(Order).where(Order.id == order.id).options(selectinload(Order.lines)))
    assert o is not None
    out = order_to_out(o)
    from app.payments_stripe import active as card_payments

    # With card payment on, the "order received" email goes out once Stripe confirms the payment (routers/payments.py).
    # Quoted shipping (Canada / international) can't be paid online yet, so those still email now.
    if not (card_payments(db) and not ful.get("quoted")):
        queue_placed_email(background, o, user)
        from app.loft.store import install_requests

        install_requests(db, o, user)  # parts bought with "Installed by HHIO loft" -> Loft Website Inbox
    return out


def queue_placed_email(background: BackgroundTasks, o: Order, user: User) -> None:
    from app.store_emails import order_number, queue_order_placed

    out = order_to_out(o)
    queue_order_placed(background, {
        "id": str(o.id), "number": order_number(o.id), "subtotal": out.subtotal, "shipping": out.shipping, "total": out.total,
        "delivery": out.fulfillment_label or "Delivery", "note": o.customer_note,
        "paid": o.payment_status == "paid", "payment_mode": o.payment_mode,
        "lines": [{"qty": l.quantity, "name": l.product_name, "label": l.label, "total": l.line_total} for l in out.lines],
    }, user.email, user.full_name or "")
