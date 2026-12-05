"""Forge Command participants. Each has its own identity, queue, and delivery adapter."""

from __future__ import annotations

from typing import Any

PARTICIPANTS: dict[str, dict[str, Any]] = {
    "chatgpt": {
        "workstation": None,
        "owns": "architecture, coordination, assignment preparation, and acceptance review",
        "adapter": "dropbox_review",
        "queue": "chatgpt",
    },
    "cursor": {
        "workstation": "HOODOO-LAPTOP",
        "owns": "website, database, and backend",
        "adapter": "cursor_cli",
        "queue": "cursor",
    },
    "claude": {
        "workstation": "HOODOO-NORTH",
        "owns": "manufacturing application development",
        "adapter": "claude_queue",
        "queue": "claude",
    },
}


def participant(name: str) -> dict[str, Any]:
    key = name.strip().lower()
    if key not in PARTICIPANTS:
        raise KeyError(key)
    return {"id": key, **PARTICIPANTS[key]}


def public_roster() -> list[dict[str, Any]]:
    return [{"id": key, **value} for key, value in PARTICIPANTS.items()]
