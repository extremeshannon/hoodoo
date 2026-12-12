"""Card payment for web orders (Stripe). See app/payments_stripe.py for keys and test/live mode."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app import payments_stripe as ps
from app.database import get_db
from app.deps import get_current_user
from app.models import Order, User
from app.orders_format import order_to_out

router = APIRouter(tags=["payments"])


def _number(order_id) -> str:
    from app.store_emails import order_number

    return order_number(order_id)


def _my_order(db: Session, order_id: UUID, user: User, lock: bool = False) -> Order:
    q = select(Order).where(Order.id == order_id)
    if lock:
        q = q.with_for_update()
    o = db.scalar(q)
    if not o or o.user_id != user.id:
        raise HTTPException(status_code=404, detail="Order not found")
    return o


def _apply_intent(o: Order, pi: dict, mode: str) -> bool:
    """Record what Stripe says about this order's PaymentIntent. Only a matching, succeeded intent marks it paid.
    Returns True when this call is the one that marked the order paid."""
    meta = pi.get("metadata") or {}
    if meta.get("order_id") != str(o.id):
        return False
    status = pi.get("status")
    if status == "succeeded" and int(pi.get("amount_received") or 0) >= ps.cents(o.total):
        if o.payment_status != "paid":
            o.payment_status = "paid"
            o.amount_paid = Decimal(int(pi["amount_received"])) / 100
            o.paid_at = datetime.now(timezone.utc)
            o.payment_mode = mode
            o.payment_intent_id = pi.get("id")
            return True
    elif status == "processing" and o.payment_status != "paid":
        o.payment_status = "processing"
    return False


def _email_paid(background: BackgroundTasks, db: Session, o: Order, user: User) -> None:
    from app.routers.orders import queue_placed_email

    full = db.scalar(select(Order).where(Order.id == o.id).options(selectinload(Order.lines)))
    if full is not None:
        queue_placed_email(background, full, user)
        from app.loft.store import install_requests

        install_requests(db, full, user)  # parts bought with "Installed by HHIO loft" -> Loft Website Inbox


@router.get("/payments/config")
def payments_config(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ps.public_config(db)


@router.post("/orders/{order_id}/pay")
def start_payment(order_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Create (or reuse) the PaymentIntent for this order's server-side total. Returns the client secret."""
    a = ps.active(db)
    if not a:
        raise HTTPException(status_code=409, detail="Online card payment isn't turned on.")
    o = _my_order(db, order_id, user, lock=True)
    if o.payment_status == "paid":
        raise HTTPException(status_code=409, detail="This order is already paid.")
    if o.status == "cancelled":
        raise HTTPException(status_code=409, detail="This order was cancelled.")
    if (o.fulfillment or {}).get("quoted"):
        raise HTTPException(status_code=409, detail="Shipping for this order is quoted first. We'll send a payment link with the final total.")
    if not o.total or o.total <= 0:
        raise HTTPException(status_code=409, detail="This order has no total to pay.")
    try:
        if o.payment_intent_id and o.payment_mode == a["mode"]:
            pi = ps.retrieve_intent(a, o.payment_intent_id)
            reusable = pi.get("status") in ("requires_payment_method", "requires_confirmation", "requires_action") and int(pi.get("amount") or 0) == ps.cents(o.total)
            if not reusable:
                _apply_intent(o, pi, a["mode"])
                if o.payment_status == "paid":
                    db.commit()
                    raise HTTPException(status_code=409, detail="This order is already paid.")
                pi = ps.create_intent(a, o, _number(o.id), user.email)
        else:
            pi = ps.create_intent(a, o, _number(o.id), user.email)
    except ps.StripeError as e:
        raise HTTPException(status_code=e.status, detail=str(e)) from e
    o.payment_intent_id = pi["id"]
    o.payment_mode = a["mode"]
    db.commit()
    return {"client_secret": pi["client_secret"], "publishable_key": a["publishable"], "mode": a["mode"],
            "amount": f"{o.total:.2f}", "currency": "usd", "order_number": _number(o.id)}


@router.post("/orders/{order_id}/pay/verify")
def verify_payment(order_id: UUID, background: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Ask Stripe for the intent's real status (never trust the browser) and record it on the order."""
    o = _my_order(db, order_id, user, lock=True)
    if o.payment_status != "paid" and o.payment_intent_id and o.payment_mode:
        secret = ps.secret_for_mode(o.payment_mode)
        if not secret:
            raise HTTPException(status_code=409, detail="Payment keys for this order aren't available.")
        try:
            pi = ps.retrieve_intent({"secret": secret}, o.payment_intent_id)
        except ps.StripeError as e:
            raise HTTPException(status_code=e.status, detail=str(e)) from e
        just_paid = _apply_intent(o, pi, o.payment_mode)
        db.commit()
        if just_paid:
            _email_paid(background, db, o, user)
    o = db.scalar(select(Order).where(Order.id == o.id).options(selectinload(Order.lines)))
    return order_to_out(o)


@router.post("/stripe/webhook", include_in_schema=False)
async def stripe_webhook(request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    """Optional backup to /verify (customer closed the tab mid-payment). Needs {mode}_webhook_secret in the keys folder."""
    payload = await request.body()
    try:
        event = ps.verify_webhook(payload, request.headers.get("stripe-signature", ""))
    except ps.StripeError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    if event.get("type") == "payment_intent.succeeded":
        pi = (event.get("data") or {}).get("object") or {}
        if (pi.get("metadata") or {}).get("source") == "hhio-invoice":
            from app.loft.paylink import from_webhook

            from_webhook(db, pi, event["_verified_mode"])  # loft invoice paid online -> Loft Financials
            return {"received": True}
    if event.get("type") in ("payment_intent.succeeded", "payment_intent.processing"):
        pi = (event.get("data") or {}).get("object") or {}
        oid = (pi.get("metadata") or {}).get("order_id")
        if oid:
            try:
                o = db.scalar(select(Order).where(Order.id == UUID(oid)).with_for_update())
            except ValueError:
                o = None
            if o and o.payment_intent_id == pi.get("id"):
                just_paid = _apply_intent(o, pi, event["_verified_mode"])
                db.commit()
                if just_paid:
                    owner = db.get(User, o.user_id)
                    if owner is not None:
                        _email_paid(background, db, o, owner)
    return {"received": True}
