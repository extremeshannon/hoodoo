"""Account emails that carry a link: password reset, staff-made account set-up, and "your password was changed".

The wording and layout are templates (app/templates/email/store/); see app/store_mail/registry.py.
"""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from fastapi import BackgroundTasks

from app.config import Settings
from app.store_mail import send as sm


def _first(name: str | None) -> str:
    return (name or "").strip().split(" ")[0]


def send_password_reset_email(to_email: str, reset_link: str, settings: Settings, name: str = "") -> bool:
    """Return True if the email went to the account's own address (False: not sent, or test mode sent it to the
    store mailbox instead). The caller logs the link for local development when nothing could be sent."""
    status = sm.deliver("password_reset", to_email, {"name": _first(name), "link": reset_link, "hours": settings.password_reset_token_hours},
                        ref="reset")
    return status == "sent"


def send_account_setup_email(to_email: str, link: str, hours: int, name: str = "") -> str:
    """Staff made (or linked) a customer login in Forge: welcome + set-your-password link. Returns the send status."""
    return sm.deliver("account_setup", to_email, {"name": _first(name), "email": to_email, "link": link, "hours": hours}, ref="setup")


def queue_password_changed(bg: BackgroundTasks | None, user, how: str = "") -> None:
    """Tell the account owner their password changed (always on: it's a security notice)."""
    if not getattr(user, "email", None):
        return
    when = datetime.now(UTC).astimezone(ZoneInfo("America/Anchorage")).strftime("%b %-d, %Y %-I:%M %p %Z")
    sm.queue(bg, "password_changed", user.email, {"name": _first(user.full_name), "when": when, "how": how,
                                                   "link": f"{sm.site_url()}/forgot-password"}, ref=f"user:{user.id}")
