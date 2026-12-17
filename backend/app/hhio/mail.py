"""Email alerts for the Here's Hopin It Opens website, sent from the loft's own Bluehost mailbox.

Kept apart from the HoodooAK store mailer (app/mailer.py) so turning these on never changes store email.
The mailbox password is never in git or env files: it is read from a file only the server can see,
mounted into the container at HHIO_SMTP_PASSWORD_FILE (default /run/secrets/hhio/smtp_password).
No password file -> nothing is sent, and the website still saves everything to the Loft > Website Inbox.
"""
from __future__ import annotations

import html
import logging
import os
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from pathlib import Path

logger = logging.getLogger("hoodoo.hhio.mail")

MAILBOX = "shannon@heres-hopin-it-opens.com"


def _cfg() -> dict:
    pw_file = Path(os.getenv("HHIO_SMTP_PASSWORD_FILE", "/run/secrets/hhio/smtp_password"))
    try:
        pw = pw_file.read_text(encoding="utf-8").strip("\r\n")
    except OSError:
        pw = ""
    return {
        "host": os.getenv("HHIO_SMTP_HOST", "mail.heres-hopin-it-opens.com"),
        "port": int(os.getenv("HHIO_SMTP_PORT", "465")),
        "user": os.getenv("HHIO_SMTP_USER", MAILBOX),
        "password": pw,
        "to": os.getenv("HHIO_NOTIFY_EMAIL", MAILBOX),
    }


def enabled() -> bool:
    return bool(_cfg()["password"])


def alert_html(subject: str, rows: list[tuple[str, str]], link: str | None = None, link_label: str = "Open the Website Inbox", *,
               brand: str = "Here's Hopin It Opens · website", accent: str = "#49B3D8") -> str:
    """The plain table look of a loft alert (also used for the alert previews on Loft > Customer Emails)."""
    cells = "".join(
        f'<tr><td style="padding:6px 12px 6px 0;color:#526675;vertical-align:top;white-space:nowrap">{html.escape(k)}</td>'
        f'<td style="padding:6px 0;white-space:pre-wrap">{html.escape(v)}</td></tr>' for k, v in rows if v)
    return (
        '<div style="font-family:Arial,Helvetica,sans-serif;color:#14232D;max-width:620px">'
        f'<div style="border-bottom:3px solid {accent};padding:12px 0;font-weight:bold;font-size:18px">{html.escape(brand)}</div>'
        f'<h2 style="font-size:18px;margin:16px 0 8px">{html.escape(subject)}</h2><table style="border-collapse:collapse;font-size:15px">{cells}</table>'
        + (f'<p style="margin:20px 0"><a href="{html.escape(link)}" style="background:{accent};color:#fff;text-decoration:none;'
           f'padding:10px 16px;border-radius:6px;font-weight:bold">{html.escape(link_label)}</a></p>' if link else "")
        + "</div>")


def send_alert(subject: str, rows: list[tuple[str, str]], reply_to: str | None = None, link: str | None = None, *,
               brand: str = "Here's Hopin It Opens · website", from_name: str = "HHIO Website", to: str | None = None,
               accent: str = "#49B3D8", link_label: str = "Open the Website Inbox") -> bool:
    """Send one alert to the loft mailbox (or `to`). Returns True when Bluehost accepted it.
    Get Out Aviation's website uses this too, with its own brand line and sender name."""
    c = _cfg()
    subject = " ".join(subject.split())[:200]  # visitor text: no line breaks in mail headers
    reply_to = " ".join((reply_to or "").split())[:254] or None
    if reply_to and ("@" not in reply_to or any(ch in reply_to for ch in " ,<>;:\"")):
        reply_to = None
    if not c["password"]:
        logger.info("hhio alert not sent (no mailbox password on the server): %s", subject)
        return False
    text = "\n".join(f"{k}: {v}" for k, v in rows if v) + (f"\n\n{link_label}: {link}" if link else "")
    body = alert_html(subject, rows, link, link_label, brand=brand, accent=accent)
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((from_name, c["user"]))
    msg["To"] = to or c["to"]
    msg["Message-ID"] = make_msgid(domain="heres-hopin-it-opens.com")
    if reply_to:
        msg["Reply-To"] = reply_to
    msg.set_content(text)
    msg.add_alternative(body, subtype="html")
    try:
        with smtplib.SMTP_SSL(c["host"], c["port"], timeout=30, context=ssl.create_default_context()) as smtp:
            smtp.login(c["user"], c["password"])
            smtp.send_message(msg)
        return True
    except (OSError, ValueError, smtplib.SMTPException) as e:
        logger.warning("hhio alert failed: %s: %s", subject, e)
        return False


def send_document(*, to: str, subject: str, html_body: str, text_body: str, attachment: bytes | None = None,
                  filename: str = "document.pdf", bcc_loft: bool = True,
                  from_name: str = "Here's Hopin It Opens", headers: dict | None = None) -> bool:
    """Send a customer document (an invoice) from the loft mailbox, PDF attached. A copy goes to the loft (Bcc)."""
    c = _cfg()
    to = " ".join((to or "").split())[:254]
    if not to or "@" not in to or any(ch in to for ch in " ,<>;:\""):
        return False
    if not c["password"]:
        logger.info("hhio document not sent (no mailbox password on the server): %s", subject)
        return False
    msg = EmailMessage()
    msg["Subject"] = " ".join(subject.split())[:200]
    msg["From"] = formataddr((from_name, c["user"]))
    msg["To"] = to
    msg["Reply-To"] = c["user"]
    if bcc_loft and c["to"].lower() != to.lower():
        msg["Bcc"] = c["to"]
    msg["Message-ID"] = make_msgid(domain="heres-hopin-it-opens.com")
    for k, v in (headers or {}).items():
        msg[k] = " ".join(str(v).split())
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")
    if attachment:
        msg.add_attachment(attachment, maintype="application", subtype="pdf", filename=filename)
    try:
        with smtplib.SMTP_SSL(c["host"], c["port"], timeout=30, context=ssl.create_default_context()) as smtp:
            smtp.login(c["user"], c["password"])
            smtp.send_message(msg)
        return True
    except (OSError, ValueError, smtplib.SMTPException) as e:
        logger.warning("hhio document failed: %s: %s", subject, e)
        return False
