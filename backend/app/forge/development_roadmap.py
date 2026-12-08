"""Persistent development roadmap (machine-readable, published to Dropbox)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SCHEMA = "forge.development_roadmap.v1"
DEFAULT_PATH = Path(__file__).resolve().parents[2] / "docs/hoodoo-forge/chatgpt/DEVELOPMENT_ROADMAP.json"


def load_roadmap(path: Path | None = None) -> dict[str, Any]:
    target = path or DEFAULT_PATH
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"schema": SCHEMA, "items": [], "state": "unavailable"}
    if not isinstance(data, dict):
        return {"schema": SCHEMA, "items": [], "state": "invalid"}
    data.setdefault("schema", SCHEMA)
    data["state"] = "loaded"
    return data