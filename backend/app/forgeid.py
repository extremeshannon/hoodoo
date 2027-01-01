"""Shared sign-in (Forge ID) for Hoodoo: the HoodooAK store, Hoodoo Forge staff and HHIO.

One account (email + password + two-step code) is shared with the other apps that
use the same Forge ID tenant. What someone may DO here still comes only from the
local users.role and manufacturing roles: a person who first signs in here with
an account made elsewhere gets a plain "customer" account, never staff.

FORGEID_MODE:
  off     today's behaviour, local passwords only (default; also how a copy of
          Hoodoo sold to another business runs unless it has its own Forge ID)
  shadow  local passwords decide; Forge ID is kept in step and asked too, and any
          disagreement is logged. Used to prove the switch before making it.
  on      Forge ID decides. Local password columns are still written, so turning
          the mode back to off is a safe undo.
"""
from __future__ import annotations

import json
import logging
import os
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session

from app.models import User
from app.security import hash_password, verify_password

log = logging.getLogger("hoodoo.forgeid")

CLIENT_ID = os.getenv("FORGEID_CLIENT_ID", "hoodoo")


def mode() -> str:
    m = (os.getenv("FORGEID_MODE") or "off").strip().lower()
    return m if m in ("off", "shadow", "on") else "off"


class Unavailable(Exception):
    """Forge ID could not be reached."""


class Conflict(Exception):
    """Forge ID refused because the email or username is already used."""


def _secret() -> str:
    path = os.getenv("FORGEID_SECRET_FILE")
    if path:
        with open(path) as f:
            return f.read().strip()
    return os.getenv("FORGEID_SECRET", "")


def _call(method: str, path: str, body: dict | None = None, query: dict | None = None, ok404: bool = False) -> Any:
    base = (os.getenv("FORGEID_URL") or "http://forgeid:8090").rstrip("/")
    url = base + path + ("?" + urllib.parse.urlencode(query) if query else "")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": "Bearer " + _secret(), "X-Client-Id": CLIENT_ID, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=float(os.getenv("FORGEID_TIMEOUT", "6"))) as r:
            return json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = json.loads(e.read() or b"{}").get("detail", "")
        except Exception:
            pass
        if e.code == 404 and ok404:
            return None
        if e.code == 409:
            raise Conflict(str(detail)) from None
        log.error("forgeid %s %s -> %s %s", method, path, e.code, detail)
        raise Unavailable(f"{e.code} {detail}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        log.error("forgeid %s %s unreachable: %s", method, path, e)
        raise Unavailable(str(e)) from None


# ------------------------------------------------------------------ helpers

def identity_for(user: User) -> dict | None:
    return _call("GET", "/v1/lookup", query={"app_user_id": str(user.id)}, ok404=True)


def _local_for_identity(db: Session, ident: dict) -> User | None:
    for link in ident.get("links") or []:
        if link.get("client_id") == CLIENT_ID:
            try:
                return db.get(User, uuid.UUID(link["app_user_id"]))
            except (ValueError, TypeError):
                return None
    return None


def _first_sign_in(db: Session, ident: dict) -> User | None:
    """Someone with a shared account signs in here for the first time: give them a
    customer account. Never staff. If the email is already used by a local account
    that is not linked, stop: an admin has to look at it."""
    email = (ident.get("email") or "").lower()
    if not email:
        log.warning("forgeid: identity %s has no email; cannot make a local account", ident["id"])
        return None
    if db.scalar(select(User.id).where(User.email == email)):
        log.error("forgeid: identity %s email matches an unlinked local account; not signing in", ident["id"])
        return None
    user = User(email=email, hashed_password=hash_password(secrets.token_urlsafe(32)), full_name=None, role="customer")
    db.add(user)
    db.flush()
    _call("PUT", "/v1/links", {"identity_id": ident["id"], "app_user_id": str(user.id)})
    from app.shared_customers import link_login
    link_login(db, user, note="First signed in with their shared account")
    db.commit()
    log.info("forgeid: first sign-in made customer account %s for identity %s", user.id, ident["id"])
    return user


@dataclass
class AuthResult:
    user: User | None = None
    mfa_token: str | None = None
    error: str | None = None   # invalid | locked | disabled | unavailable


def _local_auth(db: Session, login_id: str, password: str) -> User | None:
    login_id = (login_id or "").strip().lower()
    if not login_id:
        return None
    user = db.scalar(select(User).where(or_(User.email == login_id, User.username == login_id)))
    if not user or not verify_password(password, user.hashed_password):
        return None
    return user


def authenticate(db: Session, login_id: str, password: str, ip: str | None = None) -> AuthResult:
    """Check a sign-in. The caller still checks user.is_active and the role it needs."""
    m = mode()
    if m == "off":
        u = _local_auth(db, login_id, password)
        return AuthResult(user=u) if u else AuthResult(error="invalid")
    if m == "shadow":
        u = _local_auth(db, login_id, password)
        try:
            r = _call("POST", "/v1/verify", {"login": login_id, "password": password, "ip": ip})
            remote_ok = bool(r.get("ok"))
            if remote_ok != bool(u):
                log.warning("forgeid shadow MISMATCH local=%s remote=%s reason=%s user=%s",
                            bool(u), remote_ok, r.get("reason"), getattr(u, "id", None))
            else:
                log.info("forgeid shadow match ok=%s", remote_ok)
        except Unavailable:
            pass
        return AuthResult(user=u) if u else AuthResult(error="invalid")
    # on
    try:
        r = _call("POST", "/v1/verify", {"login": login_id, "password": password, "ip": ip})
    except Unavailable:
        return AuthResult(error="unavailable")
    if not r.get("ok"):
        return AuthResult(error=r.get("reason") or "invalid")
    if r.get("mfa_required"):
        return AuthResult(mfa_token=r["mfa_token"])
    return _finish(db, r["identity"])


def finish_mfa(db: Session, mfa_token: str, code: str) -> AuthResult:
    try:
        r = _call("POST", "/v1/verify/mfa", {"mfa_token": mfa_token, "code": code})
    except Unavailable:
        return AuthResult(error="unavailable")
    if not r.get("ok"):
        return AuthResult(error=r.get("reason") or "invalid")
    return _finish(db, r["identity"])


def _finish(db: Session, ident: dict) -> AuthResult:
    user = _local_for_identity(db, ident) or _first_sign_in(db, ident)
    if user is None:
        return AuthResult(error="invalid")
    return AuthResult(user=user)


def error_text(err: str | None) -> str:
    return {
        "locked": "Too many tries. Wait 15 minutes and try again.",
        "disabled": "This account is turned off. Contact the shop.",
        "unavailable": "Sign-in is down for a moment. Please try again shortly.",
    }.get(err or "", "Incorrect username or password")


# ------------------------------------------------------------------ keep Forge ID in step
# Each is a no-op when the mode is off. In shadow mode a failure is logged and the
# local change still stands; in on mode a failure is raised so the user sees it.

def _guard(fn, *args):
    if mode() == "off":
        return None
    try:
        return fn(*args)
    except (Unavailable, Conflict):
        if mode() == "on":
            raise
        log.exception("forgeid shadow sync failed")
        return None


def email_in_use(email: str) -> bool:
    """On mode: is this email already a shared account (made on another site)?"""
    if mode() != "on":
        return False
    return _call("GET", "/v1/lookup", query={"email": email.strip().lower()}, ok404=True) is not None


def user_created(user: User) -> None:
    """Call after a local user row exists (flushed) with its password hash set."""
    def go():
        body = {"email": user.email, "username": user.username, "app_user_id": str(user.id),
                "password_hash": user.hashed_password, "status": "active" if user.is_active else "disabled"}
        _call("POST", "/v1/identities", body)
    _guard(go)


def user_created_or_linked(user: User) -> None:
    """Staff gave a known customer contact a login: if that email already has a
    shared account, link it (their existing password keeps working) instead of
    making a second one."""
    def go():
        try:
            user_created(user)
        except Conflict:
            ident = _call("GET", "/v1/lookup", query={"email": user.email}, ok404=True)
            if ident is None:
                raise
            _call("PUT", "/v1/links", {"identity_id": ident["id"], "app_user_id": str(user.id)})
    _guard(go)


def current_password_ok(user: User, plain: str) -> bool:
    """Is this the person's current password? (On mode asks Forge ID, because the
    password may have been changed on another site.)"""
    if mode() != "on":
        return verify_password(plain, user.hashed_password)
    ident = identity_for(user)
    login = (ident or {}).get("email") or ((ident or {}).get("usernames") or [None])[0]
    if not login:
        return False
    r = _call("POST", "/v1/verify", {"login": login, "password": plain})
    return bool(r.get("ok")) and (r.get("mfa_required") or r["identity"]["id"] == ident["id"])


def username_changed(user: User, new: str | None) -> None:
    def go():
        ident = identity_for(user)
        if ident is None:
            return
        if user.username:
            _call("DELETE", f"/v1/identities/{ident['id']}/usernames/{urllib.parse.quote(user.username)}")
        if new:
            _call("POST", f"/v1/identities/{ident['id']}/usernames", {"username": new})
    _guard(go)


def password_set(user: User) -> None:
    """Call after user.hashed_password was changed (reset, change, admin set)."""
    def go():
        ident = identity_for(user)
        if ident is None:
            user_created(user)
            return
        _call("POST", f"/v1/identities/{ident['id']}/password", {"password_hash": user.hashed_password})
    _guard(go)


def email_changed(user: User) -> None:
    def go():
        ident = identity_for(user)
        if ident is not None:
            _call("PATCH", f"/v1/identities/{ident['id']}", {"email": user.email})
    _guard(go)


def user_deleted(user: User) -> None:
    """The person deleted their account here: remove the shared sign-in everywhere."""
    def go():
        ident = identity_for(user)
        if ident is not None:
            _call("DELETE", f"/v1/identities/{ident['id']}")
    _guard(go)


# ------------------------------------------------------------------ change feed

def anonymize(db: Session, user: User) -> None:
    """Same as the HHIO app's delete: login off, name and email removed. Orders,
    loft rig and service records stay (records the shop has to keep)."""
    db.execute(text("UPDATE loft.customers SET portal_user_id = NULL, portal_status = NULL, updated_at = now() "
                    "WHERE portal_user_id = :u"), {"u": str(user.id)})
    user.is_active = False
    user.credential_version = int(user.credential_version or 0) + 1
    user.email = f"deleted-{uuid.uuid4().hex[:12]}@deleted.invalid"
    user.username = None
    user.full_name = "Deleted account"
    for tbl in ("customer_profiles", "push_tokens", "store_cart_snapshots", "password_reset_tokens"):
        db.execute(text(f"DELETE FROM {tbl} WHERE user_id = CAST(:u AS uuid)"), {"u": str(user.id)})


def delete_own_account(db: Session, user: User) -> tuple[str, str]:
    """A customer deletes their own account (phone apps; App Store rule 5.1.1(v)). Returns the old name and email.
    The loft and the shop keep service, order and invoice records."""
    from fastapi import HTTPException

    if user.role != "customer":
        raise HTTPException(403, "Staff accounts can't be deleted from the app.")
    old = (user.full_name or "", user.email)
    try:
        user_deleted(user)  # removes the shared sign-in on every site
    except (Unavailable, Conflict):
        raise HTTPException(503, "Account deletion is down for a moment. Please try again shortly.")
    anonymize(db, user)
    db.commit()
    return old


def apply_events(db: Session) -> int:
    """Pull changes made on other sites. Returns how many events were handled."""
    from app.storefront_models import StoreSetting

    if not db.execute(text("SELECT pg_try_advisory_xact_lock(7741001)")).scalar():
        return 0
    row = db.get(StoreSetting, "forgeid_events")
    after = int((row.value or {}).get("after", 0)) if row else 0
    if row is None and after == 0:
        # First run: start from now, not from the import history.
        last = _call("GET", "/v1/events", query={"after": 0, "limit": 1000})
        while last["events"]:
            after = last["last_id"]
            last = _call("GET", "/v1/events", query={"after": after, "limit": 1000})
        db.add(StoreSetting(key="forgeid_events", value={"after": after}))
        db.commit()
        return 0
    feed = _call("GET", "/v1/events", query={"after": after, "limit": 200})
    n = 0
    for ev in feed["events"]:
        n += 1
        if ev.get("source") == CLIENT_ID or not ev.get("app_user_id"):
            continue
        try:
            user = db.get(User, uuid.UUID(ev["app_user_id"]))
        except (ValueError, TypeError):
            user = None
        if user is None:
            continue
        kind = ev["kind"]
        if kind == "deleted" and user.full_name != "Deleted account":
            anonymize(db, user)
            log.info("forgeid: account %s deleted on %s; anonymized here", user.id, ev.get("source"))
        elif kind in ("password_changed", "mfa_on", "mfa_off", "disabled"):
            user.credential_version = int(user.credential_version or 0) + 1  # sign out other devices
        elif kind == "email_changed":
            ident = _call("GET", f"/v1/identities/{ev['identity_id']}", ok404=True)
            new = (ident or {}).get("email")
            if new and new != user.email and not db.scalar(select(User.id).where(User.email == new)):
                user.email = new
    if feed["events"]:
        if row is None:
            row = db.get(StoreSetting, "forgeid_events")
        row.value = {"after": feed["last_id"]}
    db.commit()
    return n


_started = False


def start_event_loop() -> None:
    global _started
    if _started or mode() == "off":
        return
    _started = True

    def loop():
        from app.database import SessionLocal
        time.sleep(5)
        while True:
            db = SessionLocal()
            try:
                while apply_events(db) >= 200:
                    pass
            except Exception:
                db.rollback()
                log.exception("forgeid event loop")
            finally:
                db.close()
            time.sleep(int(os.getenv("FORGEID_POLL_SECONDS", "30")))

    threading.Thread(target=loop, name="forgeid-events", daemon=True).start()


# ------------------------------------------------------------------ one-time copy
# docker exec hoodoo_api python -m app.forgeid import [--apply]
# Copies every local account into Forge ID with its existing password hash, so
# nobody has to reset anything. An email that already belongs to a shared account
# from another site is NOT merged here: it is listed for Shannon to decide.

def import_all(db: Session, apply: bool = False, link_usernames: tuple[str, ...] = ()) -> dict:
    """link_usernames: usernames Shannon chose to make ONE account across sites
    (e.g. "admin"): the local account with that username is linked to the shared
    account that already holds it, and signs in with that account's password."""
    out = {"linked_already": 0, "created": 0, "username_dropped": [], "email_conflict": [], "skipped_deleted": 0,
           "linked_by_username": []}
    link_usernames = tuple(u.lower() for u in link_usernames)
    for user in db.scalars(select(User).order_by(User.created_at)).all():
        if user.email.endswith("@deleted.invalid"):
            out["skipped_deleted"] += 1
            continue
        if identity_for(user) is not None:
            out["linked_already"] += 1
            continue
        if _call("GET", "/v1/lookup", query={"email": user.email}, ok404=True) is not None:
            out["email_conflict"].append(str(user.id))
            continue
        uname = user.username
        if uname and uname.lower() in link_usernames:
            ident = _call("GET", "/v1/lookup", query={"username": uname}, ok404=True)
            if ident is not None:
                if apply:
                    _call("PUT", "/v1/links", {"identity_id": ident["id"], "app_user_id": str(user.id)})
                out["linked_by_username"].append(uname)
                continue
        if uname and _call("GET", "/v1/lookup", query={"username": uname}, ok404=True) is not None:
            out["username_dropped"].append(str(user.id))
            uname = None
        if apply:
            _call("POST", "/v1/identities", {
                "email": user.email, "username": uname, "app_user_id": str(user.id),
                "password_hash": user.hashed_password, "status": "active" if user.is_active else "disabled"})
        out["created"] += 1
    out["applied"] = apply
    return out


if __name__ == "__main__":
    import sys

    from app.database import SessionLocal

    if sys.argv[1:2] == ["import"]:
        s = SessionLocal()
        try:
            links = tuple(a.split("=", 1)[1] for a in sys.argv if a.startswith("--link-username="))
            print(json.dumps(import_all(s, apply="--apply" in sys.argv, link_usernames=links), indent=2))
        finally:
            s.close()
    elif sys.argv[1:2] == ["events"]:
        s = SessionLocal()
        try:
            print("handled", apply_events(s))
        finally:
            s.close()
    else:
        print("usage: python -m app.forgeid import [--apply] [--link-username=admin] | events")
