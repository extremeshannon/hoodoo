"""Here's Hopin It Opens email framework: every email the loft sends, in one place.

  * One shared layout (templates/hhio_email/_layout.html): header, footer, brand colours. Drop a new design in there
    (or in one type's own template) and every email follows; no trigger code changes.
  * TYPES: the registry. Each email type has a key, who gets it, what triggers it, when, whether staff can switch it
    off, its subject line and its template. The Loft > Customer Emails page lists them all with a preview.
  * send(): renders a type, checks its on/off switch and the customer's opt-out, sends it from the loft mailbox
    (app/hhio/mail.py, Bluehost) and writes one row to loft.email_log.

Plain-text copies are made from the HTML, so a template only has to be written once.
Safety for test copies: HHIO_EMAIL_REDIRECT=<address> sends every customer email there instead (subject says who it was for).
"""
from __future__ import annotations

import hashlib
import hmac
import html as _h
import json
import logging
import os
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Callable

from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.hhio import mail as hm

logger = logging.getLogger("hoodoo.hhio.emails")

SITE = os.getenv("HHIO_SITE_URL", "https://www.heres-hopin-it-opens.com").rstrip("/")
FORGE = "https://forge.hoodooak.com"
BRAND = {"name": "Here's Hopin It Opens", "tag": "Parachute Loft", "phone": "907.202.5634", "phone_tel": "+19072025634",
         "email": hm.MAILBOX, "addr1": "7362 W Parks Hwy PMB213", "addr2": "Wasilla, AK 99623", "site": SITE,
         "site_short": SITE.replace("https://", ""), "glacier": "#49B3D8", "ink": "#14232D", "ice": "#EAF5FA", "slate": "#526675"}
TPL_DIR = Path(__file__).resolve().parents[1] / "templates" / "hhio_email"
_env = Environment(loader=FileSystemLoader(str(TPL_DIR)), autoescape=select_autoescape(["html"]))
_env.filters["d"] = lambda v: v.strftime("%b %-d, %Y") if v else "—"
_env.filters["money"] = lambda c: f"${(c or 0) / 100:,.2f}"


# ------------------------------------------------------------------ registry
@dataclass
class EmailType:
    key: str
    name: str
    audience: str            # who gets it
    trigger: str             # what sends it
    timing: str              # when
    group: str               # Account, Service, Billing, Reminders, Loft alerts
    subject: str             # Jinja string, same context as the template
    template: str | None     # templates/hhio_email/<template>.html (None = loft alert table)
    sample: Callable[[], dict]
    default_on: bool = True
    switchable: bool = True  # False: the email is part of a flow that can't work without it (password links, invoices)
    optout: bool = False     # True: a customer who opted out of loft emails doesn't get it
    status: str = "existing"  # existing (was already sent before the framework) | new
    note: str = ""
    staff: bool = False      # goes to the loft mailbox, not a customer


def _sample_items() -> list[dict]:
    t = date.today()
    return [
        {"rig_label": "Rivera · Vector 3", "rig_desc": "Vector 3 V348 · s/n 12345", "items": [
            {"what": "Reserve repack due", "due": t + timedelta(days=6), "stage_label": "Due in 6 days", "tone": "warn",
             "detail": "Reserve inspection & repack (180-day cycle)."},
            {"what": "AAD battery / service due", "due": t + timedelta(days=40), "stage_label": "Due in 40 days", "tone": "info",
             "detail": "Vigil 2+ battery replacement."}]},
        {"rig_label": "Rivera · Javelin Odyssey", "rig_desc": "Javelin Odyssey · s/n J9876", "items": [
            {"what": "AAD service life ends", "due": t + timedelta(days=85), "stage_label": "Due in 85 days", "tone": "info",
             "detail": "Cypres 2: 12½-year service life ends. The unit can't be used after this date."}]},
    ]


def _s_reminder() -> dict:
    return {"first": "Alex", "name": "Alex Rivera", "groups": _sample_items(), "n_items": 3}


def _s_dz() -> dict:
    t = date.today()
    return {"first": "Alaska Skydive Center", "name": "Alaska Skydive Center", "n_items": 3, "groups": [
        {"rig_label": "DZ Student 4", "rig_desc": "Javelin Odyssey · s/n 44321", "items": [
            {"what": "Reserve repack due", "due": t + timedelta(days=29), "stage_label": "Due in 29 days", "tone": "info", "detail": ""}]},
        {"rig_label": "DZ Tandem 2", "rig_desc": "Sigma II · s/n T-2201", "items": [
            {"what": "Reserve repack due", "due": t - timedelta(days=3), "stage_label": "Overdue 3 days", "tone": "bad", "detail": ""},
            {"what": "AAD battery / service due", "due": t + timedelta(days=12), "stage_label": "Due in 12 days", "tone": "warn", "detail": "Cypres 2 4-year maintenance."}]}]}


def _s_thanks() -> dict:
    t = date.today()
    return {"first": "Alex", "wo": "WO-0123", "rig_label": "Rivera · Vector 3", "services": ["Reserve Inspection & Repack, Sport/Student", "Pack Main, Sport/Student"],
            "next_repack": t + timedelta(days=180), "battery_due": t + timedelta(days=400), "aad_life": None}


def _s_intake() -> dict:
    return {"first": "Alex", "wo": "WO-0123", "email": "alex@example.com", "new_account": True, "token": "SAMPLE-TOKEN",
            "pending": False, "days": 7, "stages": "Received → Scheduled → In the works → Ready for pickup"}


def _s_reset() -> dict:
    return {"first": "Alex", "token": "SAMPLE-TOKEN", "hours": 24}


def _s_welcome() -> dict:
    return {"first": "Alex", "email": "alex@example.com", "pending": False}


def _s_invite() -> dict:
    return {"first": "Alex", "email": "alex@example.com", "token": "SAMPLE-TOKEN", "days": 7, "existing_login": False}


def _s_changed() -> dict:
    return {"first": "Alex", "email": "alex@example.com", "when": "Dec 17, 2026 10:42 AM"}


def _s_invoice() -> dict:
    return {"first": "Alex", "number": "HHIO-20042", "balance_cents": 11500, "amount_cents": 11500, "tax_cents": 0, "tax_label": "Tax",
            "due": "Dec 31, 2026", "notes": "", "pay_url": SITE + "/pay/SAMPLE",
            "groups": [{"no": "WO-0123", "rig_label": "Rivera · Vector 3", "lines": [
                {"description": "Reserve Inspection & Repack, Sport/Student", "amount_cents": 10000},
                {"description": "Pack Main, Sport/Student", "amount_cents": 1500}]}]}


def _s_receipt() -> dict:
    return {"first": "Alex", "number": "HHIO-20042", "paid_cents": 11500, "method": "Card (online)", "received_on": date.today(),
            "balance_cents": 0, "pdf_url": SITE + "/pay/SAMPLE/pdf"}


def _s_message() -> dict:
    return {"first": "Alex", "what": "message", "summary": "Question about a line set"}


def _s_update() -> dict:
    return {"first": "Alex", "wo": "WO-0123", "rig_label": "Rivera · Vector 3", "update": "Reserve packed, ready for pickup",
            "services": "Reserve Inspection & Repack"}


def _s_alert() -> dict:
    return {"rows": [("From", "Alex Rivera"), ("Email", "alex@example.com"), ("Message", "Sample message text.")]}


TYPES: list[EmailType] = [
    # ---- account
    EmailType("account_welcome", "Welcome (new website account)", "Customer", "Customer creates an account on the website (/register)",
              "Right away", "Account", "Welcome to My Loft · Here's Hopin It Opens", "account_welcome", _s_welcome, status="new"),
    EmailType("account_invite", "Account invite (set your password)", "Customer", "Staff click \"Invite to My Loft\" on a customer",
              "Right away; link good for 7 days", "Account", "Your loft account is ready · Here's Hopin It Opens", "account_invite", _s_invite,
              switchable=False, status="new"),
    EmailType("password_reset", "Password reset", "Customer (any HHIO login)", "\"Forgot password\" on the website",
              "Right away; link good for 24 hours", "Account", "Reset your loft password · Here's Hopin It Opens", "password_reset", _s_reset,
              switchable=False),
    EmailType("password_changed", "Password changed", "Customer", "A password is set or changed from an emailed link",
              "Right away", "Account", "Your loft password was changed · Here's Hopin It Opens", "password_changed", _s_changed, status="new"),
    # ---- service
    EmailType("intake_received", "Rig checked in (+ set password for new accounts)", "Customer", "Rig drop-off form (manifest QR / website), or staff release an intake from spam",
              "Right away", "Service", "We've got your rig: work order {{ wo }} · Here's Hopin It Opens", "intake_received", _s_intake,
              switchable=False, note="Carries the set-password link for a brand-new account, so it can't be switched off."),
    EmailType("thank_you", "Thank you for your business", "Rig owner (customer)", "Work order marked Completed (signed inspection or status change)",
              "Right away, once per work order", "Service", "Thanks from Here's Hopin It Opens · {{ rig_label }} is ready", "thank_you", _s_thanks,
              optout=True, status="new", note="Shows the rig's next reserve repack due date. Dropzone rigs are skipped unless the setting below is on."),
    EmailType("job_update", "Work order update", "Customer", "Staff send a customer update on a work order (Forge app or website) with \"email\" ticked",
              "Right away", "Service", "{{ update }} · {{ wo }} · Here's Hopin It Opens", "job_update", _s_update, status="new",
              note="The same note also shows in My Loft and goes to the HHIO app as a phone alert."),
    EmailType("message_received", "We got your message (auto-reply)", "Website visitor", "Contact form or gear request on the website (not spam)",
              "Right away", "Service", "We got your {{ what }} · Here's Hopin It Opens", "message_received", _s_message,
              default_on=False, status="new", note="Off by default: anyone can type any address into a web form."),
    # ---- reminders
    EmailType("reminder", "Coming due reminders", "Rig owner (customer)", "Nightly job, 03:00 Alaska",
              "Reserve repack 30 + 7 days before and when overdue; AAD life 90 + 30; AAD battery/service 60 + 14; other life limits 60 + 14; ADs/SBs 60 + 14 (editable)",
              "Reminders", "{{ n_items }} item{{ 's' if n_items != 1 }} coming due on your gear · Here's Hopin It Opens", "reminder", _s_reminder,
              optout=True, status="new", note="One email per customer per night listing every item coming due. Each item + due date + stage goes once."),
    EmailType("dz_digest", "Dropzone rigs digest", "Dropzone (Alaska Skydive Center)", "Nightly job, 03:00 Alaska",
              "Same lead times as the reminders", "Reminders", "Dropzone rigs: {{ n_items }} item{{ 's' if n_items != 1 }} coming due · Here's Hopin It Opens",
              "dz_digest", _s_dz, optout=True, status="new", note="All dropzone-owned rigs in one email to the dropzone customer (Financials > Settings)."),
    # ---- billing
    EmailType("invoice", "Invoice (PDF attached)", "Customer", "Staff click Send on an invoice", "When sent", "Billing",
              "Invoice {{ number }} from Here's Hopin It Opens", "invoice", _s_invoice, switchable=False),
    EmailType("payment_receipt", "Payment receipt", "Customer", "A payment is recorded (online card payment, or staff record cash/check/card)",
              "Right away, once per payment", "Billing", "Payment received for {{ number }} · Here's Hopin It Opens", "payment_receipt", _s_receipt,
              status="new"),
    # ---- loft alerts (to the loft mailbox)
    EmailType("alert_intake", "New rig drop-off", "Loft mailbox", "Rig drop-off form", "Right away", "Loft alerts",
              "New work order WO-0123: Alex Rivera checked in a rig", None, _s_alert, staff=True),
    EmailType("alert_message", "New website message", "Loft mailbox", "Contact form", "Right away", "Loft alerts",
              "Website message: General question", None, _s_alert, staff=True),
    EmailType("alert_request", "New gear request", "Loft mailbox", "Gear request form", "Right away", "Loft alerts",
              "New gear request #12 from Alex Rivera", None, _s_alert, staff=True),
    EmailType("alert_account", "Website account to confirm", "Loft mailbox", "Sign-up whose email matches an existing loft customer",
              "Right away", "Loft alerts", "Website account to confirm: Alex Rivera", None, _s_alert, staff=True),
    EmailType("alert_paid", "Invoice paid online", "Loft mailbox", "Online card payment", "Right away", "Loft alerts",
              "Invoice HHIO-20042 paid online: $115.00", None, _s_alert, staff=True),
    EmailType("alert_store", "Store part install request", "Loft mailbox", "Store order with a loft install", "Right away", "Loft alerts",
              "Store order 1001: part install request", None, _s_alert, staff=True),
]
BY_KEY = {t.key: t for t in TYPES}
GROUPS = ["Account", "Service", "Reminders", "Billing", "Loft alerts"]

# Lead times etc. (loft.settings). Lists are days before the due date, any order.
DEFAULTS = {
    "remind_repack_days": "30,7",
    "remind_aad_life_days": "90,30",
    "remind_aad_battery_days": "60,14",
    "remind_other_days": "60,14",
    "remind_adsb_days": "60,14",
    "remind_overdue_window": "30",
    "thanks_dz": "off",
}
LEAD_LABELS = [("remind_repack_days", "Reserve repack"), ("remind_aad_life_days", "AAD service life ends"),
               ("remind_aad_battery_days", "AAD battery / maintenance / cutter"), ("remind_other_days", "Other service-life limits"),
               ("remind_adsb_days", "Open ADs / SBs with a due date")]


# ------------------------------------------------------------------ settings
def available(db: Session) -> bool:
    return bool(db.execute(text("SELECT to_regclass('loft.email_log')")).scalar())


def _all_settings(db: Session) -> dict:
    out = dict(DEFAULTS)
    out.update({k: v for k, v in db.execute(text("SELECT key, value FROM loft.settings WHERE key LIKE 'email_on_%' OR key LIKE 'remind_%' "
                                                 "OR key = 'thanks_dz'")).all()})
    return out


def settings(db: Session) -> dict:
    return _all_settings(db)


def _put(db: Session, k: str, v: str) -> None:
    db.execute(text("""INSERT INTO loft.settings (key, value, updated_at) VALUES (:k, :v, now())
                       ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()"""), {"k": k, "v": v})


def is_on(key: str, db: Session | None = None) -> bool:
    t = BY_KEY.get(key)
    if not t:
        return False
    if not t.switchable:
        return True
    try:
        if db is None:
            from app.database import SessionLocal
            with SessionLocal() as s:
                v = s.execute(text("SELECT value FROM loft.settings WHERE key = :k"), {"k": "email_on_" + key}).scalar()
        else:
            v = db.execute(text("SELECT value FROM loft.settings WHERE key = :k"), {"k": "email_on_" + key}).scalar()
    except Exception:  # noqa: BLE001 - settings table missing: fall back to the default
        v = None
    return t.default_on if v is None else v == "on"


def set_on(db: Session, key: str, on: bool) -> None:
    t = BY_KEY.get(key)
    if not t or not t.switchable:
        raise ValueError("That email can't be switched off")
    _put(db, "email_on_" + key, "on" if on else "off")
    db.commit()


def days_list(v: str) -> list[int]:
    out = sorted({int(x) for x in re.findall(r"\d+", v or "") if 0 < int(x) <= 730})
    return out


def save_leads(db: Session, form: dict) -> None:
    for k, label in LEAD_LABELS:
        if k in form:
            nums = days_list(str(form[k]))
            if str(form[k]).strip() and not nums:
                raise ValueError(f"{label}: enter days as numbers, like 30, 7")
            _put(db, k, ", ".join(str(n) for n in sorted(nums, reverse=True)))
    if "remind_overdue_window" in form:
        v = str(form["remind_overdue_window"]).strip()
        if not v.isdigit() or not 0 <= int(v) <= 365:
            raise ValueError("Overdue window: a number of days from 0 to 365")
        _put(db, "remind_overdue_window", v)
    if "thanks_dz_marker" in form:
        _put(db, "thanks_dz", "on" if form.get("thanks_dz") == "1" else "off")
    db.commit()


# ------------------------------------------------------------------ opt-out / unsubscribe
def _secret() -> bytes:
    from app.config import get_settings
    return ("hhio-unsub:" + get_settings().jwt_secret).encode()


def unsub_token(cid: int) -> str:
    return hmac.new(_secret(), f"c{cid}".encode(), hashlib.sha256).hexdigest()[:32]


def unsub_url(cid: int) -> str:
    return f"{SITE}/unsubscribe?c={cid}&t={unsub_token(cid)}"


def check_unsub(cid: str | int, token: str) -> int | None:
    try:
        cid = int(cid)
    except (TypeError, ValueError):
        return None
    return cid if hmac.compare_digest(unsub_token(cid), (token or "")[:64]) else None


def set_opt_out(db: Session, cid: int, out: bool, by: str = "") -> None:
    db.execute(text("""UPDATE loft.customers SET email_opt_out = :o, email_opt_out_at = CASE WHEN :o THEN now() ELSE NULL END,
                       updated_at = now() WHERE id = :id"""), {"o": out, "id": cid})
    db.execute(text("INSERT INTO loft.email_log (kind, customer_id, status, detail, created_by) VALUES ('opt_out', :c, 'skipped', CAST(:d AS jsonb), :b)"),
               {"c": cid, "d": json.dumps({"opt_out": out}), "b": by or None})
    db.commit()


def opted_out(db: Session, cid: int | None) -> bool:
    if not cid:
        return False
    return bool(db.execute(text("SELECT email_opt_out FROM loft.customers WHERE id = :c"), {"c": cid}).scalar())


# ------------------------------------------------------------------ render
def html_to_text(h: str) -> str:
    s = re.sub(r"(?is)<(style|head|script)[^>]*>.*?</\1>", "", h)
    s = re.sub(r'(?is)<a [^>]*href="([^"]+)"[^>]*>(.*?)</a>', lambda m: f"{re.sub('<[^>]+>', '', m.group(2)).strip()} ({_h.unescape(m.group(1))})"
               if _h.unescape(m.group(1)) not in m.group(2) else m.group(2), s)
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"(?i)</(p|div|h1|h2|h3|tr|li|table)>", "\n", s)
    s = re.sub(r"(?i)<li[^>]*>", "- ", s)
    s = re.sub(r"(?i)</t[dh]>", "  ", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = _h.unescape(s)
    lines = [" ".join(x.split()) for x in s.splitlines()]
    out, blank = [], False
    for ln in lines:
        if not ln:
            if not blank and out:
                out.append("")
            blank = True
        else:
            out.append(ln)
            blank = False
    return "\n".join(out).strip() + "\n"


def render(key: str, ctx: dict) -> tuple[str, str, str]:
    """(subject, html, text) for one email type."""
    t = BY_KEY[key]
    c = {"B": BRAND, "SITE": SITE, **ctx}
    c.setdefault("first", "there")
    subject = " ".join(_env.from_string(t.subject).render(**c).split())[:200]
    if t.template is None:
        body = hm.alert_html(subject, c.get("rows") or [], c.get("link"), c.get("link_label") or "Open the Website Inbox")
    else:
        body = _env.get_template(f"{t.template}.html").render(subject=subject, **c)
    return subject, body, html_to_text(body)


def preview(key: str) -> tuple[str, str, str]:
    t = BY_KEY[key]
    ctx = t.sample()
    if t.optout:
        ctx["unsubscribe_url"] = SITE + "/unsubscribe?c=0&t=sample"
    return render(key, ctx)


# ------------------------------------------------------------------ send + log
def _log(db: Session, *, kind: str, status: str, to: str | None, subject: str | None, customer_id=None, rig_id=None, wo_id=None,
         detail: dict | None = None, by: str | None = None) -> int:
    lid = db.execute(text("""INSERT INTO loft.email_log (kind, customer_id, rig_id, work_order_id, to_email, subject, status, detail, created_by)
                             VALUES (:k, :c, :r, :w, :t, :s, :st, CAST(:d AS jsonb), :b) RETURNING id"""),
                     {"k": kind, "c": customer_id, "r": rig_id, "w": wo_id, "t": (to or "")[:254] or None, "s": (subject or "")[:250] or None,
                      "st": status, "d": json.dumps(detail or {}, default=str), "b": by}).scalar()
    db.commit()
    return lid


def send(db: Session, key: str, *, to: str, ctx: dict, customer_id: int | None = None, rig_id: int | None = None,
         wo_id: int | None = None, by: str | None = None, test: bool = False, attachment: bytes | None = None,
         filename: str = "document.pdf", bcc_loft: bool = False, detail: dict | None = None) -> tuple[bool, int | None]:
    """Render and send one email. Returns (sent, email_log id). Never raises for a mail problem."""
    t = BY_KEY[key]
    if not test and not is_on(key, db):
        return False, None
    if not test and t.optout and opted_out(db, customer_id):
        return False, None
    ctx = dict(ctx)
    if t.optout and customer_id:
        ctx.setdefault("unsubscribe_url", unsub_url(customer_id))
    subject, body, txt = render(key, ctx)
    real_to = to
    redirect = os.getenv("HHIO_EMAIL_REDIRECT", "").strip()
    if redirect and not t.staff:
        subject = f"[TEST for {to}] {subject}"
        real_to = redirect
    if test:
        subject = "[TEST] " + subject if not subject.startswith("[TEST") else subject
    headers = {}
    if t.optout and ctx.get("unsubscribe_url"):
        headers["List-Unsubscribe"] = f"<{ctx['unsubscribe_url']}>"
    ok = hm.send_document(to=real_to, subject=subject, html_body=body, text_body=txt, attachment=attachment, filename=filename,
                          bcc_loft=bcc_loft, headers=headers)
    try:
        lid = _log(db, kind=key, status=("test" if test else "sent") if ok else "failed", to=real_to, subject=subject,
                   customer_id=customer_id, rig_id=rig_id, wo_id=wo_id, detail=detail, by=by)
    except Exception:  # noqa: BLE001 - the log must never break a send
        db.rollback()
        logger.exception("email log failed for %s", key)
        lid = None
    return ok, lid


def send_quiet(db: Session, key: str, **kw) -> bool:
    """send() for event hooks: any error is logged and swallowed."""
    try:
        return send(db, key, **kw)[0]
    except Exception:  # noqa: BLE001
        db.rollback()
        logger.exception("hhio email %s failed", key)
        return False


def send_later(key: str, **kw) -> None:
    """send() in a background thread with its own DB session (for web requests)."""
    def job(s):
        return send_quiet(s, key, **kw)
    job.__name__ = f"send_{key}"
    _bg(job)


def alert(key: str, subject: str, rows: list[tuple[str, str]], reply_to: str | None = None, link: str | None = None, **kw) -> bool:
    """A loft alert (to the loft mailbox) through its on/off switch. Safe to call from a background task."""
    if not is_on(key):
        return False
    return hm.send_alert(subject, rows, reply_to, link, **kw)


def mark_once(db: Session, item_key: str, kind: str, *, rig_id=None, customer_id=None, due=None, stage=None, log_id=None) -> bool:
    """Claim an item key. True the first time only (so a thank-you or receipt goes once)."""
    r = db.execute(text("""INSERT INTO loft.email_items (item_key, kind, rig_id, customer_id, due_date, stage, log_id)
                           VALUES (:k, :kind, :r, :c, :d, :s, :l) ON CONFLICT (item_key) DO NOTHING RETURNING item_key"""),
                   {"k": item_key[:200], "kind": kind, "r": rig_id, "c": customer_id, "d": due, "s": stage, "l": log_id}).first()
    db.commit()
    return bool(r)


def unclaim(db: Session, item_key: str) -> None:
    db.execute(text("DELETE FROM loft.email_items WHERE item_key = :k"), {"k": item_key})
    db.commit()


def history(db: Session, limit: int = 200, customer_id: int | None = None) -> list[dict]:
    w = "WHERE l.customer_id = :c" if customer_id else ""
    rows = db.execute(text(f"""SELECT l.*, c.name AS cust_name FROM loft.email_log l LEFT JOIN loft.customers c ON c.id = l.customer_id
                               {w} ORDER BY l.created_at DESC, l.id DESC LIMIT {int(limit)}"""), {"c": customer_id}).mappings().all()
    out = []
    for r in rows:
        r = dict(r)
        r["type_name"] = BY_KEY[r["kind"]].name if r["kind"] in BY_KEY else {"opt_out": "Email preference changed"}.get(r["kind"], r["kind"])
        out.append(r)
    return out


def first_name(name: str | None) -> str:
    return ((name or "").split() or ["there"])[0]


# ------------------------------------------------------------------ event hooks (called from loft / website code)
def _bg(fn, *args) -> None:
    """Run a hook in its own thread with its own DB session, so a slow mail server never holds up a page."""
    import threading

    def run():
        from app.database import SessionLocal
        try:
            with SessionLocal() as s:
                fn(s, *args)
        except Exception:  # noqa: BLE001
            logger.exception("hhio email hook %s failed", getattr(fn, "__name__", fn))
    threading.Thread(target=run, daemon=True).start()


def thank_you_now(db: Session, wid: int, *, test_to: str | None = None) -> str:
    """Send the thank-you for one completed work order (once). Returns what happened."""
    if not available(db):
        return "not set up"
    from app.loft import service as sv
    w = sv.work_order(db, wid)
    if not w or w["status"] != "completed":
        return "not completed"
    if not test_to and not is_on("thank_you", db):
        return "off"
    r = sv.rig(db, w["rig_id"]) if w.get("rig_id") else None
    if r and r.get("is_dz_rig") and settings(db).get("thanks_dz") != "on" and not test_to:
        return "dropzone rig (skipped)"
    c = sv.customer(db, w["customer_id"]) if w.get("customer_id") else None
    if not c or not c.get("is_active") or not (c.get("email") or "").strip():
        return "no active customer with an email"
    if c.get("email_opt_out") and not test_to:
        return "customer opted out"
    key = f"thanks:wo:{wid}"
    if not test_to and not mark_once(db, key, "thank_you", rig_id=w.get("rig_id"), customer_id=c["id"]):
        return "already sent"
    from app.loft import billing as bl
    lines = [ln["description"] for ln in bl.lines(db, wid)] if bl.available(db) else []
    ctx = {"first": first_name(c["name"]), "name": c["name"], "wo": w["no"], "rig_label": (r or {}).get("label") or w.get("rig_label") or "your gear",
           "services": lines or [s.strip() for s in (w.get("service_labels") or "").split(",") if s.strip()],
           "next_repack": (r or {}).get("reserve_due"), "battery_due": (r or {}).get("aad_battery_change_due")}
    ok, lid = send(db, "thank_you", to=test_to or c["email"], ctx=ctx, customer_id=c["id"], rig_id=w.get("rig_id"), wo_id=wid,
                   test=bool(test_to), detail={"wo": w["no"]})
    if not test_to:
        if ok:
            db.execute(text("UPDATE loft.email_items SET log_id = :l WHERE item_key = :k"), {"l": lid, "k": key})
            db.commit()
        else:
            unclaim(db, key)  # failed: let a later completion (or a resend) try again
    return "sent" if ok else "send failed"


def on_work_order_completed(wid: int) -> None:
    _bg(thank_you_now, wid)


def receipt_now(db: Session, pid: int) -> str:
    if not available(db) or not is_on("payment_receipt", db):
        return "off"
    from app.loft import billing as bl
    p = db.execute(text("SELECT * FROM loft.payments WHERE id = :p"), {"p": pid}).mappings().first()
    if not p or p["voided_at"]:
        return "no payment"
    inv = bl.invoice(db, p["invoice_id"])
    c = (inv or {}).get("customer_row")
    if not inv or not c or not c.get("is_active") or not (c.get("email") or "").strip():
        return "no customer email"
    key = f"receipt:payment:{pid}"
    if not mark_once(db, key, "payment_receipt", customer_id=c["id"]):
        return "already sent"
    from app.loft import paylink
    method = "Card (online)" if p["method"] == "online" else dict(bl.PAY_METHODS).get(p["method"], p["method"])
    ctx = {"first": first_name(c["name"]), "number": inv["invoice_number"], "paid_cents": p["amount_cents"], "method": method,
           "received_on": p["received_on"], "balance_cents": inv["balance_cents"],
           "pdf_url": (paylink.pay_url(inv) + "/pdf") if inv.get("pay_token") else f"{SITE}/account"}
    ok, lid = send(db, "payment_receipt", to=c["email"], ctx=ctx, customer_id=c["id"], detail={"invoice": inv["invoice_number"], "payment": pid})
    if not ok:
        unclaim(db, key)
    return "sent" if ok else "send failed"


def on_payment(pid: int) -> None:
    _bg(receipt_now, pid)


# ------------------------------------------------------------------ account emails
def invite(db: Session, cid: int, by: str) -> str:
    """Staff "Invite to My Loft": make (or link) the customer's website login and email a set-password link."""
    import secrets as _s
    from sqlalchemy import select
    from app import forgeid
    from app.hhio import intake as ik
    from app.loft import service as sv
    from app.models import User
    from app.security import hash_password
    from app.storefront_models import CustomerProfile
    c = sv.customer(db, cid)
    if not c:
        raise ValueError("Customer not found")
    email = (c.get("email") or "").strip().lower()
    if not email or not re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+", email):
        raise ValueError("Add this customer's email first")
    if not c["is_active"]:
        raise ValueError("This customer is inactive. Reactivate them first.")
    user = db.scalar(select(User).where(User.email == email))
    existing = bool(user)
    if user and c.get("portal_user_id") and str(c["portal_user_id"]) != str(user.id):
        raise ValueError("This customer is linked to a different website login")
    if not user:
        shared = False
        try:
            shared = forgeid.email_in_use(email)
        except Exception:  # noqa: BLE001
            logger.warning("invite: shared sign-in lookup failed for customer %s", cid)
        user = User(email=email, hashed_password=hash_password(_s.token_urlsafe(32)), full_name=c["name"], role="customer")
        db.add(user)
        db.flush()
        db.add(CustomerProfile(user_id=user.id, phone=c.get("phone") or None, address={}, measurements={}))
        (forgeid.user_created_or_linked if shared else forgeid.user_created)(user)
        existing = shared
    other = db.execute(text("SELECT id FROM loft.customers WHERE portal_user_id = :u AND id <> :c"), {"u": str(user.id), "c": cid}).scalar()
    if other:
        raise ValueError(f"That login is already linked to customer C-{other:04d}")
    db.execute(text("UPDATE loft.customers SET portal_user_id = :u, portal_status = 'linked', updated_at = now() WHERE id = :id"),
               {"u": str(user.id), "id": cid})
    token = ik._new_token(db, user, ik.WELCOME_HOURS)
    db.commit()
    ok, _ = send(db, "account_invite", to=email, customer_id=cid, by=by,
                 ctx={"first": first_name(c["name"]), "email": email, "token": token, "days": ik.WELCOME_HOURS // 24, "existing_login": existing})
    if not ok:
        raise ValueError("The login is ready, but the email didn't go out. Try again in a minute.")
    return email
