"""ChatGPT posts an assignment. Cursor posts the result. ChatGPT reads it back."""

from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.mfg.models import MfgRole, MfgUserRole
from app.models import User
from app.security import create_access_token, hash_password


def _staff(role: str = "admin", mfg_code: str = "mfg_admin") -> str:
    db = SessionLocal()
    try:
        address = f"cmd-{uuid4().hex[:8]}@example.com"
        user = User(
            email=address,
            username=address.split("@")[0][:32],
            hashed_password=hash_password("test-pass-123"),
            role=role,
            full_name="Command",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        mfg_role = db.scalar(select(MfgRole).where(MfgRole.code == mfg_code))
        assert mfg_role is not None
        db.add(MfgUserRole(user_id=user.id, role_id=mfg_role.id))
        db.commit()
        return create_access_token(user.id, {"role": user.role, "cv": int(user.credential_version or 0)})
    finally:
        db.close()


def test_chatgpt_submits_and_reads_cursor_result(client: TestClient):
    chatgpt = {"Authorization": f"Bearer {_staff()}"}
    cursor = {"Authorization": f"Bearer {_staff('staff', 'mfg_reader')}"}
    key = f"cmd-{uuid4().hex}"

    denied = client.post("/api/v1/forge/command/assignments", json={"key": key, "assignment": "ping"})
    assert denied.status_code == 401

    created = client.post(
        "/api/v1/forge/command/assignments",
        headers=chatgpt,
        json={"key": key, "assignment": "Reply with the word pong."},
    )
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "open"
    assert created.json()["result"] is None

    again = client.post(
        "/api/v1/forge/command/assignments",
        headers=chatgpt,
        json={"key": key, "assignment": "Reply with the word pong."},
    )
    assert again.status_code == 201
    conflict = client.post(
        "/api/v1/forge/command/assignments",
        headers=chatgpt,
        json={"key": key, "assignment": "Different text."},
    )
    assert conflict.status_code == 409

    waiting = client.get("/api/v1/forge/command/assignments", headers=cursor)
    assert waiting.status_code == 200
    assert any(row["key"] == key for row in waiting.json()["assignments"])

    answered = client.post(
        f"/api/v1/forge/command/assignments/{key}/result",
        headers=cursor,
        json={"result": "pong"},
    )
    assert answered.status_code == 200, answered.text
    assert answered.json()["status"] == "done"
    assert answered.json()["result"] == "pong"

    same = client.post(
        f"/api/v1/forge/command/assignments/{key}/result",
        headers=cursor,
        json={"result": "pong"},
    )
    assert same.status_code == 200
    changed = client.post(
        f"/api/v1/forge/command/assignments/{key}/result",
        headers=cursor,
        json={"result": "other"},
    )
    assert changed.status_code == 409

    fetched = client.get(f"/api/v1/forge/command/assignments/{key}", headers=chatgpt)
    assert fetched.status_code == 200
    assert fetched.json()["assignment"] == "Reply with the word pong."
    assert fetched.json()["result"] == "pong"
    assert client.get("/api/v1/forge/command/assignments", headers=cursor).json()["assignments"] == []
