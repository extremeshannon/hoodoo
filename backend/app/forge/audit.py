"""Append-only audit history for Forge Command authorization and assignment lifecycle.

One JSON object per line in the existing Forge Command state directory. Entries are metadata only:
ids, codes, states, hashes and provenance. Instruction text, credentials and file contents are never written.
Nothing is ever rewritten or deleted here.
"""

from __future__ import annotations

import fcntl
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.forge.command_session_store import session_file_path

SCHEMA = "forge.command.audit.v1"
MAX_READ = 500
SAFE_KEYS = {
    "assignment", "actor", "code", "detail", "state", "participant", "operation", "scope", "origin", "grant",
    "report", "deliverables", "grant_kind", "expires_at", "assignees", "scopes", "max_open", "sha256",
}


def audit_path() -> Path:
    return session_file_path().parent / "command-audit.jsonl"


def _clean(value: Any, depth: int = 0) -> Any:
    if isinstance(value, str):
        return value[:300]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    if depth < 3 and isinstance(value, (list, tuple)):
        return [_clean(item, depth + 1) for item in value[:20]]
    if depth < 3 and isinstance(value, dict):
        return {str(k)[:40]: _clean(v, depth + 1) for k, v in list(value.items())[:20]}
    return str(value)[:100]


def record(event: str, path: Path | None = None, **fields: Any) -> dict[str, Any]:
    entry = {"schema": SCHEMA, "at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), "event": event}
    entry.update({key: _clean(value) for key, value in fields.items() if key in SAFE_KEYS and value is not None})
    target = path or audit_path()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            handle.write(json.dumps(entry, sort_keys=True) + "\n")
    except OSError:
        pass  # auditing must never stop the bridge, and the caller still logs
    return entry


def recent(limit: int = 50, path: Path | None = None, assignment: str | None = None) -> list[dict[str, Any]]:
    target = path or audit_path()
    try:
        lines = target.read_text(encoding="utf-8").splitlines()[-MAX_READ:]
    except OSError:
        return []
    rows = []
    for line in lines:
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if assignment is None or row.get("assignment") == assignment:
            rows.append(row)
    return rows[-limit:]
