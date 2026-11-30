"""Load Dropbox connections. Refresh tokens stay encrypted and out of API payloads."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.mfg.dropbox_api import DropboxClient, authorize_url, exchange_code
from app.mfg.models import MfgOauthState, MfgProviderConnection, MfgProviderRoot, MfgStoragePolicy
from app.mfg.secrets import SecretError, decrypt_token, encrypt_token, redact

_transport = None


def set_transport(transport) -> None:
    global _transport
    _transport = transport


def callback_url(purpose: str, settings: Settings | None = None) -> str:
    current = settings or get_settings()
    base = (current.mfg_dropbox_redirect_base or "https://www.hoodooak.com").rstrip("/")
    slug = "backups" if purpose == "backup" else purpose
    return f"{base}/api/mfg/dropbox/{slug}/callback"


def app_credentials(purpose: str, settings: Settings | None = None) -> tuple[str, str]:
    current = settings or get_settings()
    if purpose == "backup":
        return current.mfg_backup_dropbox_app_key.strip(), current.mfg_backup_dropbox_app_secret.strip()
    if purpose == "manufacturing":
        return current.mfg_dropbox_app_key.strip(), current.mfg_dropbox_app_secret.strip()
    raise SecretError("Unknown Dropbox application")


def connection_for(db: Session, purpose: str) -> MfgProviderConnection:
    row = db.scalar(select(MfgProviderConnection).where(MfgProviderConnection.purpose == purpose))
    if row is None:
        row = MfgProviderConnection(purpose=purpose, provider="dropbox", status="disconnected")
        db.add(row)
        db.flush()
    return row


def roots_for(db: Session, purpose: str = "manufacturing") -> list[str]:
    row = db.scalar(select(MfgProviderConnection).where(MfgProviderConnection.purpose == purpose))
    if row is None:
        return []
    return [item.dropbox_path for item in db.scalars(select(MfgProviderRoot).where(MfgProviderRoot.connection_id == row.id)).all()]


def client_for(db: Session, purpose: str, *, unrestricted: bool = False) -> DropboxClient:
    key, secret = app_credentials(purpose)
    if not key or not secret:
        raise SecretError("The Dropbox application is not configured")
    row = connection_for(db, purpose)
    if not row.refresh_token or not row.token_nonce or row.status != "connected":
        raise SecretError("Dropbox is not connected")
    token = decrypt_token(row.token_nonce, row.refresh_token)

    def _store(new_token: str) -> None:
        nonce, ciphertext = encrypt_token(new_token)
        row.token_nonce = nonce
        row.refresh_token = ciphertext
        db.commit()

    roots = None
    if purpose == "manufacturing" and not unrestricted:
        found = roots_for(db, purpose)
        roots = found or None
    return DropboxClient(
        key,
        secret,
        token,
        transport=_transport,
        allowed_roots=roots,
        on_token=_store,
    )


def start_oauth(db: Session, purpose: str, user_id, code_verifier: str, code_challenge: str, state: str) -> str:
    key, _secret = app_credentials(purpose)
    if not key:
        raise SecretError("The Dropbox application is not configured")
    redirect = callback_url(purpose)
    expires = datetime.now(timezone.utc) - timedelta(minutes=15)
    for old in db.scalars(select(MfgOauthState).where(MfgOauthState.expires_at < datetime.now(timezone.utc))).all():
        db.delete(old)
    db.add(
        MfgOauthState(
            state=state,
            purpose=purpose,
            user_id=user_id,
            redirect_uri=redirect,
            code_verifier=code_verifier,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
        )
    )
    db.commit()
    del expires
    return authorize_url(app_key=key, redirect_uri=redirect, state=state, code_challenge=code_challenge)


def finish_oauth(db: Session, purpose: str, state: str, code: str, session_user: str | None) -> MfgProviderConnection:
    saved = db.get(MfgOauthState, state)
    if saved is None or saved.purpose != purpose or saved.expires_at < datetime.now(timezone.utc):
        raise SecretError("This Dropbox authorization has expired")
    if session_user and str(saved.user_id) != str(session_user):
        raise SecretError("This Dropbox authorization does not match the signed-in user")
    key, secret = app_credentials(purpose)
    try:
        refresh = exchange_code(
            app_key=key,
            app_secret=secret,
            code=code,
            redirect_uri=saved.redirect_uri,
            code_verifier=saved.code_verifier,
            transport=_transport,
        )
    except Exception as exc:
        raise SecretError(redact(str(exc), [secret, code, saved.code_verifier])) from exc
    row = connection_for(db, purpose)
    nonce, ciphertext = encrypt_token(refresh)
    row.refresh_token = ciphertext
    row.token_nonce = nonce
    row.status = "connected"
    row.connected_at = datetime.now(timezone.utc)
    row.last_error = None
    db.delete(saved)
    db.commit()
    try:
        client = client_for(db, purpose)
        account = client.account()
        row.account_id = account.get("account_id") or None
        row.account_label = account.get("label") or None
        if purpose == "manufacturing":
            usage = client.space_usage()
            row.quota_used = usage["used"]
            row.quota_allocated = usage["allocated"]
            row.quota_checked_at = datetime.now(timezone.utc)
        db.commit()
    except Exception as exc:
        row.status = "error"
        row.last_error = redact(str(exc), [secret, refresh])[:300]
        db.commit()
    return row


def disconnect(db: Session, purpose: str) -> None:
    row = connection_for(db, purpose)
    row.refresh_token = None
    row.token_nonce = None
    row.status = "disconnected"
    row.account_id = None
    row.account_label = None
    row.last_error = None
    if purpose == "manufacturing":
        policy = db.get(MfgStoragePolicy, 1)
        if policy:
            policy.default_provider = "local"
    db.commit()


def set_default_provider(db: Session) -> None:
    policy = db.get(MfgStoragePolicy, 1)
    if policy is None:
        return
    row = db.scalar(select(MfgProviderConnection).where(MfgProviderConnection.purpose == "manufacturing"))
    roots = roots_for(db, "manufacturing")
    if row and row.status == "connected" and roots:
        policy.default_provider = "dropbox"
    else:
        policy.default_provider = "local"
    db.commit()


def public_connection(row: MfgProviderConnection | None) -> dict:
    if row is None:
        return {"status": "not_configured", "account": None}
    return {
        "status": row.status,
        "account": row.account_label,
        "connected_at": row.connected_at.isoformat() if row.connected_at else None,
        "last_sync": row.last_sync_at.isoformat() if row.last_sync_at else None,
        "error": row.last_error,
    }
