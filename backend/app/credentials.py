"""Login generation shared by bearer tokens, session cookies, and reset links."""

from __future__ import annotations

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models import PasswordResetToken, User


def presented_version(value: object) -> int:
    """Tokens and cookies issued before credential versions existed count as generation 0."""
    if value is None:
        return 0
    try:
        return int(value)
    except (TypeError, ValueError):
        return -1


def credentials_current(user: User, presented: object) -> bool:
    return presented_version(presented) == int(user.credential_version or 0)


def revoke_credentials(db: Session, user: User) -> None:
    """Invalidate bearer tokens, session cookies, and unused password-reset links."""
    user.credential_version = int(user.credential_version or 0) + 1
    db.execute(
        delete(PasswordResetToken).where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
    )
