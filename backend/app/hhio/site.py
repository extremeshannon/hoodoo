"""heres-hopin-it-opens.com: the parachute loft's public website and customer portal, served by Hoodoo.

Requests for the HHIO hostnames are moved under /hhio by HHIOHostMiddleware, so the site lives at the domain root
there and can never reach the shop, Forge or API routes. Anyone else asking for /hhio directly gets a 404 unless
they are signed in as Hoodoo staff (a preview before the domain points here).
"""
from __future__ import annotations

import logging
import os
import secrets
from datetime import date
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup
from sqlalchemy.orm import Session

from app.database import get_db
from app.hhio import service as hs
from app.loft import service as sv
from app.hhio import mail as hm
from app.models import User
from app import forgeid
from app import spamguard
from app.hhio import intake as ik
from app.hhio import emails as em

logger = logging.getLogger("hoodoo.hhio")

APP_DIR = Path(__file__).resolve().parents[1]
STATIC = APP_DIR / "static" / "hhio"
FONTS = APP_DIR / "static" / "forge" / "north" / "fonts"
SPRITE = APP_DIR / "static" / "forge" / "north" / "icons" / "sprite.svg"

PHONE, PHONE_TEL = "907.202.5634", "+19072025634"
EMAIL = "shannon@heres-hopin-it-opens.com"
ADDRESS = ("7362 W Parks Hwy PMB213", "Wasilla, AK 99623")
SHOP_URL = "https://hoodooak.com"


def _hosts() -> frozenset[str]:
    raw = os.getenv("HHIO_SITE_HOSTS", "heres-hopin-it-opens.com,www.heres-hopin-it-opens.com")
    return frozenset(h.strip().lower() for h in raw.split(",") if h.strip())


class HHIOHostMiddleware:
    """Serve the HHIO site at the root of its own domain by moving those requests under /hhio."""

    def __init__(self, app):
        self.app = app
        self.hosts = _hosts()

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            host = ""
            for k, v in scope.get("headers") or []:
                if k == b"host":
                    host = v.decode("latin-1").split(":")[0].strip().lower().rstrip(".")
                    break
            if host in self.hosts:
                path = scope.get("path") or "/"
                new = "/hhio" + ("" if path == "/" else path)
                scope = dict(scope, path=new, raw_path=new.encode(), hhio_host=True)
        await self.app(scope, receive, send)


router = APIRouter(prefix="/hhio", include_in_schema=False)
DB = Annotated[Session, Depends(get_db)]

_env = Environment(loader=FileSystemLoader(str(APP_DIR / "templates" / "hhio")), autoescape=select_autoescape(["html"]))


def _session_user(request: Request, db: Session) -> User | None:
    s = request.session
    uid = s.get("uid")
    if not uid:
        return None
    try:
        u = db.get(User, __import__("uuid").UUID(str(uid)))
    except ValueError:
        return None
    if not u or not u.is_active or int(s.get("cv", 0) or 0) != int(u.credential_version or 0):
        s.pop("uid", None)
        return None
    return u


def gate(request: Request, db: DB) -> User | None:
    """The site's own domain is public. Direct /hhio requests are a staff-only preview."""
    user = _session_user(request, db)
    if not request.scope.get("hhio_host") and not (user and user.role in ("staff", "admin")):
        raise HTTPException(status_code=404)
    return user


Viewer = Annotated[User | None, Depends(gate)]


def _base(request: Request) -> str:
    return "" if request.scope.get("hhio_host") else "/hhio"


def _csrf(request: Request) -> str:
    tok = request.session.get("hhio_csrf")
    if not tok:
        tok = request.session["hhio_csrf"] = secrets.token_urlsafe(24)
    return tok


async def _form(request: Request) -> dict:
    form = await request.form()
    if not secrets.compare_digest(str(form.get("csrf") or ""), str(request.session.get("hhio_csrf") or "-")):
        raise HTTPException(status_code=400, detail="This form expired. Go back, reload the page and try again.")
    if form.get("website"):  # honeypot field that people never see
        raise HTTPException(status_code=400, detail="Could not send that form.")
    return form


OWN_DOMAINS = ("heres-hopin-it-opens.com", "hoodooak.com")


def _spam(form, vals: dict, user: User | None = None) -> str | None:
    """Spam check for a website form. Signed-in customers are trusted. Spam is kept, but goes to the Spam folder."""
    if user is not None:
        return None
    return spamguard.check(vals, token=str(form.get("ft") or ""), require_token=True, own_domains=OWN_DOMAINS)


def _limit(request: Request, bucket: str, n: int) -> None:
    from app.routers.storefront import _limit as limit
    limit(request, "hhio-" + bucket, n)


def icon(name: str, cls: str = "") -> Markup:
    return Markup(f'<svg class="i {cls}" aria-hidden="true"><use href="{{B}}/static/icons/sprite.svg#{name}"/></svg>')


def render(request: Request, tpl: str, user: User | None, page: str = "", status: int = 200, **ctx) -> HTMLResponse:
    b = _base(request)
    ctx.setdefault("v", {})
    flash = request.session.pop("hhio_flash", None)
    html = _env.get_template(f"{tpl}.html").render(
        request=request, B=b, u=lambda p="": b + p if b or p else "/", icon=lambda n, c="": Markup(str(icon(n, c)).replace("{B}", b)),
        user=user, page=page, csrf=_csrf(request), ft=spamguard.form_token(), FLASH=flash, PHONE=PHONE, PHONE_TEL=PHONE_TEL, EMAIL=EMAIL, ADDRESS=ADDRESS,
        SHOP_URL=SHOP_URL, RATES=sv.RATES, RC=hs.RATE_CENTS, money=hs.money, preview=not request.scope.get("hhio_host"), year=date.today().year, **ctx)
    return HTMLResponse(html, status_code=status, headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"})


def go(request: Request, path: str, msg: str | None = None, kind: str = "ok") -> RedirectResponse:
    if msg:
        request.session["hhio_flash"] = [kind, msg[:300]]
    return RedirectResponse((_base(request) + path) or "/", status_code=303)


INBOX_URL = os.getenv("HHIO_INBOX_URL", "https://forge.hoodooak.com/loft/website")


def _notify(subject: str, rows: list[tuple[str, str]], reply_to: str | None, background: BackgroundTasks,
            key: str = "alert_message") -> None:
    """Email the loft mailbox in the background (loft alert `key`, see app/hhio/emails.py). Without the mailbox password
    on the server this does nothing."""
    if hm.enabled():
        background.add_task(em.alert, key, subject, rows, reply_to or None, INBOX_URL)


# ------------------------------------------------------------------ static
@router.get("/static/{name}")
def hhio_static(name: str):
    target = (STATIC / name).resolve()
    if target.parent != STATIC.resolve() or not target.is_file():
        raise HTTPException(status_code=404)
    return FileResponse(target, headers={"Cache-Control": "public, max-age=86400"})


@router.get("/static/fonts/{name}")
def hhio_font(name: str):
    target = (FONTS / name).resolve()
    if target.parent != FONTS.resolve() or not name.endswith(".woff2") or not target.is_file():
        raise HTTPException(status_code=404)
    return FileResponse(target, headers={"Cache-Control": "public, max-age=604800"})


@router.get("/static/icons/sprite.svg")
def hhio_sprite():
    return FileResponse(SPRITE, media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})


@router.get("/favicon.ico")
def hhio_favicon():
    return FileResponse(STATIC / "mascot.png", media_type="image/png")


@router.get("/robots.txt")
def hhio_robots(request: Request):
    body = "User-agent: *\nDisallow: /account\nDisallow: /login\n" if request.scope.get("hhio_host") else "User-agent: *\nDisallow: /\n"
    return HTMLResponse(body, media_type="text/plain")


# ------------------------------------------------------------------ public pages
@router.get("")
def home(request: Request, user: Viewer):
    return render(request, "home", user, "home")


@router.get("/pricing")
def pricing(request: Request, user: Viewer, db: DB):
    from app.loft import billing as bl
    from app.loft import store as lstore

    cp, parts = {}, {}
    try:
        if bl.has_catalog(db):
            from app.storefront_mode import cached as store_mode

            shop_open = not store_mode().get("maintenance")
            for it in bl.catalog(db):
                cp[it["code"]] = it["part_cents"] + it["service_cents"]
                if it["on_price_list"] and it["part_cents"] > 0:
                    it["buy_url"] = (f"{SHOP_URL}/product.html?id={lstore.product_code(it)}"
                                     if shop_open and it["in_store"] and it["store_product_id"] else None)
                    parts.setdefault(it["category"], []).append(it)
    except Exception:  # noqa: BLE001  the price list falls back to the standard rates
        logger.exception("hhio pricing: catalog unavailable")
        db.rollback()
    return render(request, "pricing", user, "pricing", CP=cp, PARTS=parts)


@router.get("/about")
def about(request: Request, user: Viewer):
    return render(request, "about", user, "about")


@router.get("/privacy")
def privacy(request: Request, user: Viewer):
    from app.policies import privacy_body
    return render(request, "privacy", user, "privacy", POLICY=privacy_body(EMAIL))


@router.get("/resources")
def resources(request: Request, user: Viewer):
    return render(request, "resources", user, "resources")


@router.get("/contact")
def contact(request: Request, user: Viewer, sent: int = 0):
    return render(request, "contact", user, "contact", subjects=hs.SUBJECTS, sent=bool(sent))


@router.post("/contact")
async def contact_post(request: Request, db: DB, user: Viewer, background: BackgroundTasks):
    form = await _form(request)
    _limit(request, "contact", 6)
    vals = {k: str(form.get(k) or "") for k in ("first", "last", "email", "phone", "subject", "message")}
    spam = _spam(form, vals, user)
    try:
        hs.create_message(db, name=f"{vals['first']} {vals['last']}".strip(), email=vals["email"], phone=vals["phone"],
                          subject=vals["subject"], message=vals["message"], spam_reason=spam)
    except ValueError as e:
        return render(request, "contact", user, "contact", subjects=hs.SUBJECTS, error=str(e), v=vals, status=400)
    if spam:
        logger.info("hhio contact form held as spam: %s", spam)
        return go(request, "/contact?sent=1")
    _notify(f"Website message: {vals['subject']}", [("From", f"{vals['first']} {vals['last']}".strip()), ("Email", vals["email"]),
            ("Phone", vals["phone"]), ("Subject", vals["subject"]), ("Message", vals["message"])], vals["email"], background)
    if hm.enabled():
        em.send_later("message_received", to=vals["email"], ctx={"first": vals["first"].strip() or "there", "what": "message",
                                                                 "summary": vals["subject"][:80]})
    return go(request, "/contact?sent=1")


# ------------------------------------------------------------------ gear requests (anyone)
@router.get("/request")
def request_form(request: Request, db: DB, user: Viewer, service: str = ""):
    mine = hs.my_loft(db, user) if user else None
    return render(request, "request", user, "request", mine=mine, pre=[service] if service else [])


@router.post("/request")
async def request_post(request: Request, db: DB, user: Viewer, background: BackgroundTasks):
    form = await _form(request)
    _limit(request, "request", 6)
    services = [str(s) for s in form.getlist("services")]
    vals = {k: str(form.get(k) or "") for k in ("name", "email", "phone", "gear", "message", "preferred", "rig_id")}
    if user:
        vals["name"] = vals["name"] or (user.full_name or "")
        vals["email"] = vals["email"] or user.email
    try:
        preferred = date.fromisoformat(vals["preferred"]) if vals["preferred"] else None
        spam = _spam(form, {k: vals[k] for k in ("name", "email", "phone", "gear", "message")}, user)
        rid = hs.create_request(db, user=user, name=vals["name"], email=vals["email"], phone=vals["phone"],
                                rig_id=int(vals["rig_id"]) if vals["rig_id"].isdigit() else None, gear=vals["gear"],
                                services=services, preferred=preferred, message=vals["message"], spam_reason=spam)
    except ValueError as e:
        mine = hs.my_loft(db, user) if user else None
        return render(request, "request", user, "request", mine=mine, pre=services, v=vals, error=str(e), status=400)
    if spam:
        logger.info("hhio gear request #%s held as spam: %s", rid, spam)
        return render(request, "request_sent", user, "request", rid=rid)
    _notify(f"New gear request #{rid} from {vals['name'] or vals['email']}", [("From", vals["name"]), ("Email", vals["email"]),
            ("Phone", vals["phone"]), ("Services", ", ".join(hs.RATE_NAMES.get(s, s) for s in services) or "see message"),
            ("Gear", vals["gear"]), ("Preferred date", vals["preferred"]), ("Message", vals["message"])], vals["email"], background,
            key="alert_request")
    if hm.enabled():
        em.send_later("message_received", to=vals["email"], ctx={"first": em.first_name(vals["name"]), "what": f"gear request #{rid}",
                                                                 "summary": ""})
    if user:
        return go(request, "/account", f"Request #{rid} sent. We'll call or email you to set a drop-off time.")
    return render(request, "request_sent", user, "request", rid=rid)


# ------------------------------------------------------------------ accounts
@router.get("/login")
def login(request: Request, user: Viewer):
    if user and user.role == "customer":
        return go(request, "/account")
    return render(request, "login", user, "login")


@router.post("/login")
async def login_post(request: Request, db: DB, user: Viewer):
    form = await _form(request)
    _limit(request, "login", 10)
    email = str(form.get("email") or "").strip().lower()
    if form.get("mfa_token"):
        res = forgeid.finish_mfa(db, str(form.get("mfa_token")), str(form.get("code") or ""))
        if res.user is None and res.error == "invalid":
            return render(request, "login", user, "login", error="That code didn't match. Try the newest one.",
                          mfa_token=str(form.get("mfa_token")), status=401)
    elif email:
        ip = request.client.host if request.client else None
        res = forgeid.authenticate(db, email, str(form.get("password") or ""), ip)
        if res.mfa_token:
            return render(request, "login", user, "login", mfa_token=res.mfa_token)
    else:
        res = forgeid.AuthResult(error="invalid")
    u = res.user
    if not u or not u.is_active:
        msg = "That email and password don't match." if res.error in (None, "invalid", "expired") else forgeid.error_text(res.error)
        return render(request, "login", user, "login", error=msg, email=email, status=401)
    request.session["uid"] = str(u.id)
    request.session["role"] = u.role
    request.session["cv"] = u.credential_version
    return go(request, "/account")


@router.post("/logout")
async def logout(request: Request, user: Viewer):
    await _form(request)
    for k in ("uid", "role", "cv"):
        request.session.pop(k, None)
    return go(request, "", "You're logged out.")


@router.get("/register")
def register(request: Request, user: Viewer):
    if user and user.role == "customer":
        return go(request, "/account")
    return render(request, "register", user, "register")


@router.post("/register")
async def register_post(request: Request, db: DB, user: Viewer, background: BackgroundTasks):
    form = await _form(request)
    _limit(request, "register", 5)
    vals = {k: str(form.get(k) or "") for k in ("first", "last", "email", "phone")}
    pw = str(form.get("password") or "")
    err = None
    if not vals["first"].strip() or not vals["last"].strip():
        err = "Please enter your first and last name."
    elif "@" not in vals["email"] or "." not in vals["email"].split("@")[-1] or len(vals["email"]) > 254:
        err = "Please enter a valid email address."
    elif len(pw) < 12 or len(pw) > 128:
        err = "Use a password of at least 12 characters."
    elif spamguard.check({"first": vals["first"], "last": vals["last"]}, token=str(form.get("ft") or ""), require_token=True):
        logger.info("hhio sign-up refused by the spam check")
        err = "We couldn't create that account. Please reload the page and try again, or call us."
    if not err:
        try:
            new = hs.register(db, first=vals["first"], last=vals["last"], email=vals["email"], phone=vals["phone"], password=pw)
        except ValueError as e:
            db.rollback()
            err = str(e)
    if err:
        return render(request, "register", user, "register", error=err, v=vals, status=400)
    cust = hs.customer_for(db, new.id)
    if cust and cust.get("portal_status") == "pending":
        _notify(f"Website account to confirm: {new.full_name}", [("Name", new.full_name or ""), ("Email", new.email),
                ("Phone", vals["phone"]), ("Matches loft customer", cust.get("name") or ""),
                ("What to do", "Open the Website Inbox and click \"It's them\" or \"Not them\".")], None, background, key="alert_account")
    if hm.enabled():
        em.send_later("account_welcome", to=new.email, customer_id=(cust or {}).get("id"),
                      ctx={"first": vals["first"].strip(), "email": new.email, "pending": bool(cust and cust.get("portal_status") == "pending")})
    request.session["uid"] = str(new.id)
    request.session["role"] = new.role
    request.session["cv"] = new.credential_version
    return go(request, "/account", "Welcome! Your loft account is ready.")


@router.get("/account")
def account(request: Request, db: DB, user: Viewer):
    if not user:
        return go(request, "/login")
    return render(request, "account", user, "account", me=hs.my_loft(db, user), today=sv.today(), STAGES=ik.STAGES)


# ------------------------------------------------------------------ pay an invoice online (private link, no login)
def _pay_inv(db: Session, token: str) -> dict:
    from app.loft import paylink
    inv = paylink.by_token(db, token)
    if not inv:
        raise HTTPException(status_code=404)
    return inv


@router.get("/pay/{token}")
def pay_page(request: Request, token: str, db: DB, user: Viewer, payment_intent: str = ""):
    from app import payments_stripe as ps
    from app.loft import billing as bl
    from app.loft import paylink
    _limit(request, "pay", 60)
    inv = _pay_inv(db, token)
    just = False
    if inv["status"] in ("open", "partial") and (payment_intent or inv.get("pay_intent_id")):
        just = paylink.verify(db, inv, payment_intent or None)
        if just:
            inv = _pay_inv(db, token)
    cfg = ps.public_config(db)
    just = just or (request.query_params.get("paid") == "1" and any(p["method"] == "online" and not p["voided_at"] for p in inv["payments"]))
    return render(request, "pay", user, "", inv=inv, token=token, can_pay=paylink.payable(db, inv), just_paid=just,
                  test_mode=cfg.get("mode") == "test", pay_methods=dict(bl.PAY_METHODS))


@router.get("/pay/{token}/pdf")
def pay_pdf(request: Request, token: str, db: DB, user: Viewer):
    from app.loft import billing as bl
    _limit(request, "pay", 60)
    inv = _pay_inv(db, token)
    data = bl.pdf_bytes(inv) if inv["status"] != "void" else None
    if not data:
        raise HTTPException(status_code=404)
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{inv["invoice_number"]}.pdf"',
                                                                  "Cache-Control": "private, no-store"})


@router.post("/pay/{token}/start")
def pay_start(request: Request, token: str, db: DB, user: Viewer):
    from fastapi.responses import JSONResponse
    from app.loft import paylink
    _limit(request, "pay-start", 20)
    inv = _pay_inv(db, token)
    email = (inv.get("customer_row") or {}).get("email")
    try:
        return paylink.start(db, inv, email)
    except paylink.PayError as e:
        return JSONResponse({"detail": str(e)}, status_code=e.status)


@router.post("/pay/{token}/verify")
def pay_verify(request: Request, token: str, db: DB, user: Viewer):
    from app.loft import paylink
    _limit(request, "pay-start", 20)
    inv = _pay_inv(db, token)
    paylink.verify(db, inv)
    inv = _pay_inv(db, token)
    return {"status": inv["status"], "balance_cents": inv["balance_cents"], "paid": inv["status"] == "paid"}


@router.get("/account/invoices/{iid}.pdf")
def account_invoice_pdf(request: Request, iid: int, db: DB, user: Viewer):
    if not user:
        return go(request, "/login")
    from app.loft import billing as bl
    inv = hs.my_invoice(db, user, iid)
    data = bl.pdf_bytes(inv) if inv else None
    if not data:
        raise HTTPException(status_code=404)
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{inv["invoice_number"]}.pdf"',
                                                                  "Cache-Control": "private, no-store"})


@router.get("/account/hoodoo-invoices/{number}.pdf")
def account_hoodoo_invoice_pdf(request: Request, number: str, db: DB, user: Viewer):
    if not user:
        return go(request, "/login")
    from app.mfg.invoice_doc import invoice_pdf
    from app.shared_customers import my_hoodoo_invoice
    inv = my_hoodoo_invoice(db, user, number)
    if inv is None:
        raise HTTPException(status_code=404)
    return Response(bytes(invoice_pdf(db, inv)), media_type="application/pdf", headers={
        "Content-Disposition": f'inline; filename="{inv.number}.pdf"', "Cache-Control": "private, no-store"})


# ------------------------------------------------------------------ rig intake (manifest QR code -> /intake?src=manifest)
SITE_URL = os.getenv("HHIO_SITE_URL", "https://www.heres-hopin-it-opens.com").rstrip("/")
LOFT_URL = os.getenv("HHIO_LOFT_URL", "https://forge.hoodooak.com/loft").rstrip("/")


def _intake_mail(res: dict, background: BackgroundTasks) -> None:
    if not hm.enabled():
        logger.info("intake %s: mail is off, nothing sent", res["wo"])
        return
    who = res["name"] or res["email"]
    background.add_task(em.alert, "alert_intake", f"New work order {res['wo']}: {who} checked in a rig", ik.staff_rows(res), res["email"],
                        f"{LOFT_URL}/work-orders/{res['wid']}", link_label="Open the work order")
    em.send_later("intake_received", to=res["email"], ctx=ik.intake_ctx(res), customer_id=res["customer_id"], rig_id=res.get("rig_id"),
                  wo_id=res["wid"], detail={"wo": res["wo"], "new_account": bool(res["new_account"])})


@router.get("/intake")
def intake_form(request: Request, user: Viewer, src: str = ""):
    return render(request, "intake", user, "intake", groups=ik.GROUPS, src=src[:40], rig={}, pre=[])


@router.post("/intake")
async def intake_post(request: Request, db: DB, user: Viewer, background: BackgroundTasks):
    form = await _form(request)
    _limit(request, "intake", 8)
    vals = {k: str(form.get(k) or "") for k in ("name", "email", "phone", "message", "src")}
    rig = {f: str(form.get(f) or "") for f in ik.FIELDS}
    services = [str(s) for s in form.getlist("services")]
    photos = {}
    for k in ("rig", "card"):
        up = form.get(f"{k}_photo")
        if up is not None and hasattr(up, "read"):
            data = await up.read()
            if data:
                photos[k] = (data, up.filename or "")
    spam = _spam(form, {k: vals[k] for k in ("name", "email", "phone", "message")}, user)
    src = "manifest" if vals["src"] == "manifest" else "web"
    ip = request.headers.get("x-real-ip") or (request.client.host if request.client else None)
    try:
        iid = ik.submit(db, name=vals["name"], email=vals["email"], phone=vals["phone"], services=services, message=vals["message"],
                        rig=rig, photos=photos, source=src, ip=ip, spam_reason=spam)
    except ValueError as e:
        db.rollback()
        return render(request, "intake", user, "intake", groups=ik.GROUPS, src=vals["src"], v=vals, rig=rig, pre=services,
                      error=str(e), had_photos=bool(photos), status=400)
    if spam:
        logger.info("hhio intake #%s held as spam: %s", iid, spam)
        return render(request, "intake_sent", user, "intake", res=None)
    try:
        res = ik.process(db, iid)
    except Exception:  # noqa: BLE001 - the intake is saved; staff get told so nothing is lost
        db.rollback()
        logger.exception("hhio intake #%s could not be turned into a work order", iid)
        _notify(f"Rig intake #{iid} needs a look (no work order made)", [("Name", vals["name"]), ("Email", vals["email"]),
                ("Phone", vals["phone"]), ("What to do", "The intake is saved. Open the Website Inbox and make the work order by hand.")],
                vals["email"], background)
        return render(request, "intake_sent", user, "intake", res=None)
    _intake_mail(res, background)
    return render(request, "intake_sent", user, "intake", res=res)


@router.get("/account/intake/{iid}/{kind}")
def account_intake_photo(request: Request, iid: int, kind: str, db: DB, user: Viewer):
    if not user or kind not in ("rig", "card"):
        raise HTTPException(status_code=404)
    c = hs.customer_for(db, user.id)
    q = ik._one(db, "SELECT * FROM loft.intakes WHERE id = :id", {"id": iid}) if c and c["portal_status"] == "linked" else None
    p = ik.photo_path(q[f"{kind}_photo"]) if q and q["customer_id"] == c["id"] else None
    if not p:
        raise HTTPException(status_code=404)
    return FileResponse(p, headers={"Cache-Control": "private, max-age=3600"})


# ------------------------------------------------------------------ set / reset password (links from email)
@router.get("/set-password")
def set_password_form(request: Request, db: DB, user: Viewer, token: str = ""):
    u = ik.token_user(db, token) if token else None
    return render(request, "set_password", user, "login", ok=bool(u), token=token, email=u.email if u else "")


@router.post("/set-password")
async def set_password_post(request: Request, db: DB, user: Viewer):
    form = await _form(request)
    _limit(request, "setpw", 10)
    token, pw = str(form.get("token") or ""), str(form.get("password") or "")
    u = ik.token_user(db, token) if token else None
    if not u:
        return render(request, "set_password", user, "login", ok=False, token="", email="", status=400)
    if pw != str(form.get("password2") or ""):
        return render(request, "set_password", user, "login", ok=True, token=token, email=u.email, error="The two passwords don't match.", status=400)
    try:
        u = ik.set_password(db, token, pw)
    except ValueError as e:
        db.rollback()
        return render(request, "set_password", user, "login", ok=True, token=token, email=u.email, error=str(e), status=400)
    if u.role != "customer":  # staff logins may use a second step: send them through Log In
        return go(request, "/login", "Password saved. Log in with your new password.")
    _pw_changed_mail(db, u)
    request.session["uid"] = str(u.id)
    request.session["role"] = u.role
    request.session["cv"] = u.credential_version
    return go(request, "/account", "Password saved. Welcome to My Loft!")


def _pw_changed_mail(db: Session, u: User) -> None:
    """A brand-new login's first password (from the welcome/intake link) needs no warning; a change does."""
    try:
        if not hm.enabled() or u.role != "customer":
            return
        from datetime import datetime
        cust = hs.customer_for(db, u.id)
        em.send_later("password_changed", to=u.email, customer_id=(cust or {}).get("id"),
                      ctx={"first": em.first_name(u.full_name), "email": u.email,
                           "when": datetime.now(sv.AK).strftime("%b %-d, %Y %-I:%M %p")})
    except Exception:  # noqa: BLE001
        logger.exception("password-changed email")


@router.get("/forgot")
def forgot_form(request: Request, user: Viewer):
    return render(request, "forgot", user, "login", sent=False)


@router.post("/forgot")
async def forgot_post(request: Request, db: DB, user: Viewer, background: BackgroundTasks):
    form = await _form(request)
    _limit(request, "forgot", 5)
    found = ik.forgot(db, str(form.get("email") or ""))
    if found and hm.enabled():
        em.send_later("password_reset", to=found[0].email, ctx={"first": em.first_name(found[0].full_name), "token": found[1],
                                                                "hours": ik.RESET_HOURS})
    return render(request, "forgot", user, "login", sent=True)


# ------------------------------------------------------------------ email preferences (unsubscribe link works without login)
@router.get("/unsubscribe")
def unsubscribe_form(request: Request, db: DB, user: Viewer, c: str = "", t: str = ""):
    cid = em.check_unsub(c, t)
    row = sv._one(db, "SELECT id, name, email_opt_out FROM loft.customers WHERE id = :c", {"c": cid}) if cid else None
    return render(request, "unsubscribe", user, "", ok=bool(row), c=c, t=t, out=bool(row and row["email_opt_out"]), done=None,
                  status=200 if row else 400)


@router.post("/unsubscribe")
async def unsubscribe_post(request: Request, db: DB, user: Viewer):
    form = await _form(request)
    _limit(request, "unsub", 20)
    c, t = str(form.get("c") or ""), str(form.get("t") or "")
    cid = em.check_unsub(c, t)
    if not cid or not sv._one(db, "SELECT id FROM loft.customers WHERE id = :c", {"c": cid}):
        return render(request, "unsubscribe", user, "", ok=False, c="", t="", out=False, done=None, status=400)
    out = str(form.get("action") or "out") != "in"
    em.set_opt_out(db, cid, out, by="Unsubscribe link")
    return render(request, "unsubscribe", user, "", ok=True, c=c, t=t, out=out, done=True)


@router.post("/account/emails")
async def account_emails(request: Request, db: DB, user: Viewer):
    form = await _form(request)
    if not user:
        return go(request, "/login")
    cust = hs.customer_for(db, user.id)
    if not cust or cust.get("portal_status") != "linked":
        return go(request, "/account", "Your loft records aren't connected yet.", "err")
    on = str(form.get("reminders") or "") == "1"
    em.set_opt_out(db, cust["id"], not on, by="My Loft")
    return go(request, "/account", "Reminder and thank-you emails turned " + ("on." if on else "off. Account and invoice emails still come."))
