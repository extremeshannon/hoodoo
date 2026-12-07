"""ChatGPT Dropbox submission: schema, owner grant, duplicate protection, pickup, results, status.

The Dropbox client and the Forge Command API are in-memory fakes. Nothing calls a model or the network.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest

from app.forge import bridge_daemon as bd
from app.forge.bridge_session import DevelopmentSession
from app.forge.cursor_limits import CursorLimits
from app.forge.dropbox_schema import DropboxSchemaError, validate_message_payload
from app.forge.status_document import build_status_document
from app.forge.submission import authorize, render_instructions

ROOT = bd.ROOT


def envelope(**over):
    base = {
        "schema": "forge.command.assignment.v2",
        "id": "fc-chatgpt-a-001",
        "sender": "chatgpt",
        "originator": "chatgpt:coordinator",
        "operation": "read_only",
        "assignee": "cursor",
        "title": "Read the contract heading",
        "priority": "normal",
        "text": "Read docs/hoodoo-forge/cursor/FORGE_COMMAND_CLAUDE_CONTRACT.md and quote the first heading.",
        "allowed_operations": ["read_repository", "write_forge_command_result"],
        "deliverables": ["Quote of the first heading"],
        "completion_criteria": ["Result ends with FORGE-CHATGPT-A-OK"],
    }
    base.update(over)
    return base


class FakeDropbox:
    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.folders: set[str] = set()
        self.n = 0

    def put(self, path: str, payload: dict | bytes):
        self.n += 1
        self.files[path] = payload if isinstance(payload, bytes) else json.dumps(payload).encode()

    def upload(self, path, body, mode="add"):
        self.put(path, body)

    def create_folder(self, path):
        self.folders.add(path)

    def list_folder(self, path, recursive=False):
        out = []
        for name, data in sorted(self.files.items()):
            if name.startswith(path + "/") and "/" not in name[len(path) + 1 :]:
                out.append({".tag": "file", "name": name.rsplit("/", 1)[1], "id": f"id:{abs(hash(name))}", "rev": str(len(data)) + str(hash(data) % 997), "size": len(data)})
        return out

    def download_id(self, remote_id, rev):
        for name, data in self.files.items():
            if f"id:{abs(hash(name))}" == remote_id:
                yield data
                return
        raise KeyError(remote_id)

    def rpc(self, endpoint, payload):
        if endpoint in {"files/move_v2", "files/copy_v2"}:
            src, dst = payload["from_path"], payload["to_path"]
            if src not in self.files:
                raise KeyError(src)
            data = self.files[src]
            if endpoint == "files/move_v2":
                del self.files[src]
            self.files[dst] = data
        elif endpoint == "files/delete_v2":
            self.files.pop(payload["path"], None)
        return {}


class FakeApi:
    def __init__(self):
        self.rows: dict[str, dict] = {}

    def __call__(self, method, path, token, body=None):
        if path == "/assignments" and method == "POST":
            key, text = body["key"], body["assignment"]
            row = self.rows.get(key)
            if row and row["assignment"] != text:
                return 409, {"detail": "different text"}
            self.rows.setdefault(key, {"key": key, "assignment": text, "status": "open", "result": None})
            return 201, {**self.rows[key]}
        if path.endswith("/result") and method == "POST":
            key = path.split("/")[2]
            row = self.rows[key]
            if row["result"] and row["result"] != body["result"]:
                return 409, {}
            row.update(result=body["result"], status="done")
            return 200, {**row}
        if method == "GET" and path.startswith("/assignments/"):
            row = self.rows.get(path.split("/")[2])
            return (200, {**row}) if row else (404, {})
        return 404, {}


@pytest.fixture()
def rig(tmp_path, monkeypatch):
    dbx = FakeDropbox()
    api = FakeApi()
    launch = tmp_path / "launch"
    host = tmp_path / "host.json"
    host.write_text(json.dumps({"installed": True, "authenticated": True}))
    monkeypatch.setattr(bd, "http_json", api)
    monkeypatch.setattr(bd, "LAUNCH_DIR", launch)
    monkeypatch.setattr(bd, "HOST_STATUS_PATH", host)
    monkeypatch.setattr(bd, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(bd, "LOG_PATH", tmp_path / "bridge.log")
    monkeypatch.setattr(bd, "read_token", lambda: "t")
    monkeypatch.setattr(bd, "publish_monitor_alert", lambda *a, **k: 200)
    monkeypatch.setattr(
        CursorLimits, "load", classmethod(lambda cls, path=None: CursorLimits(enabled=True, workspace=str(tmp_path)))
    )
    return type("Rig", (), {"dbx": dbx, "api": api, "launch": launch, "state": {"seen": {}, "tracked": {}, "queues": {}, "held": {}}})


def session(*, running=True, grant=True, operations=("read_only", "question", "review", "heartbeat"), max_open=2):
    s = DevelopmentSession.defaults()
    if running:
        s.start()
    if grant:
        s.grant(operations=list(operations), assignees=["cursor", "claude"], duration_s=3600, max_open=max_open, granted_by="owner")
    return s.to_dict()


def submit(rig, payload, sess, name=None):
    name = name or f"{payload['id']}.json"
    raw = json.dumps(payload).encode()
    rig.dbx.put(f"{ROOT}/Inbox/{name}", raw)
    import hashlib

    bd.handle_file(rig.dbx, sess, rig.state, "t", name, raw, hashlib.sha256(raw).hexdigest())


def test_v2_schema_accepts_structured_fields_and_rejects_shell_and_unknown_capabilities():
    message = validate_message_payload(envelope())
    assert message.extra()["priority"] == "normal"
    assert message.to_public_dict()["schema"] == "forge.command.assignment.v2"
    assert "Completion criteria" in render_instructions(message)
    for bad, code in (
        ({"allowed_operations": ["run_shell"]}, "invalid_allowed_operations"),
        ({"priority": "asap"}, "invalid_priority"),
        ({"cmd": "ls"}, "forbidden_keys"),
        ({"assignee": None}, "v2_requires_assignee"),
        ({"schema": "forge.command.assignment.v9"}, "invalid_schema"),
        ({"deliverables": "x"}, "invalid_deliverables"),
        ({"surprise": 1}, "unknown_fields"),
    ):
        with pytest.raises(DropboxSchemaError) as exc:
            validate_message_payload(envelope(**bad))
        assert exc.value.code == code
    # The legacy v1 envelope still validates unchanged.
    legacy = validate_message_payload({"id": "fc-legacy-0001", "sender": "chatgpt", "operation": "read_only", "text": "x", "assignee": "cursor"})
    assert legacy.to_public_dict()["schema"] == "forge.command.dropbox.v1"


def test_authorization_matrix():
    message = validate_message_payload(envelope())
    view = DevelopmentSession.defaults()
    assert authorize(message, view.grant_view(), open_assignments=0, assignee="cursor")[:2] == ("hold", "submission_grant_required")
    view.grant(operations=["read_only"], assignees=["claude"], duration_s=60, max_open=1, granted_by="o")
    grant = view.grant_view()
    assert authorize(message, grant, open_assignments=0, assignee="cursor")[1] == "assignee_not_granted"
    view.grant(operations=["question"], assignees=["cursor"], duration_s=60, max_open=1, granted_by="o")
    assert authorize(message, view.grant_view(), open_assignments=0, assignee="cursor")[1] == "operation_not_granted"
    view.grant(operations=["read_only"], assignees=["cursor"], duration_s=60, max_open=1, granted_by="o")
    assert authorize(message, view.grant_view(), open_assignments=1, assignee="cursor")[1] == "max_open_reached"
    assert authorize(message, view.grant_view(), open_assignments=0, assignee="cursor")[0] == "allow"
    scratch = validate_message_payload(envelope(allowed_operations=["write_scratch_file"]))
    assert authorize(scratch, view.grant_view(), open_assignments=0, assignee="cursor")[1] == "capability_not_permitted"
    view.revoke_grant()
    assert authorize(message, view.grant_view(), open_assignments=0, assignee="cursor")[1] == "submission_grant_required"
    view.grant(operations=["read_only"], assignees=["cursor"], duration_s=60, max_open=1, granted_by="o", now=datetime.now(UTC) - timedelta(hours=1))
    assert view.grant_view()["state"] == "expired"


def test_without_grant_or_session_the_envelope_is_held_not_registered(rig):
    submit(rig, envelope(), session(running=True, grant=False))
    assert rig.api.rows == {} and not rig.launch.exists()
    assert rig.state["held"]["fc-chatgpt-a-001"]["reason"] == "submission_grant_required"
    assert f"{ROOT}/Inbox/fc-chatgpt-a-001.json" in rig.dbx.files  # kept for a later scan
    ack = json.loads(rig.dbx.files[f"{ROOT}/Acknowledged/fc-chatgpt-a-001-ack.json"])
    assert ack["stage"] == "held" and ack["owner_action"]
    submit(rig, envelope(id="fc-chatgpt-a-002"), session(running=False, grant=True))
    assert rig.state["held"]["fc-chatgpt-a-002"]["reason"] == "development_not_running"
    assert rig.api.rows == {}


def test_operation_outside_grant_is_rejected_and_never_registered(rig):
    submit(rig, envelope(operation="assignment", id="fc-chatgpt-a-003"), session())
    assert rig.api.rows == {}
    error = json.loads(rig.dbx.files[f"{ROOT}/Errors/fc-chatgpt-a-003-error.json"])
    assert error["code"] in {"operation_not_granted", "scope_required"}  # assignment is judged by the development grant now


def test_test_a_cursor_flow_registers_launches_once_and_ignores_duplicates(rig):
    s = session()
    submit(rig, envelope(), s)
    key = "fc-chatgpt-a-001"
    assert rig.api.rows[key]["status"] == "open"
    request = json.loads((rig.launch / f"{key}.json").read_text())
    assert request["operation"] == "read_only" and request["profile"] == "read_only"
    assert "Completion criteria" in request["text"] and "FORGE-CHATGPT-A-OK" in request["text"]
    meta = rig.state["tracked"][key]
    assert meta["priority"] == "normal" and meta["originator"] == "chatgpt:coordinator"
    # The Inbox file moved to Acknowledged; the same envelope delivered again does not launch again.
    (rig.launch / f"{key}.json").unlink()
    submit(rig, envelope(), s)
    assert not (rig.launch / f"{key}.json").exists()
    dup = json.loads(rig.dbx.files[f"{ROOT}/Acknowledged/{key}-duplicate.json"])
    assert dup["stage"] == "duplicate_ignored"
    # A different body under the same id never replaces the first.
    submit(rig, envelope(text="a different body"), s)
    assert rig.api.rows[key]["assignment"] != "a different body" and not (rig.launch / f"{key}.json").exists()
    # Host run record -> result published to Dropbox and the API.
    run = {"id": key, "stage": "completed", "result_text": "Heading quoted. FORGE-CHATGPT-A-OK", "exit_code": 0, "pid": 1}
    bd.publish_terminal(rig.dbx, rig.state, meta, key, run)
    result = json.loads(rig.dbx.files[f"{ROOT}/Results/{key}.json"])
    assert result["result"].endswith("FORGE-CHATGPT-A-OK")
    assert rig.api.rows[key]["status"] == "done"
    assert meta["events"][0]["stage"] == "registered" and meta["events"][-1]["stage"] == "completed"


def test_test_b_claude_flow_queue_ack_progress_result_and_status(rig):
    s = session()
    payload = envelope(id="fc-chatgpt-b-001", assignee="claude", title="Claude read check")
    submit(rig, payload, s)
    key = "fc-chatgpt-b-001"
    queued = json.loads(rig.dbx.files[f"{ROOT}/Queues/claude/{key}.json"])
    assert set(queued) == {"schema", "id", "sender", "recipient", "adapter", "operation", "text", "stage", "depends_on"}
    assert "Completion criteria" in queued["text"] and f"Results/{key}.json" in queued["text"]
    assert not rig.launch.exists()  # Claude is never launched by the host

    bd.scan_claude(rig.dbx, rig.state, "t")
    assert rig.state["tracked"][key]["stage"] == "queued"

    rig.dbx.put(f"{ROOT}/Acknowledged/{key}-ack.json", {"id": key, "stage": "acknowledged"})
    bd.scan_claude(rig.dbx, rig.state, "t")
    assert rig.state["tracked"][key]["stage"] == "acknowledged"
    rig.dbx.put(f"{ROOT}/Acknowledged/{key}-ack.json", {"id": key, "stage": "running", "reason": "reading the contract"})
    bd.scan_claude(rig.dbx, rig.state, "t")
    meta = rig.state["tracked"][key]
    assert meta["acknowledged_by_participant"] and meta["stage"] == "running"
    doc = build_status_document(
        session=s, state=rig.state, activity=None, cursor_heartbeat={},
        claude_heartbeat={"id": "claude", "at": datetime.now(UTC).isoformat(), "state": "working", "current_assignment": key, "workstation": "HOODOO-BASE"},
        rows={},
    )
    claude = next(p for p in doc["participants"] if p["id"] == "claude")
    assert claude["state"] == "working" and claude["pickup"]["unattended"] is False
    assert doc["assignments"]["current"][0]["state"] == "running"

    rig.dbx.put(f"{ROOT}/Acknowledged/{key}-ack.json", {"id": key, "stage": "waiting", "reason": "blocked:Need Shannon to pick A or B"})
    bd.scan_claude(rig.dbx, rig.state, "t")
    doc = build_status_document(
        session=s, state=rig.state, activity=None, cursor_heartbeat={}, claude_heartbeat={}, rows={},
        claude_report={"owner_actions": ["Decide A or B"], "blockers": ["standing project blocker"]},
    )
    assert doc["project_blockers"] == ["standing project blocker"]
    assert next(p for p in doc["participants"] if p["id"] == "claude")["state"] in {"blocked"}
    assert doc["blockers"][0]["blocker"].startswith("Need Shannon")
    assert any(d["decision"] == "Decide A or B" for d in doc["required_owner_decisions"])

    rig.dbx.put(
        f"{ROOT}/Results/{key}.json",
        {"schema": "forge.command.result.v1", "id": key, "participant": "claude", "stage": "completed", "result": "Done. FORGE-CHATGPT-B-OK"},
    )
    bd.scan_claude(rig.dbx, rig.state, "t")
    assert rig.api.rows[key]["status"] == "done"
    assert meta["completed_at"] and meta["stage"] == "result_published"
    assert f"{ROOT}/Queues/claude/{key}.json" not in rig.dbx.files
    # Claude's own Results file is never overwritten, and a second scan never re-records it.
    before = rig.dbx.files[f"{ROOT}/Results/{key}.json"]
    bd.scan_claude(rig.dbx, rig.state, "t")
    assert bd.sync_results(rig.dbx, rig.state, "t") == 0
    assert rig.dbx.files[f"{ROOT}/Results/{key}.json"] == before
    doc = build_status_document(session=s, state=rig.state, activity=None, cursor_heartbeat={}, claude_heartbeat={}, rows={key: rig.api.rows[key]})
    done = doc["assignments"]["completed"][0]
    assert done["id"] == key and done["state"] == "finished" and done["result_path"].endswith(f"Results/{key}.json")
    assert doc["assignments"]["current"] == []


def test_pause_withholds_unacknowledged_claude_work_and_restart_restores_it(rig):
    s = session()
    submit(rig, envelope(id="fc-chatgpt-b-002", assignee="claude"), s)
    key = "fc-chatgpt-b-002"
    paused = DevelopmentSession.defaults()
    paused.start()
    paused.pause()
    bd.manage_claude_queue(rig.dbx, rig.state, paused.to_dict())
    assert f"{ROOT}/Queues/claude/{key}.json" not in rig.dbx.files
    assert f"{ROOT}/Queues/claude-held/{key}.json" in rig.dbx.files
    bd.manage_claude_queue(rig.dbx, rig.state, s)
    assert f"{ROOT}/Queues/claude/{key}.json" in rig.dbx.files
    # Work Claude already acknowledged is not pulled back.
    rig.state["tracked"][key]["acknowledged_by_participant"] = True
    bd.manage_claude_queue(rig.dbx, rig.state, paused.to_dict())
    assert f"{ROOT}/Queues/claude/{key}.json" in rig.dbx.files


def test_status_states_offline_idle_working_and_held_decisions():
    now = datetime.now(UTC)
    fresh = {"id": "cursor", "at": now.isoformat(), "state": "idle"}
    doc = build_status_document(session=session(running=False, grant=False), state={}, activity=None, cursor_heartbeat=fresh, claude_heartbeat={}, rows={})
    states = {p["id"]: p["state"] for p in doc["participants"]}
    assert states == {"cursor": "idle", "claude": "offline"}
    assert doc["session"]["mode"] == "stopped" and doc["session"]["pause_stop_interrupts_running_work"] is False
    scheduled = {"id": "claude", "at": (now - timedelta(minutes=5)).isoformat(), "state": "idle", "next_check_at": (now + timedelta(minutes=10)).isoformat(), "workstation": "HOODOO-BASE"}
    doc = build_status_document(session=session(), state={}, activity=None, cursor_heartbeat=fresh, claude_heartbeat=scheduled, rows={})
    claude = next(p for p in doc["participants"] if p["id"] == "claude")
    assert claude["availability"] == "scheduled_checkins" and claude["state"] == "idle"
    working = {"assignment_id": "x", "running": True, "stage": "running"}
    doc = build_status_document(session=session(), state={}, activity=working, cursor_heartbeat={**fresh, "state": "working"}, claude_heartbeat={}, rows={})
    assert next(p for p in doc["participants"] if p["id"] == "cursor")["state"] == "working"
    held = {"held": {"fc-chatgpt-z-001": {"reason": "submission_grant_required", "owner_action": "Issue an Inbox submission grant", "recipient": "cursor", "operation": "read_only"}}}
    doc = build_status_document(session=session(grant=False), state=held, activity=None, cursor_heartbeat=fresh, claude_heartbeat={}, rows={})
    assert doc["assignments"]["current"][0]["state"] == "held"
    assert any("grant" in d["decision"].lower() for d in doc["required_owner_decisions"])
    assert doc["deployment"]["source"]


def test_session_controls_gate_dispatch():
    s = DevelopmentSession.defaults()
    assert s.dispatch_allowed() is False
    s.start()
    assert s.dispatch_allowed() is True
    s.pause()
    assert s.dispatch_allowed() is False and s.poll_inbox_allowed() is False
    s.start()
    s.stop()
    assert s.dispatch_allowed() is False
    s.request_check_now()
    assert s.single_inbox_scan_allowed() is True and s.dispatch_allowed() is False
    restored = DevelopmentSession.from_dict(json.loads(json.dumps(s.to_dict())))
    assert restored.grant_view()["state"] == "none"
    s.grant(operations=["read_only"], assignees=["cursor"], duration_s=60, max_open=1, granted_by="o")
    again = DevelopmentSession.from_dict(json.loads(json.dumps(s.to_dict())))
    assert again.grant_active() and again.grant_view()["operations"] == ["read_only"]


def test_dependent_assignment_waits_for_a_result_then_registers(rig):
    s = session(max_open=5)
    submit(rig, envelope(id="fc-chatgpt-dep-01", assignee="claude"), s)
    dependent = envelope(id="fc-chatgpt-dep-02", depends_on=["fc-chatgpt-dep-01"])
    submit(rig, dependent, s)
    held = rig.state["held"]["fc-chatgpt-dep-02"]
    assert held["reason"] == "waiting_on_dependency" and "fc-chatgpt-dep-02" not in rig.api.rows
    assert not rig.launch.exists()
    # The dependency finishes (Claude writes its result), then the next scan releases the dependent.
    rig.dbx.put(f"{ROOT}/Results/fc-chatgpt-dep-01.json", {"schema": "forge.command.result.v1", "id": "fc-chatgpt-dep-01", "participant": "claude", "result": "ok"})
    bd.scan_claude(rig.dbx, rig.state, "t")
    submit(rig, dependent, s)
    assert (rig.launch / "fc-chatgpt-dep-02.json").exists()
    assert "fc-chatgpt-dep-02" not in rig.state["held"]


def test_grant_api_is_owner_only_scoped_and_reported(client):
    from tests.test_forge_command import _staff

    admin = {"Authorization": f"Bearer {_staff()}"}
    reader = {"Authorization": f"Bearer {_staff('staff', 'mfg_reader')}"}
    url = "/api/v1/forge/command/bridge/submission-grant"
    assert client.post(url, json={}).status_code == 401
    assert client.post(url, headers=reader, json={}).status_code == 404
    assert client.post(url, headers=admin, json={"operations": ["acceptance"]}).status_code == 422
    assert client.post(url, headers=admin, json={"assignees": ["chatgpt"]}).status_code == 422
    granted = client.post(url, headers=admin, json={"duration_s": 600, "max_open": 1})
    assert granted.status_code == 200, granted.text
    view = granted.json()["submission_grant"]
    assert view["active"] and view["operations"] == ["heartbeat", "question", "read_only", "review"]
    assert view["assignees"] == ["claude", "cursor"] and view["max_open"] == 1
    assert "assignment" not in view["operations"]  # full development is never in the default grant
    shown = client.get("/api/v1/forge/command/bridge/session", headers=reader).json()
    assert shown["submission_grant"]["active"] is True
    assert shown["pause_stop_interrupts_running_work"] is False and shown["running_work"] == []
    doc = client.get("/api/v1/forge/command/status-document", headers=reader)
    assert doc.status_code == 200
    body = doc.json()
    assert body["schema"] == "forge.command.status.v2"
    assert body["session"]["submission_grant"]["active"] is True and body["session"]["watchdog"] == "disabled"
    assert {p["id"] for p in body["participants"]} == {"cursor", "claude"}
    assert client.post(url + "/revoke", headers=reader).status_code == 404
    revoked = client.post(url + "/revoke", headers=admin).json()["submission_grant"]
    assert revoked["active"] is False and revoked["state"] == "revoked"


def test_published_contract_matches_the_implementation():
    from pathlib import Path

    from app.forge.dropbox_schema import ACCEPTED_SCHEMAS, CAPABILITIES, PRIORITIES, SCHEMA_V2
    from app.forge.submission import GRANTABLE_OPERATIONS

    folder = Path(__file__).resolve().parents[2] / "docs" / "hoodoo-forge" / "chatgpt"
    schema = json.loads((folder / "ASSIGNMENT_SCHEMA.json").read_text())
    props = schema["properties"]
    assert SCHEMA_V2 in ACCEPTED_SCHEMAS and props["schema"]["const"] == SCHEMA_V2
    assert tuple(props["priority"]["enum"]) == PRIORITIES
    assert tuple(props["allowed_operations"]["items"]["enum"]) == CAPABILITIES
    assert set(props["operation"]["enum"]) == set(GRANTABLE_OPERATIONS) | {"assignment"}
    assert set(schema["required"]) <= set(props) and schema["additionalProperties"] is False
    for name, assignee in (("EXAMPLE_CURSOR_ASSIGNMENT.json", "cursor"), ("EXAMPLE_CLAUDE_ASSIGNMENT.json", "claude")):
        example = json.loads((folder / name).read_text())
        message = validate_message_payload(example)
        assert message.assignee == assignee and message.operation == "read_only"
        assert set(example) <= set(props) and set(schema["required"]) <= set(example)
        grant = DevelopmentSession.defaults()
        grant.grant(operations=["read_only"], assignees=["cursor", "claude"], duration_s=60, max_open=1, granted_by="o")
        assert authorize(message, grant.grant_view(), open_assignments=0, assignee=assignee)[0] == "allow"


# ---- GitHub inbox ingestion -------------------------------------------------------------


def _mirror(tmp_path, monkeypatch, files: dict, *, age_s=5, error=None):
    from datetime import timedelta

    (tmp_path / "github-inbox" / "inbox").mkdir(parents=True, exist_ok=True)
    index_files = {}
    for name, payload in files.items():
        (tmp_path / "github-inbox" / "inbox" / name).write_text(json.dumps(payload))
        index_files[name] = {"path": f"inbox/{name}", "commit": "c" * 40, "blob": "b" * 40, "author": "extremeshannon", "committed_at": "2026-12-07T05:20:00Z"}
    stamp = (datetime.now(UTC) - timedelta(seconds=age_s)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    (tmp_path / "github-inbox-index.json").write_text(
        json.dumps({"repo": "extremeshannon/hoodoo-forge-command", "branch": "main", "head": "h" * 40, "fetched_at": stamp, "error": error, "files": index_files})
    )


def test_github_envelope_uses_the_same_grant_pipeline_and_records_provenance(rig, tmp_path, monkeypatch):
    payload = envelope(id="fc-chatgpt-gh-t01")
    _mirror(tmp_path, monkeypatch, {"fc-chatgpt-gh-t01.json": payload})
    # No grant: held, nothing registered, no Dropbox Inbox write, provenance kept on the hold.
    bd.scan_github(rig.dbx, session(grant=False), rig.state, "t")
    assert rig.api.rows == {} and rig.state["held"]["fc-chatgpt-gh-t01"]["origin"]["commit"] == "c" * 40
    assert not any("/Inbox/" in path for path in rig.dbx.files)
    # Grant active but session stopped: still held.
    bd.scan_github(rig.dbx, session(running=False), rig.state, "t")
    assert rig.state["held"]["fc-chatgpt-gh-t01"]["reason"] == "development_not_running" and rig.api.rows == {}
    # Authorized: registered once, launched once, provenance on the record and the ack.
    s = session()
    bd.scan_github(rig.dbx, s, rig.state, "t")
    key = "fc-chatgpt-gh-t01"
    meta = rig.state["tracked"][key]
    assert (rig.launch / f"{key}.json").exists() and meta["origin"]["transport"] == "github"
    assert meta["origin"]["path"] == f"inbox/{key}.json" and meta["origin"]["author"] == "extremeshannon"
    ack = json.loads(rig.dbx.files[f"{ROOT}/Acknowledged/{key}-ack.json"])
    assert ack["origin"]["commit"] == "c" * 40
    assert json.loads(rig.dbx.files[f"{ROOT}/Acknowledged/{key}.json"])["id"] == key
    # The file stays in the read-only repository: later scans never launch it again.
    (rig.launch / f"{key}.json").unlink()
    bd.scan_github(rig.dbx, s, rig.state, "t")
    bd.scan_github(rig.dbx, s, rig.state, "t")
    assert not (rig.launch / f"{key}.json").exists()
    assert rig.state["seen"][f"github:{key}.json"]["phase"] == "acknowledged"
    # The result carries the provenance.
    bd.publish_terminal(rig.dbx, rig.state, meta, key, {"id": key, "stage": "completed", "result_text": "ok FORGE-X-OK", "exit_code": 0, "pid": 3})
    assert json.loads(rig.dbx.files[f"{ROOT}/Results/{key}.json"])["origin"]["commit"] == "c" * 40
    doc = build_status_document(session=s, state=rig.state, activity=None, cursor_heartbeat={}, claude_heartbeat={}, rows={})
    assert doc["assignments"]["completed"][0]["origin"]["repo"] == "extremeshannon/hoodoo-forge-command"
    assert doc["github_inbox"]["head"] == "h" * 40


def test_github_rejects_forbidden_keys_and_ignores_stale_or_failed_mirrors(rig, tmp_path, monkeypatch):
    bad = envelope(id="fc-chatgpt-gh-t02")
    bad["cmd"] = "rm -rf /"
    _mirror(tmp_path, monkeypatch, {"fc-chatgpt-gh-t02.json": bad})
    bd.scan_github(rig.dbx, session(), rig.state, "t")
    assert rig.api.rows == {}
    assert json.loads(rig.dbx.files[f"{ROOT}/Errors/fc-chatgpt-gh-t02-error.json"])["code"] == "forbidden_keys"
    good = envelope(id="fc-chatgpt-gh-t03")
    _mirror(tmp_path, monkeypatch, {"fc-chatgpt-gh-t03.json": good}, age_s=900)
    bd.scan_github(rig.dbx, session(), rig.state, "t")
    assert rig.api.rows == {} and rig.state["github"]["error"] == "mirror stale"
    _mirror(tmp_path, monkeypatch, {"fc-chatgpt-gh-t03.json": good}, error="CalledProcessError")
    bd.scan_github(rig.dbx, session(), rig.state, "t")
    assert rig.api.rows == {}
