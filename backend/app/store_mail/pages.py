"""Forge > Orders > Store Emails: every automatic Hoodoo AK email, its switch, preview, test send and the send log.

Viewing and previews need mfg.view. Changing settings and running the cart job need mfg.admin. "Send a test" sends
the sample email to the store mailbox only (never to a customer), so mfg.view is enough.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.forge.north_actions import FLASH_KEY, actor
from app.forge.north_ui import render_page
from app.forge.router import reader
from app.models import User
from app.store_mail import send as sm
from app.store_mail.models import StoreCartSnapshot, StoreEmailLog, StoreEmailOptout
from app.store_mail.registry import BY_KEY, EMAILS, GROUPS
from app.store_mail.render import render, sample

router = APIRouter(include_in_schema=False)
BASE = "/forge/orders/emails"

Reader = Annotated[User, Depends(reader)]
Worker = Annotated[User, Depends(actor("mfg.view"))]
Admin = Annotated[User, Depends(actor("mfg.admin"))]
DB = Annotated[Session, Depends(get_db)]


def _back(request: Request, msg: str, kind: str = "ok", anchor: str = "") -> RedirectResponse:
    request.session[FLASH_KEY] = [kind, msg[:300]]
    return RedirectResponse(BASE + anchor, status_code=303)


def _email(key: str):
    e = BY_KEY.get(key)
    if e is None:
        raise HTTPException(status_code=404, detail="No such email")
    return e


@router.get(BASE)
def emails_page(request: Request, db: DB, user: Reader, log: str = ""):
    cfg = sm.load_settings(db)
    last_sent = dict(db.execute(select(StoreEmailLog.email_key, func.max(StoreEmailLog.created_at))
                                .where(StoreEmailLog.status.in_(("sent", "test"))).group_by(StoreEmailLog.email_key)).all())
    rows = []
    for e in EMAILS:
        try:
            subject = render(e.key, sample(e.key))[0]
        except Exception as exc:  # a broken template shows here instead of failing the page
            subject = f"(template error: {exc})"
        timing = e.timing.format(first=cfg.get("cart_first_hours"), second=cfg.get("cart_second_hours"))
        rows.append({"e": e, "on": sm.is_on(cfg, e.key), "subject": subject, "timing": timing, "last": last_sent.get(e.key)})
    q = select(StoreEmailLog).order_by(StoreEmailLog.created_at.desc()).limit(150)
    if log in BY_KEY or log == "other":
        q = q.where(StoreEmailLog.email_key == log)
    log_rows = db.scalars(q).all()
    counts = dict(db.execute(select(StoreEmailLog.status, func.count()).where(
        StoreEmailLog.created_at >= func.now() - func.make_interval(0, 0, 0, 30)).group_by(StoreEmailLog.status)).all())
    carts_open = db.scalar(select(func.count()).select_from(StoreCartSnapshot).where(StoreCartSnapshot.closed_at.is_(None), StoreCartSnapshot.item_count > 0)) or 0
    optouts = db.scalar(select(func.count()).select_from(StoreEmailOptout)) or 0
    box = sm.mailbox()
    ctx = {"title": "Store Emails", "sub": "emails", "CFG": cfg, "ROWS": rows, "GROUPS": GROUPS, "LOG": log_rows, "LOG_KEY": log,
           "COUNTS": counts, "BOX": {"ok": box["ok"], "from": box["from"], "kind": box["kind"]}, "TEST_BOX": sm.test_mailbox(),
           "SITE": sm.site_url(), "STAFF_TO": sm.staff_address(cfg), "CARTS_OPEN": carts_open, "OPTOUTS": optouts,
           "ADMIN": _can_admin(db, user), "BASE": BASE}
    return render_page(request, "store_emails", active="orders", ctx=ctx, user=user)


def _can_admin(db: Session, user: User) -> bool:
    from app.mfg.deps import permission_codes, user_can

    try:
        return bool(user_can(permission_codes(db, user.id), "mfg.admin"))
    except Exception:
        return False


@router.get(BASE + "/preview/{key}")
def preview(key: str, user: Reader, fmt: str = "html"):
    _email(key)
    subject, text, html = render(key, sample(key))
    if fmt == "text":
        return PlainTextResponse(f"Subject: {subject}\n\n{text}", headers={"Cache-Control": "no-store"})
    return HTMLResponse(html, headers={"Cache-Control": "no-store", "X-Frame-Options": "SAMEORIGIN"})


@router.post(BASE + "/test/{key}")
def send_test(request: Request, key: str, user: Worker):
    e = _email(key)
    status = sm.deliver(key, sm.test_mailbox(), sample(key), ref=f"test-by:{user.email}", force_to=sm.test_mailbox())
    if status == "test":
        return _back(request, f"Test of “{e.label}” sent to {sm.test_mailbox()}.", anchor=f"#e-{key}")
    if status == "no_mail":
        return _back(request, "No mailbox is connected on the server, so nothing was sent.", "err", f"#e-{key}")
    return _back(request, f"The test didn't send ({status}). See the send log below.", "err", f"#e-{key}")


@router.post(BASE + "/settings")
async def save_settings(request: Request, db: DB, user: Admin):
    form = await request.form()
    switches = {e.key: (form.get(f"on_{e.key}") == "on") for e in EMAILS if e.can_turn_off}

    def hours(name: str, lo: int, hi: int, default: int) -> int:
        try:
            return max(lo, min(hi, int(str(form.get(name) or default))))
        except ValueError:
            return default

    first = hours("cart_first_hours", 1, 72, 2)
    second = hours("cart_second_hours", first + 1, 168, 24)
    staff_to = sm._clean_addr(str(form.get("staff_to") or ""))
    reply_to = sm._clean_addr(str(form.get("reply_to") or ""))
    sm.save_settings(db, {"switches": switches, "cart_first_hours": first, "cart_second_hours": second,
                          "staff_to": staff_to, "reply_to": reply_to}, user.id)
    return _back(request, "Store email settings saved.")


@router.post(BASE + "/mode")
async def save_mode(request: Request, db: DB, user: Admin):
    form = await request.form()
    mode = str(form.get("mode") or "test")
    if mode == "live" and str(form.get("confirm") or "").strip().upper() != "LIVE":
        return _back(request, "Type LIVE in the box to send store emails to real customers.", "err")
    sm.save_settings(db, {"mode": "live" if mode == "live" else "test"}, user.id)
    if mode == "live":
        return _back(request, "Store emails are LIVE: customers now get their emails.")
    return _back(request, f"Store emails are in TEST mode: everything goes to {sm.test_mailbox()}.")


@router.post(BASE + "/run-carts")
def run_carts(request: Request, db: DB, user: Admin):
    from app.store_mail.carts import run_cart_reminders

    out = run_cart_reminders(db)
    return _back(request, f"Cart check done: {out['checked']} saved carts looked at, {out['first']} first and {out['second']} second reminders sent.")
