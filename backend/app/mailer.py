"""Outgoing email for the storefront and accounts (SMTP, e.g. Bluehost).

Set in the server secrets (never in git):
  SMTP_HOST=mail.hoodooak.com  SMTP_PORT=465  SMTP_USE_SSL=true
  SMTP_USER=shannon@hoodooak.com  SMTP_PASSWORD=...  SMTP_FROM="Hoodoo AK <shannon@hoodooak.com>"
  STORE_NOTIFY_EMAIL=shannon@hoodooak.com  STORE_BASE_URL=https://www.hoodooak.com

When SMTP_HOST is empty, store email goes out through the Here's Hopin It Opens Bluehost mailbox as "Hoodoo AK"
(app/store_mail/send.py). With no mailbox at all nothing is sent and every caller is told so.
Store emails are templates now (app/store_mail); send_mail below is kept for any older caller.
Sending runs after the response (FastAPI background tasks) so a slow mail server never slows checkout.
"""

from __future__ import annotations

import html
import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import make_msgid

from app.config import get_settings

logger = logging.getLogger("hoodoo.mail")


def mail_enabled() -> bool:
    from app.store_mail.send import mail_ready

    return mail_ready()


def base_url() -> str:
    """The public store address for links in emails (never the container's localhost address)."""
    from app.store_mail.send import site_url

    return site_url()


def notify_address() -> str:
    return (get_settings().store_notify_email or "").strip()


def _wrap(title: str, body_html: str) -> str:
    return (
        '<!doctype html><html><body style="margin:0;background:#090C0F;font-family:Arial,Helvetica,sans-serif;color:#e8eef4">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#090C0F"><tr><td align="center" style="padding:24px 12px">'
        '<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="max-width:600px;background:#151C22;border:1px solid #22303c;border-radius:10px">'
        '<tr><td style="padding:22px 26px;border-bottom:3px solid #32B0D5"><b style="font-size:22px;letter-spacing:.04em;color:#fff">HOODOO <span style="color:#32B0D5">AK</span></b></td></tr>'
        f'<tr><td style="padding:24px 26px;font-size:15px;line-height:1.55"><h1 style="margin:0 0 12px;font-size:20px;color:#fff">{html.escape(title)}</h1>{body_html}</td></tr>'
        '<tr><td style="padding:16px 26px;border-top:1px solid #22303c;font-size:12px;color:#9fb0c3">Hoodoo Alaska · 7362 W Parks Hwy PMB 213, Wasilla, AK 99623 · 907.202.5634</td></tr>'
        "</table></td></tr></table></body></html>"
    )


def send_mail(to: str, subject: str, text: str, html_body: str | None = None, reply_to: str | None = None) -> bool:
    """Send one ad-hoc message through the store mailbox (test mode sends it to the mailbox). True when accepted."""
    from email.message import EmailMessage
    from email.utils import formataddr

    from app.store_mail import send as sm

    box = sm.mailbox()
    if not box["ok"] or not to:
        logger.info("mail not sent (no mailbox): %s -> %s", subject, to)
        return False
    cfg = sm.load_settings()
    dest = to if cfg.get("mode") == "live" else sm.test_mailbox()
    msg = EmailMessage()
    msg["Subject"] = subject if dest == to else f"[TEST to {to}] {subject}"
    msg["From"] = formataddr((sm.FROM_NAME, box["from"]))
    msg["To"] = dest
    msg["Message-ID"] = make_msgid(domain=box["from"].split("@")[-1])
    if reply_to:
        msg["Reply-To"] = reply_to
    msg.set_content(text)
    if html_body:
        msg.add_alternative(_wrap(subject, html_body), subtype="html")
    try:
        sm._smtp_send(box, msg)
    except (OSError, ValueError, smtplib.SMTPException) as e:
        logger.error("mail failed: %s -> %s: %s", subject, dest, e)
        sm._log("other", to, dest, subject, "failed", cfg.get("mode"), None, str(e))
        return False
    sm._log("other", to, dest, subject, "sent" if dest == to else "test", cfg.get("mode"), None)
    return True


def esc(v) -> str:
    return html.escape(str(v if v is not None else ""))


def button(href: str, label: str) -> str:
    return (f'<p style="margin:18px 0"><a href="{esc(href)}" style="background:#32B0D5;color:#090C0F;text-decoration:none;'
            f'font-weight:bold;padding:11px 18px;border-radius:6px;display:inline-block">{esc(label)}</a></p>')
