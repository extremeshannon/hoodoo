"""GOA staff sign in with their SkyForge account (same username and password as skyforgeak.com).

Only SkyForge users with the admin or chief_pilot role get in (admin -> goa_admin, chief_pilot -> goa_chief_pilot).
SkyForge is asked through one SECURITY DEFINER function, goa_auth.staff(login, id), using a login role that can do
nothing else (platform-py/ops/goa_auth_skyforge.sql in the SkyForge repo). It returns a row only for active admins
and chief pilots, so nobody else's password hash ever leaves SkyForge.

Each SkyForge user gets a Hoodoo account of its own (goa.staff_links): role staff, an unusable password, and only the
goa_* role SkyForge gives it. Such a session is a "GOA-only" session: main.py lets it reach /goa and /api/goa only.
The SkyForge role is checked again every few minutes, so taking the role away in SkyForge ends GOA access.
"""
from __future__ import annotations

import logging
import os
import secrets
import time
from collections import deque
from pathlib import Path

import bcrypt
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import User

logger = logging.getLogger("hoodoo.goa.auth")

DSN_FILE = Path(os.getenv("GOA_SKYFORGE_AUTH_DSN_FILE", "/run/secrets/goa_auth/dsn"))
RECHECK_SECONDS = 300
GRACE_SECONDS = 3600  # SkyForge unreachable: keep a recently checked session this long
ROLE_MAP = {"goa_admin": "goa_admin", "goa_chief_pilot": "goa_chief_pilot"}
SESSION_FLAG = "goa_only"


class AuthUnavailable(Exception):
    pass


def configured() -> bool:
    return DSN_FILE.is_file()


def _dsn() -> str:
    try:
        return DSN_FILE.read_text(encoding="utf-8").strip()
    except OSError as e:
        raise AuthUnavailable("SkyForge sign-in is not set up on this server") from e


def _lookup(login: str | None = None, sf_id: int | None = None) -> dict | None:
    import psycopg

    try:
        with psycopg.connect(_dsn(), connect_timeout=5, autocommit=True) as conn:
            row = conn.execute("SELECT id, username, full_name, email, goa_role, password_hash FROM goa_auth.staff(%s, %s)",
                               (login, sf_id)).fetchone()
    except psycopg.Error as e:
        logger.warning("SkyForge sign-in lookup failed: %s", e)
        raise AuthUnavailable("SkyForge can't be reached right now") from e
    if not row:
        return None
    return dict(zip(("id", "username", "full_name", "email", "goa_role", "password_hash"), row))


# --------------------------------------------------------------- failed sign-in limits (per IP and per login)
_fails: dict[str, deque] = {}
WINDOW, MAX_FAILS = 900, 8


def _too_many(*keys: str) -> bool:
    now = time.monotonic()
    for k in keys:
        q = _fails.setdefault(k, deque())
        while q and now - q[0] > WINDOW:
            q.popleft()
        if len(q) >= MAX_FAILS:
            return True
    return False


def _fail(*keys: str) -> None:
    now = time.monotonic()
    for k in keys:
        _fails.setdefault(k, deque()).append(now)


def _check_pw(password: str, hashed: str | None) -> bool:
    h = (hashed or "").strip()
    if not h.startswith("$2"):
        return False
    if h.startswith("$2y$"):
        h = "$2b$" + h[4:]
    try:
        return bcrypt.checkpw(password.encode("utf-8"), h.encode("utf-8"))
    except ValueError:
        return False


# --------------------------------------------------------------- local account for a SkyForge user
def _set_role(db: Session, user_id, goa_role: str | None) -> None:
    db.execute(text("""DELETE FROM mfg_user_roles WHERE user_id = :u
                       AND role_id IN (SELECT id FROM mfg_roles WHERE code LIKE 'goa\\_%')"""), {"u": user_id})
    if goa_role:
        db.execute(text("""INSERT INTO mfg_user_roles (user_id, role_id)
                           SELECT :u, id FROM mfg_roles WHERE code = :c ON CONFLICT DO NOTHING"""), {"u": user_id, "c": goa_role})


def _local_user(db: Session, sf: dict) -> User:
    link = db.execute(text("SELECT user_id FROM goa.staff_links WHERE skyforge_user_id = :i"), {"i": sf["id"]}).first()
    name = (sf.get("full_name") or "").strip() or sf["username"]
    user = db.get(User, link[0]) if link else None
    if user is None:
        user = User(email=f"skyforge-{sf['id']}@goa.invalid", username=None, full_name=name[:255], role="staff", is_active=True,
                    hashed_password=bcrypt.hashpw(secrets.token_bytes(32), bcrypt.gensalt()).decode())
        db.add(user)
        db.flush()
        db.execute(text("""INSERT INTO goa.staff_links (skyforge_user_id, user_id, skyforge_username, goa_role)
                           VALUES (:i, :u, :n, :r)
                           ON CONFLICT (skyforge_user_id) DO UPDATE SET user_id = EXCLUDED.user_id"""),
                   {"i": sf["id"], "u": user.id, "n": sf["username"], "r": sf["goa_role"]})
    else:
        user.full_name = name[:255]
        user.is_active = True
    role = ROLE_MAP.get(sf["goa_role"] or "")
    _set_role(db, user.id, role)
    db.execute(text("""UPDATE goa.staff_links SET goa_role = :r, skyforge_username = :n, checked_at = now(), last_login_at = now()
                       WHERE skyforge_user_id = :i"""), {"r": role, "n": sf["username"], "i": sf["id"]})
    return user


def sign_in(db: Session, login: str, password: str, ip: str) -> tuple[User | None, str]:
    """Returns (user, "") or (None, message for the sign-in page)."""
    login = (login or "").strip().lower()[:120]
    if not login or not password:
        return None, "Enter your SkyForge username and password."
    if _too_many("ip:" + ip, "login:" + login):
        return None, "Too many tries. Wait 15 minutes and try again."
    try:
        sf = _lookup(login=login)
    except AuthUnavailable as e:
        return None, f"{e}. Try again in a minute."
    if not sf or not ROLE_MAP.get(sf.get("goa_role") or "") or not _check_pw(password, sf.get("password_hash")):
        _fail("ip:" + ip, "login:" + login)
        logger.info("GOA sign-in refused for %r from %s", login, ip)
        return None, "That username and password didn't work, or the account doesn't have Get Out Aviation access."
    user = _local_user(db, sf)
    db.commit()
    logger.info("GOA sign-in: SkyForge user %s (%s) as %s", sf["id"], sf["username"], sf["goa_role"])
    return user, ""


def start_session(request, user: User) -> None:
    request.session.clear()
    request.session["uid"] = str(user.id)
    request.session["role"] = user.role
    request.session["cv"] = user.credential_version
    request.session[SESSION_FLAG] = True
    request.session["csrf"] = secrets.token_urlsafe(24)


# --------------------------------------------------------------- keep access in step with SkyForge
def recheck(db: Session, user_id) -> bool:
    """For a SkyForge-linked user: refresh the GOA role from SkyForge every few minutes.
    Returns False when access is gone (the account is turned off here and the session must end)."""
    link = db.execute(text("""SELECT skyforge_user_id, goa_role, EXTRACT(EPOCH FROM now() - checked_at) AS age
                              FROM goa.staff_links WHERE user_id = :u"""), {"u": user_id}).mappings().first()
    if not link:
        return True  # not a SkyForge-linked account
    if link["age"] < RECHECK_SECONDS:
        return bool(link["goa_role"])
    try:
        sf = _lookup(sf_id=int(link["skyforge_user_id"]))
    except AuthUnavailable:
        return bool(link["goa_role"]) and link["age"] < GRACE_SECONDS
    role = ROLE_MAP.get((sf or {}).get("goa_role") or "")
    if role != link["goa_role"]:
        _set_role(db, user_id, role)
    db.execute(text("UPDATE goa.staff_links SET goa_role = :r, checked_at = now() WHERE user_id = :u"), {"r": role, "u": user_id})
    if not role:
        db.execute(text("UPDATE users SET credential_version = credential_version + 1 WHERE id = :u"), {"u": user_id})
        logger.info("GOA access ended for SkyForge user %s (no admin/chief pilot role)", link["skyforge_user_id"])
    db.commit()
    return bool(role)


def is_linked(db: Session, user_id) -> bool:
    return db.execute(text("SELECT 1 FROM goa.staff_links WHERE user_id = :u"), {"u": user_id}).first() is not None
