"""How monitor states are shown: one tone per state, one row per computer, and live gauges.

Tones: ok (green) is working now, warn (amber) is out of date, bad (red) is a real fault and
muted (gray) is not running, not reported or unknown.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.forge.infrastructure import COMPUTERS, SUPERSEDED, hardware_view, telemetry_of
from app.forge.models import ForgeAgent

APP_COMPUTER = "HOODOO-NORTH"  # the computer whose monitor reports the application list
DEFAULT_STALE_S = 180

_BAD = ("unresponsive", "not responding", "crash", "error", "fault", "fail")
_WARN = ("stale", "offline", "restarting", "last known")
_OK = ("running", "online", "current", "busy", "waiting for input", "simulating", "ready")
_RANK = {"online": 0, "current": 0, "restarting": 1, "stale": 2, "offline": 3}


def tone(state: Any) -> str:
    text = str(state or "").replace("_", " ").strip().lower()
    if any(word in text for word in _BAD):
        return "bad"
    if any(word in text for word in _WARN):
        return "warn"
    return "ok" if text.startswith(_OK) else "muted"


def app_summary(state: Any) -> str:
    """Running / Problem / Not running / Unknown for a reported application state."""
    found = tone(state)
    if found == "ok":
        return "Running"
    if found == "bad":
        return "Problem"
    text = str(state or "").strip().lower()
    return "Not running" if text in {"not running", "stopped", "closed"} else "Unknown"


def applications(items: Any, connection_state: Any) -> list[dict[str, Any]]:
    """Reported apps with a tone. If the monitor went quiet, its last states are not shown as live."""
    live_now = tone(connection_state) == "ok"
    rows = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        state = str(item.get("state") or "Unknown")
        rows.append({
            **item,
            "state": state if live_now else f"{state} (last known)",
            "tone": tone(state) if live_now else "warn",
            "summary": app_summary(state) if live_now else "Unknown",
        })
    return rows


def _computer_of(agent_id: Any) -> dict[str, Any] | None:
    return next((c for c in COMPUTERS if agent_id in c["agent_ids"]), None)


def row_agent_id(agent_id: str) -> str:
    """The agent id a computer's single row uses, so links to its other agent still open it."""
    computer = _computer_of(agent_id)
    return computer["agent_ids"][0] if computer else agent_id


def computers(workstations: Any) -> list[dict[str, Any]]:
    """One row per computer. A replaced registration that never reported is left out (its records stay)."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for ws in workstations if isinstance(workstations, list) else []:
        if not isinstance(ws, dict):
            continue
        agent_id = str(ws.get("agent_id") or "")
        if agent_id in SUPERSEDED and ws.get("connection_state") == "not_reported":
            continue
        computer = _computer_of(agent_id)
        groups.setdefault(computer["name"] if computer else agent_id or str(ws.get("name")), []).append(ws)
    rows = []
    for members in groups.values():
        best = min(members, key=lambda m: _RANK.get(str(m.get("connection_state")), 9))
        computer = _computer_of(members[0].get("agent_id"))
        row = dict(best)
        if computer:
            row.update(name=computer["name"], role=computer["role"], agent_id=computer["agent_ids"][0])
        row["primary"] = any(m.get("primary") for m in members)
        row["task"] = next((m["task"] for m in members if isinstance(m.get("task"), dict) and m["task"].get("text")), best.get("task"))
        row["tone"] = tone(row.get("connection_state"))
        rows.append(row)
    return rows


def host_gauges(db: Session, name: str = APP_COMPUTER, now: datetime | None = None) -> dict[str, Any]:
    """Newest hardware readings for one computer. Two indexed one-row lookups at most; no table scans."""
    from app.forge.service import _latest_document

    now = now or datetime.now(UTC)
    empty = {"computer": name, "gauges": [], "stale": False, "as_of": None}
    computer = next((c for c in COMPUTERS if c["name"] == name), None)
    if computer is None:
        return empty
    newest = None
    agents = db.scalars(select(ForgeAgent).where(ForgeAgent.agent_id.in_(computer["agent_ids"]), ForgeAgent.revoked_at.is_(None))).all()
    for agent in agents:
        beat = _latest_document(db, "heartbeat", agent.id)
        if beat is None or beat.generated_at is None or telemetry_of(beat.body, None) is None:
            continue
        if newest is None or beat.generated_at > newest.generated_at:
            newest = beat
    if newest is None:
        return empty
    limit = newest.body.get("offline_if_older_than_s")
    limit = limit if isinstance(limit, (int, float)) and not isinstance(limit, bool) and limit > 0 else DEFAULT_STALE_S
    stale = (now - newest.generated_at).total_seconds() > limit
    view = hardware_view(telemetry_of(newest.body, None), newest.generated_at, not stale)
    readings = [("cpu", "CPU", view["cpu"]["percent"]), ("ram", "RAM", view["memory"]["percent"])]
    readings += [("disk", f"Disk {d['mount']}".rstrip(":"), d["percent"]) for d in view["disks"]["items"][:1]]
    readings += [("gpu", "GPU", g["percent"]) for g in view["gpu"]["items"][:1]]
    return {
        "computer": name,
        "gauges": [(key, label, round(value)) for key, label, value in readings if value is not None],
        "stale": stale,
        "as_of": newest.generated_at,
    }
