"""Admin account management. Uses the disposable database."""

from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.mfg.models import MfgRole, MfgUserRole
from app.models import User
from app.security import create_access_token, hash_password, verify_password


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
