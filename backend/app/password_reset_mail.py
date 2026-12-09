"""Password reset email (sent through app.mailer)."""

from __future__ import annotations

from app.config import Settings
from app.mailer import button, send_mail


def send_password_reset_email(to_email: str, reset_link: str, settings: Settings) -> bool:
    """Return True if an email was sent. Without SMTP the caller logs the link for local development."""
    hours = settings.password_reset_token_hours
    text = (f"Use this link to choose a new Hoodoo AK password (expires in {hours} hours):\n\n{reset_link}\n\n"
            "If you didn't ask for this, you can ignore this email.")
    body = (f"<p>Use the button below to choose a new password. The link expires in {hours} hours.</p>"
            + button(reset_link, "Choose a new password")
            + "<p style=\"color:#9fb0c3\">If you didn't ask for this, you can ignore this email.</p>")
    return send_mail(to_email, "Reset your Hoodoo AK password", text, body)
