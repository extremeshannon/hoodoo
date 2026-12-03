"""Admin account management. Uses the disposable database."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.mfg.models import MfgRole, MfgUserRole
from app.models import PasswordResetToken, User
from app.routers import accounts as accounts_api
from app.routers.accounts import AccountPatch, update_account
from app.security import create_access_token, hash_password, hash_reset_token, verify_password


def _user(role: str, mfg_code: str | None = None) -> tuple[str, str]:
    db = SessionLocal()
    try:
        address = f"{role}-{uuid4().hex[:8]}@example.com"
        user = User(
            email=address,
            username=address.split("@")[0][:32],
            hashed_password=hash_password("test-pass-123"),
            role=role,
            full_name="Test",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        if mfg_code:
            mfg_role = db.scalar(select(MfgRole).where(MfgRole.code == mfg_code))
            assert mfg_role is not None
            db.add(MfgUserRole(user_id=user.id, role_id=mfg_role.id))
            db.commit()
        return str(user.id), create_access_token(user.id, {"role": user.role})
    finally:
        db.close()


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_staff_cannot_manage_accounts(client: TestClient):
    _id, token = _user("staff", "mfg_admin")
    response = client.get("/api/admin/accounts", headers=_auth(token))
    assert response.status_code == 403


def test_admin_creates_login_and_sets_password(client: TestClient):
    _id, token = _user("admin")
    handle = f"new-{uuid4().hex[:8]}"
    created = client.post(
        "/api/admin/accounts",
        headers=_auth(token),
        json={
            "email": f"{handle}@example.com",
            "username": handle,
            "full_name": "New login",
            "password": "first-pass-123",
            "role": "staff",
            "manufacturing_roles": ["mfg_reader"],
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["username"] == handle
    assert body["role"] == "staff"
    assert body["manufacturing_roles"] == ["mfg_reader"]
    assert "hashed_password" not in body
    assert "password" not in body
    listed = client.get("/api/admin/accounts", headers=_auth(token))
    assert listed.status_code == 200
    assert any(row["username"] == handle for row in listed.json()["accounts"])

    signed = client.post("/api/auth/token", data={"username": handle, "password": "first-pass-123"})
    assert signed.status_code == 200

    reset = client.post(
        f"/api/admin/accounts/{body['id']}/password",
        headers=_auth(token),
        json={"password": "second-pass-123"},
    )
    assert reset.status_code == 200
    assert reset.json() == {"ok": True}
    again = client.post("/api/auth/token", data={"username": handle, "password": "second-pass-123"})
    assert again.status_code == 200
    old = client.post("/api/auth/token", data={"username": handle, "password": "first-pass-123"})
    assert old.status_code == 401

    db = SessionLocal()
    try:
        user = db.get(User, body["id"])
        assert user is not None
        assert verify_password("second-pass-123", user.hashed_password)
    finally:
        db.close()


def test_customer_cannot_receive_manufacturing_access(client: TestClient):
    _id, token = _user("admin")
    created = client.post(
        "/api/admin/accounts",
        headers=_auth(token),
        json={
            "email": f"cust-{uuid4().hex[:8]}@example.com",
            "password": "customer-pass-123",
            "role": "customer",
            "manufacturing_roles": ["mfg_reader"],
        },
    )
    assert created.status_code == 400
    assert "staff or admin" in created.json()["detail"]


def test_admin_cannot_remove_own_access_or_the_last_admin(client: TestClient):
    admin_id, token = _user("admin")
    other_id, _other = _user("admin")
    demote_self = client.patch(
        f"/api/admin/accounts/{admin_id}",
        headers=_auth(token),
        json={"role": "staff"},
    )
    assert demote_self.status_code == 400
    assert "own admin" in demote_self.json()["detail"]

    listed = client.get("/api/admin/accounts", headers=_auth(token))
    assert listed.status_code == 200
    for row in listed.json()["accounts"]:
        if row["id"] == admin_id or row["role"] != "admin" or not row["is_active"]:
            continue
        turned_off = client.patch(
            f"/api/admin/accounts/{row['id']}",
            headers=_auth(token),
            json={"is_active": False},
        )
        assert turned_off.status_code == 200, turned_off.text
    assert other_id
    last = client.patch(
        f"/api/admin/accounts/{admin_id}",
        headers=_auth(token),
        json={"role": "staff"},
    )
    assert last.status_code == 400
    assert "at least one" in last.json()["detail"]


def test_duplicate_username_is_rejected(client: TestClient):
    _id, token = _user("admin")
    handle = f"dup-{uuid4().hex[:8]}"
    first = client.post(
        "/api/admin/accounts",
        headers=_auth(token),
        json={"email": f"{handle}@example.com", "username": handle, "password": "duplicate-pass-1", "role": "staff"},
    )
    assert first.status_code == 201
    second = client.post(
        "/api/admin/accounts",
        headers=_auth(token),
        json={"email": f"{handle}-2@example.com", "username": handle, "password": "duplicate-pass-1", "role": "staff"},
    )
    assert second.status_code == 400


def test_new_password_rejects_old_token_session_and_reset_link(client: TestClient):
    _admin_id, admin_token = _user("admin")
    handle = f"reset-{uuid4().hex[:8]}"
    created = client.post(
        "/api/admin/accounts",
        headers=_auth(admin_token),
        json={
            "email": f"{handle}@example.com",
            "username": handle,
            "password": "first-pass-123",
            "role": "staff",
        },
    )
    assert created.status_code == 201, created.text
    user_id = created.json()["id"]

    signed = client.post("/api/auth/token", data={"username": handle, "password": "first-pass-123"})
    assert signed.status_code == 200, signed.text
    old_token = signed.json()["access_token"]
    assert client.get("/api/auth/me", headers=_auth(old_token)).status_code == 200
    page = client.get("/manufacturing", follow_redirects=False)
    assert page.status_code == 200, (page.status_code, page.headers.get("set-cookie"), signed.headers.get("set-cookie"))

    raw_reset = f"reset-link-{uuid4().hex}"
    db = SessionLocal()
    try:
        db.add(
            PasswordResetToken(
                user_id=UUID(user_id),
                token_sha256=hash_reset_token(raw_reset),
                expires_at=datetime.now(UTC) + timedelta(hours=1),
            )
        )
        db.commit()
    finally:
        db.close()

    changed = client.post(
        f"/api/admin/accounts/{user_id}/password",
        headers=_auth(admin_token),
        json={"password": "second-pass-123"},
    )
    assert changed.status_code == 200

    stale = client.get("/api/auth/me", headers=_auth(old_token))
    page = client.get("/manufacturing", follow_redirects=False)
    assert stale.status_code == 401, stale.text
    assert page.status_code == 302
    assert page.headers["location"].startswith("/login")
    reused = client.post("/api/auth/reset-password", json={"token": raw_reset, "password": "third-pass-1234"})
    assert reused.status_code == 400

    fresh = client.post("/api/auth/token", data={"username": handle, "password": "second-pass-123"})
    assert fresh.status_code == 200
    assert client.get("/api/auth/me", headers=_auth(fresh.json()["access_token"])).status_code == 200
    assert client.get("/manufacturing", follow_redirects=False).status_code == 200
    old_password = client.post("/api/auth/token", data={"username": handle, "password": "first-pass-123"})
    assert old_password.status_code == 401


def test_concurrent_admin_removal_keeps_one_active_admin(client: TestClient):
    admin_id, token = _user("admin")
    other_id, _other = _user("admin")
    listed = client.get("/api/admin/accounts", headers=_auth(token))
    assert listed.status_code == 200
    for row in listed.json()["accounts"]:
        if row["id"] in {admin_id, other_id} or row["role"] != "admin" or not row["is_active"]:
            continue
        turned_off = client.patch(
            f"/api/admin/accounts/{row['id']}",
            headers=_auth(token),
            json={"is_active": False},
        )
        assert turned_off.status_code == 200, turned_off.text

    release = threading.Event()
    started: list[str] = []
    gate = threading.Lock()
    original = accounts_api._other_active_admins

    def counted(db, user_id):
        value = original(db, user_id)
        with gate:
            started.append(str(user_id))
            ready = len(started) >= 2
        if ready:
            release.set()
        else:
            release.wait(1)
        return value

    def demote(actor_id: str, target_id: str) -> str:
        db = SessionLocal()
        try:
            actor = db.get(User, UUID(actor_id))
            assert actor is not None
            update_account(UUID(target_id), AccountPatch(is_active=False), actor, db)
            return "ok"
        except HTTPException as exc:
            return str(exc.detail)
        finally:
            db.close()

    accounts_api._other_active_admins = counted
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(demote, admin_id, other_id)
            second = pool.submit(demote, other_id, admin_id)
            results = [first.result(timeout=10), second.result(timeout=10)]
    finally:
        accounts_api._other_active_admins = original

    db = SessionLocal()
    try:
        rows = db.scalars(select(User).where(User.id.in_([UUID(admin_id), UUID(other_id)]))).all()
        still_admin = [row for row in rows if row.role == "admin" and row.is_active]
    finally:
        db.close()
    assert still_admin
    assert results.count("ok") == 1
