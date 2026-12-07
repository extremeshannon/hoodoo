"""Infrastructure view: explicit states, honest telemetry, derived restarts, read-only access."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.database import SessionLocal
from app.forge import infrastructure, service
from app.forge.models import ForgeAgent, ForgeDocument
from app.mfg.models import MfgRole, MfgUserRole
from app.models import User
from app.security import create_access_token, hash_password

NORTH = "forge-agent-51982cd23578"
FORGE = "forge-agent-hoodoo-forge"
BASE = "forge-agent-hoodoo-base"


@pytest.fixture(autouse=True)
def clean(client):
    db = SessionLocal()
    try:
        for table in ("forge_notification_prefs", "forge_action_resolutions", "forge_screenshots", "forge_events", "forge_documents", "forge_agents"):
            db.execute(text(f"DELETE FROM {table}"))
        db.commit()
    finally:
        db.close()
    service.reset_limits()
    yield
    service.reset_limits()


def _token(role: str, mfg: str | None) -> str:
    db = SessionLocal()
    try:
        address = f"{role}-{uuid4().hex[:8]}@example.com"
        user = User(email=address, username=address.split("@")[0][:32], hashed_password=hash_password("test-pass-123"), role=role, full_name="T")
        db.add(user)
        db.commit()
        db.refresh(user)
        if mfg:
            row = db.scalar(select(MfgRole).where(MfgRole.code == mfg))
            db.add(MfgUserRole(user_id=user.id, role_id=row.id))
            db.commit()
        return create_access_token(user.id, {"role": user.role, "cv": user.credential_version})
    finally:
        db.close()


def _h(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _register(client: TestClient, agent_id: str, name: str) -> dict:
    admin = _token("admin", "mfg_admin")
    created = client.post("/api/v1/forge/agents", headers=_h(admin), json={"agent_id": agent_id, "name": name})
    assert created.status_code == 200, created.text
    return _h(created.json()["token"])


_counter = {"n": 0}


def _beat(client, auth, agent_id, computer, *, telemetry=None, minutes=0, instance="aaa111", pid=100, extra=None):
    _counter["n"] += 1
    body = {
        "schema_version": "forge.monitor.v1",
        "agent_id": agent_id,
        "computer": computer,
        "revision": f"{instance}-{_counter['n']:06d}",
        "ts_utc": (datetime.now(UTC) + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "uptime_s": 300.0,
        "monitor_pid": pid,
        "publish_every_s": 30,
        "offline_if_older_than_s": 120,
        **(extra or {}),
    }
    if telemetry is not None:
        body["telemetry"] = telemetry
    service.reset_limits()
    response = client.post("/api/v1/forge/agents/heartbeat", headers=auth, json=body)
    assert response.status_code == 200, response.text


def _tel(boot_minutes_ago=600, cpu=12.5, **extra):
    now = datetime.now(UTC)
    boot = now - timedelta(minutes=boot_minutes_ago)
    return {
        "schema": "forge.host.telemetry.v1",
        "collected_at_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "boot_time_utc": boot.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "uptime_s": boot_minutes_ago * 60,
        "cpu": {"percent": cpu, "cores": 8},
        "memory": {"total_bytes": 16 * 2**30, "used_bytes": 4 * 2**30},
        "disks": [{"mount": "C:", "total_bytes": 1000, "used_bytes": 250}],
        "gpus": [],
        "previous_shutdown": "unknown",
        **extra,
    }


def _status(client) -> dict:
    response = client.get("/api/v1/forge/infrastructure", headers=_h(_token("staff", "mfg_reader")))
    assert response.status_code == 200, response.text
    return response.json()


def _by_name(report, name):
    return next(item for item in report["computers"] if item["name"] == name)


def test_unregistered_and_unverified_are_not_offline_and_never_zero(client):
    report = _status(client)
    assert len(report["computers"]) == 4
    assert [c["state"] for c in report["computers"]] == ["unregistered"] * 4
    base = _by_name(report, "HOODOO-BASE")
    assert base["hardware"]["cpu"]["percent"] is None and base["hardware"]["state"] == "not_reported"
    assert base["uptime"]["computer_seconds"] is None and base["uptime"]["restarts_7d"] is None
    assert report["summary"]["offline"] == 0
    _register(client, FORGE, "HOODOO-FORGE")
    assert _by_name(_status(client), "HOODOO-FORGE")["state"] == "unverified"


def test_legacy_registration_is_listed_as_superseded_and_does_not_make_base_registered(client):
    _register(client, "claude-windows-monitor", "Claude Windows monitor")
    report = _status(client)
    assert _by_name(report, "HOODOO-BASE")["state"] == "unregistered"
    row = next(item for item in report["registrations"] if item["agent_id"] == "claude-windows-monitor")
    assert row["status"] == "superseded" and row["computer"] == "HOODOO-BASE"
    db = SessionLocal()
    try:
        assert db.scalar(select(ForgeAgent).where(ForgeAgent.agent_id == "claude-windows-monitor")) is not None  # audit row kept
    finally:
        db.close()


def test_heartbeat_without_telemetry_is_online_with_utilization_not_reported(client):
    auth = _register(client, NORTH, "HOODOO-NORTH")
    _beat(client, auth, NORTH, "HOODOO-NORTH")
    north = _by_name(_status(client), "HOODOO-NORTH")
    assert north["state"] == "online" and north["monitoring"]["collector"] == "heartbeat_only"
    assert north["hardware"]["cpu"] == {"state": "not_reported", "percent": None, "cores": None}
    assert north["hardware"]["memory"]["percent"] is None
    assert north["uptime"]["computer_seconds"] is None and north["uptime"]["monitor_seconds"] == 300
    assert any(w["code"] == "telemetry_missing" for w in north["warnings"]["items"])
    assert north["warnings"]["count"] == 0  # a missing-telemetry notice is not a warning count


def test_telemetry_is_reported_and_invalid_values_are_dropped_not_zeroed(client):
    auth = _register(client, FORGE, "HOODOO-FORGE")
    _beat(client, auth, FORGE, "HOODOO-FORGE", telemetry=_tel(cpu=0))
    forge = _by_name(_status(client), "HOODOO-FORGE")
    hw = forge["hardware"]
    assert hw["state"] == "reported" and hw["cpu"]["percent"] == 0.0 and hw["cpu"]["state"] == "reported"  # a real zero is shown
    assert hw["memory"]["percent"] == 25.0 and hw["disks"]["items"][0]["percent"] == 25.0
    assert hw["gpu"]["state"] == "unsupported"
    assert forge["uptime"]["computer_seconds"] == 600 * 60
    bad = _tel(cpu=140)
    bad["memory"] = {"total_bytes": 100, "used_bytes": -5}
    bad.pop("disks")
    _beat(client, auth, FORGE, "HOODOO-FORGE", telemetry=bad)
    hw = _by_name(_status(client), "HOODOO-FORGE")["hardware"]
    assert hw["cpu"]["percent"] is None and hw["cpu"]["state"] == "not_reported"
    assert hw["memory"]["percent"] is None and hw["disks"]["state"] == "not_reported" and hw["state"] == "not_reported"


def test_restart_and_unexpected_shutdown_are_derived_from_boot_time(client):
    auth = _register(client, FORGE, "HOODOO-FORGE")
    _beat(client, auth, FORGE, "HOODOO-FORGE", telemetry=_tel(boot_minutes_ago=600), minutes=-3)
    _beat(client, auth, FORGE, "HOODOO-FORGE", telemetry=_tel(boot_minutes_ago=1, previous_shutdown="unexpected"), minutes=0)
    forge = _by_name(_status(client), "HOODOO-FORGE")
    assert forge["uptime"]["restarts_7d"] == 1 and forge["uptime"]["unexpected_shutdowns_7d"] == 1
    assert forge["uptime"]["last_restart"]["type"] == "computer_unexpected_shutdown"
    assert forge["state"] == "restarting"  # booted a minute ago
    assert forge["warnings"]["count"] >= 1
    detail = client.get("/api/v1/forge/infrastructure/computers/hoodoo-forge?q=unexpected", headers=_h(_token("staff", "mfg_reader"))).json()["computer"]
    assert detail["events"]["total"] == 1 and detail["events"]["items"][0]["derived"] is True
    none = client.get("/api/v1/forge/infrastructure/computers/HOODOO-FORGE?q=zzzz", headers=_h(_token("staff", "mfg_reader"))).json()["computer"]
    assert none["events"]["total"] == 0


def test_stopped_application_and_monitor_restart_are_recorded_without_claiming_a_crash(client):
    auth = _register(client, FORGE, "HOODOO-FORGE")
    up = [{"name": "Claude", "running": True, "process_count": 2}]
    down = [{"name": "Claude", "running": False, "process_count": 0}]
    _beat(client, auth, FORGE, "HOODOO-FORGE", telemetry=_tel(applications=up), minutes=-2, instance="one111", pid=1)
    _beat(client, auth, FORGE, "HOODOO-FORGE", telemetry=_tel(applications=down), minutes=0, instance="two222", pid=2)
    forge = _by_name(_status(client), "HOODOO-FORGE")
    codes = {w["code"] for w in forge["warnings"]["items"]}
    assert "application_stopped" in codes
    detail = client.get("/api/v1/forge/infrastructure/computers/HOODOO-FORGE", headers=_h(_token("staff", "mfg_reader"))).json()["computer"]
    types = {item["type"] for item in detail["events"]["items"]}
    assert {"application_stopped", "monitor_restart"} <= types
    stopped = next(i for i in detail["events"]["items"] if i["type"] == "application_stopped")
    assert "Cause not known" in stopped["message"] and "crash" not in stopped["message"].lower()
    assert [a["state"] for a in forge["applications"]["items"]] == ["not running"]


def _age_heartbeat(agent_id: str, minutes: int, lifecycle: str | None = None) -> None:
    db = SessionLocal()
    try:
        agent = db.scalar(select(ForgeAgent).where(ForgeAgent.agent_id == agent_id))
        doc = db.scalar(select(ForgeDocument).where(ForgeDocument.agent_pk == agent.id, ForgeDocument.kind == "heartbeat"))
        doc.generated_at = datetime.now(UTC) - timedelta(minutes=minutes)
        if lifecycle:
            body = dict(doc.body)
            body["telemetry"] = {**body["telemetry"], "lifecycle": lifecycle}
            doc.body = body
        db.commit()
    finally:
        db.close()


@pytest.mark.parametrize("minutes,lifecycle,expected", [(1, None, "online"), (5, None, "stale"), (40, None, "offline"), (2, "restarting", "restarting"), (7, "shutting_down", "restarting")])
def test_connectivity_states(client, minutes, lifecycle, expected):
    auth = _register(client, FORGE, "HOODOO-FORGE")
    _beat(client, auth, FORGE, "HOODOO-FORGE", telemetry=_tel())
    _age_heartbeat(FORGE, minutes, lifecycle)
    forge = _by_name(_status(client), "HOODOO-FORGE")
    assert forge["state"] == expected
    if expected in {"stale", "offline"}:
        assert forge["hardware"]["current"] is False and forge["uptime"]["computer_seconds"] is None
        assert forge["uptime"]["computer_seconds_last_known"] is not None  # kept, labelled last known
        assert any(w["code"] == "no_heartbeat" for w in forge["warnings"]["items"])


def test_ai_agent_activity_is_separate_from_computer_state(client):
    developers = [{"id": "claude", "presence": "online", "activity": "working", "current_assignment": "fc-base-9", "last_heartbeat": "2026-12-07T06:00:00Z"}]
    old = (datetime.now(UTC) - timedelta(hours=9)).isoformat()
    rows = [{"key": "fc-base-9", "participant": "claude", "status": "open", "historical": False, "updated_at": old}]
    db = SessionLocal()
    try:
        report = infrastructure.build(db, developers, rows)
    finally:
        db.close()
    base = _by_name(report, "HOODOO-BASE")
    assert base["state"] == "unregistered"  # an AI heartbeat does not verify the computer
    assert base["ai_agents"][0]["presence"] == "online" and base["ai_agents"][0]["stale_assignments"] == ["fc-base-9"]
    assert any(w["code"] == "stale_assignment" for w in base["warnings"]["items"])
    assert any("does not verify" in note for note in base["notes"])
    assert report["summary"]["stale_assignments"] == 1


def test_times_are_utc_and_anchorage():
    moment = datetime(2026, 12, 7, 6, 0, 0, tzinfo=UTC)
    assert infrastructure.stamp(moment) == {"utc": "2026-12-07T06:00:00Z", "local": "2026-12-06 21:00:00 AKST"}
    assert infrastructure.stamp(None) == {"utc": None, "local": None}


def test_access_is_read_only_and_authenticated(client):
    assert client.get("/api/v1/forge/infrastructure").status_code in {401, 403}
    plain = _token("staff", None)
    assert client.get("/api/v1/forge/infrastructure", headers=_h(plain)).status_code in {403, 404}
    reader = _h(_token("staff", "mfg_reader"))
    assert client.get("/api/v1/forge/infrastructure/computers/NOPE", headers=reader).status_code == 404
    for method in (client.post, client.put, client.delete, client.patch):
        assert method("/api/v1/forge/infrastructure", headers=reader).status_code == 405
    body = client.get("/api/v1/forge/infrastructure", headers=reader).json()
    assert body["read_only"] is True and body["timezone"] == "America/Anchorage"
    assert "token" not in str(body).lower().replace("token_prefix", "")


def test_compact_form_for_the_command_status_document(client):
    auth = _register(client, FORGE, "HOODOO-FORGE")
    _beat(client, auth, FORGE, "HOODOO-FORGE", telemetry=_tel())
    db = SessionLocal()
    try:
        compact = infrastructure.compact(infrastructure.build(db, [], []))
    finally:
        db.close()
    forge = next(item for item in compact["computers"] if item["name"] == "HOODOO-FORGE")
    assert forge["cpu_percent"] == 12.5 and forge["state"] == "online"
    north = next(item for item in compact["computers"] if item["name"] == "HOODOO-NORTH")
    assert north["cpu_percent"] is None and north["state"] == "unregistered"


def test_north_keeps_its_monitor_registration_and_adds_a_separate_telemetry_identity(client):
    collector = "forge-agent-hoodoo-north-telemetry"
    monitor_auth = _register(client, NORTH, "HOODOO-NORTH")
    _beat(client, monitor_auth, NORTH, "HOODOO-NORTH", instance="mon111")
    before = _by_name(_status(client), "HOODOO-NORTH")
    assert before["agent_id"] == NORTH and before["monitoring"]["collector"] == "heartbeat_only"

    collector_auth = _register(client, collector, "HOODOO-NORTH telemetry")
    _beat(client, collector_auth, collector, "HOODOO-NORTH", telemetry=_tel(cpu=33.0), instance="tel111")
    _beat(client, monitor_auth, NORTH, "HOODOO-NORTH", instance="mon111")  # old monitor keeps posting without telemetry
    north = _by_name(_status(client), "HOODOO-NORTH")
    assert north["agent_id"] == NORTH  # the existing registration stays primary
    assert north["state"] == "online"
    assert north["hardware"]["cpu"]["percent"] == 33.0  # from the collector identity, not zero or missing
    assert north["monitoring"]["state"] == "healthy"
    assert not any(w["code"] == "telemetry_missing" for w in north["warnings"]["items"])
    # Both credentials are separate and both registrations are listed under the computer.
    regs = [r for r in client.get("/api/v1/forge/infrastructure", headers=_h(_token("admin", "mfg_admin"))).json()["registrations"] if r["computer"] == "HOODOO-NORTH"]
    assert {r["agent_id"] for r in regs} == {NORTH, collector} and all(r["status"] == "active" for r in regs)
    # HOODOO-BASE is independent: NORTH heartbeats never register or verify it.
    assert _by_name(_status(client), "HOODOO-BASE")["state"] == "unregistered"
    # A heartbeat posted with the collector's token cannot claim the monitor's agent id.
    service.reset_limits()
    wrong = client.post("/api/v1/forge/agents/heartbeat", headers=collector_auth, json={"schema_version": "forge.monitor.v1", "agent_id": NORTH, "computer": "HOODOO-NORTH", "revision": "x-000001", "ts_utc": "2026-12-07T00:00:00Z"})
    assert wrong.status_code in {400, 401, 403, 409, 422}


def test_owner_registration_controls_register_rotate_verify_revoke_and_preserve_history(client):
    collector = "forge-agent-hoodoo-north-telemetry"
    admin = _h(_token("admin", "mfg_admin"))
    reader = _h(_token("staff", "mfg_reader"))
    # The existing NORTH monitor registration and history.
    monitor_auth = _register(client, NORTH, "HOODOO-NORTH")
    _beat(client, monitor_auth, NORTH, "HOODOO-NORTH", instance="mon222")
    report = client.get("/api/v1/forge/infrastructure", headers=admin).json()
    expected = {(e["agent_id"], e["computer"]) for e in report["expected_agents"]}
    assert (collector, "HOODOO-NORTH") in expected and ("forge-agent-hoodoo-base", "HOODOO-BASE") in expected
    # Controls need an authorized user.
    assert client.post(f"/api/v1/forge/agents/{collector}/rotate").status_code == 401
    assert client.get(f"/api/v1/forge/agents/{collector}/verify", headers=reader).status_code in {401, 403, 404}
    # Register -> credential shown once; verify says never connected.
    created = client.post("/api/v1/forge/agents", headers=admin, json={"agent_id": collector, "name": "HOODOO-NORTH telemetry"}).json()
    first = created["token"]
    assert first.startswith("hfm_") and created["token_shown_once"]
    assert "token" not in client.get("/api/v1/forge/agents", headers=admin).text.replace("token_prefix", "")
    verify = client.get(f"/api/v1/forge/agents/{collector}/verify", headers=admin).json()
    assert verify["state"] == "never_connected" and verify["telemetry_in_heartbeat"] is False
    # Connect with the first credential.
    _beat(client, _h(first), collector, "HOODOO-NORTH", telemetry=_tel(), instance="tel222")
    verify = client.get(f"/api/v1/forge/agents/{collector}/verify", headers=admin).json()
    assert verify["state"] == "connected" and verify["telemetry_in_heartbeat"] is True and verify["computer_reported"] == "HOODOO-NORTH"
    # Rotate: same registration, new credential; the old one stops working.
    rotated = client.post(f"/api/v1/forge/agents/{collector}/rotate", headers=admin).json()
    assert rotated["token"] != first and rotated["rotated"]
    service.reset_limits()
    old = client.post("/api/v1/forge/agents/heartbeat", headers=_h(first), json={"schema_version": "forge.monitor.v1", "agent_id": collector, "computer": "HOODOO-NORTH", "revision": "z-000001", "ts_utc": "2026-12-07T00:00:00Z"})
    assert old.status_code == 401
    _beat(client, _h(rotated["token"]), collector, "HOODOO-NORTH", telemetry=_tel(), instance="tel222")
    # Revoke: kept in the registration list (history intact); rotate refused; generate re-enables it.
    assert client.post(f"/api/v1/forge/agents/{collector}/revoke", headers=admin).json()["revoked"] is True
    assert client.post(f"/api/v1/forge/agents/{collector}/rotate", headers=admin).status_code == 409
    assert client.get(f"/api/v1/forge/agents/{collector}/verify", headers=admin).json()["state"] == "revoked"
    regs = {r["agent_id"]: r for r in client.get("/api/v1/forge/infrastructure", headers=admin).json()["registrations"]}
    assert regs[collector]["status"] == "revoked" and regs[NORTH]["status"] == "active"
    assert client.post("/api/v1/forge/agents", headers=admin, json={"agent_id": collector, "name": "HOODOO-NORTH telemetry"}).status_code == 200
    # The existing monitor registration was never touched.
    assert client.get(f"/api/v1/forge/agents/{NORTH}/verify", headers=admin).json()["state"] in {"connected", "silent"}
    # Unknown ids are refused; no credential value reaches the audit history.
    assert client.post("/api/v1/forge/agents/nope-agent/rotate", headers=admin).status_code == 404
    from app.forge import audit

    trail = [(e["event"], e.get("participant")) for e in audit.recent(50)]
    assert ("credential_issued", collector) in trail and ("credential_rotated", collector) in trail and ("credential_revoked", collector) in trail
    assert first not in json.dumps(audit.recent(50)) and rotated["token"] not in json.dumps(audit.recent(50))
