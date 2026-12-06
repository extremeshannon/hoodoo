"""Forge Monitor contract. Uses the disposable database, never production."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text

from app.database import SessionLocal
from app.forge import service
from app.forge.models import ForgeScreenshot
from app.mfg.business_models import MfgCustomer
from app.mfg.configurator_models import MfgConfigProduct, MfgMeasurement
from app.mfg.costing_models import MfgBom, MfgBomRevision, MfgCostSnapshot
from app.mfg.equipment_models import MfgEquipment
from app.mfg.models import (
    MfgMaterial,
    MfgMaterialCategory,
    MfgMaterialVariant,
    MfgPattern,
    MfgProduct,
    MfgProductCategory,
    MfgProductRequirement,
    MfgProductRevision,
    MfgSupplier,
    MfgRole,
    MfgUserRole,
)
from app.models import User
from app.security import create_access_token, hash_password


@pytest.fixture(autouse=True)
def clear_forge_rows(client):
    db = SessionLocal()
    try:
        for table in (
            "forge_notification_prefs",
            "forge_action_resolutions",
            "forge_screenshots",
            "forge_events",
            "forge_documents",
            "forge_agents",
        ):
            db.execute(text(f"DELETE FROM {table}"))
        db.commit()
    finally:
        db.close()
    service.reset_limits()
    yield
    service.reset_limits()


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
        return address, create_access_token(user.id, {"role": user.role, "cv": user.credential_version})
    finally:
        db.close()


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _stamp(minutes: int = 0) -> str:
    return (datetime.now(UTC) + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _agent(client: TestClient, agent_id: str = "win-dev-01") -> str:
    _email, token = _user("admin", "mfg_admin")
    created = client.post("/api/v1/forge/agents", headers=_auth(token), json={"agent_id": agent_id, "name": "Development computer"})
    assert created.status_code == 200, created.text
    raw = created.json()["token"]
    assert raw.startswith("hfm_")
    listed = client.get("/api/v1/forge/agents", headers=_auth(token))
    assert raw not in listed.text
    return raw


def _status(agent_id: str, revision: str, **extra) -> dict:
    body = {
        "schema_version": "forge.monitor.v1",
        "agent_id": agent_id,
        "session_id": "sess-1",
        "revision": revision,
        "generated_at": _stamp(),
        "generated_at_utc": _stamp(),
        "publisher": "windows-service",
        "development": {"session": "sess-1", "phase": "Phase 0", "milestone": "Forge Monitor", "task": "Watch the bridge"},
        "operation": {"application": "CLO3D", "summary": "Fabric assignment", "detail": "Reported by the agent"},
        "progress": None,
        "applications": [{"id": "clo3d", "name": "CLO3D", "module": "forge.3d", "state": "simulating", "detail": ""}],
    }
    body.update(extra)
    return body


def test_migration_is_head(client: TestClient):
    db = SessionLocal()
    try:
        assert db.execute(text("SELECT version_num FROM alembic_version")).scalar() == "e981575cfc64"
    finally:
        db.close()


def test_storefront_is_not_rebranded(client: TestClient):
    page = client.get("/")
    assert page.status_code == 200
    assert "Hoodoo Alaska" in page.text
    assert "HOODOO FORGE" not in page.text
    assert "Forge Monitor" not in page.text


def test_monitor_pages_stay_staff_only(client: TestClient):
    assert client.get("/forge/monitor", follow_redirects=False).status_code == 302
    assert client.get("/manufacturing/monitor", follow_redirects=False).status_code == 302
    assert client.get("/manufacturing", follow_redirects=False).status_code == 302
    email, _token = _user("staff", "mfg_reader")
    signed = client.post("/api/auth/token", data={"username": email, "password": "test-pass-123"})
    assert signed.status_code == 200
    page = client.get("/forge/monitor")
    assert page.status_code == 200
    assert "Forge Monitor" in page.text
    assert "HOODOO" in page.text
    script = client.get("/forge/monitor/app.js")
    assert script.status_code == 200
    assert "Not reported" in script.text
    assert "/api/" not in client.get("/forge/monitor/sw.js").text.split("SHELL")[0]
    shop = client.get("/manufacturing")
    assert shop.status_code == 200
    assert "Forge Monitor" in shop.text


def test_readers_see_not_reported_rather_than_zero(client: TestClient):
    _email, token = _user("staff", "mfg_reader")
    denied = client.get("/api/v1/forge/monitor")
    assert denied.status_code == 401
    body = client.get("/api/v1/forge/monitor", headers=_auth(token)).json()
    assert body["connection"]["state"] == "not_reported"
    assert body["tests"] == {"state": "not_reported", "passed": None, "failed": None, "running": None, "total": None}
    assert body["owner_actions"]["open_count"] is None
    assert body["alerts"]["critical"] is None
    assert body["commands"]["pull_enabled"] is False
    assert body["notifications"]["push_available"] is False
    customer, customer_token = _user("customer")
    assert client.get("/api/v1/forge/monitor", headers=_auth(customer_token)).status_code == 404
    plain, plain_token = _user("staff")
    assert client.get("/api/v1/forge/monitor", headers=_auth(plain_token)).status_code == 404
    assert customer


def test_session_cookie_can_read_the_dashboard(client: TestClient):
    email, _token = _user("staff", "mfg_reader")
    assert client.post("/api/auth/token", data={"username": email, "password": "test-pass-123"}).status_code == 200
    response = client.get("/api/v1/forge/monitor")
    assert response.status_code == 200
    assert response.json()["connection"]["state"] == "not_reported"


def test_agent_contract_is_idempotent_and_read_only(client: TestClient):
    agent_id = "win-dev-01"
    raw = _agent(client, agent_id)
    agent = {"Authorization": f"Bearer {raw}"}
    _email, reader = _user("staff", "mfg_reader")
    _admin_email, admin = _user("admin", "mfg_admin")

    assert client.post("/api/v1/forge/agents", headers=_auth(reader), json={"agent_id": "other", "name": "Other"}).status_code == 404
    first = {
        "schema_version": "forge.monitor.v1",
        "agent_id": agent_id,
        "ts_utc": _stamp(),
        "uptime_s": 90,
        "publish_every_s": 30,
        "offline_if_older_than_s": 120,
        "revision": "beat-1",
    }
    beat = client.post("/api/v1/forge/agents/heartbeat", headers=agent, json=first)
    assert beat.status_code == 200, beat.text
    assert beat.json()["duplicate"] is False
    service.reset_limits()
    replay = client.post("/api/v1/forge/agents/heartbeat", headers=agent, json=first)
    assert replay.status_code == 200
    assert replay.json()["duplicate"] is True

    status = client.post("/api/v1/forge/status", headers=agent, json=_status(agent_id, "snap-1"))
    assert status.status_code == 200, status.text
    service.reset_limits()
    view = client.get("/api/v1/forge/monitor", headers=_auth(reader)).json()
    assert view["connection"]["state"] == "online"
    assert view["connection"]["demonstration"] is False
    assert view["connection"]["publisher"] == "windows-service"
    assert view["tests"]["state"] == "not_reported"
    assert view["tests"]["passed"] is None
    assert view["operation"]["progress"] is None
    assert view["operation"]["application"] == "CLO3D"
    assert view["applications"]["state"] == "reported"
    assert view["owner_actions"]["state"] == "not_reported"

    counted = _status(
        agent_id,
        "snap-2",
        development={
            "session": "sess-1",
            "phase": "Phase 0",
            "milestone": "Forge Monitor",
            "task": "Count a finished run",
            "tests": {"passed": 0, "failed": 0, "running": 0},
            "plan": ["Keep the bridge heartbeating"],
        },
        owner_actions=[{"id": "action01ab", "message": "Confirm the fabric", "state": "open"}],
        notifications=[{"id": "notice01ab", "ts_utc": _stamp(), "type": "warning", "severity": "warning", "message": "Bridge heartbeat is old"}],
        demonstration=True,
        publisher="claude-snapshot",
    )
    posted = client.post("/api/v1/forge/status", headers={**agent, "Idempotency-Key": "snap-2"}, json=counted)
    assert posted.status_code == 200, posted.text
    service.reset_limits()
    again = client.post("/api/v1/forge/status", headers={**agent, "Idempotency-Key": "snap-2"}, json=counted)
    assert again.json()["duplicate"] is True
    changed = dict(counted)
    changed["development"] = dict(counted["development"], task="Different task")
    conflict = client.post("/api/v1/forge/status", headers=agent, json=changed)
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "revision_conflict"
    stale = _status(agent_id, "snap-3", generated_at_utc=_stamp(-120), generated_at=_stamp(-120))
    rejected = client.post("/api/v1/forge/status", headers=agent, json=stale)
    assert rejected.status_code == 400
    assert rejected.json()["error"]["code"] == "stale_timestamp"

    view = client.get("/api/v1/forge/monitor", headers=_auth(reader)).json()
    assert view["tests"]["state"] == "reported"
    assert view["tests"]["passed"] == 0
    assert view["tests"]["failed"] == 0
    assert view["owner_actions"]["open_count"] == 1
    assert view["alerts"]["warning"] == 1
    assert view["connection"]["demonstration"] is True
    assert view["connection"]["publisher"] == "claude-snapshot"
    assert view["roadmap"]["plan"] == ["Keep the bridge heartbeating"]
    assert view["roadmap"]["phases"] == []

    assert client.post(f"/api/v1/forge/owner-actions/action01ab/resolve", headers=_auth(reader)).status_code == 404
    resolved = client.post("/api/v1/forge/owner-actions/action01ab/resolve", headers=_auth(admin))
    assert resolved.status_code == 200, resolved.text
    view = client.get("/api/v1/forge/monitor", headers=_auth(reader)).json()
    assert view["owner_actions"]["open_count"] == 0
    assert view["owner_actions"]["items"][0]["state"] == "resolved"
    assert view["owner_actions"]["items"][0]["origin"] == "staff"

    event = {
        "schema_version": "forge.monitor.v1",
        "agent_id": agent_id,
        "events": [{"id": "event0001", "ts_utc": _stamp(), "type": "activity", "source": "claude", "message": "Pattern created", "session_id": "sess-1"}],
    }
    created = client.post("/api/v1/forge/events", headers=agent, json=event)
    assert created.status_code == 200, created.text
    assert created.json()["created"] == 1
    duplicate = client.post("/api/v1/forge/events", headers=agent, json=event)
    assert duplicate.json()["duplicates"] == 1
    event["events"][0]["message"] = "A different message"
    assert client.post("/api/v1/forge/events", headers=agent, json=event).status_code == 409

    blob = b"\xff\xd8\xff\xe0" + b"\x00" * 32
    digest = hashlib.sha256(blob).hexdigest()
    uploaded = client.post(
        "/api/v1/forge/screenshots",
        headers=agent,
        files={"image": ("../../secret.jpg", blob, "image/jpeg")},
        data={"kind": "screenshot", "app": "CLO3D", "captured_at_utc": _stamp(), "source": "window", "sha256": digest},
    )
    assert uploaded.status_code == 200, uploaded.text
    shot_id = uploaded.json()["id"]
    stored = SessionLocal()
    try:
        row = stored.get(ForgeScreenshot, shot_id)
        assert row is not None
        assert row.storage_key.startswith("forge-monitor/")
        assert "secret" not in row.storage_key
    finally:
        stored.close()
    image = client.get(f"/api/v1/forge/screenshots/{shot_id}", headers=_auth(reader))
    assert image.status_code == 200
    assert image.headers["content-type"].startswith("image/jpeg")
    assert client.get(f"/api/v1/forge/screenshots/{shot_id}").status_code == 401
    mismatch = client.post(
        "/api/v1/forge/screenshots",
        headers=agent,
        files={"image": ("shot.jpg", blob, "image/jpeg")},
        data={"kind": "screenshot", "captured_at_utc": _stamp(), "sha256": "a" * 64, "app": "CLO3D", "source": "window"},
    )
    assert mismatch.status_code == 400
    assert mismatch.json()["error"]["code"] == "sha256_mismatch"
    service.reset_limits()
    rejected_type = client.post(
        "/api/v1/forge/screenshots",
        headers=agent,
        files={"image": ("shot.jpg", b"not an image", "image/jpeg")},
        data={"kind": "screenshot", "captured_at_utc": _stamp(), "sha256": hashlib.sha256(b"not an image").hexdigest(), "app": "CLO3D", "source": "window"},
    )
    assert rejected_type.status_code == 400
    assert rejected_type.json()["error"]["code"] == "unsupported_image"

    commands = client.get("/api/v1/forge/commands", headers=agent)
    assert commands.status_code == 200
    assert commands.json()["pull_enabled"] is False
    assert commands.json()["commands"] == []
    assert client.post("/api/v1/forge/commands", headers=agent, json={"type": "shell"}).status_code == 405

    prefs = client.post("/api/v1/forge/notifications/preferences", headers=_auth(reader), json={"in_app": True})
    assert prefs.json()["push_available"] is False

    wrong = _status("someone-else", "snap-9")
    assert client.post("/api/v1/forge/status", headers=agent, json=wrong).status_code == 403
    assert client.post("/api/v1/forge/agents/heartbeat", json=first).status_code == 401
    revoked = client.post(f"/api/v1/forge/agents/{agent_id}/revoke", headers=_auth(admin))
    assert revoked.status_code == 200
    assert client.post("/api/v1/forge/agents/heartbeat", headers=agent, json=first).status_code == 401


def test_live_snapshot_shape_is_shown_without_inventing_a_bar(client: TestClient):
    raw = _agent(client, "win-dev-live")
    agent = {"Authorization": f"Bearer {raw}"}
    _email, reader = _user("staff", "mfg_reader")
    body = {
        "schema_version": "forge.monitor.v1",
        "agent_id": "win-dev-live",
        "session_id": "sess-live",
        "revision": "live-1",
        "generated_at_utc": _stamp(),
        "generated_at": _stamp(),
        "publisher": "claude-snapshot",
        "computer_state": "online",
        "offline_after_s": 120,
        "monitor_uptime_s": 600,
        "operation": None,
        "progress": "6 of 11 planned tasks done (55%)",
        "development": {
            "session_id": "sess-live",
            "phase": "Phase 0 - Forge Monitor",
            "milestone": "Forge Monitor 0.1 live",
            "task": "Publish the snapshot",
            "application": "CLO3D",
            "next_operation": "Wait for the bridge",
            "remaining_tasks": ["Install the monitor service"],
            "tests": {"passed": 11, "failed": 0},
        },
        "applications": [],
        "owner_actions": [],
        "warnings": [],
        "errors": [],
        "notifications": [],
    }
    posted = client.post("/api/v1/forge/status", headers=agent, json=body)
    assert posted.status_code == 200, posted.text
    view = client.get("/api/v1/forge/monitor", headers=_auth(reader)).json()
    assert view["connection"]["publisher"] == "claude-snapshot"
    assert view["connection"]["reported_state"] == "online"
    assert view["connection"]["session_id"] == "sess-live"
    assert view["connection"]["uptime_seconds"] == 600
    assert view["phase"] == "Phase 0 - Forge Monitor"
    assert view["tests"]["passed"] == 11
    assert view["tests"]["failed"] == 0
    assert view["tests"]["running"] is None
    assert view["operation"]["progress"] is None
    assert view["operation"]["progress_text"] == "6 of 11 planned tasks done (55%)"
    assert view["operation"]["application"] == "CLO3D"
    assert view["roadmap"]["plan"] == ["Install the monitor service"]
    assert view["roadmap"]["phases"] == []
    assert view["owner_actions"]["open_count"] == 0


def test_reports_are_rate_limited(client: TestClient):
    raw = _agent(client, "win-dev-rate")
    agent = {"Authorization": f"Bearer {raw}"}
    first = {"schema_version": "forge.monitor.v1", "agent_id": "win-dev-rate", "ts_utc": _stamp(), "uptime_s": 1, "publish_every_s": 30, "offline_if_older_than_s": 120, "revision": "rate-1"}
    second = dict(first, revision="rate-2", uptime_s=2)
    assert client.post("/api/v1/forge/agents/heartbeat", headers=agent, json=first).status_code == 200
    limited = client.post("/api/v1/forge/agents/heartbeat", headers=agent, json=second)
    assert limited.status_code == 429
    assert limited.json()["error"]["retry_after_s"] >= 1


def test_screenshot_size_limit(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(service, "MAX_IMAGE_BYTES", 8)
    raw = _agent(client, "win-dev-size")
    blob = b"\xff\xd8\xff" + b"0123456789"
    response = client.post(
        "/api/v1/forge/screenshots",
        headers={"Authorization": f"Bearer {raw}"},
        files={"image": ("shot.jpg", blob, "image/jpeg")},
        data={"kind": "3d", "captured_at_utc": _stamp(), "sha256": hashlib.sha256(blob).hexdigest(), "app": "CLO3D", "source": "export"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "image_too_large"


def test_owner_issues_the_waiting_agent_once(client: TestClient):
    assert client.get("/api/v1/forge").status_code == 401
    assert client.post("/api/v1/forge").status_code == 401
    assert client.get("/api/v1/forge/").status_code == 401
    assert client.get("/forge/agents", follow_redirects=False).status_code == 302
    _reader_email, reader = _user("staff", "mfg_reader")
    denied = client.post(
        "/api/v1/forge/agents",
        headers=_auth(reader),
        json={"agent_id": "forge-agent-51982cd23578", "name": "Claude Windows monitor"},
    )
    assert denied.status_code == 404
    email, _admin = _user("admin", "mfg_admin")
    assert client.post("/api/auth/token", data={"username": email, "password": "test-pass-123"}).status_code == 200
    page = client.get("/forge/agents")
    assert page.status_code == 200
    assert "forge-agent-51982cd23578" in page.text
    assert "shown once" in page.text
    created = client.post("/api/v1/forge/agents", json={"agent_id": "forge-agent-51982cd23578", "name": "Claude Windows monitor"})
    assert created.status_code == 200, created.text
    token = created.json()["token"]
    assert token.startswith("hfm_")
    assert created.json()["token_shown_once"] is True
    listed = client.get("/api/v1/forge/agents")
    assert token not in listed.text
    assert "forge-agent-51982cd23578" in listed.text
    again = client.post("/api/v1/forge/agents", json={"agent_id": "forge-agent-51982cd23578", "name": "Claude Windows monitor"})
    assert again.status_code == 409
    beat = {
        "schema_version": "forge.monitor.v1",
        "agent_id": "forge-agent-51982cd23578",
        "ts_utc": _stamp(),
        "uptime_s": 1,
        "publish_every_s": 30,
        "offline_if_older_than_s": 120,
        "revision": "beat-1",
    }
    assert client.post("/api/v1/forge/agents/heartbeat", headers={"Authorization": f"Bearer {token}"}, json=beat).status_code == 200
    assert client.post("/api/v1/forge/agents/forge-agent-51982cd23578/revoke").status_code == 200
    assert client.post("/api/v1/forge/agents/heartbeat", headers={"Authorization": f"Bearer {token}"}, json=beat).status_code == 401


def test_forge_home_is_staff_only_and_honest(client: TestClient):
    forge = {"host": "forge.hoodooak.com"}
    signed_out = client.get("/", headers=forge, follow_redirects=False)
    assert signed_out.status_code == 302
    assert "login" in signed_out.headers["location"]
    www = client.get("/", headers={"host": "www.hoodooak.com"})
    assert www.status_code == 200
    assert "Hoodoo Alaska" in www.text
    assert "HOODOO FORGE" not in www.text
    email, _token = _user("staff", "mfg_reader")
    assert client.post("/api/auth/token", data={"username": email, "password": "test-pass-123"}).status_code == 200
    page = client.get("/forge")
    assert page.status_code == 200
    assert "HOODOO" in page.text
    home = client.get("/", headers=forge, follow_redirects=False)
    assert home.status_code == 302
    assert home.headers["location"] == "/forge"
    body = client.get("/api/v1/forge/home").json()
    assert body["sections"]["scheduling"]["state"] == "not_available"
    assert body["sections"]["scheduling"]["count"] is None
    assert body["connectors"]["state"] == "not_available"
    names = {item["id"]: item["state"] for item in body["modules"]}
    assert names["forge.monitor"] == "available"
    assert names["forge.cost"] == "available"
    assert names["forge.stitch"] == "not_available"
    assert names["forge.connect"] == "not_available"
    stated = " ".join(item["unknown"] or "" for item in body["sections"]["equipment"]["stated"])
    assert "unverified" in stated
    assert "pending" in stated
    assert any(item["name"] == "Epson SureColor F6200" for item in body["sections"]["equipment"]["stated"])
    _customer, customer = _user("customer")
    assert client.get("/api/v1/forge/home", headers=_auth(customer)).status_code == 404


def test_forge_host_serves_the_login_form(client: TestClient):
    forge = client.get("/login", headers={"host": "forge.hoodooak.com"})
    www = client.get("/login", headers={"host": "www.hoodooak.com"})
    assert forge.status_code == 200
    assert www.status_code == 200
    assert "Sign in" in forge.text
    assert "Sign in" in www.text


def test_alert_retry_is_idempotent_and_every_severity_counts(client: TestClient):
    _email, reader = _user("staff", "mfg_reader")
    token = _agent(client, "forge-agent-51982cd23578")
    status = _status(
        "forge-agent-51982cd23578",
        "insta-1",
        notifications=[
            {"id": "alert0001", "ts_utc": _stamp(), "type": "warning", "severity": "high", "message": "Laser door is open"},
            {"id": "alert0002", "severity": "normal", "message": "Shift note"},
            {"id": "alert0003", "severity": "warning", "message": "Low thread"},
        ],
        development={"task": "Watch the bridge", "task_started": _stamp()},
    )
    posted = client.post("/api/v1/forge/status", headers={"Authorization": f"Bearer {token}"}, json=status)
    assert posted.status_code == 200, posted.text
    service.reset_limits()
    replay = client.post(
        "/api/v1/forge/alerts",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "schema_version": "forge.monitor.v1",
            "agent_id": "forge-agent-51982cd23578",
            "events": [
                {
                    "id": "alert0001",
                    "ts_utc": _stamp(),
                    "type": "alert",
                    "source": "forge.monitor",
                    "session_id": "sess-9",
                    "severity": "high",
                    "message": "Laser door is open",
                }
            ],
        },
    )
    assert replay.status_code == 200, replay.text
    assert replay.json()["created"] == 0
    assert replay.json()["duplicates"] == 1
    changed = client.post(
        "/api/v1/forge/alerts",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "schema_version": "forge.monitor.v1",
            "agent_id": "forge-agent-51982cd23578",
            "events": [{"id": "alert0001", "ts_utc": _stamp(), "message": "A different alert"}],
        },
    )
    assert changed.status_code == 409
    view = client.get("/api/v1/forge/monitor", headers=_auth(reader)).json()
    assert view["alerts"]["critical"] == 1
    assert view["alerts"]["warning"] == 1
    assert view["alerts"]["info"] == 1
    assert view["alerts"]["critical"] + view["alerts"]["warning"] + view["alerts"]["info"] == len(view["alerts"]["items"])
    assert view["current_task"]["state"] == "current"
    assert view["current_task"]["at"]


def test_primary_card_stays_on_north_and_old_tasks_are_labeled(client: TestClient):
    _email, reader = _user("staff", "mfg_reader")
    north = _agent(client, "forge-agent-51982cd23578")
    _admin_email, admin = _user("admin", "mfg_admin")
    laptop = client.post(
        "/api/v1/forge/agents",
        headers=_auth(admin),
        json={"agent_id": "forge-agent-hoodoo-laptop", "name": "HOODOO-LAPTOP"},
    )
    assert laptop.status_code == 200, laptop.text
    laptop_token = laptop.json()["token"]
    north_status = _status(
        "forge-agent-51982cd23578",
        "north-1",
        development={"task": "Waiting for the credential", "task_started": _stamp(-10)},
    )
    assert client.post("/api/v1/forge/status", headers={"Authorization": f"Bearer {north}"}, json=north_status).status_code == 200
    service.reset_limits()
    laptop_status = _status(
        "forge-agent-hoodoo-laptop",
        "lap-1",
        development={"task": "Laptop took over", "task_started": _stamp()},
    )
    assert client.post("/api/v1/forge/status", headers={"Authorization": f"Bearer {laptop_token}"}, json=laptop_status).status_code == 200
    view = client.get("/api/v1/forge/monitor", headers=_auth(reader)).json()
    assert view["connection"]["agent_id"] == "forge-agent-51982cd23578"
    assert view["current_task"]["state"] == "last_known"
    assert view["current_task"]["text"] == "Waiting for the credential"
    assert view["task"] == "Waiting for the credential"
    primary = [row for row in view["workstations"] if row["primary"]]
    assert len(primary) == 1
    assert primary[0]["agent_id"] == "forge-agent-51982cd23578"
    laptop_row = next(row for row in view["workstations"] if row["agent_id"] == "forge-agent-hoodoo-laptop")
    assert laptop_row["primary"] is False
    assert laptop_row["name"] == "HOODOO-LAPTOP"
    assert laptop_row["task"]["text"] == "Laptop took over"
    assert laptop_row["task"]["state"] == "current"


def test_missing_task_is_idle_or_unknown(client: TestClient):
    _email, reader = _user("staff", "mfg_reader")
    token = _agent(client, "win-dev-01")
    before = client.get("/api/v1/forge/monitor", headers=_auth(reader)).json()
    assert before["current_task"]["state"] == "unknown"
    assert before["current_task"]["text"] is None
    quiet = _status("win-dev-01", "quiet-1", development={"task": ""}, operation=None, progress=None)
    assert client.post("/api/v1/forge/status", headers={"Authorization": f"Bearer {token}"}, json=quiet).status_code == 200
    after = client.get("/api/v1/forge/monitor", headers=_auth(reader)).json()
    assert after["current_task"]["state"] == "idle"
    assert after["current_task"]["at"]


def test_vault_materials_and_equipment_read_stored_rows(client: TestClient):
    for path in ("/forge/vault", "/forge/materials", "/forge/equipment"):
        signed_out = client.get(path, follow_redirects=False)
        assert signed_out.status_code == 302
        assert "login" in signed_out.headers["location"]
    _customer, customer = _user("customer")
    assert client.get("/api/v1/forge/vault", headers=_auth(customer)).status_code == 404
    email, _reader = _user("staff", "mfg_reader")
    assert client.post("/api/auth/token", data={"username": email, "password": "test-pass-123"}).status_code == 200
    suffix = uuid4().hex[:8]
    db = SessionLocal()
    try:
        before_equipment = int(db.scalar(select(func.count()).select_from(MfgEquipment)) or 0)
        category = MfgProductCategory(code=f"cat-{suffix}", name="Test category")
        db.add(category)
        db.flush()
        db.add(
            MfgProduct(
                category_id=category.id,
                code=f"prd-{suffix}",
                name="Staged test product",
                product_type="manufactured",
                fulfillment_type="made_to_order",
                organization_stage="in_work",
            )
        )
        cloth = MfgMaterialCategory(code=f"mat-{suffix}", name="Test cloth")
        db.add(cloth)
        db.flush()
        material = MfgMaterial(category_id=cloth.id, code=f"cloth-{suffix}", name="Unpriced cloth", status="active")
        db.add(material)
        db.flush()
        db.add(MfgMaterialVariant(material_id=material.id, code="plain"))
        db.commit()
    finally:
        db.close()
    vault = client.get("/api/v1/forge/vault").json()
    assert vault["stages"]["in_work"] >= 1
    assert vault["stages"]["production"] + vault["stages"]["in_work"] + vault["stages"]["archive"] + vault["stages"]["unstaged"] == len(vault["products"])
    staged = next(item for item in vault["products"] if item["code"] == f"prd-{suffix}")
    assert staged["organization_stage"] == "in_work"
    assert "path" not in staged
    materials = client.get("/api/v1/forge/materials").json()
    assert materials["inventory"] is None
    cloth_row = next(item for item in materials["items"] if item["code"] == f"cloth-{suffix}")
    assert cloth_row["variants"][0]["purchase_cost"] is None
    assert cloth_row["variants"][0]["width"] is None
    assert cloth_row["variants"][0]["color"] is None
    equipment = client.get("/api/v1/forge/equipment").json()
    assert equipment["count"] == len(equipment["items"])
    assert equipment["count"] == before_equipment
    assert all(item["name"] != "Epson SureColor F6200" for item in equipment["items"])
    heat = next(item for item in equipment["stated"] if item["name"] == "Heat transfer")
    assert heat["known"] is None
    page = client.get("/forge/vault")
    assert page.status_code == 200
    assert "Forge Vault" in page.text or "library.js" in page.text
    www = client.get("/", headers={"host": "www.hoodooak.com"})
    assert "Hoodoo Alaska" in www.text
    assert "HOODOO FORGE" not in www.text


def test_config_flow_cost_and_qc_read_stored_rows(client: TestClient):
    paths = ("/forge/config", "/forge/fit", "/forge/flow", "/forge/approve", "/forge/cost", "/forge/qc", "/forge/stitch")
    for path in paths:
        signed_out = client.get(path, follow_redirects=False)
        assert signed_out.status_code == 302
        assert "login" in signed_out.headers["location"]
    _customer, customer = _user("customer")
    assert client.get("/api/v1/forge/cost", headers=_auth(customer)).status_code == 404
    email, _reader = _user("staff", "mfg_reader")
    assert client.post("/api/auth/token", data={"username": email, "password": "test-pass-123"}).status_code == 200
    suffix = uuid4().hex[:8]
    db = SessionLocal()
    try:
        category = MfgProductCategory(code=f"cfg-{suffix}", name="Config category")
        db.add(category)
        db.flush()
        product = MfgProduct(
            category_id=category.id,
            code=f"cfg-{suffix}",
            name="Configurable gauntlet",
            product_type="manufactured",
            fulfillment_type="made_to_order",
        )
        db.add(product)
        db.flush()
        db.add(MfgConfigProduct(product_id=product.id, mode="quote_only", published=False, base_price=None))
        buyer = MfgCustomer(kind="individual", name=f"Fit {suffix}")
        db.add(buyer)
        db.flush()
        db.add(MfgMeasurement(customer_id=buyer.id, name=f"Hands {suffix}", payload={"cuff": None}))
        db.add(MfgProductRevision(product_id=product.id, revision_number=1, status="draft"))
        bom = MfgBom(product_id=product.id, name=f"BOM {suffix}")
        db.add(bom)
        db.flush()
        revision = MfgBomRevision(bom_id=bom.id, revision=1, status="draft")
        db.add(revision)
        db.flush()
        db.add(
            MfgCostSnapshot(
                product_id=product.id,
                bom_revision_id=revision.id,
                batch_qty=Decimal("1"),
                material_cost=None,
                labor_cost=None,
                setup_cost=None,
                unit_cost=None,
                cost_state="unknown",
            )
        )
        db.commit()
    finally:
        db.close()
    config = client.get("/api/v1/forge/config").json()
    assert any(f"cfg-{suffix}" in item and "base price not configured" in item for item in config["sections"][0]["items"])
    assert "gauntlets" in config["note"]
    fit = client.get("/api/v1/forge/fit").json()
    assert any(f"Hands {suffix}" in item and "cuff: unknown" in item for item in fit["sections"][0]["items"])
    cost = client.get("/api/v1/forge/cost").json()
    snapshot = next(item for item in cost["sections"][2]["items"] if f"cfg-{suffix}" in item)
    assert "unit not configured" in snapshot
    assert "0.00" not in snapshot
    approve = client.get("/api/v1/forge/approve").json()
    assert any(f"cfg-{suffix}" in item and "not approved" in item for item in approve["sections"][0]["items"])
    stitch = client.get("/api/v1/forge/stitch").json()
    assert stitch["state"] == "not_available"
    assert stitch["sections"][0]["items"] == []
    flow = client.get("/api/v1/forge/flow").json()
    assert "not operational" in flow["note"]
    page = client.get("/forge/cost")
    assert page.status_code == 200
    assert "library.js" in page.text


def test_connect_stays_unavailable_and_patterns_read_stored_rows(client: TestClient):
    for path in ("/forge/connect", "/forge/patterns"):
        signed_out = client.get(path, follow_redirects=False)
        assert signed_out.status_code == 302
        assert "login" in signed_out.headers["location"]
    _customer, customer = _user("customer")
    assert client.get("/api/v1/forge/connect", headers=_auth(customer)).status_code == 404
    email, _reader = _user("staff", "mfg_reader")
    assert client.post("/api/auth/token", data={"username": email, "password": "test-pass-123"}).status_code == 200
    suffix = uuid4().hex[:8]
    db = SessionLocal()
    try:
        db.add(MfgPattern(code=f"pat-{suffix}", name="Stored draft", pattern_type="master", status="draft"))
        db.commit()
    finally:
        db.close()
    connect = client.get("/api/v1/forge/connect").json()
    assert connect["state"] == "not_available"
    assert connect["schema_version"] == "forge.connect.v1"
    assert connect["sections"][0]["items"] == []
    planned = connect["sections"][1]["items"]
    assert planned
    assert all("not operational" in item and "no jobs stored" in item for item in planned)
    assert all("running" not in item for item in planned)
    patterns = client.get("/api/v1/forge/patterns").json()
    row = next(item for item in patterns["sections"][0]["items"] if f"pat-{suffix}" in item)
    assert "draft" in row
    assert "no stored size names" in row
    assert "approve" in patterns["note"]
    home = client.get("/api/v1/forge/home").json()
    assert home["connectors"]["state"] == "not_available"
    assert home["connectors"]["href"] == "/forge/connect"
    assert client.get("/forge/connect").status_code == 200
    assert client.get("/forge/stitch").status_code == 200


def test_suppliers_and_requirements_read_stored_rows(client: TestClient):
    for path in ("/forge/suppliers", "/forge/requirements"):
        signed_out = client.get(path, follow_redirects=False)
        assert signed_out.status_code == 302
        assert "login" in signed_out.headers["location"]
    _customer, customer = _user("customer")
    assert client.get("/api/v1/forge/suppliers", headers=_auth(customer)).status_code == 404
    email, _reader = _user("staff", "mfg_reader")
    assert client.post("/api/auth/token", data={"username": email, "password": "test-pass-123"}).status_code == 200
    suffix = uuid4().hex[:8]
    db = SessionLocal()
    try:
        category = MfgProductCategory(code=f"req-{suffix}", name="Requirement category")
        db.add(category)
        db.flush()
        product = MfgProduct(
            category_id=category.id,
            code=f"req-{suffix}",
            name="Requirement product",
            product_type="manufactured",
            fulfillment_type="made_to_order",
        )
        db.add(product)
        db.flush()
        db.add(MfgSupplier(code=f"sup-{suffix}", name=f"Unlisted {suffix}", active=True))
        db.add(
            MfgProductRequirement(
                product_id=product.id,
                section_code="cut",
                section_name="Cutting",
                item_code=f"item-{suffix}",
                title="Stored step",
                status="not_started",
            )
        )
        db.commit()
    finally:
        db.close()
    suppliers = client.get("/api/v1/forge/suppliers").json()
    row = next(item for item in suppliers["sections"][0]["items"] if f"sup-{suffix}" in item)
    assert "email not recorded" in row
    assert "@" not in row
    requirements = client.get("/api/v1/forge/requirements").json()
    assert any(item.startswith("not_started") for item in requirements["sections"][0]["items"])
    assert requirements["sections"][1]["items"] == []
    assert "percentage" in requirements["note"]
    assert "0%" not in requirements["note"]
    home = client.get("/api/v1/forge/home").json()
    assert home["sections"]["development"]["href"] == "/forge/requirements"


def test_package_001_pages_stay_staff_only(client: TestClient):
    for path in ("/forge", "/forge/products", "/forge/products/not-a-record", "/forge/materials", "/forge/shell.js", "/forge/products.js", "/forge/orders", "/forge/production", "/forge/orders.js", "/forge/production.js"):
        assert client.get(path, follow_redirects=False).status_code == 302
    email, _token = _user("staff", "mfg_reader")
    signed = client.post("/api/auth/token", data={"username": email, "password": "test-pass-123"})
    assert signed.status_code == 200
    home = client.get("/forge")
    assert home.status_code == 200
    assert "hf-main" in home.text
    assert "Manufacturing Dashboard" in home.text
    products = client.get("/forge/products")
    assert products.status_code == 200
    assert "Loading products" in products.text
    workspace = client.get("/forge/products/not-a-record")
    assert workspace.status_code == 200
    assert "products.js" in workspace.text
    shell = client.get("/forge/shell.js")
    assert "Dashboard" in shell.text
    assert "Not staged" not in shell.text
    library = client.get("/forge/materials")
    assert "hf-main" in library.text
    store = client.get("/")
    assert "HOODOO FORGE" not in store.text
    assert client.get("/forge/orders").status_code == 200
    assert "Loading orders" in client.get("/forge/orders").text
    assert "Orders and approvals" in client.get("/forge/orders.js").text
    assert "Save schedule" in client.get("/forge/production.js").text
