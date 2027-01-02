"""Package 009: monitor & command (live Forge Monitor data)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.forge import north_live as live
from app.forge import north_status
from app.models import User


def _map_logs(events: list) -> list[tuple[str, str, str, str, str, str]]:
    rows: list[tuple[str, str, str, str, str, str]] = []
    for ev in events:
        if not isinstance(ev, dict):
            continue
        kind = "ok"
        message = live.fmt_plain(ev.get("message") or ev.get("title") or ev.get("type"))
        rows.append(
            (
                live.fmt_plain(ev.get("ts_utc") or ev.get("at")),
                kind,
                live.fmt_plain(ev.get("source") or "System"),
                message,
                live.fmt_plain(ev.get("agent") or ev.get("user")),
                live.fmt_plain(ev.get("detail")),
            )
        )
    return rows


def _apps2(items: list) -> list[tuple[str, str, str, str, str, str, str, int, int]]:
    rows: list[tuple[str, str, str, str, str, str, str, int, int]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        state = live.fmt_plain(item.get("state")) or "Unknown"
        rows.append(
            (
                "forge",
                live.fmt_plain(item.get("name")) or live.MISSING,
                live.fmt_plain(item.get("module") or item.get("detail")) or live.MISSING,
                item.get("summary") or north_status.app_summary(state),
                state,
                item.get("tone") or north_status.tone(state),
                live.MISSING,
                0,
                0,
            )
        )
    return rows


def _workstations(mon: dict[str, Any]) -> list[tuple[str, str, str, str, int, str]]:
    rows: list[tuple[str, str, str, str, int, str]] = []
    for item in mon.get("workstations") or []:
        if not isinstance(item, dict):
            continue
        conn = live.fmt_plain(item.get("connection_state")) or "unknown"
        status = "Online" if conn == "current" else conn.replace("_", " ").title()
        ws_id = live.fmt_plain(item.get("agent_id")) or live.MISSING
        rows.append(
            (
                live.fmt_plain(item.get("name")) or live.MISSING,
                live.fmt_plain(item.get("role")) or live.MISSING,
                status,
                item.get("tone") or north_status.tone(conn),
                0,
                ws_id,
            )
        )
    return rows


def _first_ws_id(mon: dict[str, Any]) -> str | None:
    for item in mon.get("workstations") or []:
        if isinstance(item, dict) and item.get("agent_id"):
            return str(item["agent_id"])
    return None


def _base(db: Session, user: User) -> dict[str, Any]:
    mon = live.monitor_context(db, user)
    dash = mon["monitor"]
    shell = live.monitor_shell()
    ws = _workstations(mon)
    apps2 = _apps2(mon.get("applications") or [])
    logs = _map_logs(mon.get("events") or [])

    alerts = []
    raw_alerts = dash.get("alerts")
    alert_items = raw_alerts.get("items") if isinstance(raw_alerts, dict) else raw_alerts
    for alert in alert_items or []:
        if isinstance(alert, dict):
            alerts.append(
                (
                    live.fmt_plain(alert.get("severity") or "Info"),
                    live.fmt_plain(alert.get("at") or alert.get("ts_utc")),
                    live.fmt_plain(alert.get("system") or "Forge"),
                    live.fmt_plain(alert.get("title") or alert.get("message")),
                )
            )

    shell["WORKSTATIONS"] = ws
    shell["MON_APPS"] = [
        (item.get("kind") or "app", live.fmt_plain(item.get("name")), live.fmt_plain(item.get("state")))
        for item in mon.get("applications") or []
        if isinstance(item, dict)
    ]
    ws_id = _first_ws_id(mon)
    shell["MON_WS_ID"] = ws_id
    ws_href = f"/forge/monitor/workstations/{ws_id}" if ws_id else "/forge/monitor/workstations"
    shell["MON_TABS"] = [
        ("Forge Monitor", "/forge/monitor"),
        ("Workstations", ws_href),
        ("Applications", "/forge/monitor/applications"),
        ("AI Agents", "/forge/monitor/agents"),
        ("Command Center", "/forge/command"),
        ("Job Queue", "/forge/monitor/jobs"),
        ("Activity Logs", "/forge/monitor/logs"),
        ("System Health", "/forge/monitor/health"),
    ]
    shell["APPS2"] = apps2
    shell["APPS2_EMPTY"] = not apps2
    shell["LOGS"] = logs
    shell["LOG_STATS"][0] = ("list", "Events (24h)", str(len(logs)), "", "orange")
    shell["HL_ALERTS"] = alerts
    shell["HL_STATS"][1] = ("bell", "Open Alerts", str(len(alerts)), "", "red")
    shell["MON_EMPTY"] = not mon["reported"]
    shell["MON_NOTE"] = "Offline" if not mon["reported"] else live.fmt_plain(dash.get("connection", {}).get("state"))
    shell["CMD_STATS"] = []
    shell["CMD_WS"] = []
    shell["CMD_JOBS"] = []
    shell["CMD_ALERTS"] = []
    shell["AUTO_JOBS"] = []
    shell["JOBQ"] = []
    shell["AGENTS"] = []
    return shell


def mon_dashboard_page(db: Session, user: User) -> dict[str, Any]:
    return {"MON_TAB": "Forge Monitor", "title": "Forge Monitor Dashboard", "sub": "dashboard", **_base(db, user)}


def mon_apps_page(db: Session, user: User) -> dict[str, Any]:
    return {"MON_TAB": "Applications", "title": "Applications", "sub": "apps", **_base(db, user)}


def mon_agents_page(db: Session, user: User) -> dict[str, Any]:
    """Registered Forge Monitor agents (credentials) and recorded AI usage."""
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import func, select

    from app.forge.models import ForgeAgent, ForgeAiUsageEntry

    now = datetime.now(UTC)
    agents = []
    for a in db.scalars(select(ForgeAgent).order_by(ForgeAgent.name)).all():
        if a.revoked_at:
            state = "Revoked"
        elif a.last_seen_at and now - a.last_seen_at <= timedelta(minutes=10):
            state = "Online"
        elif a.last_seen_at:
            state = "Offline"
        else:
            state = "Never connected"
        agents.append((a.name, a.agent_id, state, live.fmt_dt(a.last_seen_at), live.fmt_date(a.created_at)))
    usage = [
        (app_name.replace("_", " ").title(), provider.title(), int(n), f"{int(tok or 0):,}")
        for app_name, provider, n, tok in db.execute(
            select(ForgeAiUsageEntry.application, ForgeAiUsageEntry.provider, func.count(), func.sum(ForgeAiUsageEntry.total_tokens))
            .group_by(ForgeAiUsageEntry.application, ForgeAiUsageEntry.provider)
            .order_by(ForgeAiUsageEntry.application)
        ).all()
    ]
    return {"MON_TAB": "AI Agents", "title": "AI Agents", "sub": "agents", **_base(db, user), "AGENT_ROWS": agents, "AI_USAGE": usage}


def mon_jobs_page(db: Session, user: User) -> dict[str, Any]:
    """Command Center assignments: the agent work queue. Dispatch and results stay in the Command Center."""
    from sqlalchemy import select

    from app.forge.models import ForgeCommandAssignment

    rows = [
        (
            r.key,
            r.lifecycle_state.replace("_", " ").title(),
            r.queue_category.replace("_", " ").title(),
            r.priority,
            (r.agent_target or "—").title(),
            r.workstation or live.MISSING,
            live.fmt_dt(r.updated_at),
            (r.assignment or "").strip().splitlines()[0][:120] if r.assignment else live.MISSING,
        )
        for r in db.scalars(select(ForgeCommandAssignment).order_by(ForgeCommandAssignment.updated_at.desc()).limit(100)).all()
    ]
    states: dict[str, int] = {}
    for r in rows:
        states[r[1]] = states.get(r[1], 0) + 1
    return {"MON_TAB": "Job Queue", "title": "Automation Jobs", "sub": "jobs", **_base(db, user), "JOB_ROWS": rows, "JOB_STATES": sorted(states.items())}


def mon_logs_page(db: Session, user: User) -> dict[str, Any]:
    return {"MON_TAB": "Activity Logs", "title": "System Logs", "sub": "logs", **_base(db, user)}


def mon_health_page(db: Session, user: User) -> dict[str, Any]:
    return {"MON_TAB": "System Health", "title": "System Health", "sub": "health", **_base(db, user)}


def mon_command_page(db: Session, user: User) -> dict[str, Any]:
    return {"title": "Forge Command", "sub": "command", **_base(db, user)}


def mon_workstation_page(db: Session, user: User, ws_id: str) -> dict[str, Any] | None:
    base = _base(db, user)
    ws_id = north_status.row_agent_id(ws_id)
    row = next((w for w in base["WORKSTATIONS"] if w[5] == ws_id), None)
    if row is None:
        return None
    logs = [lg for lg in base["LOGS"] if ws_id in " ".join(lg)] if base["LOGS"] else []
    return {"title": f"Workstation {row[0]}", "sub": "workstation", "MON_TAB": "Workstations", "WS_ROW": row, "WS_LOGS": logs, **base}


def api_agents_list():
    return []


def api_monitor_feed(db: Session, user: User):
    return live.monitor_context(db, user)


