"""Outgoing email for the storefront and accounts (SMTP, e.g. Bluehost).

Set in the server secrets (never in git):
  SMTP_HOST=mail.hoodooak.com  SMTP_PORT=465  SMTP_USE_SSL=true
  SMTP_USER=shannon@hoodooak.com  SMTP_PASSWORD=...  SMTP_FROM="Hoodoo AK <shannon@hoodooak.com>"
  STORE_NOTIFY_EMAIL=shannon@hoodooak.com  STORE_BASE_URL=https://www.hoodooak.com

When SMTP_HOST is empty nothing is sent and every caller is told so; pages never claim an email went out.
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
    s = get_settings()
    return bool((s.smtp_host or "").strip() and (s.smtp_from or s.smtp_user or "").strip())


def base_url() -> str:
    s = get_settings()
    return (s.store_base_url or s.public_base_url or "").rstrip("/")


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
    """Send one message. Returns True when the server accepted it."""
    s = get_settings()
    if not mail_enabled() or not to:
        logger.info("mail not sent (SMTP not configured): %s -> %s", subject, to)
        return False
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = (s.smtp_from or s.smtp_user or "").strip()
    msg["To"] = to
    msg["Message-ID"] = make_msgid(domain="hoodooak.com")
    if reply_to:
        msg["Reply-To"] = reply_to
    msg.set_content(text)
    if html_body:
        msg.add_alternative(_wrap(subject, html_body), subtype="html")
    try:
        if s.smtp_use_ssl:
            with smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=30, context=ssl.create_default_context()) as smtp:
                if s.smtp_user:
                    smtp.login(s.smtp_user, s.smtp_password or "")
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=30) as smtp:
                if s.smtp_use_tls:
                    smtp.starttls(context=ssl.create_default_context())
                if s.smtp_user:
                    smtp.login(s.smtp_user, s.smtp_password or "")
                smtp.send_message(msg)
    except (OSError, smtplib.SMTPException) as e:
        logger.error("mail failed: %s -> %s: %s", subject, to, e)
        return False
    logger.info("mail sent: %s -> %s", subject, to)
    return True


def esc(v) -> str:
    return html.escape(str(v if v is not None else ""))


def button(href: str, label: str) -> str:
    return (f'<p style="margin:18px 0"><a href="{esc(href)}" style="background:#32B0D5;color:#090C0F;text-decoration:none;'
            f'font-weight:bold;padding:11px 18px;border-radius:6px;display:inline-block">{esc(label)}</a></p>')
