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


def publish_roadmap(client) -> dict[str, str]:
    """Mirror DEVELOPMENT_ROADMAP.json to Dropbox ChatGPT folder (called from bridge tick)."""
    import json
    from datetime import UTC, datetime

    data = load_roadmap()
    data["published_at"] = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    body = (json.dumps(data, indent=2) + "\n").encode("utf-8")
    remote = "/Hoodoo Forge/Forge Command/ChatGPT/DEVELOPMENT_ROADMAP.json"
    client.upload(remote, body, mode="overwrite")
    return {"path": remote, "schema": data.get("schema", SCHEMA)}