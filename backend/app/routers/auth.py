from __future__ import annotations

import logging
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user
from app.models import PasswordResetToken, User
from app.password_reset_mail import send_password_reset_email
from app.schemas import (
    USERNAME_RE,
    ForgotPasswordIn,
    ForgotPasswordOut,
    ResetPasswordIn,
    ResetPasswordOut,
    Token,
    UserOut,
    UserRegister,
)
from pydantic import BaseModel, Field

from app import forgeid
from app.security import create_access_token, hash_password, hash_reset_token

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=Token)
def register(body: UserRegister, db: Session = Depends(get_db)):
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Public signup is closed while the shop is in progress. Contact the shop for access.",
    )
    email = body.email.lower().strip()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered")
    uname = (body.username or "").strip().lower() or None
    if uname:
        if not USERNAME_RE.fullmatch(uname):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Username must be 3–32 characters (letters, digits, . _ -)",
            )
        if db.scalar(select(User).where(User.username == uname)):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username already taken")
    user = User(
        email=email,
        username=uname,
        hashed_password=hash_password(body.password),
        full_name=body.full_name,
        role="customer",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return Token(access_token=create_access_token(user.id, {"role": user.role, "cv": user.credential_version}))


@router.post("/token", response_model=Token)
def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    request: Request,
    db: Session = Depends(get_db),
):
    """OAuth2 password flow: `username` = email address or username handle, `password` = password."""
    login_id = (form_data.username or "").strip().lower()
    if not login_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    res = forgeid.authenticate(db, login_id, form_data.password, request.client.host if request.client else None)
    if res.mfa_token:
        # Shared account with a two-step code: the client posts the code to /api/auth/token/mfa.
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail={"mfa_required": True, "mfa_token": res.mfa_token,
                            "message": "Enter the 6-digit code from your authenticator app."})
    if res.user is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE if res.error == "unavailable" else status.HTTP_401_UNAUTHORIZED,
            detail=forgeid.error_text(res.error),
            headers={"WWW-Authenticate": "Bearer"},
        )
    return _issue(request, res.user)


class MfaTokenIn(BaseModel):
    mfa_token: str = Field(min_length=10, max_length=200)
    code: str = Field(min_length=6, max_length=10)


@router.post("/token/mfa", response_model=Token)
def login_mfa(body: MfaTokenIn, request: Request, db: Session = Depends(get_db)):
    """Second step of a sign-in with a two-step code (shared accounts only)."""
    res = forgeid.finish_mfa(db, body.mfa_token, body.code)
    if res.user is None:
        detail = "That code didn't work. Sign in again." if res.error == "expired" else (
            "That code didn't match. Try the newest one." if res.error == "invalid" else forgeid.error_text(res.error))
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)
    return _issue(request, res.user)


def _issue(request: Request, user: User) -> Token:
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is inactive. Ask an admin to reactivate it.")
    request.session["uid"] = str(user.id)
    request.session["role"] = user.role
    request.session["cv"] = user.credential_version
    if not request.session.get("csrf"):
        request.session["csrf"] = secrets.token_urlsafe(24)
    return Token(access_token=create_access_token(user.id, {"role": user.role, "cv": user.credential_version}))


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


def _send_reset(email: str, name: str, link: str, settings) -> None:
    if send_password_reset_email(email, link, settings, name):
        logger.info("Password reset email sent to %s", email)
    else:
        logger.warning("Password reset for %s was not emailed to the account (no mailbox, or store emails in test mode)", email)


_GENERIC_FORGOT_MSG = "If an account exists for that email, you'll receive reset instructions shortly."


@router.post("/forgot-password", response_model=ForgotPasswordOut)
def forgot_password(body: ForgotPasswordIn, background: BackgroundTasks, db: Session = Depends(get_db)):
    """
    Creates a one-time reset token. Response is always the same whether the email exists
    (avoid account enumeration). With SMTP configured, sends mail; otherwise logs the link (dev).
    """
    settings = get_settings()
    email = body.email.lower().strip()
    user = db.scalar(select(User).where(User.email == email, User.is_active.is_(True)).with_for_update())

    if user:
        db.execute(
            delete(PasswordResetToken).where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.used_at.is_(None),
            )
        )
        raw = secrets.token_urlsafe(32)
        token_hash = hash_reset_token(raw)
        expires = datetime.now(UTC) + timedelta(hours=settings.password_reset_token_hours)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_sha256=token_hash,
                expires_at=expires,
            )
        )
        db.commit()

        from app.mailer import base_url

        link = f"{base_url()}/reset-password?token={raw}"
        # Sent after the response, so the reply takes the same time whether or not the account exists.
        background.add_task(_send_reset, user.email, user.full_name or "", link, settings)

    return ForgotPasswordOut(message=_GENERIC_FORGOT_MSG)


@router.post("/reset-password", response_model=ResetPasswordOut)
def reset_password(body: ResetPasswordIn, background: BackgroundTasks, db: Session = Depends(get_db)):
    """Exchange a valid token from the email (or dev log) for a new password."""
    now = datetime.now(UTC)
    th = hash_reset_token(body.token.strip())
    user_id = db.scalar(select(PasswordResetToken.user_id).where(PasswordResetToken.token_sha256 == th))
    user = db.get(User, user_id, with_for_update=True) if user_id else None
    row = db.scalar(
        select(PasswordResetToken).where(
            PasswordResetToken.token_sha256 == th,
            PasswordResetToken.used_at.is_(None),
        )
    )
    if not user or not user.is_active or not row or row.expires_at < now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset link. Request a new one from Forgot password.",
        )
    user.hashed_password = hash_password(body.password)
    user.credential_version += 1
    row.used_at = now
    forgeid.password_set(user)
    db.commit()
    from app.password_reset_mail import queue_password_changed

    queue_password_changed(background, user, "with a reset link")
    return ResetPasswordOut(message="Your password was updated. You can sign in now.")
