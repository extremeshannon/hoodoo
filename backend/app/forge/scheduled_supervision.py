"""Supported scheduled supervision windows (ChatGPT + Claude check-ins)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.forge.dropbox_heartbeat import dropbox_heartbeat
from app.forge.operational_mode import snapshot as operational_snapshot

SCHEMA = "forge.scheduled_supervision.v1"

# Owner-approved cadence documented in Forge Command; enforced as read-only schedule metadata.
WINDOWS = (
    {"id": "chatgpt_status_poll", "every_minutes": 15, "participant": "chatgpt", "action": "read_status_document"},
    {"id": "claude_queue_checkin", "every_minutes": 15, "participant": "claude", "action": "read_claude_queue"},
    {"id": "cursor_bridge_tick", "every_minutes": 1, "participant": "cursor", "action": "bridge_poll"},
)


def snapshot(db: Session, *, session: dict[str, Any] | None = None) -> dict[str, Any]:
    mode = operational_snapshot(db).get("mode") or "STANDBY"
    sess = session or {}
    poll_s = int(sess.get("poll_interval_s") or 30)
    claude = dropbox_heartbeat(db, "claude")
    now = datetime.now(UTC)
    claude_due = _due(claude.get("at") if claude else None, minutes=15, now=now)
    return {
        "schema": SCHEMA,
        "operational_mode": mode,
        "supervision_active": mode == "ACTIVE" and bool(sess.get("dispatch_allowed")),
        "windows": [
            {
                **win,
                "enabled": _window_enabled(win, mode, sess),
                "due": win["id"] == "claude_queue_checkin" and claude_due,
            }
            for win in WINDOWS
        ],
        "bridge_poll_interval_s": poll_s,
        "claude_last_heartbeat": claude.get("at") if claude else None,
        "note": "Scheduled supervision never dispatches assignments while operational mode is STANDBY.",
    }


def _window_enabled(win: dict[str, Any], mode: str, sess: dict[str, Any]) -> bool:
    if mode != "ACTIVE":
        return False
    if win["participant"] == "chatgpt":
        return bool(sess.get("enable_chatgpt"))
    if win["participant"] == "claude":
        return bool(sess.get("enable_claude"))
    if win["participant"] == "cursor":
        return bool(sess.get("enable_cursor"))
    return False


def _due(iso: str | None, *, minutes: int, now: datetime) -> bool:
    if not iso:
        return True
    try:
        when = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return True
    return (now - when).total_seconds() >= minutes * 60