"""Deterministic Forge Command bridge. Polls Dropbox only while the owner session allows it.

The poller does not call a model. Assignment text is never executed as a shell command.
A launch request is written only while the owner session is running, execution is enabled,
and the assignment is not on the historical skip list. The host runner starts the CLI.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.database import SessionLocal
from app.forge.adapters import plan_delivery
from app.forge.command_lifecycle import finished_assignment, without_queued
from app.forge.cursor_delivery import cursor_cli_available, key_available
from app.forge.cursor_limits import CursorLimits, allow_cursor_run, host_status, write_launch_request
from app.forge.participants import public_roster
from app.forge import audit
from app.forge.status_document import STATUS_PATH, build_status_document
from app.forge.submission import authorize, note_event, open_count, render_instructions, authorize_development
from app.forge.dropbox_schema import (
    DropboxSchemaError,
    assignment_body,
    operation_acquires_workstream_lock,
    operation_releases_workstream_lock,
    validate_message_payload,
)
from app.mfg.connections import client_for

ROOT = "/Hoodoo Forge/Forge Command"
TOKEN_PATH = Path(
    os.environ.get("FORGE_COMMAND_TOKEN_FILE", "/home/ubuntu/hoodoo-secrets/forge-command/bridge.token")
)
STATE_PATH = Path(
    os.environ.get("FORGE_COMMAND_STATE_FILE", "/var/lib/hoodoo/mfg/forge-command/bridge-state.json")
)
HOST_STATUS_PATH = STATE_PATH.parent / "cursor-cli-host.json"
LAUNCH_DIR = STATE_PATH.parent / "cursor-launch"
RUN_DIR = STATE_PATH.parent / "cursor-runs"
LOCK_PATH = Path(
    os.environ.get("FORGE_COMMAND_LOCK_FILE", "/var/lib/hoodoo/mfg/forge-command/bridge.lock")
)
LOG_PATH = Path(
    os.environ.get("FORGE_COMMAND_LOG_FILE", "/var/lib/hoodoo/mfg/forge-command/bridge.log")
)
API_BASE = os.environ.get("FORGE_COMMAND_API_BASE", "http://127.0.0.1:8000/api/v1/forge/command")


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def log(message: str) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    line = f"{utc_now()} {message}\n"
    with LOG_PATH.open("a", encoding="utf-8") as handle:
        handle.write(line)
    if LOG_PATH.stat().st_size > 200_000:
        text = LOG_PATH.read_text(encoding="utf-8")
        LOG_PATH.write_text(text[-100_000:], encoding="utf-8")


def load_state() -> dict[str, Any]:
    if not STATE_PATH.exists():
        return {"seen": {}, "partials": {}, "tracked": {}, "workstreams": {}}
    return json.loads(STATE_PATH.read_text(encoding="utf-8"))


def save_state(state: dict[str, Any]) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(STATE_PATH)


def read_token() -> str:
    return TOKEN_PATH.read_text(encoding="utf-8").strip()


def http_json(method: str, path: str, token: str, body: dict | None = None) -> tuple[int, Any]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        f"{API_BASE}{path}",
        data=data,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = response.read()
            return response.status, json.loads(raw.decode("utf-8")) if raw else None
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            parsed = json.loads(raw.decode("utf-8")) if raw else None
        except json.JSONDecodeError:
            parsed = {"detail": "request failed"}
        return exc.code, parsed


def assignee_enabled(session: dict[str, Any], assignee: str) -> bool:
    if assignee == "cursor":
        return bool(session.get("enable_cursor", True))
    if assignee == "claude":
        return bool(session.get("enable_claude", True))
    return True


def should_scan_inbox(session: dict[str, Any]) -> bool:
    from app.forge.operational_mode import allows_inbox_scan

    op = (session.get("operational_mode") or {}).get("mode") or "ACTIVE"
    manual = bool(session.get("check_now_pending"))
    if not allows_inbox_scan(op, manual_check_now=manual):
        return False
    if not session.get("enable_chatgpt", True):
        return False
    return bool(session.get("poll_inbox_allowed") or session.get("check_now_pending"))


def should_dispatch(session: dict[str, Any]) -> bool:
    from app.forge.operational_mode import allows_cursor_dispatch

    op = (session.get("operational_mode") or {}).get("mode") or "ACTIVE"
    return bool(session.get("dispatch_allowed")) and allows_cursor_dispatch(op)


def upload_json(client, folder: str, name: str, payload: dict) -> None:
    body = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
    client.upload(f"{ROOT}/{folder}/{name}", body, mode="overwrite")


def scan_inbox(client, session: dict[str, Any], state: dict[str, Any], token: str) -> None:
    entries = [
        entry
        for entry in client.list_folder(f"{ROOT}/Inbox")
        if entry.get(".tag") == "file" and str(entry.get("name", "")).endswith(".json")
    ]
    names = {str(entry.get("name")) for entry in entries}
    partials = state.setdefault("partials", {})
    for name in list(partials):
        if name not in names:
            partials.pop(name, None)
    for entry in entries:
        name = str(entry.get("name"))
        remote_id = str(entry.get("id") or "")
        rev = str(entry.get("rev") or "")
        size = int(entry.get("size") or 0)
        if size <= 0 or not remote_id.startswith("id:"):
            partials[name] = {"rev": rev, "size": size, "at": utc_now()}
            continue
        raw = b"".join(client.download_id(remote_id, rev))
        if len(raw) != size:
            partials[name] = {"rev": rev, "size": size, "at": utc_now()}
            continue
        digest = hashlib.sha256(raw).hexdigest()
        seen = state.setdefault("seen", {})
        if _inbox_seen_skip(seen.get(name), digest):
            continue
        handle_file(client, session, state, token, name, raw, digest)


def archive_inbox(client, name: str) -> None:
    try:
        client.rpc(
            "files/move_v2",
            {"from_path": f"{ROOT}/Inbox/{name}", "to_path": f"{ROOT}/Archive/{name}", "autorename": True},
        )
    except Exception:
        log(f"inbox copy kept for {name}")


def dependency_done(state: dict[str, Any], key: str, token: str) -> bool:
    """A dependency is done when it has a stored result. Historical ids have none and never satisfy it."""
    if (state.get("tracked") or {}).get(key, {}).get("completed_at"):
        return True
    status, row = http_json("GET", f"/assignments/{urllib.parse.quote(key)}", token)
    return status == 200 and bool(row) and row.get("status") == "done" and bool(row.get("result"))


def hold_message(client, state, message, name: str, code: str, detail: str, owner_action: str | None, origin: dict | None = None) -> None:
    """Keep the Inbox file for a later scan and tell ChatGPT why, once per reason."""
    held = state.setdefault("held", {})
    entry = held.get(message.id)
    if entry and entry.get("reason") == code:
        return
    extra = message.extra()
    held[message.id] = {
        "reason": code,
        "detail": detail,
        "owner_action": owner_action,
        "source": name,
        "recipient": message.recipient or message.assignee,
        "operation": message.operation,
        "sender": message.sender,
        "title": extra.get("title"),
        "originator": extra.get("originator"),
        "priority": extra.get("priority"),
        "depends_on": list(message.depends_on),
        "held_at": utc_now(),
        "origin": origin,
    }
    upload_json(
        client,
        "Acknowledged",
        f"{message.id}-ack.json",
        {
            "schema": "forge.command.ack.v1",
            "id": message.id,
            "source": name,
            "stage": "held",
            "dispatched": False,
            "reason": code,
            "detail": detail,
            "owner_action": owner_action,
            "origin": origin,
            "at": utc_now(),
        },
    )
    log(f"held {message.id} {code}")


GITHUB_INDEX_MAX_AGE_S = 300


def _inbox_seen_skip(seen_entry: dict | None, digest: str) -> bool:
    """Skip only terminal successes/conflicts; re-try errors so policy fixes can register the same envelope."""
    if not seen_entry or seen_entry.get("sha256") != digest:
        return False
    return seen_entry.get("phase") in {"acknowledged", "skipped_conflict"}


def scan_github(client, session: dict[str, Any], state: dict[str, Any], token: str) -> None:
    """Feed inbox/*.json from the read-only GitHub mirror through the same validation and grant pipeline.

    The host runner fetches the mirror. This reads it, records commit provenance, and never writes to GitHub.
    """
    index_path = STATE_PATH.parent / "github-inbox-index.json"
    mirror = STATE_PATH.parent / "github-inbox"
    try:
        index = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    state["github"] = {k: index.get(k) for k in ("repo", "branch", "head", "fetched_at", "error")}
    if index.get("error") or not isinstance(index.get("files"), dict):
        return
    try:
        age = (datetime.now(UTC) - datetime.fromisoformat(str(index.get("fetched_at")).replace("Z", "+00:00"))).total_seconds()
    except ValueError:
        return
    if age > GITHUB_INDEX_MAX_AGE_S:
        state["github"]["error"] = "mirror stale"
        return
    seen = state.setdefault("seen", {})
    for name, info in sorted(index["files"].items()):
        path = mirror / "inbox" / name
        if "/" in name or not name.endswith(".json") or path.is_symlink() or not path.is_file():
            continue
        raw = path.read_bytes()
        if not raw or len(raw) > 65_536:
            continue
        digest = hashlib.sha256(raw).hexdigest()
        key = f"github:{name}"
        if _inbox_seen_skip(seen.get(key), digest):
            continue
        origin = {
            "transport": "github",
            "key": key,
            "repo": index.get("repo"),
            "branch": index.get("branch"),
            "path": info.get("path"),
            "commit": info.get("commit"),
            "blob": info.get("blob"),
            "author": info.get("author"),
            "committed_at": info.get("committed_at"),
            "mirror_head": index.get("head"),
        }
        handle_file(client, session, state, token, name, raw, digest, origin)


def handle_review_envelope(
    client,
    session: dict[str, Any],
    state: dict[str, Any],
    token: str,
    name: str,
    payload: dict[str, Any],
    digest: str,
    origin: dict | None,
    skey: str,
) -> None:
    from app.forge.chatgpt_review import (
        ReviewValidationError,
        authorize_review_sender,
        review_digest,
        validate_review_envelope,
    )

    seen = state.setdefault("seen", {})
    try:
        envelope = validate_review_envelope(payload)
    except ReviewValidationError as exc:
        upload_json(
            client,
            "Errors",
            f"{Path(name).stem}-error.json",
            {"schema": "forge.command.bridge.error.v1", "code": exc.code, "detail": str(exc), "at": utc_now()},
        )
        seen[skey] = {"sha256": digest, "phase": "error", "at": utc_now()}
        log(f"rejected review {name} {exc.code}")
        return
    rid = envelope["id"]
    prior = seen.get(skey)
    if prior and prior.get("sha256") == digest and prior.get("phase") == "acknowledged":
        log(f"duplicate review ignored {rid}")
        return
    verdict_granted, code, detail = authorize_review_sender(sender=envelope.get("sender", "chatgpt"), grant=session.get("submission_grant") or {})
    if verdict_granted != "allow":
        phase = "error" if verdict_granted == "reject" else "held"
        if verdict_granted == "reject":
            upload_json(client, "Errors", f"{rid}-error.json", {"schema": "forge.command.bridge.error.v1", "code": code, "detail": detail, "id": rid, "at": utc_now()})
        seen[skey] = {"sha256": digest, "phase": phase, "at": utc_now(), "key": rid}
        log(f"review {verdict_granted} {rid} {code}")
        return
    body_digest = review_digest(envelope)
    status, result = http_json(
        "POST",
        "/reviews/ingest",
        token,
        {"envelope": payload, "digest": body_digest, "origin": origin},
    )
    if status not in {200, 201}:
        detail_msg = result.get("detail") if isinstance(result, dict) else str(result)
        upload_json(
            client,
            "Errors",
            f"{rid}-error.json",
            {"schema": "forge.command.bridge.error.v1", "code": "review_apply_failed", "detail": str(detail_msg)[:400], "id": rid, "at": utc_now()},
        )
        seen[skey] = {"sha256": digest, "phase": "error", "at": utc_now()}
        log(f"review apply failed {rid} {status}")
        return
    upload_json(
        client,
        "Reviews",
        f"{rid}.json",
        {
            "schema": "forge.command.review.record.v1",
            "id": rid,
            "target_assignment": envelope["target_assignment"],
            "verdict": envelope["verdict"],
            "origin": origin,
            "result": result,
            "at": utc_now(),
        },
    )
    upload_json(
        client,
        "Acknowledged",
        f"{rid}-ack.json",
        {
            "schema": "forge.command.ack.v1",
            "id": rid,
            "stage": "review_applied",
            "target_assignment": envelope["target_assignment"],
            "verdict": envelope["verdict"],
            "lifecycle_state": (result or {}).get("lifecycle_state") if isinstance(result, dict) else None,
            "at": utc_now(),
        },
    )
    seen[skey] = {"sha256": digest, "phase": "acknowledged", "key": rid, "at": utc_now(), "target": envelope["target_assignment"]}
    if not origin:
        archive_inbox(client, name)
    audit.record("review_applied", assignment=envelope["target_assignment"], participant="chatgpt", state=envelope["verdict"])
    log(f"review applied {rid} -> {envelope['target_assignment']} {envelope['verdict']}")


def handle_supervision_checkin(
    client,
    session: dict[str, Any],
    state: dict[str, Any],
    name: str,
    payload: dict[str, Any],
    digest: str,
    origin: dict | None,
    skey: str,
) -> None:
    from app.forge.chatgpt_supervision_checkin import (
        CHECKIN_SCHEMA,
        CheckinValidationError,
        authorize_checkin,
        to_heartbeat_record,
        validate_checkin,
    )

    seen = state.setdefault("seen", {})
    try:
        envelope = validate_checkin(payload)
    except CheckinValidationError as exc:
        upload_json(
            client,
            "Errors",
            f"{Path(name).stem}-error.json",
            {"schema": "forge.command.bridge.error.v1", "code": exc.code, "detail": str(exc), "at": utc_now()},
        )
        seen[skey] = {"sha256": digest, "phase": "error", "at": utc_now()}
        log(f"rejected check-in {name} {exc.code}")
        return
    cid = envelope["id"]
    prior = seen.get(skey)
    if prior and prior.get("sha256") == digest and prior.get("phase") == "acknowledged":
        log(f"duplicate supervision check-in ignored {cid}")
        return
    verdict, code, detail = authorize_checkin(session=session)
    if verdict != "allow":
        phase = "error" if verdict == "reject" else "held"
        if verdict == "reject":
            upload_json(
                client,
                "Errors",
                f"{cid}-error.json",
                {"schema": "forge.command.bridge.error.v1", "code": code, "detail": detail, "id": cid, "at": utc_now()},
            )
        seen[skey] = {"sha256": digest, "phase": phase, "at": utc_now(), "key": cid}
        log(f"check-in {verdict} {cid} {code}")
        return
    heartbeat = to_heartbeat_record(envelope)
    upload_json(client, "Queues/chatgpt", "heartbeat.json", heartbeat)
    upload_json(
        client,
        "Supervision",
        f"{cid}.json",
        {"schema": "forge.command.supervision_checkin.record.v1", "envelope": envelope, "origin": origin, "at": utc_now()},
    )
    upload_json(
        client,
        "Acknowledged",
        f"{cid}-ack.json",
        {
            "schema": "forge.command.ack.v1",
            "id": cid,
            "stage": "supervision_checkin",
            "at": envelope["at"],
            "note": (envelope.get("note") or "")[:400],
        },
    )
    seen[skey] = {"sha256": digest, "phase": "acknowledged", "key": cid, "at": utc_now()}
    if not origin:
        archive_inbox(client, name)
    audit.record("supervision_checkin", participant="chatgpt", assignment=cid, state="acknowledged")
    log(f"supervision check-in {cid}")


def handle_file(client, session, state, token, name: str, raw: bytes, digest: str, origin: dict | None = None) -> None:
    seen = state.setdefault("seen", {})
    skey = origin["key"] if origin else name
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        code = "invalid_json"
        upload_json(
            client,
            "Errors",
            f"{Path(name).stem}-error.json",
            {
                "schema": "forge.command.bridge.error.v1",
                "code": code,
                "detail": str(exc)[:400],
                "source": name,
                "contract": "/Hoodoo Forge/Forge Command/ChatGPT/REVIEW_SCHEMA.json",
                "at": utc_now(),
            },
        )
        seen[skey] = {"sha256": digest, "phase": "error", "at": utc_now()}
        log(f"rejected {name} {code}")
        return
    from app.forge.chatgpt_review import REVIEW_SCHEMA
    from app.forge.chatgpt_supervision_checkin import CHECKIN_SCHEMA, HEARTBEAT_SCHEMA

    if isinstance(payload, dict) and payload.get("schema") == REVIEW_SCHEMA:
        handle_review_envelope(client, session, state, token, name, payload, digest, origin, skey)
        return
    if isinstance(payload, dict) and (
        payload.get("schema") == CHECKIN_SCHEMA
        or (payload.get("schema") == HEARTBEAT_SCHEMA and payload.get("id") == "chatgpt")
    ):
        handle_supervision_checkin(client, session, state, name, payload, digest, origin, skey)
        return
    try:
        message = validate_message_payload(payload)
    except DropboxSchemaError as exc:
        code = getattr(exc, "code", "invalid_json")
        upload_json(
            client,
            "Errors",
            f"{Path(name).stem}-error.json",
            {
                "schema": "forge.command.bridge.error.v1",
                "code": code,
                "detail": str(getattr(exc, "message", "") or "")[:400],
                "source": name,
                "contract": "/Hoodoo Forge/Forge Command/ChatGPT/ASSIGNMENT_SCHEMA.json",
                "at": utc_now(),
            },
        )
        audit.record("rejected", code=code, detail=str(getattr(exc, "message", "") or "")[:300], origin={"path": name} if name else None)
        seen[skey] = {"sha256": digest, "phase": "error", "at": utc_now()}
        log(f"rejected {name} {code}")
        return

    assignee = message.assignee or "cursor"
    if not assignee_enabled(session, assignee):
        upload_json(
            client,
            "Errors",
            f"{message.id}-error.json",
            {"schema": "forge.command.bridge.error.v1", "code": "channel_disabled", "id": message.id, "at": utc_now()},
        )
        seen[skey] = {"sha256": digest, "phase": "error", "at": utc_now()}
        log(f"channel disabled {message.id} {assignee}")
        return

    tracked_all = state.setdefault("tracked", {})
    prior = tracked_all.get(message.id)
    if prior is not None:
        if prior.get("sha256") == digest:
            # Duplicate delivery of an id that is already registered. It never plans or launches again.
            note_event(prior, "duplicate_ignored", name)
            upload_json(
                client,
                "Acknowledged",
                f"{message.id}-duplicate.json",
                {
                    "schema": "forge.command.ack.v1",
                    "id": message.id,
                    "stage": "duplicate_ignored",
                    "dispatched": False,
                    "reason": "duplicate_delivery_not_executed",
                    "at": utc_now(),
                },
            )
            seen[skey] = {"sha256": digest, "phase": "acknowledged", "key": message.id, "at": utc_now(), "duplicate": True}
            if not origin:
                archive_inbox(client, name)
            log(f"duplicate delivery ignored {message.id}")
        else:
            seen[skey] = {"sha256": digest, "phase": "skipped_conflict", "key": message.id, "at": utc_now()}
            log(f"already registered with different text {message.id}")
        return

    audit.record("submitted", assignment=message.id, operation=message.operation, participant=assignee, origin=origin and {k: origin.get(k) for k in ("transport", "repo", "path", "commit", "author")})
    op_mode = (session.get("operational_mode") or {}).get("mode") or "ACTIVE"
    if message.operation == "assignment":
        verdict, code, detail = authorize_development(
            message,
            session.get("development_grant") or {},
            open_assignments=open_count(tracked_all),
            assignee=assignee,
            operational_mode=op_mode,
        )
    else:
        verdict, code, detail = authorize(
            message,
            session.get("submission_grant") or {},
            open_assignments=open_count(tracked_all),
            assignee=assignee,
        )
    if verdict != "allow":
        audit.record("rejected" if verdict == "reject" else "held", assignment=message.id, code=code, detail=detail, operation=message.operation)
    if verdict == "reject":
        prior = seen.get(skey) or {}
        if not (prior.get("phase") == "error" and prior.get("sha256") == digest and prior.get("reject_code") == code):
            upload_json(
                client,
                "Errors",
                f"{message.id}-error.json",
                {"schema": "forge.command.bridge.error.v1", "code": code, "detail": detail, "id": message.id, "at": utc_now()},
            )
            log(f"rejected {message.id} {code}")
        state.setdefault("held", {}).pop(message.id, None)
        seen[skey] = {"sha256": digest, "phase": "error", "at": utc_now(), "reject_code": code, "key": message.id}
        return
    if verdict == "hold":
        hold_message(client, state, message, name, code, detail, {"submission_grant_required": "Issue an Inbox submission grant", "development_grant_required": "Issue a development grant"}.get(code, "Close or finish an open assignment"), origin)
        return
    if not should_dispatch(session):
        hold_message(client, state, message, name, "development_not_running", "Development is not running.", "Start development", origin)
        return
    waiting = [dep for dep in message.depends_on if not dependency_done(state, dep, token)]
    if waiting:
        hold_message(client, state, message, name, "waiting_on_dependency", "Waiting for a result from: " + ", ".join(waiting), None, origin)
        return
    state.setdefault("held", {}).pop(message.id, None)

    workstreams = state.setdefault("workstreams", {})
    if message.workstream and operation_acquires_workstream_lock(message.operation):
        lock = workstreams.get(message.workstream)
        if lock and lock.get("developer") != assignee and lock.get("key") != message.id:
            upload_json(
                client,
                "Errors",
                f"{message.id}-error.json",
                {
                    "schema": "forge.command.bridge.error.v1",
                    "code": "workstream_locked",
                    "id": message.id,
                    "at": utc_now(),
                },
            )
            seen[skey] = {"sha256": digest, "phase": "error", "at": utc_now()}
            log(f"workstream locked {message.id}")
            return

    status, registered = http_json(
        "POST",
        "/assignments",
        token,
        {"key": message.id, "assignment": assignment_body(message)},
    )
    if status == 409:
        seen[skey] = {"sha256": digest, "phase": "skipped_conflict", "key": message.id, "at": utc_now()}
        log(f"already registered with different text {message.id}")
        return
    if status not in (200, 201):
        log(f"register failed {message.id} {status}")
        return
    recipient = message.recipient or assignee
    completed = {key for key, meta in state.get("tracked", {}).items() if meta.get("completed_at")}
    subscription = host_status(HOST_STATUS_PATH)
    decision = plan_delivery(
        recipient=recipient,
        dispatch_allowed=should_dispatch(session),
        recipient_enabled=assignee_enabled(session, recipient),
        already_invoked=False,
        depends_on=message.depends_on,
        completed_ids=completed,
        cursor_key_present=subscription["authenticated"],
        cursor_cli_present=subscription["installed"],
    )
    if message.workstream and operation_releases_workstream_lock(message.operation):
        lock = workstreams.get(message.workstream)
        if lock and lock.get("key") == message.id:
            workstreams.pop(message.workstream, None)
    elif message.workstream and operation_acquires_workstream_lock(message.operation):
        workstreams[message.workstream] = {"developer": assignee, "key": message.id, "since": utc_now()}
    upload_json(
        client,
        "Acknowledged",
        f"{message.id}-ack.json",
        {
            "schema": "forge.command.ack.v1",
            "id": message.id,
            "source": name,
            "api_status": (registered or {}).get("status"),
            "registered_at": utc_now(),
            "stage": decision.stage,
            "origin": origin,
            "recipient": recipient,
            "adapter": decision.adapter,
            "dispatched": False,
            "reason": decision.reason,
        },
    )
    state.setdefault("queues", {}).setdefault(decision.queue, [])
    if message.id not in state["queues"][decision.queue]:
        state["queues"][decision.queue].append(message.id)
    state.setdefault("tracked", {})[message.id] = {
        "source": name,
        "operation": message.operation,
        "sender": message.sender,
        "assignee": assignee,
        "recipient": recipient,
        "adapter": decision.adapter,
        "workstream": message.workstream,
        "depends_on": list(message.depends_on),
        "sha256": digest,
        "registered_at": utc_now(),
        "stage": decision.stage,
        "dispatched": False,
        "reason": decision.reason,
        "title": message.extra().get("title"),
        "originator": message.extra().get("originator"),
        "priority": message.extra().get("priority") or "normal",
        "owner_actions": list(message.extra().get("owner_actions") or ()),
        "assignment_sha256": hashlib.sha256(assignment_body(message).encode("utf-8")).hexdigest(),
        "origin": origin,
    }
    note_event(state["tracked"][message.id], "registered", f"{decision.stage}:{decision.reason}")
    state["tracked"][message.id]["scope"] = message.extra().get("scope")
    state["tracked"][message.id]["completion_criteria"] = list(message.extra().get("completion_criteria") or ())
    state["tracked"][message.id]["deliverables_requested"] = list(message.extra().get("deliverables") or ())
    audit.record("registered", assignment=message.id, state=decision.stage, participant=recipient, operation=message.operation, scope=message.extra().get("scope"), origin=origin and {k: origin.get(k) for k in ("transport", "commit", "path")})
    seen[skey] = {"sha256": digest, "phase": "acknowledged", "key": message.id, "at": utc_now()}
    if decision.write_queue:
        try:
            client.create_folder(f"{ROOT}/Queues/{decision.queue}")
        except Exception:
            pass
        upload_json(
            client,
            f"Queues/{decision.queue}",
            f"{message.id}.json",
            {
                "schema": "forge.command.queue.v1",
                "id": message.id,
                "sender": message.sender,
                "recipient": recipient,
                "adapter": decision.adapter,
                "operation": message.operation,
                "text": render_instructions(message, claude=recipient == "claude"),
                "stage": decision.stage,
                "depends_on": list(message.depends_on),
            },
        )
    if decision.invoke_cursor:
        limits = CursorLimits.load()
        active = sum(
            1
            for meta in state.get("tracked", {}).values()
            if meta.get("stage") in {"launching", "initialized", "running", "dispatched"}
            and not meta.get("completed_at")
            and not meta.get("result_published")
        )
        allowed, reason = allow_cursor_run(limits, message.id, active)
        state["tracked"][message.id]["dispatched"] = False
        if not allowed:
            state["tracked"][message.id]["reason"] = reason
            log(f"cursor cli not started {message.id} {reason}")
        else:
            from app.forge.cursor_execution import operation_category, profile_for_operation
            from app.forge.execution_profiles import resolve_profile

            scope = message.extra().get("scope") or {}
            scope_kind = scope.get("kind") if isinstance(scope, dict) else None
            profile_key, profile_cfg = resolve_profile(message.operation, scope_kind)
            write_launch_request(
                LAUNCH_DIR,
                {
                    "id": message.id,
                    "model": "composer-2.5",
                    "timeout_s": min(profile_cfg.get("timeout_s") or limits.timeout_s, limits.timeout_s, 900),
                    "max_retries": 0,
                    "workspace": limits.workspace,
                    "operation": message.operation,
                    "category": operation_category(message.operation),
                    "scope": scope,
                    "profile": profile_cfg.get("base_profile") or profile_for_operation(message.operation, scope_kind),
                    "profile_key": profile_key,
                    "max_turns": profile_cfg.get("max_turns"),
                    "allowed_operations": list(message.extra().get("allowed_operations") or []),
                    "text": render_instructions(message),
                },
            )
            state["tracked"][message.id]["stage"] = "queued"
            state["tracked"][message.id]["reason"] = "launch_requested"
            state["tracked"][message.id]["ack_corrected"] = True
            note_event(state["tracked"][message.id], "launch_requested", "cursor")
            log(f"cursor launch requested {message.id}")
    if origin:
        # The GitHub repository is read-only here. Keep a Dropbox copy of the exact envelope beside the ack.
        client.upload(f"{ROOT}/Acknowledged/{name}", raw, mode="overwrite")
    else:
        try:
            client.rpc(
                "files/move_v2",
                {
                    "from_path": f"{ROOT}/Inbox/{name}",
                    "to_path": f"{ROOT}/Acknowledged/{name}",
                    "autorename": True,
                },
            )
        except Exception:
            log(f"ack written; inbox copy kept for {message.id}")
    log(f"acknowledged {message.id}")


def sync_results(client, state: dict[str, Any], token: str) -> int:
    historical = CursorLimits.load().historical_ids
    pending = 0
    for key, meta in list(state.get("tracked", {}).items()):
        if meta.get("completed_at") or key in historical:
            continue
        pending += 1
        status, row = http_json("GET", f"/assignments/{urllib.parse.quote(key)}", token)
        if status != 200 or not row or row.get("status") != "done" or not row.get("result"):
            continue
        upload_json(
            client,
            "Results",
            f"{key}.json",
            {"schema": "forge.command.result.v1", "id": key, "result": row["result"], "completed_at": utc_now()},
        )
        source = str(meta.get("source") or f"{key}.json")
        try:
            client.rpc(
                "files/copy_v2",
                {
                    "from_path": f"{ROOT}/Acknowledged/{source}",
                    "to_path": f"{ROOT}/Archive/{source}",
                    "autorename": True,
                },
            )
        except Exception:
            log(f"result published; archive copy skipped for {key}")
        meta["completed_at"] = utc_now()
        pending -= 1
        log(f"result published {key}")
    return pending


def observe_host_runs(client, state: dict[str, Any]) -> None:
    """Mirror the host record. An exited process is never left dispatched."""
    from app.forge.bridge_run_reconciliation import (
        relocate_archived_run_files,
        should_ingest_terminal,
    )

    if not RUN_DIR.is_dir():
        return
    relocate_archived_run_files(RUN_DIR)
    for path in RUN_DIR.glob("*.json"):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        key = str(record.get("id") or "")
        meta = state.get("tracked", {}).get(key)
        if not meta:
            continue
        stage = str(record.get("stage") or record.get("phase") or "")
        if stage in {"completed", "failed", "cancelled", "timed_out"}:
            if not should_ingest_terminal(meta, record, path):
                continue
            publish_terminal(client, state, meta, key, record)
            continue
        if stage in {"launching", "initialized", "running"} and meta.get("stage") != stage:
            meta["stage"] = stage
            meta["dispatched"] = True
            meta["invocation_id"] = str(record.get("pid") or "")
            meta["reason"] = stage
            meta["running"] = True
            note_event(meta, stage, "cursor")
            if stage == "initialized" or (stage == "running" and not meta.get("accepted_at")):
                meta["accepted_at"] = meta.get("accepted_at") or utc_now()
                audit.record("accepted", assignment=key, participant="cursor", state="accepted")
            if stage == "running":
                audit.record("running", assignment=key, participant="cursor", state="running")
            upload_json(
                client,
                "Acknowledged",
                f"{key}-ack.json",
                {
                    "schema": "forge.command.ack.v1",
                    "id": key,
                    "source": meta.get("source"),
                    "stage": stage,
                    "dispatched": True,
                    "running": True,
                    "invocation_id": meta["invocation_id"],
                    "reason": stage,
                },
            )
            log(f"cursor {stage} {key}")


def release_completed_queue(client, state: dict[str, Any], key: str, meta: dict[str, Any]) -> None:
    """Remove a finished assignment from every recipient queue."""
    state["queues"] = without_queued(state.get("queues") or {}, key)
    recipient = str(meta.get("recipient") or meta.get("assignee") or "cursor")
    queue = "claude" if recipient == "claude" else "cursor"
    try:
        client.rpc("files/delete_v2", {"path": f"{ROOT}/Queues/{queue}/{key}.json"})
    except Exception:
        log(f"queue file already absent {key}")


REPORT_SCHEMA = "forge.command.completion.v1"
LIFECYCLE_OF_STAGE = {"completed": "completed", "failed": "failed", "timed_out": "failed", "cancelled": "failed", "startup_failed": "failed"}


def publish_completion_report(client, state, meta: dict[str, Any], key: str, *, stage: str, summary: str, agent: str, run: dict[str, Any] | None = None, deliverables: list | None = None, evidence: list | None = None) -> None:
    """One structured report per development assignment, for ChatGPT to retrieve.

    Contents are references and hashes plus small deliverables copied to Deliverables/{id}/. No credentials,
    no environment, no instruction text. The report is a record only: it authorizes nothing.
    """
    if (meta.get("report_published") and not meta.get("retry_attempt_id")) or meta.get("operation") != "assignment":
        return
    if stage != "completed":
        return
    refs = []
    for item in (deliverables or [])[:20]:
        if isinstance(item, dict):
            ref = {"path": str(item.get("path"))[:200], "bytes": item.get("bytes"), "sha256": item.get("sha256")}
            remote = None
            if item.get("publishable") and isinstance(item.get("content"), str) and item.get("path"):
                name = Path(str(item["path"])).name
                try:
                    client.upload(f"{ROOT}/Deliverables/{key}/{name}", item["content"].encode("utf-8"), mode="overwrite")
                    remote = f"{ROOT}/Deliverables/{key}/{name}"
                except Exception:
                    remote = None
            ref["dropbox_path"] = remote
            refs.append(ref)
        else:
            refs.append({"path": str(item)[:200], "bytes": None, "sha256": None, "dropbox_path": None})
    observation = (run or {}).get("observation")
    proof = list(evidence or [])
    if isinstance(observation, dict):
        proof.append({
            "kind": "host_observation",
            "scope_prefix": observation.get("scope_prefix"),
            "no_tracked_file_changed": not observation.get("changed_tracked_files") and not observation.get("removed_tracked_files"),
            "nothing_written_outside_scope": not observation.get("out_of_scope_files"),
            "out_of_scope_files": observation.get("out_of_scope_files"),
            "checked_by": "forge-cursor-runner (host), not by the model",
        })
    if run:
        proof.append({"kind": "run", "session_id": run.get("session_id"), "exit_code": run.get("exit_code"), "duration_s": run.get("duration_s"), "model": run.get("model"), "profile": run.get("profile")})
    document = {
        "schema": REPORT_SCHEMA,
        "id": key,
        "title": meta.get("title"),
        "state": LIFECYCLE_OF_STAGE.get(stage, "completed" if stage in {"completed", "result_published"} else stage),
        "agent": agent,
        "originator": meta.get("originator"),
        "scope": meta.get("scope"),
        "origin": meta.get("origin"),
        "registered_at": meta.get("registered_at"),
        "accepted_at": meta.get("accepted_at"),
        "completed_at": meta.get("completed_at") or utc_now(),
        "summary": summary[:4000],
        "completion_criteria": meta.get("completion_criteria") or [],
        "deliverables": refs,
        "evidence": proof,
        "progress": meta.get("events") or [],
        "blockers": meta.get("blockers") or [],
        "owner_decisions": meta.get("owner_actions") or [],
        "authorization": {
            "grant": "development",
            "does_not_authorize": ["production_deployment", "computer_restart", "application_termination", "destructive_operation", "manufacturing_release"],
        },
        "review": {
            "state": "awaiting_chatgpt_review" if stage == "completed" else "failed_execution",
            "note": "ChatGPT reviews this report; Forge Command has recorded the agent's completion."
            if stage == "completed"
            else "Execution failed; see Errors and execution_attempts. Retry only when authorized.",
        },
    }
    if stage == "completed":
        upload_json(client, "Reports", f"{key}.json", document)
    meta["report_published"] = True
    meta["report"] = {"path": f"{ROOT}/Reports/{key}.json", "deliverables": len(refs)}
    meta["deliverables"] = [{k: r.get(k) for k in ("path", "bytes", "sha256", "dropbox_path")} for r in refs]
    audit.record("report_published", assignment=key, state=document["state"], participant=agent, report=meta["report"]["path"], deliverables=[r["path"] for r in refs])


def publish_terminal(client, state: dict[str, Any], meta: dict[str, Any], key: str, record: dict[str, Any]) -> None:
    from app.forge.bridge_run_reconciliation import record_terminal_ingestion, should_ingest_terminal

    run_path = RUN_DIR / f"{key}.json"
    if not should_ingest_terminal(meta, record, run_path):
        return
    stage = str(record.get("stage") or "failed")
    answer = str(record.get("result_text") or record.get("failure_reason") or stage)[:4000]
    meta["completed_at"] = meta.get("completed_at") or utc_now()
    meta["stage"] = stage
    meta["dispatched"] = False
    meta["running"] = False
    meta["invocation_id"] = str(record.get("pid") or meta.get("invocation_id") or "")
    meta["reason"] = str(record.get("failure_reason") or record.get("stop_reason") or stage)
    meta["exit_code"] = record.get("exit_code")
    note_event(meta, stage, answer[:120])
    meta["session_id"] = record.get("session_id") or None
    meta["duration_s"] = record.get("duration_s")
    meta["usage"] = record.get("usage") if isinstance(record.get("usage"), dict) else None
    meta["category"] = str(record.get("category") or meta.get("category") or "")
    outcome = "completed" if stage == "completed" else "failed"
    execution = {
        "attempt_id": str(record.get("attempt_id") or meta.get("retry_attempt_id") or meta.get("invocation_id") or ""),
        "stage": stage,
        "exit_code": record.get("exit_code"),
        "duration_s": record.get("duration_s"),
        "profile": record.get("profile"),
        "profile_key": record.get("profile_key"),
        "max_turns": record.get("max_turns"),
        "model": record.get("model"),
        "failure_reason": record.get("failure_reason"),
        "at": utc_now(),
    }
    retry_attempt = meta.get("retry_attempt_id")
    republish = bool(retry_attempt) and meta.get("api_published")
    if not meta.get("api_published") or republish:
        status, _body = http_json(
            "POST",
            f"/assignments/{urllib.parse.quote(key)}/result",
            read_token(),
            {"result": answer, "outcome": outcome, "execution": execution},
        )
        if status in {200, 201}:
            meta["api_published"] = True
        elif status == 409 and not republish:
            meta["api_published"] = True
            log(f"result already stored {key}")
        elif status == 409 and republish:
            pass
        else:
            log(f"result publish failed {key} {status}")
            return
    folder = "Results" if stage == "completed" else "Errors"
    if not meta.get("dropbox_published") or republish:
        try:
            upload_json(
                client,
                folder,
                f"{key}.json",
                {
                    "schema": "forge.command.result.v1" if stage == "completed" else "forge.command.error.v1",
                    "id": key,
                    "stage": stage,
                    "result": answer,
                    "exit_code": record.get("exit_code"),
                    "stop_reason": record.get("stop_reason"),
                    "session_id": record.get("session_id") or None,
                    "duration_s": record.get("duration_s"),
                    "usage": meta.get("usage"),
                    "category": meta.get("category") or None,
                    "origin": meta.get("origin"),
                    "counts": record.get("counts"),
                    "checksums": record.get("checksums"),
                    "observation": record.get("observation"),
                    "unexecuted_scratch_files": record.get("unexecuted_scratch_files"),
                    "stdout": record.get("stdout"),
                    "stderr": record.get("stderr"),
                    "retry": False,
                },
            )
            upload_json(
                client,
                "Acknowledged",
                f"{key}-ack.json",
                {
                    "schema": "forge.command.ack.v1",
                    "id": key,
                    "source": meta.get("source"),
                    "stage": stage,
                    "dispatched": False,
                    "running": False,
                    "reason": meta["reason"],
                    "invocation_id": meta["invocation_id"],
                },
            )
            meta["dropbox_published"] = True
        except Exception:
            log(f"dropbox result failed {key}")
            return
    meta["accepted_at"] = meta.get("accepted_at") or meta.get("registered_at")
    try:
        publish_completion_report(client, state, meta, key, stage=stage, summary=answer, agent="cursor", run=record, deliverables=record.get("deliverables"))
    except Exception as exc:
        log(f"completion report failed {key} {type(exc).__name__}")
    audit.record("completed" if stage == "completed" else "failed", assignment=key, state=stage, participant="cursor", code=meta.get("reason"))
    if not meta.get("monitor_published"):
        category = meta.get("category") or "unspecified"
        status = publish_monitor_alert(key, f"{key} {stage}. category={category}. {answer}", stage)
        if status not in {200, 201}:
            log(f"monitor result failed {key} {status}")
            return
        meta["monitor_published"] = True
    meta["published_attempt_id"] = str(record.get("attempt_id") or meta.get("retry_attempt_id") or meta.get("invocation_id") or "")
    record_terminal_ingestion(meta, record, stage=stage)
    meta["result_published"] = True
    meta["stage"] = "result_published"
    if stage == "completed":
        meta.pop("retry_attempt_id", None)
    upload_json(
        client,
        "Acknowledged",
        f"{key}-ack.json",
        {
            "schema": "forge.command.ack.v1",
            "id": key,
            "source": meta.get("source"),
            "stage": stage,
            "dispatched": False,
            "running": False,
            "reason": stage,
            "invocation_id": meta.get("invocation_id") or None,
            "exit_code": record.get("exit_code"),
        },
    )
    release_completed_queue(client, state, key, meta)
    log(f"result published {key} {stage}")


def publish_startup_failure(client, meta: dict[str, Any], key: str, record: dict[str, Any]) -> None:
    if meta.get("failure_published"):
        return
    error = str(record.get("error") or "CLI exited before agent initialization")[:500]
    pid = str(record.get("pid") or "")
    meta["stage"] = "startup_failed"
    meta["dispatched"] = False
    meta["process_launched"] = True
    meta["agent_initialized"] = False
    meta["invocation_id"] = pid
    meta["reason"] = "startup_failed"
    meta["failure_published"] = True
    meta["model"] = record.get("model") or meta.get("model") or "composer-2.5"
    failure = {
        "schema": "forge.command.error.v1",
        "id": key,
        "stage": "startup_failed",
        "dispatched": False,
        "process_launched": True,
        "agent_initialized": False,
        "invocation_id": pid,
        "model": meta["model"],
        "error": error,
        "retry": False,
        "at": utc_now(),
    }
    upload_json(client, "Errors", f"{key}.json", failure)
    upload_json(
        client,
        "Acknowledged",
        f"{key}-ack.json",
        {
            "schema": "forge.command.ack.v1",
            "id": key,
            "source": meta.get("source"),
            "api_status": "open",
            "stage": "startup_failed",
            "dispatched": False,
            "process_launched": True,
            "agent_initialized": False,
            "invocation_id": pid,
            "reason": "startup_failed",
            "error": error,
        },
    )
    result = (
        f"Startup failed before agent initialization. Process {pid} launched, then the CLI exited. "
        f"{error} No agent session was initialized. This assignment is failed acceptance evidence and will not be retried."
    )
    status, _body = http_json(
        "POST",
        f"/assignments/{urllib.parse.quote(key)}/result",
        read_token(),
        {"result": result},
    )
    log(f"startup failure published {key} result_status={status}")
    publish_monitor_alert(key, result)


def publish_initialized(client, meta: dict[str, Any], key: str, record: dict[str, Any]) -> None:
    pid = str(record.get("pid") or "")
    meta["stage"] = "dispatched"
    meta["dispatched"] = True
    meta["process_launched"] = True
    meta["agent_initialized"] = True
    meta["invocation_id"] = pid
    meta["reason"] = "agent_initialized"
    meta["model"] = record.get("model") or "composer-2.5"
    upload_json(
        client,
        "Acknowledged",
        f"{key}-ack.json",
        {
            "schema": "forge.command.ack.v1",
            "id": key,
            "source": meta.get("source"),
            "stage": "dispatched",
            "dispatched": True,
            "process_launched": True,
            "agent_initialized": True,
            "invocation_id": pid,
            "model": meta["model"],
            "reason": "agent_initialized",
        },
    )
    log(f"cursor agent initialized {key} pid={pid}")


def publish_monitor_alert(key: str, message: str, stage: str = "failed") -> int:
    token_path = Path(
        os.environ.get(
            "FORGE_MONITOR_TOKEN_FILE",
            "/home/ubuntu/hoodoo-secrets/forge-command/monitor.token",
        )
    )
    if not token_path.is_file():
        log(f"monitor alert not posted for {key}")
        return
    token = token_path.read_text(encoding="utf-8").strip()
    status, _body = http_json_url(
        "POST",
        "http://127.0.0.1:8000/api/v1/forge/alerts",
        token,
        {
            "schema_version": "forge.monitor.v1",
            "agent_id": "forge-agent-hoodoo-forge",
            "events": [
                {
                    "id": f"{key}-{stage}"[:80],
                    "type": "alert",
                    "severity": "warning",
                    "source": "forge-cursor",
                    "message": message[:500],
                    "ts_utc": utc_now(),
                }
            ],
        },
    )
    log(f"monitor alert {key} status={status}")
    return status


def http_json_url(method: str, url: str, token: str, body: dict | None = None) -> tuple[int, Any]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        url,
        data=data,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = response.read()
            return response.status, json.loads(raw.decode("utf-8")) if raw else None
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            parsed = json.loads(raw.decode("utf-8")) if raw else None
        except json.JSONDecodeError:
            parsed = {"detail": "request failed"}
        return exc.code, parsed


def correct_uninvoked(client, state: dict[str, Any]) -> None:
    """Registration is not dispatch. Rewrite acknowledgments that claimed otherwise."""
    historical = CursorLimits.load().historical_ids
    for key, meta in state.get("tracked", {}).items():
        if key in historical or finished_assignment(meta):
            continue
        if meta.get("invocation_id"):
            continue
        if meta.get("reason") in {"launch_requested", "cursor_cli_started"}:
            continue
        if meta.get("stage") in {"queued", "blocked"} and meta.get("ack_corrected"):
            continue
        recipient = str(meta.get("recipient") or meta.get("assignee") or "cursor")
        reason = "queued_for_claude" if recipient == "claude" else "cursor_invocation_not_enabled"
        meta["stage"] = "queued"
        meta["dispatched"] = False
        meta["reason"] = reason
        meta["ack_corrected"] = True
        upload_json(
            client,
            "Acknowledged",
            f"{key}-ack.json",
            {
                "schema": "forge.command.ack.v1",
                "id": key,
                "source": meta.get("source"),
                "api_status": "open",
                "stage": "queued",
                "recipient": recipient,
                "dispatched": False,
                "reason": reason,
                "corrected_at": utc_now(),
            },
        )
        log(f"corrected false dispatch {key}")


def _read_entry(client, entry: dict, limit: int = 65_536) -> dict | None:
    size = int(entry.get("size") or 0)
    if size <= 0 or size > limit or not str(entry.get("id") or "").startswith("id:"):
        return None
    raw = b"".join(client.download_id(entry["id"], entry.get("rev") or ""))
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _folder_files(client, folder: str) -> dict[str, dict]:
    try:
        return {
            str(item.get("name")): item
            for item in client.list_folder(f"{ROOT}/{folder}")
            if item.get(".tag") == "file"
        }
    except Exception:
        return {}


def _short_list(value: Any, limit: int = 5) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item)[:300] for item in value[:limit] if isinstance(item, (str, int, float))]


CLAUDE_ACK_STAGES = {"acknowledged", "running", "waiting", "completed", "failed", "cancelled"}


def scan_claude(client, state: dict[str, Any], token: str) -> None:
    """Read the files Claude's attended session writes for assignments we queued.

    Claude writes Acknowledged/{id}-ack.json (stage acknowledged, running, waiting, completed, failed),
    Results/{id}.json or Errors/{id}.json, and the heartbeat. A bridge acknowledgement never uses those
    stage names, so the two writers cannot be confused. The bridge records Claude's outcome in the
    authoritative API once; nothing in a file is executed.
    """
    historical = CursorLimits.load().historical_ids
    mine = {
        key: meta
        for key, meta in state.get("tracked", {}).items()
        if (meta.get("recipient") or meta.get("assignee")) == "claude"
        and not meta.get("completed_at")
        and key not in historical
    }
    if not mine:
        return
    acks = _folder_files(client, "Acknowledged")
    results = _folder_files(client, "Results")
    errors = _folder_files(client, "Errors")
    for key, meta in mine.items():
        entry = acks.get(f"{key}-ack.json")
        if entry and meta.get("claude_ack_rev") != entry.get("rev"):
            data = _read_entry(client, entry)
            stage = str((data or {}).get("stage") or "")
            if data and data.get("id") == key and stage in CLAUDE_ACK_STAGES:
                meta["claude_ack_rev"] = entry.get("rev")
                meta["acknowledged_by_participant"] = True
                reason = str(data.get("reason") or data.get("note") or "")[:300]
                if stage == "running":
                    meta["stage"], meta["running"], meta["blockers"] = "running", True, []
                elif stage == "waiting":
                    paused = reason.startswith("paused_by_owner")
                    meta["stage"], meta["running"] = ("waiting" if paused else "blocked"), False
                    meta["blockers"] = [] if paused else [reason.removeprefix("blocked:").strip() or "waiting"]
                elif stage == "acknowledged" and meta.get("stage") in {"queued", "registered"}:
                    meta["stage"] = "acknowledged"
                note_event(meta, stage, reason)
                meta["accepted_at"] = meta.get("accepted_at") or utc_now()
                audit.record({"acknowledged": "accepted"}.get(stage, stage), assignment=key, participant="claude", state=stage, detail=reason)
                log(f"claude ack {key} {stage}")
        for folder, files, failed in (("Results", results, False), ("Errors", errors, True)):
            entry = files.get(f"{key}.json")
            if not entry or meta.get("api_published"):
                continue
            data = _read_entry(client, entry)
            if not data or data.get("id") != key:
                continue
            if not failed and data.get("participant") != "claude":
                continue
            text = data.get("result") or data.get("error") or data.get("reason")
            if not isinstance(text, str) or not text.strip():
                continue
            failed = failed or str(data.get("stage") or "completed") in {"failed", "refused"}
            body = ("FAILED: " if failed else "") + text.strip()
            status, _row = http_json(
                "POST",
                f"/assignments/{urllib.parse.quote(key)}/result",
                token,
                {"result": body[:8000]},
            )
            if status not in {200, 201, 409}:
                log(f"claude result not stored {key} {status}")
                continue
            meta.update(
                api_published=True,
                dropbox_published=True,
                result_published=True,
                completed_at=utc_now(),
                running=False,
                blockers=[],
                failed=failed,
                stage="failed" if failed else "result_published",
                reason="claude_result",
            )
            note_event(meta, "failed" if failed else "completed", "claude " + folder.lower() + " file ingested")
            audit.record("failed" if failed else "completed", assignment=key, participant="claude", state="failed" if failed else "completed")
            try:
                publish_completion_report(
                    client, state, meta, key, stage="failed" if failed else "completed", summary=text.strip(), agent="claude",
                    deliverables=data.get("deliverables") if isinstance(data.get("deliverables"), list) else None,
                    evidence=[{"kind": "claude_reported", "items": [str(x)[:300] for x in (data.get("evidence") or [])[:10]]}] if isinstance(data.get("evidence"), list) else None,
                )
            except Exception as exc:
                log(f"completion report failed {key} {type(exc).__name__}")
            release_completed_queue(client, state, key, meta)
            log(f"claude result recorded {key}")
            break


def reconcile_historical(state: dict[str, Any]) -> None:
    """Close, in the bridge's own records only, historical assignments that were never executed or replayed.

    Nothing is deleted: the tracked entry, its events and the audit trail stay; it is only marked closed so it
    cannot count as open or be picked up again. Done once per assignment.
    """
    from app.forge.command_lifecycle import HISTORICAL_ASSIGNMENT_KEYS

    for key in sorted(HISTORICAL_ASSIGNMENT_KEYS):
        meta = (state.get("tracked") or {}).get(key)
        if not isinstance(meta, dict) or meta.get("completed_at") or meta.get("reconciled"):
            continue
        at = utc_now()
        meta["reconciled"] = {"at": at, "state": "historical_closed_not_replayed", "was_stage": meta.get("stage"), "was_reason": meta.get("reason")}
        meta["completed_at"] = at
        meta["running"] = False
        meta["stage"] = "historical_closed"
        note_event(meta, "reconciled", "Historical assignment closed in bridge records; never replayed, history kept")
        for queue in (state.get("queues") or {}).values():
            if key in queue:
                queue.remove(key)
        audit.record("reconciled", assignment=key, state="historical_closed", code="historical_not_replayed", participant=meta.get("assignee"))
        log(f"reconciled historical {key}")


def manage_claude_queue(client, state: dict[str, Any], session: dict[str, Any]) -> None:
    """Pause and Stop withdraw Claude work that Claude has not acknowledged. Restart restores it.

    This does not interrupt an assignment Claude already started.
    """
    allow = should_dispatch(session)
    for key in list((state.get("queues") or {}).get("claude") or []):
        meta = state.get("tracked", {}).get(key)
        if not meta or finished_assignment(meta) or meta.get("acknowledged_by_participant") or meta.get("running"):
            continue
        try:
            if not allow and not meta.get("withheld"):
                client.rpc(
                    "files/move_v2",
                    {"from_path": f"{ROOT}/Queues/claude/{key}.json", "to_path": f"{ROOT}/Queues/claude-held/{key}.json", "autorename": False},
                )
                meta["withheld"] = True
                note_event(meta, "withheld", "development not running")
                log(f"claude queue withheld {key}")
            elif allow and meta.get("withheld"):
                client.rpc(
                    "files/move_v2",
                    {"from_path": f"{ROOT}/Queues/claude-held/{key}.json", "to_path": f"{ROOT}/Queues/claude/{key}.json", "autorename": False},
                )
                meta["withheld"] = False
                note_event(meta, "restored", "development running")
                log(f"claude queue restored {key}")
        except Exception:
            log(f"claude queue move skipped {key}")


def ensure_folders(client) -> None:
    for folder in ("Queues/claude-held", "ChatGPT", "Reports", "Deliverables", "Reviews"):
        try:
            client.create_folder(f"{ROOT}/{folder}")
        except Exception:
            pass


def _read_json(path) -> dict[str, Any]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def publish_status_document(client, db, session: dict[str, Any], state: dict[str, Any]) -> None:
    from sqlalchemy import select

    from app.forge.command_center import assignment_view
    from app.forge.developer_status import load_heartbeat
    from app.forge.dropbox_heartbeat import claude_progress_report, dropbox_heartbeat
    from app.forge.models import ForgeCommandAssignment

    keys = list((state.get("tracked") or {}).keys())
    rows = {
        row.key: assignment_view(row)
        for row in db.scalars(select(ForgeCommandAssignment).where(ForgeCommandAssignment.key.in_(keys))).all()
    } if keys else {}
    try:
        from app.forge import infrastructure

        infra = infrastructure.compact(infrastructure.build(db, session.get("developers") or [], [assignment_view(r) for r in db.scalars(select(ForgeCommandAssignment)).all()]))
    except Exception as exc:  # the status document must still publish
        infra = {"state": "unavailable", "error": type(exc).__name__}
    document = build_status_document(
        infrastructure=infra,
        audit_entries=audit.recent(60),
        cursor_host=_read_json(HOST_STATUS_PATH),
        session=session,
        state=state,
        activity=load_cursor_activity(),
        cursor_heartbeat=load_heartbeat(STATE_PATH.parent / "cursor-heartbeat.json"),
        claude_heartbeat=dropbox_heartbeat(db, "claude"),
        claude_report=claude_progress_report(db),
        rows=rows,
    )
    from app.forge.scheduled_supervision import supervision_package

    document["supervision"] = supervision_package(db, session=session, state=state, extra={"backup": _read_json(STATE_PATH.parent / "storage-snapshot.json")})
    document["paths"]["reviews"] = f"{ROOT}/Reviews/"
    document["paths"]["review_inbox_github"] = "extremeshannon/hoodoo-forge-command inbox/*.json (schema forge.command.review.v1)"
    body = (json.dumps(document, indent=2, sort_keys=True) + "\n").encode("utf-8")
    client.upload(STATUS_PATH, body, mode="overwrite")
    state["status_document_published_at"] = document.get("updated_at") or utc_now()
    try:
        from app.forge.development_roadmap import publish_roadmap

        state["development_roadmap_publish"] = publish_roadmap(client)
    except Exception:
        pass


def publish_status(client, session: dict[str, Any], pending: int) -> None:
    upload_json(
        client,
        "Status",
        "bridge-status.json",
        {
            "schema": "forge.command.status.v1",
            "updated_at": utc_now(),
            "display_status": session.get("display_status"),
            "automated_communication": session.get("automated_communication"),
            "pending_count": pending,
            "poll_inbox": should_scan_inbox(session),
            "dispatch_allowed": should_dispatch(session),
            "cursor_cli": cursor_cli_available() or host_status(HOST_STATUS_PATH)["installed"],
            "cursor_subscription": host_status(HOST_STATUS_PATH)["authenticated"],
            "cursor_execution_enabled": CursorLimits.load().enabled,
            "cursor_execution": load_cursor_activity(),
            "cursor_api_key": key_available(),
            "participants": public_roster(),
        },
    )


def load_cursor_activity() -> dict | None:
    from app.forge.cursor_execution import load_activity

    return load_activity(STATE_PATH.parent / "cursor-activity.json")


def hold_lock():
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    handle = LOCK_PATH.open("a+")
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit("Forge Command bridge is already running")
    return handle


def main() -> None:
    lock = hold_lock()
    log("bridge started; development polling follows the owner session")
    ensured = False
    while True:
        sleep_s = 60
        cleared = False
        scanned = False
        try:
            token = read_token()
            status, session = http_json("GET", "/bridge/session", token)
            if status != 200 or not isinstance(session, dict):
                log(f"session unread {status}")
                time.sleep(sleep_s)
                continue
            from app.forge.cursor_execution import write_execution_host_context

            write_execution_host_context(STATE_PATH.parent, session)
            op = session.get("operational_mode") or {}
            changed = op.get("changed_at")
            acked = op.get("acknowledged_at")
            if changed and (not acked or changed > acked):
                ack_status, _ = http_json("POST", "/bridge/operational-mode/ack", token, {})
                if ack_status == 200:
                    log(f"operational mode {op.get('mode')} acknowledged by bridge")
            sleep_s = float(session.get("poll_interval_s") or 30)
            if not should_scan_inbox(session):
                sleep_s = min(sleep_s, 60)
            db = SessionLocal()
            try:
                client = client_for(db, "manufacturing", unrestricted=True)
                if not ensured:
                    ensure_folders(client)
                    ensured = True
                state = load_state()
                scanned = should_scan_inbox(session)
                cleared = bool(session.get("check_now_pending")) and scanned
                if scanned:
                    scan_inbox(client, session, state, token)
                    scan_github(client, session, state, token)
                observe_host_runs(client, state)
                correct_uninvoked(client, state)
                reconcile_historical(state)
                scan_claude(client, state, token)
                manage_claude_queue(client, state, session)
                pending = sync_results(client, state, token)
                publish_status(client, session, pending)
                try:
                    publish_status_document(client, db, session, state)
                except Exception as exc:
                    log(f"status document failed {type(exc).__name__}")
                save_state(state)
            finally:
                db.close()
            http_json(
                "POST",
                "/bridge/heartbeat",
                token,
                {"pending_count": pending, "cleared_check_now": cleared},
            )
            log(f"tick status={session.get('display_status')} scanned={scanned}")
        except Exception as exc:
            log(f"tick failed {type(exc).__name__}")
        time.sleep(max(sleep_s, 5))


if __name__ == "__main__":
    main()
