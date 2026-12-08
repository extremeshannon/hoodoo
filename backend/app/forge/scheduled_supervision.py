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


def supervision_package(
    db: Session,
    *,
    session: dict[str, Any] | None = None,
    state: dict[str, Any] | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    from app.forge.command_notifications import build_notifications
    from app.forge.development_queue import queue_snapshot
    from app.forge.development_roadmap import load_roadmap
    from app.forge.ai_budget import snapshot as budget_snapshot

    sess = session or {}
    queue = queue_snapshot(db, limit=50)
    roadmap = load_roadmap()
    waiting_review = [row.get("key") for row in (queue.get("buckets") or {}).get("review", []) if row.get("key")]
    recommended = []
    for item in roadmap.get("items") or []:
        if item.get("status") in {"ready", "in_progress"} and not item.get("blocked"):
            recommended.append({"id": item.get("id"), "title": item.get("title"), "agent": item.get("agent")})
            if len(recommended) >= 5:
                break
    return {
        "schema": "forge.supervision.package.v1",
        "scheduled": snapshot(db, session=sess, state=state or {}),
        "queue_counts": queue.get("counts"),
        "assignments_awaiting_review": waiting_review[:20],
        "roadmap": {"schema": roadmap.get("schema"), "priority": roadmap.get("overall_priority"), "item_count": len(roadmap.get("items") or [])},
        "recommended_next_assignments": recommended,
        "notifications": build_notifications(db, sess, extra=extra or {}),
        "ai_budget": budget_snapshot(db),
        "chatgpt_retrieval": {
            "status_document": "/Hoodoo Forge/Forge Command/Status/forge-command-status.json",
            "github_mirror_inbox": "extremeshannon/hoodoo-forge-command inbox/",
            "dropbox_chatgpt_contracts": "/Hoodoo Forge/Forge Command/ChatGPT/",
            "supervision_api": "/api/v1/forge/command/supervision",
            "note": "ChatGPT reads on a schedule (chatgpt_status_poll); no always-on conversation required.",
        },
    }


def snapshot(
    db: Session,
    *,
    session: dict[str, Any] | None = None,
    state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    mode = operational_snapshot(db).get("mode") or "STANDBY"
    sess = session or {}
    bridge_state = state or {}
    poll_s = int(sess.get("poll_interval_s") or 30)
    claude = dropbox_heartbeat(db, "claude")
    now = datetime.now(UTC)
    claude_due = _due(claude.get("at") if claude else None, minutes=15, now=now)
    chatgpt_due = _due(bridge_state.get("status_document_published_at"), minutes=15, now=now)
    return {
        "schema": SCHEMA,
        "operational_mode": mode,
        "supervision_active": mode == "ACTIVE" and bool(sess.get("dispatch_allowed")),
        "status_document_published_at": bridge_state.get("status_document_published_at"),
        "windows": [
            {
                **win,
                "enabled": _window_enabled(win, mode, sess),
                "due": (
                    chatgpt_due
                    if win["id"] == "chatgpt_status_poll"
                    else claude_due
                    if win["id"] == "claude_queue_checkin"
                    else False
                ),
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