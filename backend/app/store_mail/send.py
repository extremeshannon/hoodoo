"""Sending Hoodoo AK store emails: settings, on/off switches, test mode, the mailbox, and the send log.

Mailbox: when the store's own SMTP settings (SMTP_HOST ...) are set, those are used. Otherwise mail goes out
through the Here's Hopin It Opens Bluehost mailbox (same password file as app/hhio/mail.py), with the sender
name "Hoodoo AK".

Test mode (the default): every email, customer or staff, goes to the mailbox itself instead of the real address,
with "[TEST to <address>]" in the subject. Nothing reaches a real customer until an admin switches the store
emails to Live in Forge (Orders > Store Emails).

Settings live in store_settings key "store_emails":
  {"mode": "test"|"live", "switches": {key: true|false}, "cart_first_hours": 2, "cart_second_hours": 24,
   "staff_to": "...", "reply_to": "..."}
"""
from __future__ import annotations

import logging
import os
import smtplib
import ssl
import threading
import time
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import formataddr, make_msgid, parseaddr
from pathlib import Path
from typing import Any

from fastapi import BackgroundTasks

from app.config import get_settings
from app.store_mail.registry import BY_KEY

logger = logging.getLogger("hoodoo.store_mail")

SETTINGS_KEY = "store_emails"
FROM_NAME = "Hoodoo AK"
DEFAULT_SITE = "https://www.hoodooak.com"
DEFAULTS: dict[str, Any] = {"mode": "test", "switches": {}, "cart_first_hours": 2, "cart_second_hours": 24, "staff_to": "", "reply_to": ""}


# ---------------------------------------------------------------- mailbox


def _hhio_box() -> dict[str, Any]:
    pw_file = Path(os.getenv("HHIO_SMTP_PASSWORD_FILE", "/run/secrets/hhio/smtp_password"))
    try:
        pw = pw_file.read_text(encoding="utf-8").strip("\r\n")
    except OSError:
        pw = ""
    user = os.getenv("HHIO_SMTP_USER", "shannon@heres-hopin-it-opens.com")
    return {"kind": "hhio", "host": os.getenv("HHIO_SMTP_HOST", "mail.heres-hopin-it-opens.com"),
            "port": int(os.getenv("HHIO_SMTP_PORT", "465")), "ssl": True, "tls": False,
            "user": user, "password": pw, "from": user, "ok": bool(pw)}


def mailbox() -> dict[str, Any]:
    """Which mailbox sends store email. ok=False means no mailbox is set up (nothing is sent)."""
    s = get_settings()
    if (s.smtp_host or "").strip() and (s.smtp_from or s.smtp_user or "").strip():
        addr = parseaddr((s.smtp_from or s.smtp_user or "").strip())[1] or (s.smtp_user or "")
        return {"kind": "store", "host": s.smtp_host, "port": s.smtp_port, "ssl": bool(s.smtp_use_ssl), "tls": bool(s.smtp_use_tls),
                "user": s.smtp_user or "", "password": s.smtp_password or "", "from": addr, "ok": True}
    return _hhio_box()


def mail_ready() -> bool:
    return bool(mailbox()["ok"])


def test_mailbox() -> str:
    """Where test-mode email and Forge test sends go: the sending mailbox itself."""
    return mailbox()["from"] or "shannon@heres-hopin-it-opens.com"


def site_url() -> str:
    s = get_settings()
    for u in (s.store_base_url, s.public_base_url):
        u = (u or "").strip().rstrip("/")
        if u and "localhost" not in u and "127.0.0.1" not in u:
            return u
    return DEFAULT_SITE


def forge_url() -> str:
    return site_url().replace("://www.", "://forge.")


# ---------------------------------------------------------------- settings


def load_settings(db=None) -> dict[str, Any]:
    from app.database import SessionLocal
    from app.storefront_models import StoreSetting

    own = db is None
    db = db or SessionLocal()
    try:
        row = db.get(StoreSetting, SETTINGS_KEY)
        out = dict(DEFAULTS)
        if row is not None and isinstance(row.value, dict):
            out.update({k: v for k, v in row.value.items() if k in DEFAULTS})
        return out
    except Exception:  # table missing on an old copy: behave as defaults (test mode)
        logger.exception("store email settings unreadable")
        return dict(DEFAULTS)
    finally:
        if own:
            db.close()


def save_settings(db, values: dict[str, Any], user_id=None) -> dict[str, Any]:
    from app.storefront_models import StoreSetting

    cur = load_settings(db)
    cur.update({k: v for k, v in values.items() if k in DEFAULTS})
    row = db.get(StoreSetting, SETTINGS_KEY)
    if row is None:
        db.add(StoreSetting(key=SETTINGS_KEY, value=cur, updated_by=user_id))
    else:
        row.value = cur
        row.updated_by = user_id
    db.commit()
    return cur


def is_on(cfg: dict[str, Any], key: str) -> bool:
    """Security and sign-up emails can't be turned off. Others follow their switch, or their default."""
    e = BY_KEY.get(key)
    if e is None or not e.can_turn_off:
        return True
    sw = cfg.get("switches") or {}
    return bool(sw[key]) if key in sw else e.default_on


def staff_address(cfg: dict[str, Any]) -> str:
    return (cfg.get("staff_to") or "").strip() or (get_settings().store_notify_email or "").strip() or test_mailbox()


# ---------------------------------------------------------------- send


def _clean_addr(a: str | None) -> str:
    a = " ".join((a or "").split())[:254]
    if not a or "@" not in a or any(ch in a for ch in " ,<>;:\"\r\n"):
        return ""
    return a


_SEND_LOCK = threading.Lock()
RETRY_WAITS = (4, 20, 60)  # seconds; Bluehost refuses connections when several arrive at once


def _smtp_once(box: dict[str, Any], msg: EmailMessage) -> None:
    if box["ssl"]:
        with smtplib.SMTP_SSL(box["host"], box["port"], timeout=30, context=ssl.create_default_context()) as smtp:
            if box["user"]:
                smtp.login(box["user"], box["password"])
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(box["host"], box["port"], timeout=30) as smtp:
            if box["tls"]:
                smtp.starttls(context=ssl.create_default_context())
            if box["user"]:
                smtp.login(box["user"], box["password"])
            smtp.send_message(msg)


def _smtp_send(box: dict[str, Any], msg: EmailMessage) -> None:
    """One message at a time per process, retrying when the server refuses or drops the connection.
    Login and address errors are not retried."""
    with _SEND_LOCK:
        for i, wait in enumerate((0,) + RETRY_WAITS):
            if wait:
                time.sleep(wait)
            try:
                _smtp_once(box, msg)
                return
            except (smtplib.SMTPAuthenticationError, smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused):
                raise
            except (OSError, smtplib.SMTPServerDisconnected, smtplib.SMTPConnectError) as e:
                if i == len(RETRY_WAITS):
                    raise
                logger.info("smtp busy (%s), retrying in %ss", e, RETRY_WAITS[i])


def _log(key: str, to: str, sent_to: str, subject: str, status: str, mode: str, ref: str | None, error: str | None = None) -> None:
    from app.database import SessionLocal
    from app.store_mail.models import StoreEmailLog

    db = SessionLocal()
    try:
        db.add(StoreEmailLog(email_key=key[:40], to_addr=(to or "")[:320] or None, sent_to=(sent_to or "")[:320] or None,
                             subject=(subject or "")[:250], status=status, mode=mode, ref=(str(ref) if ref else None),
                             error=(error or None) and error[:2000]))
        db.commit()
    except Exception:
        logger.exception("store email log write failed")
        db.rollback()
    finally:
        db.close()


def deliver(key: str, to: str, ctx: dict[str, Any] | None = None, *, ref: str | None = None, reply_to: str | None = None,
            force_to: str | None = None, cfg: dict[str, Any] | None = None) -> str:
    """Render and send one store email now. Returns the log status:
    sent | test (sent to the test mailbox) | off | no_mail | failed | bad_address.
    force_to sends to that address no matter the mode (Forge "Send test", always the mailbox)."""
    from app.store_mail.render import render

    cfg = cfg or load_settings()
    mode = "test" if cfg.get("mode") != "live" else "live"
    to = _clean_addr(to)
    subject, text, html_body = render(key, ctx or {})
    if force_to is None and not is_on(cfg, key):
        _log(key, to, "", subject, "off", mode, ref)
        return "off"
    box = mailbox()
    if not box["ok"]:
        _log(key, to, "", subject, "no_mail", mode, ref, "No mailbox is set up on the server")
        logger.info("store email not sent (no mailbox): %s -> %s", key, to)
        return "no_mail"
    if force_to:
        dest, status, subj = _clean_addr(force_to), "test", f"[TEST] {subject}"
    elif mode != "live":
        dest, status, subj = test_mailbox(), "test", f"[TEST to {to or 'nobody'}] {subject}"
    else:
        dest, status, subj = to, "sent", subject
    if not dest:
        _log(key, to, "", subject, "bad_address", mode, ref)
        return "bad_address"
    msg = EmailMessage()
    msg["Subject"] = " ".join(subj.split())[:240]
    msg["From"] = formataddr((FROM_NAME, box["from"]))
    msg["To"] = dest
    rt = _clean_addr(reply_to) or _clean_addr(cfg.get("reply_to")) or ""
    if rt and rt.lower() != box["from"].lower():
        msg["Reply-To"] = rt
    msg["Message-ID"] = make_msgid(domain=(box["from"].split("@")[-1] or "hoodooak.com"))
    msg["X-Hoodoo-Email"] = key
    msg.set_content(text)
    msg.add_alternative(html_body, subtype="html")
    try:
        _smtp_send(box, msg)
    except (OSError, ValueError, smtplib.SMTPException) as e:
        logger.warning("store email failed: %s -> %s: %s", key, dest, e)
        _log(key, to, dest, subject, "failed", mode, ref, str(e))
        return "failed"
    _log(key, to, dest, subject, status, mode, ref)
    logger.info("store email %s: %s -> %s", status, key, dest)
    return status


def queue(bg: BackgroundTasks | None, key: str, to: str, ctx: dict[str, Any], **kw) -> bool:
    """Send after the response (or right now without background tasks). Returns True when a mailbox is set up."""
    if bg is None:
        deliver(key, to, ctx, **kw)
    else:
        bg.add_task(deliver, key, to, ctx, **kw)
    return mail_ready()


def now() -> datetime:
    return datetime.now(UTC)
