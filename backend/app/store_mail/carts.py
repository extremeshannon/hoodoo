"""Saved carts and cart reminders.

The store cart lives in the customer's browser. When a signed-in customer's cart changes, the store page saves a
copy here (PUT /api/store/cart/saved). That copy is used for two things only:
  - restoring the cart when they sign in on another device (GET /api/store/cart/saved), and
  - "you left something in your cart" reminders (run_cart_reminders, every 10 minutes from cron).
Prices in the copy are for display. Orders are always priced again on the server.

Reminder rules: only signed-in customers (role customer) with an active account; first reminder when the cart has
been untouched for cart_first_hours (2), second for cart_second_hours (24) after the first was sent; never for carts
older than 7 days; never after they order (any order placed after the cart was saved), empty the cart, or turn
reminders off (link in every reminder). Changing the cart again starts the count over, but at most one first
reminder per 3 days.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import uuid
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import User
from app.store_mail import send as sm
from app.store_mail.models import StoreCartSnapshot, StoreEmailOptout

logger = logging.getLogger("hoodoo.store_mail.carts")
router = APIRouter(tags=["store-emails"])

MAX_LINES = 40
MAX_AGE_DAYS = 7
FIRST_GAP_DAYS = 3


# ---------------------------------------------------------------- opt-out links


def _sig(user_id: str, kind: str) -> str:
    from app.config import get_settings

    key = (get_settings().jwt_secret or "").encode()
    return hmac.new(key, f"optout:{kind}:{user_id}".encode(), hashlib.sha256).hexdigest()[:32]


def optout_token(user_id, kind: str = "cart") -> str:
    return f"{kind}.{user_id}.{_sig(str(user_id), kind)}"


def optout_link(user_id, kind: str = "cart") -> str:
    return f"{sm.site_url()}/api/store/emails/optout?t={optout_token(user_id, kind)}"


def opted_out(db: Session, user_id, kind: str = "cart") -> bool:
    return db.get(StoreEmailOptout, (user_id, kind)) is not None


_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Hoodoo AK emails</title></head><body style="margin:0;background:#090C0F;color:#E8EEF4;font-family:Arial,Helvetica,sans-serif">
<div style="max-width:520px;margin:60px auto;padding:28px;background:#151C22;border:1px solid #22303C;border-radius:12px">
<b style="font-size:22px;letter-spacing:.06em">HOODOO <span style="color:#32B0D5">AK</span></b>
<h1 style="font-size:20px">{title}</h1><p style="line-height:1.6">{body}</p>
<p><a style="color:#32B0D5" href="/shop.html">Back to the shop</a></p></div></body></html>"""


@router.get("/api/store/emails/optout", include_in_schema=False)
def optout(t: str = "", db: Session = Depends(get_db)) -> HTMLResponse:
    try:
        kind, uid, sig = t.split(".", 2)
        user_id = uuid.UUID(uid)
    except ValueError:
        return HTMLResponse(_PAGE.format(title="That link isn't valid", body="Copy the whole link from the email, or call us at 907.202.5634."), 400)
    if kind not in ("cart",) or not hmac.compare_digest(sig, _sig(str(user_id), kind)) or db.get(User, user_id) is None:
        return HTMLResponse(_PAGE.format(title="That link isn't valid", body="Copy the whole link from the email, or call us at 907.202.5634."), 400)
    if not opted_out(db, user_id, kind):
        db.add(StoreEmailOptout(user_id=user_id, kind=kind))
        db.commit()
    return HTMLResponse(_PAGE.format(title="Cart reminders are off",
                                     body="We won't email you about items left in your cart. Order emails (receipts, shipping) still come as usual."))


# ---------------------------------------------------------------- saved cart API


class SavedLine(BaseModel):
    name: str = Field("", max_length=160)
    qty: int = Field(1, ge=0, le=999)
    unit: float | None = Field(None, ge=0, le=100000)
    label: str = Field("", max_length=240)
    img: str = Field("", max_length=300)
    href: str = Field("", max_length=300)
    raw: dict[str, Any] = Field(default_factory=dict)  # the browser's own cart line, for restoring


class SavedCartIn(BaseModel):
    lines: list[SavedLine] = Field(default_factory=list, max_length=MAX_LINES)


def _money(v) -> str | None:
    try:
        return f"{Decimal(str(v)):.2f}" if v is not None else None
    except InvalidOperation:
        return None


def _local(href: str) -> str:
    h = (href or "").strip()
    return h if h and not h.startswith(("//", "javascript:")) and "://" not in h else ""


@router.put("/api/store/cart/saved")
def save_cart(body: SavedCartIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict[str, Any]:
    if user.role != "customer":
        return {"saved": False}
    import json

    lines = []
    for l in body.lines:
        if l.qty <= 0 or not l.name.strip():
            continue
        raw = l.raw if len(json.dumps(l.raw, default=str)) <= 4000 else {}
        lines.append({"name": l.name.strip(), "qty": l.qty, "unit": _money(l.unit), "label": l.label.strip(),
                      "total": _money((l.unit or 0) * l.qty) if l.unit is not None else None, "img": _local(l.img), "href": _local(l.href), "raw": raw})
    count = sum(l["qty"] for l in lines)
    sub = sum((Decimal(l["total"]) for l in lines if l["total"]), Decimal("0")) if lines else None
    row = db.get(StoreCartSnapshot, user.id)
    now = sm.now()
    if row is None:
        row = StoreCartSnapshot(user_id=user.id)
        db.add(row)
    changed = [ {k: v for k, v in x.items() if k != "raw"} for x in (row.lines or [])] != [{k: v for k, v in x.items() if k != "raw"} for x in lines] or row.closed_at is not None
    row.lines = lines
    row.item_count = count
    row.subtotal = sub
    if changed:
        row.updated_at = now
        if not lines:
            row.closed_at, row.closed_reason = now, "emptied"
        else:
            row.closed_at, row.closed_reason = None, None
            if row.reminder1_at and row.reminder1_at < now - timedelta(days=FIRST_GAP_DAYS):
                row.reminder1_at = None
            row.reminder2_at = None if row.reminder1_at is None else row.reminder2_at
    db.commit()
    return {"saved": True, "items": count}


@router.get("/api/store/cart/saved")
def get_saved_cart(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict[str, Any]:
    row = db.get(StoreCartSnapshot, user.id)
    if row is None or row.closed_at is not None or not row.lines:
        return {"lines": []}
    return {"lines": [l.get("raw") for l in row.lines if l.get("raw")], "updated_at": row.updated_at.isoformat()}


def close_for_order(db: Session, user_id) -> None:
    """Called when the customer places an order: their saved cart is done (no reminders)."""
    try:
        row = db.get(StoreCartSnapshot, user_id)
        if row is not None and row.closed_at is None:
            row.closed_at, row.closed_reason = sm.now(), "ordered"
            db.commit()
    except Exception:
        db.rollback()
        logger.exception("closing saved cart failed")


# ---------------------------------------------------------------- reminder job


def _ordered_since(db: Session, user_id, since) -> bool:
    from app.models import Order

    return db.scalar(select(Order.id).where(Order.user_id == user_id, Order.created_at >= since).limit(1)) is not None


def run_cart_reminders(db: Session, *, dry_run: bool = False) -> dict[str, int]:
    cfg = sm.load_settings(db)
    first_h = max(1, int(cfg.get("cart_first_hours") or 2))
    second_h = max(first_h + 1, int(cfg.get("cart_second_hours") or 24))
    on1, on2 = sm.is_on(cfg, "cart_reminder_1"), sm.is_on(cfg, "cart_reminder_2")
    now = sm.now()
    out = {"checked": 0, "first": 0, "second": 0, "skipped": 0}
    rows = db.scalars(select(StoreCartSnapshot).where(StoreCartSnapshot.closed_at.is_(None), StoreCartSnapshot.item_count > 0,
                                                      StoreCartSnapshot.updated_at >= now - timedelta(days=MAX_AGE_DAYS))).all()
    for row in rows:
        out["checked"] += 1
        user = db.get(User, row.user_id)
        if user is None or not user.is_active or user.role != "customer" or not user.email:
            out["skipped"] += 1
            continue
        if _ordered_since(db, user.id, row.updated_at):
            row.closed_at, row.closed_reason = now, "ordered"
            db.commit()
            out["skipped"] += 1
            continue
        if opted_out(db, user.id, "cart"):
            out["skipped"] += 1
            continue
        age = now - row.updated_at
        key = None
        if row.reminder1_at is None and age >= timedelta(hours=first_h):
            key = "cart_reminder_1" if on1 else None
        elif row.reminder1_at is not None and row.reminder2_at is None and age >= timedelta(hours=second_h) and row.reminder1_at >= row.updated_at:
            key = "cart_reminder_2" if on2 else None
        if key is None:
            continue
        ctx = {"name": (user.full_name or "").split(" ")[0], "lines": row.lines, "count": row.item_count,
               "subtotal": f"{row.subtotal:.2f}" if row.subtotal is not None else "",
               "link": f"{sm.site_url()}/checkout-cart.html?restore=1", "optout": optout_link(user.id)}
        if dry_run:
            out["first" if key == "cart_reminder_1" else "second"] += 1
            continue
        status = sm.deliver(key, user.email, ctx, ref=f"cart:{user.id}", cfg=cfg)
        if status in ("sent", "test"):
            if key == "cart_reminder_1":
                row.reminder1_at = now
                out["first"] += 1
            else:
                row.reminder2_at = now
                out["second"] += 1
            db.commit()
    return out
