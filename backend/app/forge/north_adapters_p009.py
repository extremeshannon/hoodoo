"""Package 009: monitor & command (live Forge Monitor data)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.forge import north_live as live
from app.models import User


def _base(db: Session, user: User) -> dict[str, Any]:
    mon = live.monitor_context(db, user)
    dash = mon["monitor"]
    ws = []
    for item in mon["workstations"]:
        if not isinstance(item, dict):
            continue
        ws.append(
            (
                item.get("name") or live.MISSING,
                item.get("role") or live.MISSING,
                item.get("connection") or "Offline",
                int(item.get("cpu_pct") or 0),
                int(item.get("mem_pct") or 0),
            )
        )
    apps = []
    for item in mon["applications"]:
        if isinstance(item, dict):
            apps.append((item.get("kind") or "app", item.get("name") or live.MISSING, item.get("state") or "Unknown"))
    events = []
    for ev in mon["events"]:
        if isinstance(ev, dict):
            events.append(
                (
                    live.fmt_plain(ev.get("ts_utc")),
                    ev.get("type") or "event",
                    ev.get("message") or "",
                )
            )
    return {
        "MON_KPI": [],
        "WORKSTATIONS": ws,
        "MON_APPS": apps,
        "AGENTS": [],
        "MON_AGENT_TASKS": [],
        "AUTO_JOBS": [],
        "SYS_HEALTH": [],
        "MON_ALERTS": [],
        "OUTPUT_24H": [],
        "MON_EMPTY": not mon["reported"],
        "MON_NOTE": "Offline" if not mon["reported"] else live.fmt_plain(dash.get("connection", {}).get("state")),
        "LOGS": [],
        "JOBQ": [],
        "CMD_STATS": [],
        "CMD_WS": [],
        "CMD_JOBS": [],
        "CMD_ALERTS": [],
    }


def mon_dashboard_page(db: Session, user: User) -> dict[str, Any]:
    return {"title": "Forge Monitor Dashboard", "sub": "dashboard", **_base(db, user)}


def mon_apps_page(db: Session, user: User) -> dict[str, Any]:
    return {"title": "Applications", "sub": "apps", **_base(db, user)}


def mon_agents_page(db: Session, user: User) -> dict[str, Any]:
    return {"title": "AI Agents", "sub": "agents", **_base(db, user)}


def mon_jobs_page(db: Session, user: User) -> dict[str, Any]:
    return {"title": "Automation Jobs", "sub": "jobs", **_base(db, user)}


def mon_logs_page(db: Session, user: User) -> dict[str, Any]:
    return {"title": "System Logs", "sub": "logs", **_base(db, user)}


def mon_health_page(db: Session, user: User) -> dict[str, Any]:
    return {"title": "System Health", "sub": "health", **_base(db, user)}


def mon_command_page(db: Session, user: User) -> dict[str, Any]:
    return {"title": "Forge Command", "sub": "command", **_base(db, user)}


def mon_workstation_page(db: Session, user: User, ws_id: str) -> dict[str, Any]:
    return {
        "title": f"Workstation {ws_id}",
        "sub": "workstation",
        "WS": {"name": ws_id, "role": live.MISSING, "gauges": [], "apps": [], "alerts": [], "activity": []},
        **_base(db, user),
    }


def api_agents_list():
    return []


def api_monitor_feed(db: Session, user: User):
    return live.monitor_context(db, user)


def api_job_action(name: str, action: str):
    return {"ok": False, "error": "not_available"}