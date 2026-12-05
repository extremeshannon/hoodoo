from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.security import decode_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/token", auto_error=False)


def session_user(db: Session, session: dict) -> User | None:
    try:
        user_id = UUID(str(session.get("uid")))
    except (ValueError, TypeError):
        return None
    user = db.get(User, user_id)
    if user is None or not user.is_active or session.get("cv", 0) != user.credential_version:
        return None
    return user


def get_current_user_optional(
    db: Annotated[Session, Depends(get_db)],
    token: Annotated[str | None, Depends(oauth2_scheme)],
) -> User | None:
    if not token:
        return None
    payload = decode_token(token)
    if not payload or "sub" not in payload:
        return None
    try:
        uid = UUID(payload["sub"])
    except (ValueError, TypeError):
        return None
    user = db.get(User, uid)
    if not user or not user.is_active or payload.get("cv", 0) != user.credential_version:
        return None
    return user


def user_from_bearer_or_session(db: Session, token: str | None, session: dict) -> User | None:
    """Bearer wins when it is present. A browser download sends only the staff session cookie."""
    if token:
        payload = decode_token(token)
        if not payload or "sub" not in payload:
            return None
        try:
            uid = UUID(payload["sub"])
        except (ValueError, TypeError):
            return None
        user = db.get(User, uid)
        if not user or not user.is_active or payload.get("cv", 0) != user.credential_version:
            return None
        return user
    return session_user(db, session)


def get_current_user(
    user: Annotated[User | None, Depends(get_current_user_optional)],
) -> User:
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_staff(user: Annotated[User, Depends(get_current_user)]) -> User:
    if user.role not in ("staff", "admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff access required")
    return user


def require_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
    return user
