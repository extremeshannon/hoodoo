"""Persistent development roadmap (machine-readable, published to Dropbox)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SCHEMA = "forge.development_roadmap.v1"
BUNDLED_PATH = Path(__file__).resolve().parent / "data" / "DEVELOPMENT_ROADMAP.json"
DOCS_PATH = Path(__file__).resolve().parents[2] / "docs/hoodoo-forge/chatgpt/DEVELOPMENT_ROADMAP.json"
DROPBOX_PATH = "/Hoodoo Forge/Forge Command/ChatGPT/DEVELOPMENT_ROADMAP.json"
_CACHE: dict[str, Any] | None = None


def load_roadmap(path: Path | None = None, *, db=None) -> dict[str, Any]:
    global _CACHE
    if path is not None:
        return _load_file(path)
    if _CACHE and _CACHE.get("state") == "loaded":
        return dict(_CACHE)
    for candidate in (BUNDLED_PATH, DOCS_PATH):
        if candidate.is_file():
            data = _load_file(candidate)
            if data.get("items"):
                _CACHE = data
                return data
    if db is not None:
        try:
            from app.mfg.connections import client_for

            client = client_for(db, "manufacturing")
            meta = client.metadata(DROPBOX_PATH)
            if meta.get(".tag") == "file":
                payload = json.loads(b"".join(client.download_id(meta["id"], meta["rev"])))
                if isinstance(payload, dict) and payload.get("items"):
                    data = _normalize(payload)
                    _CACHE = data
                    return data
        except Exception:
            pass
    return {"schema": SCHEMA, "items": [], "state": "unavailable", "overall_priority": None}


def _load_file(target: Path) -> dict[str, Any]:
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"schema": SCHEMA, "items": [], "state": "unavailable"}
    return _normalize(data)


def _normalize(data: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(data, dict):
        return {"schema": SCHEMA, "items": [], "state": "invalid"}
    data.setdefault("schema", SCHEMA)
    data["state"] = "loaded"
    return data


def clear_roadmap_cache() -> None:
    global _CACHE
    _CACHE = None


def publish_roadmap(client) -> dict[str, str]:
    """Mirror authoritative roadmap to Dropbox ChatGPT folder (called from bridge tick)."""
    from datetime import UTC, datetime

    clear_roadmap_cache()
    data = load_roadmap()
    data["published_at"] = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    body = (json.dumps(data, indent=2) + "\n").encode("utf-8")
    client.upload(DROPBOX_PATH, body, mode="overwrite")
    return {"path": DROPBOX_PATH, "schema": data.get("schema", SCHEMA), "item_count": len(data.get("items") or [])}