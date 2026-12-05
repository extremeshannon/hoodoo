#!/usr/bin/env python3
"""Forge Command bridge: Dropbox transport → Hoodoo API → local Cursor mailbox.

Deterministic polling service (not an AI agent). Python 3.9+, stdlib only.

Safety
------
* Never executes shell, commands, or scripts from Dropbox payloads.
* Registers work only through /api/v1/forge/command (staff bearer token).
* Credentials from FORGE_COMMAND_TOKEN_FILE or FORGE_API_TOKEN_FILE (never printed).

Transports
----------
* local — watch a Dropbox sync folder on the machine where Cursor runs (default).
* dropbox-api — list/download/upload via Dropbox HTTP API (VPS or laptop).

State and mailbox live outside git (default ~/.hoodoo/forge-command-bridge).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable

from schema_loader import load_schema_module
from state_store import BridgeState, default_state_dir, mailbox_path, write_mailbox

dropbox_schema = load_schema_module()
DropboxSchemaError = dropbox_schema.DropboxSchemaError
ValidatedForgeCommandMessage = dropbox_schema.ValidatedForgeCommandMessage
assignment_body = dropbox_schema.assignment_body
operation_acquires_workstream_lock = dropbox_schema.operation_acquires_workstream_lock
operation_releases_workstream_lock = dropbox_schema.operation_releases_workstream_lock
validate_message_payload = dropbox_schema.validate_message_payload

FORGE_FOLDERS = ("Inbox", "Acknowledged", "Results", "Status", "Errors", "Archive")
DEFAULT_API = "https://www.hoodooak.com/api/v1/forge/command"
DROPBOX_API = "https://api.dropboxapi.com"
DROPBOX_CONTENT = "https://content.dropboxapi.com"


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def read_token() -> str:
    for env_name in ("FORGE_COMMAND_TOKEN_FILE", "FORGE_API_TOKEN_FILE"):
        file_name = os.environ.get(env_name, "").strip()
        if file_name:
            return Path(file_name).expanduser().read_text(encoding="utf-8").strip()
    direct = os.environ.get("FORGE_COMMAND_TOKEN", "").strip()
    if direct:
        return direct
    raise SystemExit(
        "Set FORGE_COMMAND_TOKEN_FILE to a staff bearer token file outside git "
        "(same token used for Forge Command API)."
    )


def http_json(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    body: dict | None = None,
    timeout: int = 60,
) -> tuple[int, Any]:
    data = None
    req_headers = dict(headers or {})
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    request = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
            if not raw:
                return response.status, None
            return response.status, json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            parsed = json.loads(raw.decode("utf-8")) if raw else None
        except json.JSONDecodeError:
            parsed = {"detail": raw.decode("utf-8", errors="replace")}
        return exc.code, parsed


class ForgeCommandApi:
    def __init__(self, base_url: str, token: str, *, dry_run: bool = False):
        self.base = base_url.rstrip("/")
        self.auth = {"Authorization": f"Bearer {token}"}
        self.dry_run = dry_run

    def register(self, key: str, assignment: str) -> dict[str, Any]:
        if self.dry_run:
            return {"key": key, "status": "open", "assignment": assignment, "result": None}
        status, data = http_json(
            "POST",
            f"{self.base}/assignments",
            headers=self.auth,
            body={"key": key, "assignment": assignment},
        )
        if status not in (200, 201):
            raise RuntimeError(f"API register failed ({status}): {data}")
        return data  # type: ignore[return-value]

    def list_open(self) -> list[dict[str, Any]]:
        if self.dry_run:
            return []
        status, data = http_json("GET", f"{self.base}/assignments", headers=self.auth)
        if status != 200:
            raise RuntimeError(f"API list failed ({status}): {data}")
        return list((data or {}).get("assignments") or [])

    def fetch(self, key: str) -> dict[str, Any]:
        status, data = http_json("GET", f"{self.base}/assignments/{urllib.parse.quote(key)}", headers=self.auth)
        if status != 200:
            raise RuntimeError(f"API fetch failed ({status}): {data}")
        return data  # type: ignore[return-value]

    def submit_result(self, key: str, result: str) -> dict[str, Any]:
        if self.dry_run:
            return {"key": key, "status": "done", "result": result}
        status, data = http_json(
            "POST",
            f"{self.base}/assignments/{urllib.parse.quote(key)}/result",
            headers=self.auth,
            body={"result": result},
        )
        if status != 200:
            raise RuntimeError(f"API result failed ({status}): {data}")
        return data  # type: ignore[return-value]

    def get_session(self) -> dict[str, Any]:
        if self.dry_run:
            return {
                "mode": "stopped",
                "automated_communication": False,
                "poll_interval_s": 30,
                "enable_chatgpt": True,
                "enable_cursor": True,
                "enable_claude": True,
                "poll_inbox_allowed": False,
                "dispatch_allowed": False,
                "check_now_pending": False,
                "display_status": "stopped",
            }
        status, data = http_json("GET", f"{self.base}/bridge/session", headers=self.auth)
        if status != 200:
            raise RuntimeError(f"API session failed ({status}): {data}")
        return data  # type: ignore[return-value]

    def post_heartbeat(self, pending_count: int, *, cleared_check_now: bool = False) -> dict[str, Any]:
        if self.dry_run:
            return {}
        status, data = http_json(
            "POST",
            f"{self.base}/bridge/heartbeat",
            headers=self.auth,
            body={"pending_count": pending_count, "cleared_check_now": cleared_check_now},
        )
        if status != 200:
            raise RuntimeError(f"API heartbeat failed ({status}): {data}")
        return data  # type: ignore[return-value]


class LocalForgeFolders:
    def __init__(self, root: Path):
        self.root = root.expanduser()
        for name in FORGE_FOLDERS:
            (self.root / name).mkdir(parents=True, exist_ok=True)

    def inbox_files(self) -> list[Path]:
        inbox = self.root / "Inbox"
        return sorted(path for path in inbox.glob("*.json") if path.is_file())

    def read_bytes(self, path: Path) -> bytes:
        return path.read_bytes()

    def write_json(self, folder: str, name: str, payload: dict, *, overwrite: bool = False) -> Path:
        target = self.root / folder / name
        if target.exists() and not overwrite:
            stem = Path(name).stem
            suffix = Path(name).suffix
            target = self.root / folder / f"{stem}-{int(time.time())}{suffix}"
        target.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return target

    def move(self, source: Path, folder: str, name: str | None = None) -> Path:
        dest_dir = self.root / folder
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / (name or source.name)
        if dest.exists():
            dest = dest_dir / f"{source.stem}-{int(time.time())}{source.suffix}"
        shutil.move(str(source), str(dest))
        return dest


class DropboxApiFolders:
    """Minimal Dropbox client for Forge Command folders (stdlib only)."""

    def __init__(self, app_key: str, app_secret: str, refresh_token: str, remote_root: str):
        self.app_key = app_key
        self.app_secret = app_secret
        self.refresh_token = refresh_token
        self.remote_root = remote_root.rstrip("/")
        self._access = ""

    def _refresh(self) -> None:
        body = urllib.parse.urlencode(
            {
                "grant_type": "refresh_token",
                "refresh_token": self.refresh_token,
                "client_id": self.app_key,
                "client_secret": self.app_secret,
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            f"{DROPBOX_API}/oauth2/token",
            data=body,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=60) as response:
            data = json.loads(response.read().decode("utf-8"))
        self._access = str(data.get("access_token") or "")
        if not self._access:
            raise RuntimeError("Dropbox token refresh returned no access token")

    def _rpc(self, endpoint: str, payload: dict) -> dict:
        if not self._access:
            self._refresh()
        request = urllib.request.Request(
            f"{DROPBOX_API}/2/{endpoint}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {self._access}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 401:
                self._refresh()
                return self._rpc(endpoint, payload)
            raise
        return json.loads(raw.decode("utf-8")) if raw else {}

    def _download_path(self, path: str) -> bytes:
        if not self._access:
            self._refresh()
        request = urllib.request.Request(
            f"{DROPBOX_CONTENT}/2/files/download",
            headers={
                "Authorization": f"Bearer {self._access}",
                "Dropbox-API-Arg": json.dumps({"path": path}),
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.read()

    def _upload_path(self, path: str, payload: bytes, *, overwrite: bool = False) -> None:
        if not self._access:
            self._refresh()
        mode = "overwrite" if overwrite else "add"
        request = urllib.request.Request(
            f"{DROPBOX_CONTENT}/2/files/upload",
            data=payload,
            headers={
                "Authorization": f"Bearer {self._access}",
                "Content-Type": "application/octet-stream",
                "Dropbox-API-Arg": json.dumps({"path": path, "mode": mode, "autorename": not overwrite, "mute": True}),
            },
            method="POST",
        )
        urllib.request.urlopen(request, timeout=120).read()

    def _move(self, from_path: str, to_path: str) -> None:
        self._rpc("files/move_v2", {"from_path": from_path, "to_path": to_path, "autorename": True})

    def inbox_entries(self) -> list[dict[str, Any]]:
        data = self._rpc("files/list_folder", {"path": f"{self.remote_root}/Inbox", "recursive": False})
        entries = list(data.get("entries") or [])
        return [entry for entry in entries if entry.get(".tag") == "file" and str(entry.get("name", "")).endswith(".json")]

    def read_entry(self, entry: dict[str, Any]) -> bytes:
        return self._download_path(str(entry["path_display"]))

    def write_json_remote(self, folder: str, name: str, payload: dict) -> None:
        remote = f"{self.remote_root}/{folder}/{name}"
        self._upload_path(remote, (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8"))

    def move_entry(self, entry: dict[str, Any], folder: str) -> None:
        name = str(entry.get("name") or "message.json")
        dest = f"{self.remote_root}/{folder}/{name}"
        self._move(str(entry["path_display"]), dest)


def resolve_assignee(message: ValidatedForgeCommandMessage, developer: str) -> str:
    return message.assignee or developer


def workstream_blocked(
    state: BridgeState,
    message: ValidatedForgeCommandMessage,
    developer: str,
) -> str | None:
    if not message.workstream:
        return None
    lock = state.workstreams.get(message.workstream)
    if lock is None:
        return None
    active_dev = lock.get("developer") or state.developer
    assignee = resolve_assignee(message, developer)
    if operation_releases_workstream_lock(message.operation):
        if active_dev != assignee and lock.get("key") != message.id:
            return f"workstream {message.workstream} is held by {active_dev}"
        return None
    if operation_acquires_workstream_lock(message.operation):
        if active_dev != assignee:
            return f"workstream {message.workstream} is locked by {active_dev}"
    return None


def apply_workstream_lock(state: BridgeState, message: ValidatedForgeCommandMessage, developer: str) -> None:
    if not message.workstream:
        return
    assignee = resolve_assignee(message, developer)
    if operation_releases_workstream_lock(message.operation):
        lock = state.workstreams.get(message.workstream)
        if lock and lock.get("key") == message.id:
            state.workstreams.pop(message.workstream, None)
        return
    if operation_acquires_workstream_lock(message.operation):
        state.workstreams[message.workstream] = {
            "developer": assignee,
            "key": message.id,
            "since": utc_now(),
        }


def assignee_channel_enabled(session: dict[str, Any], assignee: str) -> bool:
    name = assignee.strip().lower()
    if name == "cursor":
        return bool(session.get("enable_cursor", True))
    if name == "claude":
        return bool(session.get("enable_claude", True))
    return True


def process_inbox_item(
    *,
    source_id: str,
    raw: bytes,
    state: BridgeState,
    api: ForgeCommandApi,
    developer: str,
    put_error: Callable[[str, dict], None],
    acknowledge: Callable[[str, dict], None],
    dry_run: bool,
    session: dict[str, Any],
    dispatch_to_developer: bool,
) -> ValidatedForgeCommandMessage | None:
    digest = sha256_bytes(raw)
    prior = state.seen.get(source_id)
    if prior and prior.get("content_sha256") == digest and prior.get("phase") in {
        "acknowledged",
        "completed",
        "archived",
        "error",
    }:
        return None

    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        put_error(source_id, {"schema": "forge.command.bridge.error.v1", "code": "invalid_json", "detail": str(exc)})
        state.seen[source_id] = {"content_sha256": digest, "phase": "error", "at": utc_now()}
        return None

    try:
        message = validate_message_payload(payload)
    except DropboxSchemaError as exc:
        put_error(
            source_id,
            {
                "schema": "forge.command.bridge.error.v1",
                "code": exc.code,
                "detail": exc.message,
                "source": source_id,
                "at": utc_now(),
            },
        )
        state.seen[source_id] = {"content_sha256": digest, "phase": "error", "at": utc_now()}
        return None

    assignee = resolve_assignee(message, developer)
    if not assignee_channel_enabled(session, assignee):
        put_error(
            message.id,
            {
                "schema": "forge.command.bridge.error.v1",
                "code": "channel_disabled",
                "detail": f"assignee {assignee} is disabled by the owner",
                "id": message.id,
                "at": utc_now(),
            },
        )
        state.seen[source_id] = {"content_sha256": digest, "phase": "error", "key": message.id, "at": utc_now()}
        return None

    blocked = workstream_blocked(state, message, developer)
    if blocked and dispatch_to_developer:
        put_error(
            message.id,
            {
                "schema": "forge.command.bridge.error.v1",
                "code": "workstream_locked",
                "detail": blocked,
                "id": message.id,
                "at": utc_now(),
            },
        )
        state.seen[source_id] = {"content_sha256": digest, "phase": "error", "key": message.id, "at": utc_now()}
        return None

    body = assignment_body(message)
    try:
        registered = api.register(message.id, body)
    except RuntimeError as exc:
        put_error(
            message.id,
            {
                "schema": "forge.command.bridge.error.v1",
                "code": "api_register_failed",
                "detail": str(exc),
                "id": message.id,
                "at": utc_now(),
            },
        )
        state.seen[source_id] = {"content_sha256": digest, "phase": "error", "key": message.id, "at": utc_now()}
        return None

    if dispatch_to_developer:
        apply_workstream_lock(state, message, developer)
    ack = {
        "schema": "forge.command.ack.v1",
        "id": message.id,
        "source": source_id,
        "api_status": registered.get("status"),
        "registered_at": utc_now(),
        "stage": "queued" if dispatch_to_developer else "registered",
        "dispatched": False,
        "reason": "cursor_invocation_not_enabled" if dispatch_to_developer else "development_not_running",
        "session_status": session.get("display_status"),
    }
    acknowledge(source_id, ack)
    state.seen[source_id] = {
        "content_sha256": digest,
        "phase": "acknowledged",
        "key": message.id,
        "at": utc_now(),
    }
    if dispatch_to_developer:
        state.tracked[message.id] = {
            "source": source_id,
            "operation": message.operation,
            "workstream": message.workstream,
            "assignee": assignee,
            "text": message.text,
            "registered_at": utc_now(),
        }
    return message


def rebuild_mailbox(state: BridgeState, state_dir: Path) -> None:
    pending: list[dict[str, Any]] = []
    for key, meta in state.tracked.items():
        if meta.get("completed_at"):
            continue
        pending.append(
            {
                "key": key,
                "operation": meta.get("operation"),
                "workstream": meta.get("workstream"),
                "assignee": meta.get("assignee"),
                "text": meta.get("text"),
                "source": meta.get("source"),
                "registered_at": meta.get("registered_at"),
            }
        )
    write_mailbox(state_dir, pending)


def publish_status(
    folders: LocalForgeFolders | DropboxApiFolders,
    *,
    developer: str,
    state: BridgeState,
    transport: str,
    pending_count: int,
    cursor_available: bool,
    session: dict[str, Any],
) -> None:
    payload = {
        "schema": "forge.command.status.v1",
        "updated_at": utc_now(),
        "developer": developer,
        "transport": transport,
        "pending_count": pending_count,
        "cursor_available": cursor_available,
        "workstreams": state.workstreams,
        "bridge_state_updated_at": state.updated_at,
        "session": {
            "display_status": session.get("display_status"),
            "mode": session.get("mode"),
            "automated_communication": session.get("automated_communication"),
            "poll_interval_s": session.get("poll_interval_s"),
            "enable_chatgpt": session.get("enable_chatgpt"),
            "enable_cursor": session.get("enable_cursor"),
            "enable_claude": session.get("enable_claude"),
        },
    }
    if isinstance(folders, LocalForgeFolders):
        folders.write_json("Status", "bridge-status.json", payload, overwrite=True)
    else:
        folders.write_json_remote("Status", "bridge-status.json", payload)


def scan_outbox(state_dir: Path, api: ForgeCommandApi) -> list[tuple[str, str]]:
    outbox = state_dir / "outbox"
    outbox.mkdir(parents=True, exist_ok=True)
    posted: list[tuple[str, str]] = []
    for path in sorted(outbox.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            key = str(data.get("key") or path.stem)
            result = str(data.get("result") or "")
            if not result.strip():
                continue
            api.submit_result(key, result)
            posted.append((key, result))
            done = state_dir / "outbox-done" / path.name
            done.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(path), str(done))
        except Exception:
            err = state_dir / "outbox-failed" / path.name
            err.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(path), str(err))
    return posted


def sync_api_results(
    state: BridgeState,
    api: ForgeCommandApi,
    folders: LocalForgeFolders | DropboxApiFolders,
) -> None:
    open_rows = {row["key"]: row for row in api.list_open()}
    for key, meta in list(state.tracked.items()):
        if meta.get("completed_at"):
            continue
        row = open_rows.get(key)
        if row is None:
            try:
                row = api.fetch(key)
            except RuntimeError:
                continue
        if row.get("status") != "done" or not row.get("result"):
            continue
        result_doc = {
            "schema": "forge.command.result.v1",
            "id": key,
            "result": row["result"],
            "completed_at": utc_now(),
            "source": meta.get("source"),
        }
        name = f"{key}.json"
        if isinstance(folders, LocalForgeFolders):
            folders.write_json("Results", name, result_doc, overwrite=True)
            source_name = Path(str(meta.get("source") or f"{key}.json")).name
            ack = folders.root / "Acknowledged" / source_name
            if ack.exists():
                folders.move(ack, "Archive", source_name)
        else:
            folders.write_json_remote("Results", name, result_doc)
        meta["completed_at"] = utc_now()
        state.tracked[key] = meta
        seen_key = str(meta.get("source") or "")
        if seen_key in state.seen:
            state.seen[seen_key]["phase"] = "archived"


def run_once(
    *,
    transport: str,
    local_root: Path | None,
    dropbox: DropboxApiFolders | None,
    state: BridgeState,
    state_dir: Path,
    api: ForgeCommandApi,
    developer: str,
    dry_run: bool,
    session: dict[str, Any],
    scan_inbox: bool,
) -> None:
    messages: list[ValidatedForgeCommandMessage] = []
    dispatch_to_developer = bool(session.get("dispatch_allowed"))

    if not scan_inbox:
        scan_outbox(state_dir, api)
        sync_target: LocalForgeFolders | DropboxApiFolders | None = (
            LocalForgeFolders(local_root) if transport == "local" and local_root else dropbox
        )
        if sync_target is not None:
            sync_api_results(state, api, sync_target)
        rebuild_mailbox(state, state_dir)
        cursor_flag = state_dir / "cursor-available"
        publish_status(
            sync_target if sync_target is not None else LocalForgeFolders(local_root or Path(".")),
            developer=developer,
            state=state,
            transport=transport,
            pending_count=len([1 for m in state.tracked.values() if not m.get("completed_at")]),
            cursor_available=cursor_flag.exists(),
            session=session,
        )
        return

    if transport == "local":
        assert local_root is not None
        folders = LocalForgeFolders(local_root)

        def put_error(source: str, doc: dict) -> None:
            folders.write_json("Errors", f"{Path(source).stem}-error.json", doc)
            src_path = local_root / "Inbox" / Path(source).name
            if src_path.exists():
                folders.move(src_path, "Errors", Path(source).name)

        def acknowledge(source: str, doc: dict) -> None:
            folders.write_json("Acknowledged", f"{doc['id']}-ack.json", doc)
            src_path = local_root / "Inbox" / Path(source).name
            if src_path.exists():
                folders.move(src_path, "Acknowledged", Path(source).name)

        for path in folders.inbox_files():
            msg = process_inbox_item(
                source_id=path.name,
                raw=folders.read_bytes(path),
                state=state,
                api=api,
                developer=developer,
                put_error=put_error,
                acknowledge=acknowledge,
                dry_run=dry_run,
                session=session,
                dispatch_to_developer=dispatch_to_developer,
            )
            if msg:
                messages.append(msg)
        sync_target: LocalForgeFolders | DropboxApiFolders = folders
    else:
        assert dropbox is not None
        sync_target = dropbox

        def put_error_api(name: str, doc: dict) -> None:
            dropbox.write_json_remote("Errors", f"{Path(name).stem}.json", doc)

        def acknowledge_api(source: str, doc: dict) -> None:
            dropbox.write_json_remote("Acknowledged", f"{doc['id']}-ack.json", doc)

        for entry in dropbox.inbox_entries():
            source_id = str(entry.get("name") or "")
            msg = process_inbox_item(
                source_id=source_id,
                raw=dropbox.read_entry(entry),
                state=state,
                api=api,
                developer=developer,
                put_error=put_error_api,
                acknowledge=acknowledge_api,
                dry_run=dry_run,
                session=session,
                dispatch_to_developer=dispatch_to_developer,
            )
            if msg:
                messages.append(msg)
                dropbox.move_entry(entry, "Acknowledged")

    scan_outbox(state_dir, api)
    sync_api_results(state, api, sync_target)
    rebuild_mailbox(state, state_dir)
    cursor_flag = state_dir / "cursor-available"
    publish_status(
        sync_target,
        developer=developer,
        state=state,
        transport=transport,
        pending_count=len([1 for m in state.tracked.values() if not m.get("completed_at")]),
        cursor_available=cursor_flag.exists(),
        session=session,
    )


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Forge Command Dropbox bridge")
    parser.add_argument("--transport", choices=("local", "dropbox-api"), default="local")
    parser.add_argument(
        "--local-root",
        default=os.environ.get("FORGE_COMMAND_LOCAL_ROOT", ""),
        help="Dropbox sync path to 'Forge Command' (local transport)",
    )
    parser.add_argument("--dropbox-root", default="/Hoodoo Forge/Forge Command")
    parser.add_argument("--api-base", default=os.environ.get("FORGE_COMMAND_API_BASE", DEFAULT_API))
    parser.add_argument("--developer", default=os.environ.get("FORGE_COMMAND_DEVELOPER", "cursor"))
    parser.add_argument("--state-dir", default=str(default_state_dir()))
    parser.add_argument("--interval", type=float, default=30.0)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    state_dir = Path(args.state_dir).expanduser()
    state_path = state_dir / "state.json"
    state = BridgeState.load(state_path)
    state.developer = args.developer.strip().lower() or "cursor"

    token = read_token()
    api = ForgeCommandApi(args.api_base, token, dry_run=args.dry_run)

    local_root: Path | None = None
    dropbox: DropboxApiFolders | None = None
    if args.transport == "local":
        if not args.local_root:
            raise SystemExit("--local-root or FORGE_COMMAND_LOCAL_ROOT is required for local transport")
        local_root = Path(args.local_root)
    else:
        app_key = os.environ.get("FORGE_COMMAND_DROPBOX_APP_KEY", "").strip()
        app_secret = os.environ.get("FORGE_COMMAND_DROPBOX_APP_SECRET", "").strip()
        refresh_file = os.environ.get("FORGE_COMMAND_DROPBOX_REFRESH_TOKEN_FILE", "").strip()
        if not (app_key and app_secret and refresh_file):
            raise SystemExit(
                "dropbox-api transport needs FORGE_COMMAND_DROPBOX_APP_KEY, "
                "FORGE_COMMAND_DROPBOX_APP_SECRET, and FORGE_COMMAND_DROPBOX_REFRESH_TOKEN_FILE"
            )
        refresh = Path(refresh_file).expanduser().read_text(encoding="utf-8").strip()
        dropbox = DropboxApiFolders(app_key, app_secret, refresh, args.dropbox_root)

    while True:
        session = api.get_session()
        manual_check = bool(session.get("check_now_pending"))
        scan_inbox = bool(session.get("poll_inbox_allowed")) or manual_check
        run_once(
            transport=args.transport,
            local_root=local_root,
            dropbox=dropbox,
            state=state,
            state_dir=state_dir,
            api=api,
            developer=state.developer,
            dry_run=args.dry_run,
            session=session,
            scan_inbox=scan_inbox and bool(session.get("enable_chatgpt", True)),
        )
        pending_count = len([1 for m in state.tracked.values() if not m.get("completed_at")])
        api.post_heartbeat(pending_count, cleared_check_now=manual_check and scan_inbox)
        state.save(state_path)
        if args.once:
            break
        if session.get("poll_inbox_allowed"):
            sleep_s = float(session.get("poll_interval_s") or args.interval)
        else:
            sleep_s = float(min(session.get("poll_interval_s") or args.interval, 60))
        time.sleep(max(sleep_s, 5.0))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())