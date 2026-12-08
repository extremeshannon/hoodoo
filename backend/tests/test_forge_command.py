"""ChatGPT posts an assignment. Cursor posts the result. ChatGPT reads it back."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.database import SessionLocal
from app.forge.models import ForgeCommandAssignment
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


def test_command_center_reads_records_and_blocks_historical_replay(client: TestClient):
    admin = {"Authorization": f"Bearer {_staff()}"}
    reader = {"Authorization": f"Bearer {_staff('staff', 'mfg_reader')}"}
    assert client.get("/forge/command", follow_redirects=False).status_code == 302
    page = client.get("/forge/command", headers=admin)
    assert page.status_code == 200
    assert "command-center.js" in page.text
    assert "Command records could not be loaded" not in page.text
    assert client.post("/api/v1/forge/command/assignments", headers=admin, json={"key": "fc-auto-002", "assignment": "do not run"}).status_code == 409
    now = datetime.now(UTC)
    with SessionLocal.begin() as db:
        db.execute(delete(ForgeCommandAssignment).where(ForgeCommandAssignment.key == "fc-auto-002"))
    with SessionLocal.begin() as db:
        db.add(ForgeCommandAssignment(
            id=uuid4(), key="fc-auto-002", assignment="historical", assignment_sha256="a" * 64,
            status="open", created_at=now, updated_at=now,
        ))
    replay = client.post("/api/v1/forge/command/assignments/fc-auto-002/result", headers=admin, json={"result": "ran"})
    assert replay.status_code == 409
    denied = client.post("/api/v1/forge/command/assignments/fc-auto-002/close", headers=reader)
    assert denied.status_code == 404
    closed = client.post("/api/v1/forge/command/assignments/fc-auto-002/close", headers=admin)
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "closed"
    assert closed.json()["dispatchable"] is False
    again = client.post("/api/v1/forge/command/assignments/fc-auto-002/close", headers=admin)
    assert again.status_code == 200 and again.json()["status"] == "closed"
    overview = client.get("/api/v1/forge/command/overview", headers=admin)
    assert overview.status_code == 200, overview.text
    body = overview.json()
    assert body["session"]["automated_communication"] is False
    assert body["assignments"]["blocked"] is None
    assert "inventory" in body
    assert body["inventory"]["physical_computers"] >= 4
    assert body["connected_computers"] == body["inventory"]["physical_computers_online"]
    assert "dispatchable_open" in body["assignments"]
    assert body["assignments"]["historical_open"] >= 0
    assert any(row["id"] == "codex" and row["standby"] for row in body["participants"])
    assert any(row["name"] == "HOODOO-BASE" and row["registered"] is False for row in body["computers"])
    activity = client.get("/api/v1/forge/command/activity", headers=admin)
    assert activity.status_code == 200 and activity.json()["total"] >= 1
    root = Path(__file__).resolve().parents[1]
    script = (root / "app/templates/forge/command-center.js").read_text()
    status_js = (root / "app/templates/forge/command-center-status.js").read_text()
    shell = (root / "app/templates/forge/shell.js").read_text()
    import subprocess

    node = __import__("shutil").which("node")
    if node:
        for path in sorted((root / "app/templates/forge").glob("*.js")):
            subprocess.run([node, "--check", str(path)], check=True)
    for label in ("Command Center", "Agents", "Tasks", "Computers", "Approvals", "Activity"):
        assert label in script
    assert "Command readiness" in script and "hf-pill" in status_js
    assert client.get("/forge/command-center-status.js").status_code == 200
    for href in ("/forge/command/agents", "/forge/command/tasks", "/forge/command/computers", "/forge/command/approvals", "/forge/command/activity"):
        assert href in shell


def test_assignment_counts_separate_historical_open():
    from app.forge.command_center import assignment_counts

    rows = [
        {"status": "open", "historical": False, "dispatchable": True},
        {"status": "open", "historical": True, "dispatchable": False},
        {"status": "done", "historical": False, "dispatchable": False},
    ]
    counts = assignment_counts(rows)
    assert counts["active"] == 1
    assert counts["dispatchable_open"] == 1
    assert counts["historical_open"] == 1
    assert counts["completed"] == 1
