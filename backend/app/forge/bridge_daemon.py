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
from app.forge.cursor_delivery import cursor_cli_available, key_available
from app.forge.cursor_limits import CursorLimits, allow_cursor_run, host_status, write_launch_request
from app.forge.participants import public_roster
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
    if not session.get("enable_chatgpt", True):
        return False
    return bool(session.get("poll_inbox_allowed") or session.get("check_now_pending"))


def should_dispatch(session: dict[str, Any]) -> bool:
    return bool(session.get("dispatch_allowed"))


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
        if seen.get(name, {}).get("sha256") == digest and seen[name].get("phase") in {
            "acknowledged",
            "error",
            "skipped_conflict",
        }:
            continue
        handle_file(client, session, state, token, name, raw, digest)


def handle_file(client, session, state, token, name: str, raw: bytes, digest: str) -> None:
    seen = state.setdefault("seen", {})
    try:
        payload = json.loads(raw.decode("utf-8"))
        message = validate_message_payload(payload)
    except (UnicodeDecodeError, json.JSONDecodeError, DropboxSchemaError) as exc:
        code = getattr(exc, "code", "invalid_json")
        upload_json(
            client,
            "Errors",
            f"{Path(name).stem}-error.json",
            {"schema": "forge.command.bridge.error.v1", "code": code, "source": name, "at": utc_now()},
        )
        seen[name] = {"sha256": digest, "phase": "error", "at": utc_now()}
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
        seen[name] = {"sha256": digest, "phase": "error", "at": utc_now()}
        log(f"channel disabled {message.id} {assignee}")
        return

    if message.operation in {"assignment", "question", "blocker", "review"} and not should_dispatch(session):
        log(f"held {message.id} until development is running")
        return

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
            seen[name] = {"sha256": digest, "phase": "error", "at": utc_now()}
            log(f"workstream locked {message.id}")
            return

    status, registered = http_json(
        "POST",
        "/assignments",
        token,
        {"key": message.id, "assignment": assignment_body(message)},
    )
    if status == 409:
        seen[name] = {"sha256": digest, "phase": "skipped_conflict", "key": message.id, "at": utc_now()}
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
    }
    seen[name] = {"sha256": digest, "phase": "acknowledged", "key": message.id, "at": utc_now()}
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
                "text": message.text,
                "stage": decision.stage,
                "depends_on": list(message.depends_on),
            },
        )
    if decision.invoke_cursor:
        limits = CursorLimits.load()
        active = sum(
            1
            for meta in state.get("tracked", {}).values()
            if meta.get("stage") == "dispatched" and not meta.get("completed_at")
        )
        allowed, reason = allow_cursor_run(limits, message.id, active)
        state["tracked"][message.id]["dispatched"] = False
        if not allowed:
            state["tracked"][message.id]["reason"] = reason
            log(f"cursor cli not started {message.id} {reason}")
        else:
            prompt = (
                f"Forge Command assignment {message.id}. Operation: {message.operation}. "
                "Do not spawn subagents. Do not deploy. Do not purchase usage. "
                "Do not access production secrets. Use the development checkout only.\n\n"
                f"{message.text}"
            )
            write_launch_request(
                LAUNCH_DIR,
                {
                    "id": message.id,
                    "model": "composer-2.5",
                    "timeout_s": min(limits.timeout_s, 900),
                    "max_retries": 0,
                    "workspace": limits.workspace,
                    "prompt": prompt,
                },
            )
            state["tracked"][message.id]["stage"] = "queued"
            state["tracked"][message.id]["reason"] = "launch_requested"
            state["tracked"][message.id]["ack_corrected"] = True
            log(f"cursor launch requested {message.id}")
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
    pending = 0
    for key, meta in list(state.get("tracked", {}).items()):
        if meta.get("completed_at"):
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
    """A process id is a launch. Dispatch is recorded only after initialization."""
    if not RUN_DIR.is_dir():
        return
    for path in RUN_DIR.glob("*.json"):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        key = str(record.get("id") or "")
        meta = state.get("tracked", {}).get(key)
        if not meta:
            continue
        phase = str(record.get("phase") or "")
        if phase == "startup_failed":
            publish_startup_failure(client, meta, key, record)
        elif phase == "initialized" and not meta.get("agent_initialized"):
            publish_initialized(client, meta, key, record)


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


def publish_monitor_alert(key: str, message: str) -> None:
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
                    "id": f"{key}-startup-failed",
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
        if key in historical:
            continue
        if meta.get("invocation_id") or meta.get("completed_at"):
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
            "cursor_api_key": key_available(),
            "participants": public_roster(),
        },
    )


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
            sleep_s = float(session.get("poll_interval_s") or 30)
            if not should_scan_inbox(session):
                sleep_s = min(sleep_s, 60)
            db = SessionLocal()
            try:
                client = client_for(db, "manufacturing", unrestricted=True)
                state = load_state()
                scanned = should_scan_inbox(session)
                cleared = bool(session.get("check_now_pending")) and scanned
                if scanned:
                    scan_inbox(client, session, state, token)
                observe_host_runs(client, state)
                correct_uninvoked(client, state)
                pending = sync_results(client, state, token)
                publish_status(client, session, pending)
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
