"""Per-developer Forge Command status. This does not call a model or start a session."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.forge.command_lifecycle import finished_assignment

HEARTBEAT_FRESH_S = 90


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def _fresh(value: str | None, now: datetime) -> bool:
    seen = _parse_time(value)
    if seen is None:
        return False
    return (now - seen).total_seconds() <= HEARTBEAT_FRESH_S


def load_heartbeat(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def developer_cards(
    *,
    session: dict[str, Any],
    activity: dict[str, Any] | None,
    queues: dict[str, list] | None,
    tracked: dict[str, dict] | None,
    cursor_heartbeat: dict[str, Any] | None,
    claude_heartbeat: dict[str, Any] | None,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Status for Cursor and Claude. Start, pause, and stop remain the owner session."""
    moment = now or datetime.now(UTC)
    current = activity or {}
    queue_map = queues or {}
    history = tracked or {}
    cards = []
    for developer, enabled_key, heartbeat, queue_name in (
        ("cursor", "enable_cursor", cursor_heartbeat or {}, "cursor"),
        ("claude", "enable_claude", claude_heartbeat or {}, "claude"),
    ):
        last_result = None
        last_error = None
        usage = None
        for key, meta in history.items():
            if str(meta.get("recipient") or meta.get("assignee") or "") != developer:
                continue
            if meta.get("result_published") or meta.get("completed_at"):
                if meta.get("stage") in {"failed", "startup_failed"} or meta.get("exit_code") not in {None, 0}:
                    last_error = key
                else:
                    last_result = key
                if isinstance(meta.get("usage"), dict):
                    usage = meta.get("usage")
        if last_result is None and developer == "claude" and heartbeat.get("last_completed"):
            last_result = str(heartbeat["last_completed"])[:80]
        working = bool(current.get("running")) if developer == "cursor" else str(heartbeat.get("state") or "") == "working"
        seen = str(heartbeat.get("at") or "")
        pending = [
            item
            for item in (queue_map.get(queue_name) or [])
            if not finished_assignment(history.get(item))
        ]
        cards.append(
            {
                "id": developer,
                "enabled": bool(session.get(enabled_key, True)),
                "presence": "online" if _fresh(seen, moment) else "offline",
                "activity": "working" if working else "idle",
                "current_assignment": current.get("assignment_id") if developer == "cursor" and working else heartbeat.get("current_assignment"),
                "progress": current.get("stage") if developer == "cursor" and working else heartbeat.get("progress"),
                "last_heartbeat": seen or None,
                "workstation": heartbeat.get("workstation"),
                "last_result": last_result,
                "error": current.get("failure_reason") if developer == "cursor" and current.get("stage") == "failed" else last_error,
                "usage": usage if developer == "cursor" else heartbeat.get("usage"),
                "pending": pending,
                "dependencies": heartbeat.get("blocked_on") if isinstance(heartbeat.get("blocked_on"), list) else [],
                "start_pause_stop": "owner_session",
            }
        )
    return cards
