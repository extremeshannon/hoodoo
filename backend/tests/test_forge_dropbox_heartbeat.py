"""Claude's Dropbox heartbeat feeds Command Center presence and the HOODOO-BASE computer, read-only."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from app.forge import dropbox_heartbeat as hb
from tests.test_mfg_dropbox import _auth, _grant, _login

OVERVIEW = "/api/v1/forge/command/overview"


def _beat(age_s, **extra):
    at = (datetime.now(UTC) - timedelta(seconds=age_s)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"schema": hb.HEARTBEAT_SCHEMA, "id": "claude", "workstation": "HOODOO-BASE", "agent": None, "at": at,
            "state": "idle", "current_assignment": None, "progress": None, "blocked_on": [],
            "last_completed": "fc-base-001", **extra}


@pytest.fixture(autouse=True)
def _fresh_cache():
    hb.clear_cache()
    yield
    hb.clear_cache()


def test_reader_only_touches_the_heartbeat_file_and_caches_briefly():
    assert hb.heartbeat_path("claude") == "/Hoodoo Forge/Forge Command/Queues/claude/heartbeat.json"
    with pytest.raises(ValueError):
        hb.heartbeat_path("../../etc")
    clock, calls = [100.0], []

    def fetch(db, queue):
        calls.append(queue)
        return {"id": queue}

    first = hb.dropbox_heartbeat(None, "claude", now=lambda: clock[0], fetch=fetch)
    clock[0] += hb.CACHE_SECONDS - 1
    assert hb.dropbox_heartbeat(None, "claude", now=lambda: clock[0], fetch=fetch) is first and calls == ["claude"]
    clock[0] += 2
    hb.dropbox_heartbeat(None, "claude", now=lambda: clock[0], fetch=fetch)
    assert calls == ["claude", "claude"]

    def broken(db, queue):
        raise RuntimeError("dropbox unreachable")

    hb.clear_cache()
    assert hb.dropbox_heartbeat(None, "claude", fetch=broken) == {}


def test_fetch_rejects_wrong_schema_wrong_queue_and_oversize(monkeypatch):
    class Client:
        def __init__(self, body, size=None):
            self.body, self.size = body, size

        def metadata(self, path):
            assert path == hb.heartbeat_path("claude")
            return {".tag": "file", "id": "id:1", "rev": "r", "size": self.size or len(self.body)}

        def download_id(self, file_id, rev):
            yield self.body

    def use(client):
        monkeypatch.setattr("app.mfg.connections.client_for", lambda db, purpose: client)

    good = json.dumps(_beat(1)).encode()
    use(Client(good))
    assert hb._fetch(None, "claude")["workstation"] == "HOODOO-BASE"
    use(Client(json.dumps({**_beat(1), "schema": "other"}).encode()))
    assert hb._fetch(None, "claude") == {}
    use(Client(json.dumps({**_beat(1), "id": "cursor"}).encode()))
    assert hb._fetch(None, "claude") == {}
    use(Client(good, size=hb.MAX_BYTES + 1))
    assert hb._fetch(None, "claude") == {}


def _overview(client, monkeypatch, beat):
    monkeypatch.setattr(hb, "_fetch", lambda db, queue: beat if queue == "claude" else {})
    hb.clear_cache()
    headers = _auth(_login(client, *_grant("staff", "mfg_reader")))
    response = client.get(OVERVIEW, headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    claude = next(item for item in body["session"]["developers"] if item["id"] == "claude")
    base = next(item for item in body["computers"] if item["name"] == "HOODOO-BASE")
    return body, claude, base


def test_fresh_heartbeat_shows_claude_online_and_names_hoodoo_base(client, monkeypatch):
    body, claude, base = _overview(client, monkeypatch, _beat(5))
    assert claude["presence"] == "online" and claude["workstation"] == "HOODOO-BASE" and claude["heartbeat_source"] == "dropbox"
    assert claude["last_result"] == "fc-base-001"
    assert base["connection_state"] == "online" and base["last_heartbeat"] == claude["last_heartbeat"]
    assert base["registered"] is False and "attended session" in base["reported_by"]
    # Nothing is dispatched or started by reading a heartbeat.
    assert body["session"]["dispatch_allowed"] is False and body["session"]["automated_communication"] is False
    agents = {row["id"]: row for row in body["participants"]}
    assert agents["claude"]["telemetry"] == "heartbeat" and agents["claude"]["presence"] == "online"
    north = next(item for item in body["computers"] if item["name"] == "HOODOO-NORTH")
    assert "reported_by" not in north


def test_stale_or_missing_heartbeat_reads_offline_or_unavailable(client, monkeypatch):
    _, claude, base = _overview(client, monkeypatch, _beat(600))
    assert claude["presence"] == "offline" and base["connection_state"] == "offline" and base["last_heartbeat"]
    _, claude, base = _overview(client, monkeypatch, {})
    assert claude["presence"] == "offline" and claude["last_heartbeat"] is None and claude["heartbeat_source"] is None
    assert base["connection_state"] == "not_registered" and "reported_by" not in base
