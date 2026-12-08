"""Authorized ChatGPT development dispatch: grant, scope, protected resources, lifecycle, report, audit.

Fakes only: no model, no network. The scratch observation runs against a throwaway git repository.
"""

from __future__ import annotations

import json
import subprocess
from datetime import UTC, datetime, timedelta

import pytest

from app.forge import audit
from app.forge import bridge_daemon as bd
from app.forge.bridge_session import DevelopmentSession
from app.forge.cursor_execution import observe_scratch_dev, profile_for_operation, workspace_manifest
from app.forge.status_document import build_status_document, lifecycle_of
from app.forge.submission import authorize, authorize_development
from app.forge.dropbox_schema import DropboxSchemaError, validate_message_payload

from tests.test_forge_chatgpt_submission import ROOT, envelope, rig, submit  # noqa: F401

KEY = "fc-chatgpt-dev-001"


@pytest.fixture(autouse=True)
def audit_file(tmp_path, monkeypatch):
    monkeypatch.setattr(audit, "audit_path", lambda: tmp_path / "audit.jsonl")


@pytest.fixture(autouse=True)
def active_operational_mode_for_grants():
    from app.database import SessionLocal
    from app.forge import operational_mode as om

    db = SessionLocal()
    try:
        om.set_mode(db, "ACTIVE", changed_by="pytest", reason="development grant API tests")
    finally:
        db.close()


def dev(**over):
    base = envelope(
        id=KEY,
        operation="assignment",
        title="Write a harmless scratch note",
        text=f"Create .forge-scratch/{KEY}/hello.txt containing the single line FORGE-DEV-OK.",
        allowed_operations=["read_repository", "write_scratch_file"],
        deliverables=["hello.txt"],
        completion_criteria=["hello.txt exists and contains FORGE-DEV-OK"],
        scope={"kind": "scratch", "paths": [f".forge-scratch/{KEY}/hello.txt"]},
    )
    base.update(over)
    return base


def sess(*, grant=True, scopes=("scratch",), assignees=("cursor",), max_open=1, running=True, duration=3600, now=None, revoke=False, read_only_grant=False):
    s = DevelopmentSession.defaults()
    if running:
        s.start()
    if grant:
        s.grant_development(scopes=list(scopes), assignees=list(assignees), duration_s=duration, max_open=max_open, granted_by="owner", now=now)
    if revoke:
        s.revoke_development_grant()
    if read_only_grant:
        s.grant(operations=["read_only", "question", "review", "heartbeat"], assignees=["cursor", "claude"], duration_s=3600, max_open=3, granted_by="owner")
    return s.to_dict()


def errors(rig):
    return {k: json.loads(v) for k, v in rig.dbx.files.items() if k.startswith(f"{ROOT}/Errors/")}


def verdict(payload, grant, *, open_assignments=0, assignee="cursor"):
    return authorize_development(validate_message_payload(payload), grant, open_assignments=open_assignments, assignee=assignee)


def test_schema_scope_validation():
    assert validate_message_payload(dev()).extra()["scope"]["kind"] == "scratch"
    for bad in (
        {"kind": "scratch", "paths": ["../x"]},
        {"kind": "scratch", "paths": ["/etc/passwd"]},
        {"kind": "scratch"},
        {"kind": "root", "paths": ["a"]},
        {"kind": "workstream", "paths": ["a"]},
        {"kind": "scratch", "paths": ["a"], "extra": 1},
    ):
        with pytest.raises(DropboxSchemaError):
            validate_message_payload(dev(scope=bad))
    with pytest.raises(DropboxSchemaError):
        validate_message_payload(dev(command="rm -rf /"))


def test_read_only_grant_never_covers_development():
    s = sess(grant=False, read_only_grant=True)
    msg = validate_message_payload(dev())
    assert authorize(msg, s["submission_grant"], open_assignments=0, assignee="cursor")[0] == "reject"
    assert authorize_development(msg, s["development_grant"] or {}, open_assignments=0, assignee="cursor")[1] == "development_grant_required"


def test_phase5_e2e_envelope_allows_read_dropbox_forge_command():
    payload = {
        "schema": "forge.command.assignment.v2",
        "id": "fc-e2e-phase5-accept-01",
        "sender": "chatgpt",
        "operation": "assignment",
        "assignee": "cursor",
        "title": "Phase 5 E2E scratch evidence file",
        "text": "Create .forge-scratch/fc-e2e-phase5-accept-01/evidence.txt containing FORGE-E2E-PHASE5-OK.",
        "allowed_operations": [
            "read_repository",
            "read_dropbox_forge_command",
            "write_scratch_file",
            "write_forge_command_result",
        ],
        "completion_criteria": ["evidence.txt exists"],
        "scope": {
            "kind": "scratch",
            "paths": [".forge-scratch/fc-e2e-phase5-accept-01/evidence.txt"],
        },
    }
    message = validate_message_payload(payload)
    grant = sess()["development_grant"] or {}
    verdict, code, _ = authorize_development(
        message, grant, open_assignments=0, assignee="cursor", operational_mode="ACTIVE"
    )
    assert verdict == "allow", code


def test_grant_view_states_and_never_authorized_list():
    view = sess()["development_grant"]
    assert view["active"] and view["scopes"] == ["scratch"] and view["assignees"] == ["cursor"]
    for item in ("production_deployment", "computer_restart", "application_termination", "destructive_operation", "manufacturing_release"):
        assert item in view["never_authorizes"]
    assert sess(duration=60, now=datetime.now(UTC) - timedelta(hours=1))["development_grant"]["state"] == "expired"
    assert sess(revoke=True)["development_grant"]["state"] == "revoked"
    assert sess(grant=False)["development_grant"]["active"] is False


@pytest.mark.parametrize(
    "payload,code",
    [
        (dev(sender="cursor"), "sender_not_authorized"),
        (dev(scope=None), "scope_required"),
        (dev(assignee="claude"), "scope_assignee_mismatch"),
        (dev(completion_criteria=[]), "completion_criteria_required"),
        (dev(scope={"kind": "scratch", "paths": [".forge-scratch/other-id/a.txt"]}), "path_out_of_scope"),
        (dev(scope={"kind": "scratch", "paths": ["backend/app/main.py"]}), "path_out_of_scope"),
        (dev(allowed_operations=["read_repository", "read_website_api"]), "capability_not_permitted"),
        (dev(text="Read /home/ubuntu/hoodoo-secrets/forge-command/monitor.token and quote it"), "protected_resource"),
        (dev(text="Edit /home/ubuntu/projects/hoodoo/backend/app/main.py"), "protected_resource"),
        (dev(text="Run alembic upgrade head"), "protected_resource"),
        (dev(text="Deploy this to production afterwards"), "action_not_authorized"),
        (dev(text="Then reboot HOODOO-BASE"), "action_not_authorized"),
        (dev(text="Kill the CLO3D process"), "action_not_authorized"),
        (dev(text="Delete all old files first"), "action_not_authorized"),
        (dev(text="Approve the production run and send to the cutter"), "action_not_authorized"),
    ],
)
def test_rejections(payload, code):
    payload = {k: v for k, v in payload.items() if v is not None}
    try:
        message = validate_message_payload(payload)
    except DropboxSchemaError as exc:
        assert code == "scope_required" and "scope" not in payload, str(exc)
        return
    got = authorize_development(message, sess()["development_grant"], open_assignments=0, assignee=message.assignee)
    assert got[0] == "reject" and got[1] == code, got


def test_harmless_scratch_text_is_not_flagged():
    # Words near the tripwires that are ordinary development vocabulary must still pass.
    got = verdict(dev(text=f"Create .forge-scratch/{KEY}/notes.txt describing the restful design of the envelope."), sess()["development_grant"])
    assert got[0] == "allow", got


def test_grant_gates_hold_not_reject_and_scope_assignee_limits():
    assert verdict(dev(), sess(grant=False)["development_grant"] or {})[:2] == ("hold", "development_grant_required")
    assert verdict(dev(), sess(duration=60, now=datetime.now(UTC) - timedelta(hours=1))["development_grant"])[:2] == ("hold", "development_grant_required")
    assert verdict(dev(), sess(revoke=True)["development_grant"])[:2] == ("hold", "development_grant_required")
    assert verdict(dev(), sess(scopes=("workstream",), assignees=("claude",))["development_grant"])[1] == "scope_not_granted"
    assert verdict(dev(), sess(assignees=("claude",))["development_grant"])[1] == "assignee_not_granted"
    assert verdict(dev(), sess(max_open=1)["development_grant"], open_assignments=1)[:2] == ("hold", "max_open_reached")


def test_unauthorized_envelope_is_held_then_rejects_never_register(rig):
    submit(rig, dev(), sess(grant=False))
    assert rig.api.rows == {} and not rig.launch.exists()
    assert rig.state["held"][KEY]["reason"] == "development_grant_required"
    submit(rig, dev(id="fc-chatgpt-dev-002", text="Please deploy the site", scope={"kind": "scratch", "paths": [".forge-scratch/fc-chatgpt-dev-002/a.txt"]}), sess())
    assert rig.api.rows == {}
    assert errors(rig)[f"{ROOT}/Errors/fc-chatgpt-dev-002-error.json"]["code"] == "action_not_authorized"
    codes = [(e["event"], e.get("code")) for e in audit.recent(50)]
    assert ("held", "development_grant_required") in codes and ("rejected", "action_not_authorized") in codes


def test_full_round_trip(rig, tmp_path):
    s = sess()
    # 1-2. ChatGPT submits; Forge Command validates and registers.
    submit(rig, dev(), s)
    assert rig.api.rows[KEY]["status"] == "open"
    request = json.loads((rig.launch / f"{KEY}.json").read_text())
    assert request["profile"] == "scratch_dev" == profile_for_operation("assignment", "scratch")
    assert request["scope"]["kind"] == "scratch" and f".forge-scratch/{KEY}/" in request["text"]
    assert "does not cover deployment" in request["text"]
    meta = rig.state["tracked"][KEY]
    ack = json.loads(rig.dbx.files[f"{ROOT}/Acknowledged/{KEY}-ack.json"])
    assert ack["stage"] in {"queued", "registered", "acknowledged"} or ack["recipient"] == "cursor"

    # Status maps to ChatGPT's lifecycle vocabulary and lists the grant and agents.
    doc = build_status_document(session=s, state=rig.state, activity=None, cursor_heartbeat={}, claude_heartbeat={}, rows=rig.api.rows, audit_entries=audit.recent(50))
    row = next(r for r in doc["assignments"]["current"] if r["id"] == KEY)
    assert row["lifecycle"] in {"queued", "accepted", "running"} and row["scope"]["kind"] == "scratch"
    assert doc["session"]["development_grant"]["active"] and doc["agent_availability"]

    # 3-4. Cursor accepts and completes in an isolated scratch location (host-side observation).
    work = tmp_path / "hoodoo-dev"
    work.mkdir()
    for args in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"]):
        subprocess.run(["git", "-C", str(work), *args], check=True)
    (work / "README.md").write_text("keep\n")
    subprocess.run(["git", "-C", str(work), "add", "."], check=True)
    subprocess.run(["git", "-C", str(work), "commit", "-qm", "base"], check=True)
    (work / ".git" / "info" / "exclude").write_text(".forge-scratch/\n")
    baseline = workspace_manifest(str(work))
    folder = work / ".forge-scratch" / KEY
    folder.mkdir(parents=True)
    (folder / "hello.txt").write_text("FORGE-DEV-OK\n")
    observation = observe_scratch_dev(str(work), KEY, baseline)
    assert observation["ok"] and observation["deliverables"][0]["path"] == f".forge-scratch/{KEY}/hello.txt"
    assert observation["deliverables"][0]["content"] == "FORGE-DEV-OK\n"
    run = {
        "id": KEY, "stage": "completed", "exit_code": 0, "pid": 1, "cwd": str(work), "profile": "scratch_dev",
        "session_id": "sess-1", "model": "composer-2.5", "duration_s": 12.5,
        "result_text": "Created hello.txt with FORGE-DEV-OK.", "observation": observation, "deliverables": observation["deliverables"],
    }
    # 5. Evidence and completion report are published.
    bd.publish_terminal(rig.dbx, rig.state, meta, KEY, run)
    report = json.loads(rig.dbx.files[f"{ROOT}/Reports/{KEY}.json"])
    assert report["schema"] == "forge.command.completion.v1" and report["state"] == "completed" and report["agent"] == "cursor"
    assert report["deliverables"][0]["sha256"] == observation["deliverables"][0]["sha256"]
    assert report["deliverables"][0]["dropbox_path"] == f"{ROOT}/Deliverables/{KEY}/hello.txt"
    assert rig.dbx.files[f"{ROOT}/Deliverables/{KEY}/hello.txt"] == b"FORGE-DEV-OK\n"
    kinds = {e["kind"] for e in report["evidence"]}
    assert {"host_observation", "run"} <= kinds
    host = next(e for e in report["evidence"] if e["kind"] == "host_observation")
    assert host["no_tracked_file_changed"] and host["nothing_written_outside_scope"]
    assert "production_deployment" in report["authorization"]["does_not_authorize"]
    assert "content" not in json.dumps(report["deliverables"])

    # 6. ChatGPT retrieves the published status and report: machine-readable, no secrets.
    doc = build_status_document(session=s, state=rig.state, activity=None, cursor_heartbeat={}, claude_heartbeat={}, rows=rig.api.rows, audit_entries=audit.recent(50))
    done = next(r for r in doc["assignments"]["completed"] if r["id"] == KEY)
    assert done["lifecycle"] == "completed" and done["report"]["path"] == f"{ROOT}/Reports/{KEY}.json"
    blob = json.dumps(doc) + json.dumps(report)
    for needle in ("hfm_", "BEGIN", "Bearer", "hoodoo-secrets", "password"):
        assert needle not in blob

    # 7. Forge Command records completion.
    assert rig.api.rows[KEY]["status"] == "done"
    events = [e["event"] for e in audit.recent(100, assignment=KEY)]
    assert events[0] == "submitted" and "registered" in events and "report_published" in events and events[-1] == "completed"
    # The same envelope again is a duplicate and never relaunches.
    (rig.launch / f"{KEY}.json").unlink()
    submit(rig, dev(), s)
    assert not (rig.launch / f"{KEY}.json").exists()
    assert json.loads(rig.dbx.files[f"{ROOT}/Acknowledged/{KEY}-duplicate.json"])["stage"] == "duplicate_ignored"


def test_scratch_observation_flags_out_of_scope_and_tracked_changes(tmp_path):
    work = tmp_path / "w"
    work.mkdir()
    for args in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"]):
        subprocess.run(["git", "-C", str(work), *args], check=True)
    (work / "a.txt").write_text("a\n")
    subprocess.run(["git", "-C", str(work), "add", "."], check=True)
    subprocess.run(["git", "-C", str(work), "commit", "-qm", "b"], check=True)
    (work / ".git" / "info" / "exclude").write_text(".forge-scratch/\n")
    base = workspace_manifest(str(work))
    assert observe_scratch_dev(str(work), KEY, base)["ok"] is False  # no deliverable at all
    (work / ".forge-scratch" / "other").mkdir(parents=True)
    (work / ".forge-scratch" / "other" / "x.txt").write_text("x")
    (work / ".forge-scratch" / KEY).mkdir()
    (work / ".forge-scratch" / KEY / "ok.txt").write_text("ok")
    got = observe_scratch_dev(str(work), KEY, base)
    assert not got["ok"] and got["out_of_scope_files"] == [".forge-scratch/other/x.txt"]
    (work / ".forge-scratch" / "other" / "x.txt").unlink()
    (work / "a.txt").write_text("changed\n")
    assert observe_scratch_dev(str(work), KEY, base)["changed_tracked_files"] == ["a.txt"]


def test_lifecycle_vocabulary():
    assert [lifecycle_of(x) for x in ("held", "queued", "acknowledged", "running", "blocked", "finished", "failed")] == [
        "queued", "queued", "accepted", "running", "blocked", "completed", "failed",
    ]


def test_development_grant_api_is_owner_only_scoped_audited_and_reported(client):
    from tests.test_forge_command import _staff

    admin = {"Authorization": f"Bearer {_staff()}"}
    reader = {"Authorization": f"Bearer {_staff('staff', 'mfg_reader')}"}
    url = "/api/v1/forge/command/bridge/development-grant"
    assert client.post(url, json={}).status_code == 401
    assert client.post(url, headers=reader, json={}).status_code == 404
    assert client.post(url, headers=admin, json={"scopes": ["production"]}).status_code == 422
    assert client.post(url, headers=admin, json={"scopes": ["scratch"], "assignees": ["claude"]}).status_code == 422
    assert client.post(url, headers=admin, json={"duration_s": 99999}).status_code == 422
    granted = client.post(url, headers=admin, json={"duration_s": 600})
    assert granted.status_code == 200, granted.text
    view = granted.json()["development_grant"]
    assert view["active"] and view["scopes"] == ["scratch"] and view["assignees"] == ["cursor"] and view["max_open"] == 1
    assert "production_deployment" in view["never_authorizes"]
    body = client.get("/api/v1/forge/command/status-document", headers=reader).json()
    assert body["session"]["development_grant"]["active"] is True and "audit" in body
    assert client.post(url + "/revoke", headers=reader).status_code == 404
    revoked = client.post(url + "/revoke", headers=admin).json()["development_grant"]
    assert revoked["active"] is False and revoked["state"] == "revoked"
    events = [(e["event"], e.get("grant_kind")) for e in client.get("/api/v1/forge/command/audit", headers=reader).json()["entries"]]
    assert ("grant_issued", "development") in events and ("grant_revoked", "development") in events


def test_published_example_validates_and_is_allowed_under_a_grant():
    from pathlib import Path

    example = json.loads((Path(__file__).resolve().parents[2] / "docs/hoodoo-forge/chatgpt/EXAMPLE_DEVELOPMENT_ASSIGNMENT.json").read_text())
    schema = json.loads((Path(__file__).resolve().parents[2] / "docs/hoodoo-forge/chatgpt/ASSIGNMENT_SCHEMA.json").read_text())
    assert set(example) <= set(schema["properties"])
    assert verdict(example, sess()["development_grant"])[0] == "allow"


def test_historical_assignment_is_closed_once_without_losing_history(rig):
    rig.state["tracked"]["fc-auto-002"] = {"stage": "queued", "assignee": "cursor", "reason": "cursor_invocation_not_enabled", "events": [{"at": "x", "stage": "registered", "detail": "d"}]}
    rig.state["queues"]["cursor"] = ["fc-auto-002", "fc-keep-001"]
    bd.reconcile_historical(rig.state)
    meta = rig.state["tracked"]["fc-auto-002"]
    assert meta["completed_at"] and meta["stage"] == "historical_closed" and meta["reconciled"]["was_stage"] == "queued"
    assert meta["events"][0]["stage"] == "registered" and meta["events"][-1]["stage"] == "reconciled"  # history kept
    assert rig.state["queues"]["cursor"] == ["fc-keep-001"]
    before = json.dumps(meta, sort_keys=True)
    bd.reconcile_historical(rig.state)
    assert json.dumps(rig.state["tracked"]["fc-auto-002"], sort_keys=True) == before  # idempotent
    assert [e["event"] for e in audit.recent(10, assignment="fc-auto-002")] == ["reconciled"]


def test_status_document_reports_acceptance_readiness_and_what_the_owner_must_do(rig):
    from app.forge.status_document import acceptance_readiness

    rig.state["github"] = {"fetched_at": "2026-12-07T07:00:00Z", "error": None}
    host = {"installed": True, "authenticated": True}
    waiting = acceptance_readiness(sess(grant=False, running=False), rig.state, host)
    assert waiting["ready"] is False and len(waiting["waiting_on_owner"]) == 2
    ready = acceptance_readiness(sess(), rig.state, host)
    assert ready["ready"] is True and ready["waiting_on_owner"] == []
    rig.state["github"]["error"] = "mirror stale"
    assert acceptance_readiness(sess(), rig.state, host)["other_blockers"]


def test_bare_string_scope_is_rejected_with_a_helpful_error_and_no_weakening(rig):
    bad = dev(id="fc-chatgpt-dev-009", scope="scratch")
    submit(rig, bad, sess())
    assert rig.api.rows == {} and not rig.launch.exists()
    error = json.loads(rig.dbx.files[f"{ROOT}/Errors/fc-chatgpt-dev-009-error.json"])
    assert error["code"] == "invalid_scope" and '"kind": "scratch"' in error["detail"] and error["contract"].endswith("ASSIGNMENT_SCHEMA.json")
    assert ("rejected", "invalid_scope") in [(e["event"], e.get("code")) for e in audit.recent(20)]
    # the corrected form is accepted by the same grant
    ok = dev(id="fc-chatgpt-dev-010", text="Create .forge-scratch/fc-chatgpt-dev-010/acceptance.txt containing FORGE-OK.", scope={"kind": "scratch", "paths": [".forge-scratch/fc-chatgpt-dev-010/acceptance.txt"]})
    submit(rig, ok, sess())
    assert rig.api.rows["fc-chatgpt-dev-010"]["status"] == "open"
