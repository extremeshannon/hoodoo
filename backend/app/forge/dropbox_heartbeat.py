"""Read-only Forge Command heartbeat for a developer queue, read from Dropbox.

The bridge normally copies these heartbeats to the server. While automated communication is stopped
nothing does, so presence would read offline even when an attended session is writing them. This reads
the one heartbeat file through the existing manufacturing Dropbox connection. It never writes,
dispatches, or starts anything, and any failure reads as "no heartbeat".
"""

from __future__ import annotations

import json
import time
from typing import Any

HEARTBEAT_SCHEMA = "forge.command.heartbeat.v1"
QUEUES = ("claude", "cursor")
MAX_BYTES = 16_384
CACHE_SECONDS = 20
_cache: dict[str, tuple[float, dict[str, Any]]] = {}


def heartbeat_path(queue: str) -> str:
    if queue not in QUEUES:
        raise ValueError("Unknown queue")
    return f"/Hoodoo Forge/Forge Command/Queues/{queue}/heartbeat.json"


def _fetch(db, queue: str) -> dict[str, Any]:
    from app.mfg.connections import client_for

    client = client_for(db, "manufacturing")
    meta = client.metadata(heartbeat_path(queue))
    if meta.get(".tag") != "file" or int(meta.get("size") or 0) > MAX_BYTES:
        return {}
    payload = json.loads(b"".join(client.download_id(meta["id"], meta["rev"])))
    if not isinstance(payload, dict) or payload.get("schema") != HEARTBEAT_SCHEMA or payload.get("id") != queue:
        return {}
    return payload


def dropbox_heartbeat(db, queue: str, *, now=time.monotonic, fetch=None) -> dict[str, Any]:
    moment = now()
    cached = _cache.get(queue)
    if cached and moment - cached[0] < CACHE_SECONDS:
        return cached[1]
    try:
        value = (fetch or _fetch)(db, queue)
    except Exception:  # an unreachable Dropbox, missing file or bad JSON all mean "no heartbeat"
        value = {}
    _cache[queue] = (moment, value)
    return value


def clear_cache() -> None:
    _cache.clear()
