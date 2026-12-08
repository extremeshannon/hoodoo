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


def _fresh(value: str | None, now: datetime, *, max_seconds: int = HEARTBEAT_FRESH_S) -> bool:
    seen = _parse_time(value)
    if seen is None:
        return False
    return (now - seen).total_seconds() <= max_seconds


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
    claude_progress: dict[str, Any] | None = None,
    chatgpt_heartbeat: dict[str, Any] | None = None,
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
        if developer == "claude" and claude_progress:
            progress_at = str(claude_progress.get("updated") or "")
            if not _fresh(seen, moment) and _fresh(progress_at, moment, max_seconds=86_400):
                seen = progress_at or seen
        pending = [
            item
            for item in (queue_map.get(queue_name) or [])
            if not finished_assignment(history.get(item))
        ]
        presence = "online" if _fresh(seen, moment) else "offline"
        if developer == "claude" and presence == "offline" and claude_progress:
            progress_at = str(claude_progress.get("updated") or "")
            if _fresh(progress_at, moment, max_seconds=86_400):
                presence = "scheduled_checkins"
                seen = progress_at or seen
        progress_note = None
        if developer == "claude" and claude_progress:
            progress_note = claude_progress.get("activity") or claude_progress.get("development_stage")
        cards.append(
            {
                "id": developer,
                "enabled": bool(session.get(enabled_key, True)),
                "presence": presence,
                "activity": "working" if working else ("active" if progress_note and presence != "offline" else "idle"),
                "current_assignment": current.get("assignment_id")
                if developer == "cursor" and working
                else heartbeat.get("current_assignment") or ((claude_progress or {}).get("assignment") if developer == "claude" else None),
                "progress": current.get("stage") if developer == "cursor" and working else heartbeat.get("progress") or progress_note,
                "last_heartbeat": seen or None,
                "workstation": heartbeat.get("workstation") or (claude_progress.get("computer") if claude_progress else None),
                "last_result": last_result,
                "error": current.get("failure_reason") if developer == "cursor" and current.get("stage") == "failed" else last_error,
                "usage": usage if developer == "cursor" else heartbeat.get("usage"),
                "pending": pending,
                "dependencies": heartbeat.get("blocked_on") if isinstance(heartbeat.get("blocked_on"), list) else [],
                "start_pause_stop": "owner_session",
                "progress_report_at": claude_progress.get("updated") if claude_progress else None,
            }
        )
    chatgpt = chatgpt_heartbeat or {}
    chatgpt_seen = str(chatgpt.get("at") or "")
    cards.append(
        {
            "id": "chatgpt",
            "enabled": bool(session.get("enable_chatgpt", True)),
            "presence": "online" if _fresh(chatgpt_seen, moment) else "offline",
            "activity": chatgpt.get("state") or "supervising",
            "current_assignment": None,
            "progress": chatgpt.get("note"),
            "last_heartbeat": chatgpt_seen or None,
            "workstation": None,
            "last_result": chatgpt.get("checkin_id"),
            "error": None,
            "usage": None,
            "pending": [],
            "dependencies": [],
            "start_pause_stop": "owner_supervised_checkins",
        }
    )
    return cards
