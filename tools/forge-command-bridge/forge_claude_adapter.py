"""Local Forge Command adapter for Claude on HOODOO-BASE.

Polling, registration, and heartbeat do not call a model. Model execution stays
stopped unless the local limits file explicitly enables it. This module does not
install Claude Code and does not read production files.
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.forge.dropbox_schema import DropboxSchemaError, validate_message_payload  # noqa: E402

AGENT_ID = None  # HOODOO-BASE has no Forge Monitor agent; forge-agent-51982cd23578 belongs to HOODOO-NORTH
WORKSTATION = "HOODOO-BASE"
DETERMINISTIC_OPERATIONS = frozenset({"heartbeat", "status"})


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def load_limits(root: Path) -> dict:
    path = root / "state" / "limits.json"
    if not path.is_file():
        return {"model_execution": False, "session": "stopped"}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"model_execution": False, "session": "stopped"}
    if not isinstance(data, dict):
        return {"model_execution": False, "session": "stopped"}
    return {
        "model_execution": bool(data.get("model_execution", False)),
        "session": str(data.get("session") or "stopped"),
    }


def model_execution_allowed(limits: dict) -> bool:
    return bool(limits.get("model_execution")) and limits.get("session") == "running"


def claude_command_argv(binary: str, prompt: str, workspace: str) -> list[str]:
    """Future headless argv. The adapter does not run it while model execution is stopped."""
    argv = [
        binary,
        "-p",
        prompt,
        "--permission-mode",
        "dontAsk",
        "--max-turns",
        "4",
        "--output-format",
        "json",
        "--tools",
        "Read",
        "--disallowedTools",
        "Bash",
        "--disallowedTools",
        "mcp__*",
        "--cwd",
        workspace,
    ]
    if "--bare" in argv or "--dangerously-skip-permissions" in argv or "bypassPermissions" in argv:
        raise RuntimeError("Refusing separately billed or unrestricted Claude execution")
    return argv


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def write_registration(root: Path, now: str | None = None) -> dict:
    payload = {
        "schema": "forge.command.heartbeat.v1",
        "id": "claude",
        "workstation": WORKSTATION,
        "agent": AGENT_ID,
        "at": now or utc_now(),
        "state": "idle",
        "current_assignment": None,
        "progress": None,
        "blocked_on": [],
        "model": "not_called",
    }
    _write(root / "heartbeat.json", payload)
    _write(root / "state" / "registration.json", payload)
    return payload


def _seen(root: Path) -> dict:
    path = root / "state" / "seen.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def poll_once(root: Path, *, now: str | None = None) -> list[dict]:
    """Read one local queue. Heartbeat is answered here. Model work stays held."""
    stamp = now or utc_now()
    write_registration(root, stamp)
    limits = load_limits(root)
    seen = _seen(root)
    outcomes = []
    queue = root / "queue"
    queue.mkdir(parents=True, exist_ok=True)
    for path in sorted(queue.glob("*.json")):
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        try:
            payload = json.loads(raw.decode("utf-8"))
            message = validate_message_payload(payload)
        except (json.JSONDecodeError, DropboxSchemaError) as exc:
            outcome = {"id": path.stem, "stage": "rejected", "reason": str(exc), "model": "not_called"}
            _write(root / "errors" / f"{path.stem}.json", outcome)
            outcomes.append(outcome)
            continue
        prior = seen.get(message.id)
        if isinstance(prior, dict) and prior.get("sha256") == digest:
            outcomes.append({"id": message.id, "stage": "duplicate", "reason": "duplicate_execution", "model": "not_called"})
            continue
        if message.operation in DETERMINISTIC_OPERATIONS:
            result = {
                "schema": "forge.command.result.v1",
                "id": message.id,
                "stage": "completed",
                "result": f"claude heartbeat registered\nagent: {AGENT_ID}\nworkstation: {WORKSTATION}\nmodel: not_called\nFORGE-LIVE-011-OK",
                "usage": None,
                "model": "not_called",
            }
            _write(root / "results" / f"{message.id}.json", result)
            seen[message.id] = {"sha256": digest, "stage": "completed", "at": stamp}
            outcomes.append({"id": message.id, "stage": "completed", "reason": "heartbeat", "model": "not_called"})
            continue
        if not model_execution_allowed(limits):
            held = {
                "schema": "forge.command.ack.v1",
                "id": message.id,
                "stage": "held",
                "reason": "model_execution_stopped",
                "model": "not_called",
            }
            _write(root / "acknowledged" / f"{message.id}-ack.json", held)
            seen[message.id] = {"sha256": digest, "stage": "held", "at": stamp}
            outcomes.append({"id": message.id, "stage": "held", "reason": "model_execution_stopped", "model": "not_called"})
            continue
        refused = {"id": message.id, "stage": "refused", "reason": "claude_process_not_enabled", "model": "not_called"}
        _write(root / "errors" / f"{message.id}.json", refused)
        seen[message.id] = {"sha256": digest, "stage": "refused", "at": stamp}
        outcomes.append(refused)
    _write(root / "state" / "seen.json", seen)
    return outcomes
