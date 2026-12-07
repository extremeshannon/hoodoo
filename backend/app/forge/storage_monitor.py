"""VPS storage snapshot for Forge Command (host-collected, read-only in API)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.config import get_settings

SCHEMA = "forge.storage.v1"
THRESHOLDS = (
    ("advisory", 70),
    ("warning", 80),
    ("critical", 90),
    ("emergency", 95),
)


def _snapshot_path() -> Path:
    root = (get_settings().mfg_storage_root or "").strip() or "/var/lib/hoodoo/mfg"
    return Path(root) / "forge-command" / "storage-snapshot.json"


def _level(used_percent: float) -> str:
    for name, bound in reversed(THRESHOLDS):
        if used_percent >= bound:
            return name
    return "normal"


def load_snapshot() -> dict[str, Any]:
    """Return the latest host-written snapshot or an honest not-collected payload."""
    path = _snapshot_path()
    if not path.is_file():
        return {
            "schema": SCHEMA,
            "state": "not_collected",
            "detail": "Host storage collector has not written storage-snapshot.json yet.",
            "thresholds": {name: pct for name, pct in THRESHOLDS},
        }
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"schema": SCHEMA, "state": "error", "detail": type(exc).__name__}
    if not isinstance(raw, dict):
        return {"schema": SCHEMA, "state": "error", "detail": "invalid_snapshot"}
    disk = raw.get("root_disk") or {}
    pct = disk.get("used_percent")
    if isinstance(pct, (int, float)):
        raw["alert_level"] = _level(float(pct))
    raw.setdefault("schema", SCHEMA)
    raw.setdefault("state", "reported")
    raw.setdefault("thresholds", {name: p for name, p in THRESHOLDS})
    return raw


def compact(snapshot: dict[str, Any]) -> dict[str, Any]:
    disk = snapshot.get("root_disk") or {}
    return {
        "state": snapshot.get("state", "not_collected"),
        "alert_level": snapshot.get("alert_level", "unknown"),
        "used_percent": disk.get("used_percent"),
        "available_bytes": disk.get("available_bytes"),
        "total_bytes": disk.get("total_bytes"),
        "collected_at": snapshot.get("collected_at"),
        "warnings": snapshot.get("warnings") or [],
    }