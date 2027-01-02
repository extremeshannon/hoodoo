"""Dashboard monitor panels: truthful status colours, one row per computer, real gauges."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import delete, select

from app.database import SessionLocal
from app.forge import north_adapters_p009 as p009
from app.forge import north_status as ns
from app.forge.models import ForgeAgent, ForgeDocument

NORTH = "forge-agent-51982cd23578"
NORTH_TEL = "forge-agent-hoodoo-north-telemetry"
PLACEHOLDER = "claude-windows-monitor"


@pytest.mark.parametrize("state,expected", [
    ("Running", "ok"), ("Running (minimized)", "ok"), ("Busy", "ok"), ("Waiting for input", "ok"), ("online", "ok"),
    ("Not running", "muted"), ("not_reported", "muted"), ("Unknown", "muted"), ("", "muted"), (None, "muted"),
    ("stale", "warn"), ("offline", "warn"), ("Running (last known)", "warn"),
    ("Unresponsive", "bad"), ("Crashed", "bad"),
])
def test_tone(state, expected):
    assert ns.tone(state) == expected


def test_not_running_is_never_counted_as_running():
    items = ns.applications([{"name": "CLO3D", "state": "Running"}, {"name": "LightBurn", "state": "Not running"}], "online")
    rows = p009._apps2(items)
    assert [(r[1], r[3], r[5]) for r in rows] == [("CLO3D", "Running", "ok"), ("LightBurn", "Not running", "muted")]


def test_a_quiet_monitor_does_not_show_apps_as_running_now():
    row = ns.applications([{"name": "CLO3D", "state": "Running"}], "stale")[0]
    assert (row["state"], row["tone"], row["summary"]) == ("Running (last known)", "warn", "Unknown")


def _ws(agent_id, state, text=None):
    return {"agent_id": agent_id, "name": agent_id, "connection_state": state, "primary": False, "task": {"state": "idle", "text": text}}


def test_one_row_per_computer_and_no_placeholder():
    rows = ns.computers([_ws(PLACEHOLDER, "not_reported"), _ws(NORTH, "stale", "Cutting"), _ws(NORTH_TEL, "online"), _ws("other", "not_reported")])
    assert [(r["name"], r["connection_state"], r["tone"]) for r in rows] == [("HOODOO-NORTH", "online", "ok"), ("other", "not_reported", "muted")]
    assert rows[0]["agent_id"] == NORTH and rows[0]["task"]["text"] == "Cutting"
    assert ns.row_agent_id(NORTH_TEL) == NORTH
    assert ns.computers([_ws(PLACEHOLDER, "online")]), "a placeholder that starts reporting must be shown"


@pytest.fixture
def north():
    """HOODOO-NORTH's two agents with one report each; removed afterwards."""
    with SessionLocal() as db:
        made = []
        for agent_id, name in ((NORTH, "HOODOO-NORTH"), (NORTH_TEL, "HOODOO-NORTH telemetry"), (PLACEHOLDER, "Claude Windows monitor")):
            assert db.scalar(select(ForgeAgent.id).where(ForgeAgent.agent_id == agent_id)) is None
            agent = ForgeAgent(agent_id=agent_id, name=name, token_hash=uuid4().hex * 2, token_prefix="hfm_test")
            db.add(agent)
            made.append(agent)
        db.flush()

        def report(agent, kind, body, at):
            db.add(ForgeDocument(agent_pk=agent.id, kind=kind, revision=uuid4().hex, instance="t", counter=1, body=body,
                                 body_sha256="0" * 64, generated_at=at, received_at=at))
            db.commit()

        now = datetime.now(UTC)
        report(made[0], "status", {"applications": [
            {"id": "clo3d", "name": "CLO3D", "module": "forge.3d", "state": "Running"},
            {"id": "lightburn", "name": "LightBurn", "module": "forge.cut", "state": "Not running"}]}, now)
        pks = [a.id for a in made]
        yield db, made, report, now
        db.rollback()
        db.execute(delete(ForgeDocument).where(ForgeDocument.agent_pk.in_(pks)))
        db.execute(delete(ForgeAgent).where(ForgeAgent.id.in_(pks)))
        db.commit()


TEL = {"telemetry": {"cpu": {"percent": 3.4, "cores": 32}, "memory": {"used_bytes": 25, "total_bytes": 100},
                     "disks": [{"mount": "C:", "used_bytes": 47, "total_bytes": 100}], "gpus": [{"name": "G", "percent": 0.0}]},
       "offline_if_older_than_s": 120}


def test_gauges_are_real_and_go_stale(north):
    db, agents, report, now = north
    assert ns.host_gauges(db)["gauges"] == []
    report(agents[1], "heartbeat", TEL, now)
    host = ns.host_gauges(db)
    assert host["gauges"] == [("cpu", "CPU", 3), ("ram", "RAM", 25), ("disk", "Disk C", 47), ("gpu", "GPU", 0)]
    assert host["stale"] is False
    assert ns.host_gauges(db, now=now + timedelta(minutes=5))["stale"] is True


def test_rendered_dashboard(client, north):
    from test_forge_north_live import _FORGE_HOST, _sign_in, _staff_user

    db, agents, report, now = north
    report(agents[1], "heartbeat", TEL, now)
    _sign_in(client, _staff_user())
    page = client.get("/forge", headers=_FORGE_HOST).text
    apps = page[page.index("Application Status <small>"):page.index("Workstations &amp; Equipment")]
    assert "on HOODOO-NORTH" in apps
    assert re.search(r't-ok"><i class="dot ok"></i>Running<', apps) and re.search(r't-muted"><i class="dot muted"></i>Not running<', apps)
    stations = page[page.index("Workstations &amp; Equipment"):page.index('class="panel monitor"')]
    assert "Claude Windows monitor" not in stations and "telemetry" not in stations
    assert stations.count('title="HOODOO-NORTH"') == 1
    assert "(Live)" in page and 'data-gauge="cpu"' in page and "No hardware readings" not in page
    monitor = client.get("/forge/monitor", headers=_FORGE_HOST).text
    assert re.search(r"<b>1 / 2</b>\s*Apps Running", monitor)
    assert client.get(f"/forge/monitor/workstations/{NORTH_TEL}", headers=_FORGE_HOST).status_code == 200
