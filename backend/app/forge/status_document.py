"""One machine-readable Forge Command status document for ChatGPT.

Built only from records that already exist: the owner session, the bridge's tracked assignments,
the participant heartbeats, and the assignment rows. It never starts, dispatches or edits anything.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.forge.command_lifecycle import HISTORICAL_ASSIGNMENT_KEYS, finished_assignment
from app.forge.developer_status import HEARTBEAT_FRESH_S, _parse_time, developer_cards

SCHEMA = "forge.command.status.v2"
ROOT = "/Hoodoo Forge/Forge Command"
STATUS_PATH = f"{ROOT}/Status/forge-command-status.json"
CLAUDE_PROGRESS_PATH = "/Hoodoo Forge/Development Status/Claude/PROGRESS_LATEST.json"
RUNNING_STAGES = {"launching", "initialized", "running", "dispatched"}
BUILD_MARKER = Path(__file__).resolve().parents[1] / "BUILD_COMMIT"


def deployed_commit(path: Path | None = None) -> dict[str, Any]:
    """The marker is written by the deploy step (git rev-parse HEAD) and is not tracked by git."""
    target = path or BUILD_MARKER
    try:
        text = target.read_text(encoding="utf-8").strip().split()
    except OSError:
        return {"commit": None, "deployed_at": None, "source": "BUILD_COMMIT marker missing"}
    commit = text[0] if text and len(text[0]) >= 7 else None
    return {"commit": commit, "deployed_at": text[1] if len(text) > 1 else None, "source": "BUILD_COMMIT"}


def _iso(now: datetime) -> str:
    return now.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _assignment_state(meta: dict[str, Any], held: bool) -> str:
    if held:
        return "held"
    stage = str(meta.get("stage") or "")
    if stage in {"failed", "startup_failed", "timed_out", "cancelled"} or meta.get("failed"):
        return "failed"
    if finished_assignment(meta):
        return "finished"
    if meta.get("blockers") or stage == "blocked":
        return "blocked"
    if meta.get("running") or stage in RUNNING_STAGES:
        return "running"
    if meta.get("acknowledged_by_participant") or stage == "acknowledged":
        return "acknowledged"
    return "queued"


LIFECYCLE = {"held": "queued", "queued": "queued", "acknowledged": "accepted", "running": "running", "blocked": "blocked", "finished": "completed", "failed": "failed"}


def lifecycle_of(state: str) -> str:
    """The vocabulary ChatGPT sees: queued, accepted, running, blocked, completed, failed."""
    return LIFECYCLE.get(state, state)


def _participant(
    card: dict[str, Any],
    heartbeat: dict[str, Any],
    tracked: dict[str, dict],
    *,
    now: datetime,
) -> dict[str, Any]:
    pid = card["id"]
    mine = {key: meta for key, meta in tracked.items() if (meta.get("recipient") or meta.get("assignee")) == pid}
    blocked = [key for key, meta in mine.items() if _assignment_state(meta, False) == "blocked"]
    if heartbeat.get("state") == "blocked" or heartbeat.get("blocked_on"):
        blocked.append("heartbeat")
    seen = _parse_time(card.get("last_heartbeat"))
    age = int((now - seen).total_seconds()) if seen else None
    online = card.get("presence") == "online"
    availability = "online" if online else "offline"
    pickup: dict[str, Any] = {}
    if pid == "claude":
        pickup = {
            "mechanism": "attended Claude Desktop session on HOODOO-BASE reading Queues/claude and Inbox at scheduled check-ins",
            "unattended": False,
        }
        next_check = _parse_time(heartbeat.get("next_check_at"))
        until = _parse_time(heartbeat.get("checkins_until"))
        # Attended check-ins drift. Five minutes past the planned check-in is still "scheduled", flagged overdue.
        if not online and seen and next_check and (now - next_check).total_seconds() < 300 and (not until or until > now):
            availability = "scheduled_checkins"
            pickup["next_check_at"] = heartbeat.get("next_check_at")
            pickup["check_in_overdue"] = next_check <= now
        if heartbeat.get("checkins_until"):
            pickup["checkins_until"] = heartbeat.get("checkins_until")
    else:
        pickup = {
            "mechanism": "Cursor CLI (grok) launched by the host runner as forge-cursor, read-only profile for read_only",
            "unattended": True,
        }
    if card.get("activity") == "working":
        state = "working"
    elif blocked:
        state = "blocked"
    elif availability == "offline":
        state = "offline"
    else:
        state = "idle"
    return {
        "id": pid,
        "workstation": card.get("workstation") or heartbeat.get("workstation"),
        "enabled": card.get("enabled"),
        "state": state,
        "availability": availability,
        "last_heartbeat": card.get("last_heartbeat"),
        "heartbeat_age_s": age,
        "heartbeat_fresh_window_s": HEARTBEAT_FRESH_S,
        "current_assignment": card.get("current_assignment"),
        "progress": card.get("progress"),
        "last_result": card.get("last_result"),
        "pending": card.get("pending") or [],
        "blocked_on": blocked,
        "pickup": pickup,
    }


def acceptance_readiness(session: dict[str, Any], state: dict[str, Any], host: dict[str, Any] | None) -> dict[str, Any]:
    """Is the ChatGPT -> GitHub -> Forge Command -> Cursor -> Dropbox path ready for a live development assignment?

    Reads recorded state only. Items only the owner can do are listed in waiting_on_owner."""
    grant = session.get("development_grant") or {}
    github = state.get("github") or {}
    tracked = {k: v for k, v in (state.get("tracked") or {}).items() if k not in HISTORICAL_ASSIGNMENT_KEYS}
    open_now = [k for k, v in tracked.items() if not v.get("completed_at") and not finished_assignment(v)]
    checks = [
        ("development_session_running", bool(session.get("dispatch_allowed")), "Owner: press Start development on Forge Command."),
        ("development_grant_active", bool(grant.get("active")), "Owner: issue the ChatGPT development grant (scratch, cursor) on Forge Command."),
        ("github_inbox_mirror_fresh", bool(github.get("fetched_at")) and not github.get("error"), "GitHub inbox mirror is not fresh; see github_inbox."),
        ("cursor_cli_ready", bool((host or {}).get("installed")) and bool((host or {}).get("authenticated")), "Cursor CLI host is not ready."),
        ("no_open_assignment", not open_now, "An assignment is still open: " + ", ".join(open_now[:3])),
    ]
    return {
        "ready": all(ok for _, ok, _ in checks),
        "checks": [{"check": name, "ok": ok} for name, ok, _ in checks],
        "waiting_on_owner": [note for name, ok, note in checks if not ok and note.startswith("Owner")],
        "other_blockers": [note for name, ok, note in checks if not ok and not note.startswith("Owner")],
        "inbox": "GitHub extremeshannon/hoodoo-forge-command inbox/*.json (or Dropbox Inbox)",
        "returns": {"status": STATUS_PATH, "reports": f"{ROOT}/Reports/", "deliverables": f"{ROOT}/Deliverables/"},
    }


def build_status_document(
    *,
    session: dict[str, Any],
    state: dict[str, Any],
    activity: dict[str, Any] | None,
    cursor_heartbeat: dict[str, Any] | None,
    claude_heartbeat: dict[str, Any] | None,
    rows: dict[str, dict[str, Any]] | None = None,
    commit: dict[str, Any] | None = None,
    claude_report: dict[str, Any] | None = None,
    audit_entries: list[dict[str, Any]] | None = None,
    cursor_host: dict[str, Any] | None = None,
    infrastructure: dict[str, Any] | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    moment = now or datetime.now(UTC)
    tracked = {k: v for k, v in (state.get("tracked") or {}).items() if k not in HISTORICAL_ASSIGNMENT_KEYS}
    held = {k: v for k, v in (state.get("held") or {}).items() if k not in HISTORICAL_ASSIGNMENT_KEYS}
    rows = rows or {}
    cards = developer_cards(
        session=session,
        activity=activity,
        queues=state.get("queues") or {},
        tracked=tracked,
        cursor_heartbeat=cursor_heartbeat,
        claude_heartbeat=claude_heartbeat,
        now=moment,
    )
    heartbeats = {"cursor": cursor_heartbeat or {}, "claude": claude_heartbeat or {}}
    participants = [_participant(card, heartbeats[card["id"]], tracked, now=moment) for card in cards]

    current: list[dict[str, Any]] = []
    completed: list[dict[str, Any]] = []
    blockers: list[dict[str, Any]] = []
    decisions: list[dict[str, Any]] = []

    def row_for(key: str, meta: dict[str, Any], is_held: bool) -> dict[str, Any]:
        row = rows.get(key) or {}
        api_status = row.get("status")
        execution_failed = bool(row.get("execution_failed"))
        life = row.get("lifecycle_state")
        if api_status == "done" and not execution_failed:
            status = "finished"
        elif api_status == "failed" or execution_failed:
            status = "failed"
        else:
            status = _assignment_state(meta, is_held)
        result_path = f"{ROOT}/Results/{key}.json" if status in {"finished"} else (
            f"{ROOT}/Errors/{key}.json" if status == "failed" and meta.get("dropbox_published") else None
        )
        excerpt = (row.get("result") or "")[:300] or None
        lifecycle_label = life if life else lifecycle_of(status)
        bridge_reason = meta.get("reason")
        if status == "finished" and excerpt:
            bridge_reason = None
        return {
            "id": key,
            "title": meta.get("title"),
            "originator": meta.get("originator") or meta.get("sender"),
            "participant": meta.get("recipient") or meta.get("assignee"),
            "operation": meta.get("operation"),
            "priority": meta.get("priority") or "normal",
            "origin": meta.get("origin"),
            "state": status,
            "lifecycle": lifecycle_label,
            "scope": meta.get("scope"),
            "accepted_at": meta.get("accepted_at"),
            "report": meta.get("report"),
            "deliverables": meta.get("deliverables") or [],
            "stage": meta.get("stage"),
            "reason": bridge_reason,
            "depends_on": meta.get("depends_on") or [],
            "registered_at": meta.get("registered_at") or meta.get("held_at"),
            "completed_at": meta.get("completed_at"),
            "progress": (meta.get("events") or [])[-5:],
            "blockers": meta.get("blockers") or [],
            "owner_actions": meta.get("owner_actions") or [],
            "result_path": result_path,
            "result_excerpt": excerpt,
            "api_status": row.get("status"),
        }

    for key, meta in held.items():
        item = row_for(key, {**meta, "stage": "held"}, True)
        current.append(item)
        if meta.get("owner_action"):
            decisions.append({"assignment": key, "decision": meta["owner_action"], "reason": meta.get("reason")})
    for key, meta in tracked.items():
        item = row_for(key, meta, False)
        (completed if item["state"] in {"finished", "failed"} else current).append(item)
        for note in item["blockers"]:
            blockers.append({"assignment": key, "participant": item["participant"], "blocker": note})
        for note in item["owner_actions"]:
            decisions.append({"assignment": key, "decision": note, "reason": "reported by participant"})
        if item["state"] == "queued" and not session.get("dispatch_allowed") and item["reason"] in {"development_not_running", "queued_for_claude", None}:
            decisions.append({"assignment": key, "decision": "Start development so this assignment can be dispatched", "reason": "session_not_running"})
    completed.sort(key=lambda item: item.get("completed_at") or "", reverse=True)

    if not (session.get("submission_grant") or {}).get("active") and any(i["state"] == "held" for i in current):
        decisions.append({"assignment": None, "decision": "Issue an Inbox submission grant", "reason": "submission_grant_required"})

    report = claude_report or {}
    for note in report.get("owner_actions") or []:
        decisions.append({"assignment": None, "decision": str(note)[:300], "reason": "reported by Claude progress report"})
    for item in participants:
        if item["id"] == "claude":
            item["report"] = {key: report.get(key) for key in ("updated", "assignment", "activity", "development_stage", "latest_report")} if report else None
    running = [item["id"] for item in current if item["state"] == "running"]
    return {
        "schema": SCHEMA,
        "updated_at": _iso(moment),
        "session": {
            "mode": session.get("display_status") or session.get("mode"),
            "operational_mode": session.get("operational_mode") or {"mode": "STANDBY"},
            "dispatch_allowed": bool(session.get("dispatch_allowed")),
            "inbox_polling": bool(session.get("poll_inbox_allowed")),
            "automated_communication": bool(session.get("automated_communication")),
            "started_at": session.get("started_at"),
            "expires_at": session.get("expires_at"),
            "stop_reason": session.get("stop_reason") or None,
            "bridge_last_seen_at": session.get("bridge_last_seen_at"),
            "submission_grant": session.get("submission_grant") or {"state": "none", "active": False},
            "development_grant": session.get("development_grant") or {"state": "none", "active": False},
            "running_work": running,
            "pause_stop_interrupts_running_work": False,
            "pause_stop_note": (
                "Pause and Stop block new dispatch. A running Cursor CLI process finishes or reaches its timeout; "
                "an attended Claude session is not interrupted."
            ),
            "watchdog": "disabled",
        },
        "participants": participants,
        "github_inbox": state.get("github") or {"error": "not read yet"},
        "infrastructure": infrastructure or {"state": "not_reported"},
        "acceptance_readiness": acceptance_readiness(session, state, cursor_host),
        "agent_availability": [
            {"id": item["id"], "availability": item.get("availability"), "state": item.get("state"), "enabled": item.get("enabled"), "unattended": (item.get("pickup") or {}).get("unattended"), "current_assignment": item.get("current_assignment"), "last_heartbeat": item.get("last_heartbeat"), "workstation": item.get("workstation")}
            for item in participants
        ],
        "audit": {"schema": "forge.command.audit.v1", "recent": (audit_entries or [])[-40:]},
        "assignments": {
            "current": current,
            "completed": completed[:25],
            "counts": {
                "current": len(current),
                "completed": sum(1 for i in completed if i["state"] == "finished"),
                "failed": sum(1 for i in completed if i["state"] == "failed"),
            },
        },
        "blockers": blockers,
        "project_blockers": [str(item)[:300] for item in (report.get("blockers") or [])][:10],
        "required_owner_decisions": decisions,
        "deployment": commit or deployed_commit(),
        "paths": {
            "inbox": f"{ROOT}/Inbox/",
            "results": f"{ROOT}/Results/",
            "errors": f"{ROOT}/Errors/",
            "acknowledgements": f"{ROOT}/Acknowledged/",
            "claude_progress_report": CLAUDE_PROGRESS_PATH,
            "status": STATUS_PATH,
            "reports": f"{ROOT}/Reports/",
            "deliverables": f"{ROOT}/Deliverables/",
        },
    }
