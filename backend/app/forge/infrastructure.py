"""Read-only infrastructure view built from the existing Forge Monitor tables.

Nothing here writes telemetry. Missing telemetry stays missing: a value that no monitor reported is
`None` with state `not_reported`, never zero. Four layers are kept apart:

* computer connectivity   - is the computer sending anything we can authenticate
* monitoring service      - is the Forge Monitor agent on it healthy
* application status      - what the monitor says about applications
* AI agent activity       - Claude / Cursor presence and assignments (a different source entirely)

Stored times are UTC. Each exposed time also carries an America/Anchorage rendering.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.forge.models import ForgeAgent, ForgeCommandAssignment, ForgeDocument, ForgeEvent, ForgeScreenshot

SCHEMA = "forge.infrastructure.v1"
LOCAL_ZONE = "America/Anchorage"
TZ = ZoneInfo(LOCAL_ZONE)

DEFAULT_OFFLINE_AFTER_S = 120  # a monitor may declare its own limit
OFFLINE_AFTER_S = 900  # silence beyond this is offline; between the two it is stale
RESTARTING_WINDOW_S = 600
CURRENT_WARNING_WINDOW = timedelta(hours=24)
STALE_ASSIGNMENT_AFTER = timedelta(hours=4)
STATUS_DOC_STALE = timedelta(hours=1)
EVENT_PAGE_MAX = 50

# The registry of computers. Names are display names; agents are matched by agent_id or exact name.
COMPUTERS: tuple[dict[str, Any], ...] = (
    {
        "name": "HOODOO-NORTH",
        "os": "windows",
        "role": "CLO3D and Forge Monitor host",
        "agent_ids": ("forge-agent-51982cd23578", "forge-agent-hoodoo-north-telemetry"),
        "ai": (),
    },
    {
        "name": "HOODOO-BASE",
        "os": "windows",
        "role": "Claude manufacturing application workstation",
        "agent_ids": ("forge-agent-hoodoo-base",),
        "ai": ("claude",),
    },
    {
        "name": "HOODOO-LAPTOP",
        "os": "windows",
        "role": "Cursor Desktop development workstation (owner laptop)",
        "agent_ids": ("forge-agent-hoodoo-laptop",),
        "ai": ("cursor",),
    },
    {
        "name": "HOODOO-FORGE",
        "os": "linux",
        "role": "Cursor website, database and backend host (VPS)",
        "agent_ids": ("forge-agent-hoodoo-forge",),
        "ai": ("cursor",),
    },
)

# Registrations that were replaced. They stay in the audit tables and are listed, never deleted.
SUPERSEDED: dict[str, dict[str, str]] = {
    "claude-windows-monitor": {
        "computer": "HOODOO-BASE",
        "reason": "Early placeholder registration. It never sent a heartbeat. HOODOO-BASE reports through forge-agent-hoodoo-base.",
    },
}

EVENT_RESTART = "computer_restart"
EVENT_UNEXPECTED = "computer_unexpected_shutdown"
EVENT_MONITOR_RESTART = "monitor_restart"
EVENT_APP_STOPPED = "application_stopped"
EVENT_GAP = "heartbeat_gap"
DERIVED_EVENTS = (EVENT_RESTART, EVENT_UNEXPECTED, EVENT_MONITOR_RESTART, EVENT_APP_STOPPED, EVENT_GAP)


# -- time ------------------------------------------------------------------------------------------

def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def iso(value: datetime | None) -> str | None:
    value = _utc(value)
    return None if value is None else value.strftime("%Y-%m-%dT%H:%M:%SZ")


def local(value: datetime | None) -> str | None:
    value = _utc(value)
    return None if value is None else value.astimezone(TZ).strftime("%Y-%m-%d %H:%M:%S %Z")


def stamp(value: datetime | None) -> dict[str, str | None]:
    return {"utc": iso(value), "local": local(value)}


def _age(value: datetime | None, now: datetime) -> int | None:
    value = _utc(value)
    return None if value is None else max(0, int((now - value).total_seconds()))


def _parse(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return _utc(datetime.fromisoformat(text))
    except ValueError:
        return None


# -- telemetry -------------------------------------------------------------------------------------

def _number(value: Any, low: float = 0.0, high: float | None = None) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or value < low or (high is not None and value > high):
        return None
    return float(value)


def _whole(value: Any) -> int | None:
    number = _number(value)
    return None if number is None else int(number)


def _text(value: Any, limit: int = 120) -> str:
    return "" if value is None else str(value).replace("\x00", "").strip()[:limit]


def _percent(used: int | None, total: int | None) -> float | None:
    if used is None or not total:
        return None
    return round(min(100.0, used * 100.0 / total), 1)


def telemetry_of(heartbeat: dict | None, status: dict | None) -> dict | None:
    """The collector's `telemetry` block on the heartbeat, else a monitor's `resources` block on status."""
    if isinstance(heartbeat, dict) and isinstance(heartbeat.get("telemetry"), dict):
        return heartbeat["telemetry"]
    if isinstance(status, dict) and isinstance(status.get("resources"), dict):
        return status["resources"]
    return None


def hardware_view(tel: dict | None, as_of: datetime | None, current: bool) -> dict[str, Any]:
    """Each metric is reported, unsupported (the collector says so) or not_reported. Never a fake zero."""
    missing = {"state": "not_reported"}
    base: dict[str, Any] = {
        "state": "not_reported",
        "as_of": stamp(as_of),
        "current": current,
        "cpu": dict(missing, percent=None, cores=None),
        "memory": dict(missing, percent=None, used_bytes=None, total_bytes=None),
        "disks": {"state": "not_reported", "items": []},
        "gpu": {"state": "not_reported", "items": []},
    }
    if not isinstance(tel, dict):
        return base
    cpu = tel.get("cpu") if isinstance(tel.get("cpu"), dict) else {}
    percent = _number(cpu.get("percent") if cpu else tel.get("cpu_percent"), 0, 100)
    if percent is not None:
        base["cpu"] = {"state": "reported", "percent": round(percent, 1), "cores": _whole(cpu.get("cores"))}
    memory = tel.get("memory") if isinstance(tel.get("memory"), dict) else {}
    total, used = _whole(memory.get("total_bytes")), _whole(memory.get("used_bytes"))
    mem_percent = _number(memory.get("percent"), 0, 100)
    if mem_percent is None:
        mem_percent = _percent(used, total)
    if mem_percent is not None:
        base["memory"] = {"state": "reported", "percent": round(mem_percent, 1), "used_bytes": used, "total_bytes": total}
    disks = []
    for item in tel.get("disks") if isinstance(tel.get("disks"), list) else []:
        if not isinstance(item, dict):
            continue
        d_total, d_used = _whole(item.get("total_bytes")), _whole(item.get("used_bytes"))
        d_percent = _percent(d_used, d_total)
        if d_percent is None:
            continue
        disks.append({"mount": _text(item.get("mount") or item.get("name"), 40), "percent": d_percent, "used_bytes": d_used, "total_bytes": d_total})
    if disks:
        base["disks"] = {"state": "reported", "items": disks[:12]}
    if "gpus" in tel and isinstance(tel.get("gpus"), list):
        gpus = []
        for item in tel["gpus"]:
            if not isinstance(item, dict):
                continue
            g_percent = _number(item.get("percent"), 0, 100)
            gpus.append({
                "name": _text(item.get("name"), 80),
                "percent": None if g_percent is None else round(g_percent, 1),
                "memory_percent": _percent(_whole(item.get("memory_used_bytes")), _whole(item.get("memory_total_bytes"))),
                "temperature_c": _number(item.get("temperature_c"), -50, 200),
            })
        base["gpu"] = {"state": "reported", "items": gpus[:8]} if gpus else {"state": "unsupported", "items": [], "note": "The collector found no supported GPU."}
    raw = tel.get("unavailable") if isinstance(tel.get("unavailable"), dict) else {}
    reasons = {_text(k, 30): _text(v, 160) for k, v in list(raw.items())[:12] if _text(k, 30)}
    for metric, key in (("cpu", "cpu"), ("memory", "memory"), ("disks", "disks"), ("gpu", "gpus")):
        if base[metric]["state"] in {"not_reported", "unsupported"} and reasons.get(key):
            base[metric]["note"] = "Collector could not read this: " + reasons[key]
    base["unavailable"] = reasons
    version = tel.get("collector") if isinstance(tel.get("collector"), dict) else {}
    base["collector_version"] = _text(version.get("version"), 20) or None
    reported = [base["cpu"]["state"], base["memory"]["state"], base["disks"]["state"]]
    base["state"] = "reported" if all(item == "reported" for item in reported) else ("partial" if "reported" in reported else "not_reported")
    return base


# -- observation (called from the heartbeat endpoint; writes only ForgeEvent audit rows) -----------

def _record(db: Session, agent: ForgeAgent, client_id: str, etype: str, message: str, when: datetime, detail: dict | None = None) -> None:
    if db.scalar(select(ForgeEvent.id).where(ForgeEvent.agent_pk == agent.id, ForgeEvent.client_id == client_id)) is not None:
        return
    body = {"schema_version": "forge.monitor.v1", "derived": True, "detail": detail or {}}
    db.add(ForgeEvent(
        agent_pk=agent.id,
        client_id=client_id[:80],
        ts_utc=when,
        event_type=etype,
        source="forge-infrastructure",
        message=message[:400],
        body=body,
        body_sha256=hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest(),
    ))


def _apps(tel: dict | None) -> dict[str, bool]:
    result: dict[str, bool] = {}
    for item in (tel or {}).get("applications") or []:
        if isinstance(item, dict) and isinstance(item.get("running"), bool) and _text(item.get("name"), 80):
            result[_text(item["name"], 80)] = item["running"]
    return result


def observe(db: Session, agent: ForgeAgent, body: dict, previous: dict | None, previous_at: datetime | None, when: datetime) -> None:
    """Compare this heartbeat with the previous one and record restarts, gaps and stopped applications.

    The previous heartbeat is what the monitor said last; nothing is inferred beyond that. A crash is
    never claimed: a stopped application is recorded as stopped with the cause unknown.
    """
    if previous is None:
        return
    tel, old = telemetry_of(body, None), telemetry_of(previous, None)
    boot, old_boot = _parse((tel or {}).get("boot_time_utc")), _parse((old or {}).get("boot_time_utc"))
    if boot and old_boot and abs((boot - old_boot).total_seconds()) > 120:
        verdict = _text((tel or {}).get("previous_shutdown"), 20)
        unexpected = verdict == "unexpected"
        etype = EVENT_UNEXPECTED if unexpected else EVENT_RESTART
        label = {"unexpected": "after an unexpected shutdown", "clean": "after a clean shutdown"}.get(verdict, "(shutdown cause not recorded)")
        _record(db, agent, f"infra-boot-{boot:%Y%m%dT%H%M%S}", etype, f"Computer restarted {label}. Boot time {iso(boot)}.", boot, {"boot_time_utc": iso(boot), "previous_shutdown": verdict or "unknown"})
    monitor_changed = (previous.get("monitor_pid") is not None and body.get("monitor_pid") != previous.get("monitor_pid")) or (
        isinstance(previous.get("revision"), str) and isinstance(body.get("revision"), str) and previous["revision"].rsplit("-", 1)[0] != body["revision"].rsplit("-", 1)[0]
    )
    if monitor_changed:
        _record(db, agent, f"infra-monitor-{_text(body.get('revision'), 40)}", EVENT_MONITOR_RESTART, "The Forge Monitor agent restarted (new process or instance).", when, {"monitor_pid": body.get("monitor_pid")})
    limit = int(_number(body.get("offline_if_older_than_s"), 1) or DEFAULT_OFFLINE_AFTER_S)
    if previous_at is not None and (when - previous_at).total_seconds() > max(limit * 2, 180):
        _record(db, agent, f"infra-gap-{when:%Y%m%dT%H%M%S}", EVENT_GAP, f"No heartbeat between {iso(previous_at)} and {iso(when)}.", when, {"from": iso(previous_at), "to": iso(when)})
    was, now_apps = _apps(old), _apps(tel)
    for name, running in was.items():
        if running and now_apps.get(name) is False:
            _record(db, agent, f"infra-app-{name[:30]}-{when:%Y%m%dT%H%M%S}", EVENT_APP_STOPPED, f"{name} was running and is no longer running. Cause not known.", when, {"application": name})


# -- state derivation ------------------------------------------------------------------------------

def _latest(db: Session, kind: str, pks: list) -> ForgeDocument | None:
    if not pks:
        return None
    # Sort only narrow columns (never the wide JSONB body) and fetch the single winning row by
    # primary key. Sorting whole documents across thousands of rows took seconds per call.
    winner = db.execute(
        select(ForgeDocument.id)
        .where(ForgeDocument.kind == kind, ForgeDocument.agent_pk.in_(pks))
        .order_by(ForgeDocument.generated_at.desc().nullslast(), ForgeDocument.received_at.desc())
        .limit(1)
    ).scalar()
    return db.get(ForgeDocument, winner) if winner is not None else None


def _derived_events(db: Session, pks: list, since: datetime) -> list[ForgeEvent]:
    if not pks:
        return []
    return list(db.scalars(
        select(ForgeEvent)
        .where(ForgeEvent.agent_pk.in_(pks), ForgeEvent.event_type.in_(DERIVED_EVENTS), ForgeEvent.ts_utc >= since)
        .order_by(ForgeEvent.ts_utc.desc())
    ).all())


def _human_age(seconds: int | None) -> str:
    if seconds is None:
        return "never"
    if seconds < 90:
        return f"{seconds}s"
    if seconds < 5400:
        return f"{seconds // 60}m"
    if seconds < 172800:
        return f"{seconds // 3600}h"
    return f"{seconds // 86400}d"


def connectivity(agent: ForgeAgent | None, heartbeat: ForgeDocument | None, tel: dict | None, restarts: list[ForgeEvent], now: datetime) -> dict[str, Any]:
    if agent is None:
        return {"state": "unregistered", "reason": "No Forge Monitor agent is registered for this computer.", "last_heartbeat": stamp(None), "age_seconds": None, "offline_after_seconds": None}
    if heartbeat is None or heartbeat.generated_at is None:
        return {"state": "unverified", "reason": "An agent is registered but has never recorded a heartbeat. The computer's state is not known.", "last_heartbeat": stamp(None), "age_seconds": None, "offline_after_seconds": None}
    body = heartbeat.body if isinstance(heartbeat.body, dict) else {}
    limit = int(_number(body.get("offline_if_older_than_s"), 1) or DEFAULT_OFFLINE_AFTER_S)
    age = _age(heartbeat.generated_at, now)
    lifecycle = _text((tel or {}).get("lifecycle"), 20)
    uptime = _whole((tel or {}).get("uptime_s"))
    recent_boot = uptime is not None and uptime < RESTARTING_WINDOW_S and any((_age(item.ts_utc, now) or 0) < RESTARTING_WINDOW_S for item in restarts)
    result = {"last_heartbeat": stamp(heartbeat.generated_at), "age_seconds": age, "offline_after_seconds": limit}
    if age is not None and age <= limit:
        if lifecycle == "restarting" or recent_boot:
            return {"state": "restarting", "reason": "The computer reported a recent restart and is coming back.", **result}
        return {"state": "online", "reason": f"Heartbeat received {_human_age(age)} ago.", **result}
    if lifecycle in {"shutting_down", "restarting"} and age is not None and age <= RESTARTING_WINDOW_S:
        return {"state": "restarting", "reason": "The last heartbeat announced a shutdown or restart.", **result}
    if age is not None and age <= OFFLINE_AFTER_S:
        return {"state": "stale", "reason": f"No heartbeat for {_human_age(age)}. Limit is {limit}s. Not yet treated as offline.", **result}
    return {"state": "offline", "reason": f"No heartbeat for {_human_age(age)}. Last seen {local(heartbeat.generated_at)}.", **result}


def _upload_error_current(
    upload: dict,
    *,
    conn: dict,
    status: ForgeDocument | None,
    heartbeat: ForgeDocument | None,
    now: datetime,
) -> str | None:
    upload_error = _text(upload.get("last_error") or upload.get("disabled_reason"), 200) or None
    if not upload_error or conn.get("state") not in {"online", "restarting"}:
        return upload_error
    last_ok = _parse(upload.get("last_success_at") or upload.get("last_ok_at"))
    if last_ok is not None and (_age(last_ok, now) or 999999) < 3600:
        return None
    hb_at = heartbeat.generated_at if heartbeat is not None else None
    st_at = status.generated_at if status is not None else None
    age = _age(hb_at, now) if hb_at is not None else None
    limit = int(conn.get("offline_after_seconds") or DEFAULT_OFFLINE_AFTER_S)
    fresh = age is not None and age <= limit
    # Status payloads can retain a stale upload error while heartbeats keep succeeding (e.g. deploy blip).
    if fresh and re.search(r"\b502\b|temporarily unavailable|connection reset|timed out", upload_error, re.I):
        if re.search(r"/agents/heartbeat", upload_error, re.I):
            return None
        if hb_at and st_at and hb_at > st_at:
            return None
    return upload_error


def monitoring_view(
    agent: ForgeAgent | None,
    heartbeat: ForgeDocument | None,
    status: ForgeDocument | None,
    conn: dict,
    tel: dict | None,
    now: datetime | None = None,
) -> dict[str, Any]:
    if agent is None:
        return {"state": "not_installed", "reason": "No Forge Monitor agent is registered.", "collector": "none", "monitor_uptime_seconds": None, "monitor_pid": None, "publish_every_seconds": None, "upload_error": None}
    body = heartbeat.body if heartbeat is not None and isinstance(heartbeat.body, dict) else {}
    status_body = status.body if status is not None and isinstance(status.body, dict) else {}
    upload = status_body.get("upload") if isinstance(status_body.get("upload"), dict) else {}
    moment = now or datetime.now(UTC)
    upload_error = _upload_error_current(upload, conn=conn, status=status, heartbeat=heartbeat, now=moment)
    if heartbeat is None:
        state, reason = "unverified", "Registered, no heartbeat recorded."
    elif conn["state"] in {"stale", "offline"}:
        state, reason = "silent", "The monitor has stopped reporting."
    elif upload_error:
        state, reason = "degraded", f"The monitor reports an upload problem: {upload_error}"
    else:
        state, reason = "healthy", "The monitor is reporting on schedule."
    return {
        "state": state,
        "reason": reason,
        "collector": "host_telemetry" if isinstance(body.get("telemetry"), dict) else "heartbeat_only",
        "monitor_uptime_seconds": _whole(body.get("uptime_s")),
        "monitor_pid": _whole(body.get("monitor_pid")),
        "publish_every_seconds": _whole(body.get("publish_every_s")),
        "upload_error": upload_error,
    }


def _applications(status: ForgeDocument | None, tel: dict | None, as_of: datetime | None) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in (tel or {}).get("applications") or []:
        if isinstance(item, dict) and _text(item.get("name"), 80) and isinstance(item.get("running"), bool):
            name = _text(item["name"], 80)
            seen.add(name)
            items.append({"name": name, "state": "running" if item["running"] else "not running", "source": "process check"})
    body = status.body if status is not None and isinstance(status.body, dict) else {}
    for item in body.get("applications") if isinstance(body.get("applications"), list) else []:
        if isinstance(item, dict):
            name = _text(item.get("name") or item.get("id"), 80) or "Unnamed"
            if name not in seen:
                items.append({"name": name, "state": _text(item.get("state"), 80) or "not reported", "source": "monitor status"})
    return {"state": "reported" if items else "not_reported", "as_of": stamp(as_of), "items": items}


def _ai_agents(computer: dict, developers: list[dict], assignments: list[dict], now: datetime) -> list[dict[str, Any]]:
    cards = {str(card.get("id")): card for card in developers or []}
    result = []
    for agent_id in computer["ai"]:
        card = dict(cards.get(agent_id) or {})
        ws = str(card.get("workstation") or "").upper()
        if ws and ws != computer["name"].upper():
            card = {
                **card,
                "presence": "not_reported",
                "activity": "not_reported",
                "scoped_away": True,
                "scope_note": f"Heartbeat targets {ws}, not {computer['name']}.",
            }
        mine = [row for row in assignments if row.get("participant") == agent_id and row.get("status") == "open" and not row.get("historical")]
        stale = []
        for row in mine:
            updated = _parse(row.get("updated_at"))
            if updated is not None and now - updated > STALE_ASSIGNMENT_AFTER:
                stale.append(row["key"])
        result.append({
            "id": agent_id,
            "source": "Forge Command heartbeat (attended session or CLI adapter), not a process check",
            "presence": card.get("presence") or "not_reported",
            "activity": card.get("activity"),
            "current_assignment": card.get("current_assignment"),
            "last_heartbeat": stamp(_parse(card.get("last_heartbeat"))),
            "open_assignments": [row["key"] for row in mine],
            "stale_assignments": stale,
        })
    return result


def _warnings(computer: dict, conn: dict, mon: dict, hw: dict, status_doc: ForgeDocument | None, status_body: dict, events: list[ForgeEvent], ai: list[dict], now: datetime) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def add(code: str, severity: str, message: str, scope: str = "current", since: datetime | None = None) -> None:
        out.append({"code": code, "severity": severity, "message": message, "scope": scope, "since": stamp(since)})

    if conn["state"] in {"stale", "offline"}:
        add("no_heartbeat", "critical" if conn["state"] == "offline" else "warning", conn["reason"])
    if conn["state"] == "unverified":
        add("unverified", "warning", conn["reason"])
    if conn["state"] == "unregistered":
        add("unregistered", "warning", conn["reason"])
    if mon["state"] == "degraded":
        add("monitor_degraded", "warning", mon["reason"])
    if conn["state"] in {"online", "restarting"} and hw["state"] != "reported":
        add("telemetry_missing", "info", "This monitor is reporting a heartbeat but no complete CPU, memory and disk telemetry. Utilization is shown as not reported, not as zero.")
    for event in events:
        age = _age(event.ts_utc, now) or 0
        recent = timedelta(seconds=age) <= CURRENT_WARNING_WINDOW
        if event.event_type in {EVENT_UNEXPECTED, EVENT_APP_STOPPED, EVENT_GAP}:
            add(event.event_type, "critical" if event.event_type == EVENT_UNEXPECTED else "warning", event.message, "current" if recent else "historical", event.ts_utc)
    if status_doc is not None:
        doc_age = _age(status_doc.generated_at, now)
        old_report = doc_age is not None and timedelta(seconds=doc_age) > STATUS_DOC_STALE
        for item in status_body.get("alerts") if isinstance(status_body.get("alerts"), list) else []:
            if isinstance(item, dict) and _text(item.get("message"), 240):
                add("monitor_alert", "warning", _text(item["message"], 240) + (f" (from a status report {_human_age(doc_age)} old)" if old_report else ""), "historical" if old_report else "current", status_doc.generated_at)
    for agent in ai:
        for key in agent["stale_assignments"]:
            add("stale_assignment", "warning", f"Assignment {key} for {agent['id']} has been open with no update for over {int(STALE_ASSIGNMENT_AFTER.total_seconds() // 3600)} hours.")
    return out


def _shots(db: Session, pks: list) -> tuple[dict | None, int]:
    if not pks:
        return None, 0
    count = db.scalar(select(func.count()).select_from(ForgeScreenshot).where(ForgeScreenshot.agent_pk.in_(pks))) or 0
    latest = db.scalar(select(ForgeScreenshot).where(ForgeScreenshot.agent_pk.in_(pks)).order_by(ForgeScreenshot.captured_at.desc().nullslast(), ForgeScreenshot.received_at.desc()))
    if latest is None:
        return None, 0
    return {"id": str(latest.id), "kind": latest.kind, "app": latest.app_name, "captured_at": stamp(latest.captured_at), "url": f"/api/v1/forge/screenshots/{latest.id}"}, int(count)


def _agents_for(db: Session, computer: dict) -> list[ForgeAgent]:
    rows = list(db.scalars(select(ForgeAgent).order_by(ForgeAgent.created_at.asc())).all())
    wanted = set(computer["agent_ids"])
    return [row for row in rows if row.agent_id in wanted or row.name.upper() == computer["name"]]


def _computer(
    db: Session,
    computer: dict,
    developers: list[dict],
    assignments: list[dict],
    now: datetime,
    *,
    claude_report: dict[str, Any] | None = None,
    operational_mode: str = "STANDBY",
) -> dict[str, Any]:
    all_agents = _agents_for(db, computer)
    active = [row for row in all_agents if row.revoked_at is None]
    agent = active[0] if active else None
    # History from every registration that ever belonged to this computer is kept for events and screenshots.
    history_pks = [row.id for row in all_agents] + [
        row.id for row in db.scalars(select(ForgeAgent).where(ForgeAgent.agent_id.in_([k for k, v in SUPERSEDED.items() if v["computer"] == computer["name"]]))).all()
    ]
    # A computer may have two separate identities: the original Forge Monitor agent (applications, screenshots)
    # and a telemetry collector with its own credential. Connectivity follows the newest heartbeat from either;
    # hardware follows the newest heartbeat that carries telemetry; the monitor layer follows the monitor agent.
    # With one agent every value below is the same as before.
    pks = [agent.id] if agent is not None else []
    all_pks = [row.id for row in active]
    status = _latest(db, "status", pks)
    monitor_heartbeat = _latest(db, "heartbeat", pks)
    heartbeat = _latest(db, "heartbeat", all_pks) if len(all_pks) > 1 else monitor_heartbeat
    status_body = status.body if status is not None and isinstance(status.body, dict) else {}
    heartbeat_body = heartbeat.body if heartbeat is not None and isinstance(heartbeat.body, dict) else {}
    tel = telemetry_of(heartbeat_body, status_body)
    if len(all_pks) > 1 and tel is None:
        for doc in db.scalars(
            select(ForgeDocument).where(ForgeDocument.kind == "heartbeat", ForgeDocument.agent_pk.in_(all_pks))
            .order_by(ForgeDocument.generated_at.desc().nullslast(), ForgeDocument.received_at.desc()).limit(6)
        ).all():
            found = telemetry_of(doc.body if isinstance(doc.body, dict) else {}, None)
            if found is not None:
                tel = found
                break
    week = _derived_events(db, history_pks, now - timedelta(days=7))
    restarts = [item for item in week if item.event_type in {EVENT_RESTART, EVENT_UNEXPECTED}]
    conn = connectivity(agent, heartbeat, tel, restarts, now)
    mon = monitoring_view(agent, monitor_heartbeat, status, conn, tel, now)
    as_of = _parse((tel or {}).get("collected_at_utc")) or (heartbeat.generated_at if heartbeat is not None else None)
    hw = hardware_view(tel, as_of, conn["state"] in {"online", "restarting"})
    boot = _parse((tel or {}).get("boot_time_utc"))
    uptime = _whole((tel or {}).get("uptime_s"))
    last_restart = restarts[0] if restarts else None
    ai = _ai_agents(computer, developers, assignments, now)
    applications = _applications(status, tel, as_of)
    warnings = _warnings(computer, conn, mon, hw, status, status_body, week, ai, now)
    shot, shot_count = _shots(db, history_pks)
    # A computer with no monitor agent but a live AI heartbeat is *unverified*, never offline.
    notes = []
    if agent is None and any(item["presence"] == "online" for item in ai):
        notes.append("An AI agent on this computer is sending Forge Command heartbeats, but that does not verify the computer or monitor.")
    from app.forge.capabilities import build_computer_capabilities

    credentials = [
        {
            "agent_id": row.agent_id,
            "name": row.name,
            "revoked": row.revoked_at is not None,
            "last_seen": stamp(row.last_seen_at),
            "created": stamp(row.created_at),
        }
        for row in active
    ]
    capabilities = build_computer_capabilities(
        computer,
        agents=active,
        ai_agents=ai,
        conn=conn,
        mon=mon,
        applications=applications,
        now=now,
        claude_report=claude_report if computer["name"] == "HOODOO-BASE" else None,
    )
    from app.forge.readiness_layers import build_readiness_layers

    readiness_layers = build_readiness_layers(
        computer["name"],
        conn=conn,
        mon=mon,
        ai_agents=ai,
        capabilities=capabilities,
        claude_report=claude_report if computer["name"] == "HOODOO-BASE" else None,
        operational_mode=operational_mode,
    )
    return {
        "id": computer["name"],
        "name": computer["name"],
        "os": computer["os"],
        "role": computer["role"],
        "registered": agent is not None,
        "agent_id": None if agent is None else agent.agent_id,
        "credentials": credentials,
        "capabilities": capabilities,
        "readiness_layers": readiness_layers,
        "state": conn["state"],
        "connectivity": conn,
        "monitoring": mon,
        "hardware": hw,
        "uptime": {
            "computer_seconds": uptime if conn["state"] in {"online", "restarting"} else None,
            "computer_seconds_last_known": uptime,
            "boot_time": stamp(boot),
            "monitor_seconds": mon["monitor_uptime_seconds"],
            "state": "reported" if uptime is not None else "not_reported",
            "last_restart": {"at": stamp(last_restart.ts_utc), "type": last_restart.event_type, "message": last_restart.message} if last_restart else None,
            "restarts_7d": sum(1 for item in restarts) if (tel is not None or restarts) else None,
            "unexpected_shutdowns_7d": sum(1 for item in restarts if item.event_type == EVENT_UNEXPECTED) if (tel is not None or restarts) else None,
            "previous_shutdown": _text((tel or {}).get("previous_shutdown"), 20) or "not_reported",
        },
        "applications": applications,
        "ai_agents": ai,
        "warnings": {"count": sum(1 for item in warnings if item["scope"] == "current" and item["severity"] != "info"), "info_count": sum(1 for item in warnings if item["severity"] == "info"), "historical_count": sum(1 for item in warnings if item["scope"] == "historical"), "items": warnings},
        "latest_screenshot": shot,
        "screenshot_count": shot_count,
        "notes": notes,
    }


def _registrations(db: Session) -> list[dict[str, Any]]:
    known = {aid for item in COMPUTERS for aid in item["agent_ids"]} | {item["name"] for item in COMPUTERS}
    rows = []
    for agent in db.scalars(select(ForgeAgent).order_by(ForgeAgent.created_at.asc())).all():
        belongs = next((c["name"] for c in COMPUTERS if agent.agent_id in c["agent_ids"] or agent.name.upper() == c["name"]), None)
        note = SUPERSEDED.get(agent.agent_id)
        rows.append({
            "agent_id": agent.agent_id,
            "name": agent.name,
            "status": "revoked" if agent.revoked_at else ("superseded" if note else "active"),
            "computer": belongs or (note or {}).get("computer"),
            "reason": (note or {}).get("reason"),
            "created": stamp(agent.created_at),
            "last_seen": stamp(agent.last_seen_at),
        })
    return rows


def build(db: Session, developers: list[dict] | None = None, assignments: list[dict] | None = None, now: datetime | None = None) -> dict[str, Any]:
    from app.forge.dropbox_heartbeat import claude_progress_report
    from app.forge.operational_mode import snapshot

    moment = now or datetime.now(UTC)
    claude_report = claude_progress_report(db)
    operational_mode = snapshot(db).get("mode") or "STANDBY"
    computers = [
        _computer(
            db,
            item,
            developers or [],
            assignments or [],
            moment,
            claude_report=claude_report,
            operational_mode=operational_mode,
        )
        for item in COMPUTERS
    ]
    states = [item["state"] for item in computers]
    summary = {
        "computers": len(computers),
        **{state: states.count(state) for state in ("online", "offline", "stale", "unregistered", "unverified", "restarting")},
        "warnings": sum(item["warnings"]["count"] for item in computers),
        "stale_assignments": sum(len(agent["stale_assignments"]) for item in computers for agent in item["ai_agents"]),
        "active_ai_assignments": sum(len(agent["open_assignments"]) for item in computers for agent in item["ai_agents"]),
        "with_hardware_telemetry": sum(1 for item in computers if item["hardware"]["state"] in {"reported", "partial"}),
    }
    return {
        "schema_version": SCHEMA,
        "generated_at": stamp(moment),
        "timezone": LOCAL_ZONE,
        "read_only": True,
        "summary": summary,
        "computers": computers,
        "registrations": _registrations(db),
        "expected_agents": [{"agent_id": aid, "computer": c["name"]} for c in COMPUTERS for aid in c["agent_ids"]],
        "definitions": {
            "online": "A heartbeat arrived within the monitor's own limit.",
            "stale": f"No heartbeat beyond the limit but under {OFFLINE_AFTER_S // 60} minutes. Not yet offline.",
            "offline": f"A registered monitor has been silent over {OFFLINE_AFTER_S // 60} minutes.",
            "unregistered": "No monitor agent exists. The computer's state is not known and is not called offline.",
            "unverified": "An agent exists but has never reported.",
            "restarting": "The computer announced a shutdown or restart, or a restart was just detected.",
            "missing_telemetry": "Not reported is never shown as zero.",
        },
    }


def detail(db: Session, name: str, developers: list[dict], assignments: list[dict], *, q: str, event_type: str, page: int, page_size: int, shot_page: int, shot_size: int, now: datetime | None = None) -> dict[str, Any] | None:
    moment = now or datetime.now(UTC)
    computer = next((item for item in COMPUTERS if item["name"] == name.upper()), None)
    if computer is None:
        return None
    view = _computer(db, computer, developers, assignments, moment)
    pks = [row.id for row in _agents_for(db, computer)] + [row.id for row in db.scalars(select(ForgeAgent).where(ForgeAgent.agent_id.in_([k for k, v in SUPERSEDED.items() if v["computer"] == computer["name"]]))).all()]
    page_size = min(max(page_size, 1), EVENT_PAGE_MAX)
    events: dict[str, Any] = {"total": 0, "page": page, "page_size": page_size, "items": []}
    shots: dict[str, Any] = {"total": 0, "page": shot_page, "page_size": shot_size, "items": []}
    if pks:
        filters = [ForgeEvent.agent_pk.in_(pks)]
        if q.strip():
            term = f"%{q.strip()[:80]}%"
            filters.append(or_(ForgeEvent.message.ilike(term), ForgeEvent.event_type.ilike(term), ForgeEvent.source.ilike(term), ForgeEvent.client_id.ilike(term)))
        if event_type.strip():
            filters.append(ForgeEvent.event_type == event_type.strip()[:40])
        total = db.scalar(select(func.count()).select_from(ForgeEvent).where(*filters)) or 0
        rows = db.scalars(select(ForgeEvent).where(*filters).order_by(ForgeEvent.ts_utc.desc().nullslast(), ForgeEvent.received_at.desc()).offset((max(page, 1) - 1) * page_size).limit(page_size)).all()
        events = {
            "total": int(total), "page": max(page, 1), "page_size": page_size,
            "items": [{"id": row.client_id, "type": row.event_type, "source": row.source, "message": row.message, "at": stamp(row.ts_utc or row.received_at), "derived": row.event_type in DERIVED_EVENTS} for row in rows],
        }
        shot_size = min(max(shot_size, 1), 24)
        shot_total = db.scalar(select(func.count()).select_from(ForgeScreenshot).where(ForgeScreenshot.agent_pk.in_(pks))) or 0
        shot_rows = db.scalars(select(ForgeScreenshot).where(ForgeScreenshot.agent_pk.in_(pks)).order_by(ForgeScreenshot.captured_at.desc().nullslast(), ForgeScreenshot.received_at.desc()).offset((max(shot_page, 1) - 1) * shot_size).limit(shot_size)).all()
        shots = {
            "total": int(shot_total), "page": max(shot_page, 1), "page_size": shot_size,
            "items": [{"id": str(row.id), "kind": row.kind, "app": row.app_name, "captured_at": stamp(row.captured_at), "current": (_age(row.captured_at, moment) or 0) < 3600, "url": f"/api/v1/forge/screenshots/{row.id}"} for row in shot_rows],
        }
    view["events"] = events
    view["screenshots"] = shots
    view["event_types"] = sorted({row for row in db.scalars(select(ForgeEvent.event_type).where(ForgeEvent.agent_pk.in_(pks)).distinct()).all()}) if pks else []
    return {"schema_version": SCHEMA, "generated_at": stamp(moment), "timezone": LOCAL_ZONE, "read_only": True, "computer": view}


def compact(report: dict[str, Any]) -> dict[str, Any]:
    """The small form placed in the consolidated Dropbox status document for ChatGPT."""
    return {
        "schema_version": report["schema_version"],
        "generated_at": report["generated_at"],
        "timezone": report["timezone"],
        "summary": report["summary"],
        "computers": [
            {
                "name": item["name"],
                "state": item["state"],
                "reason": item["connectivity"]["reason"],
                "last_heartbeat": item["connectivity"]["last_heartbeat"],
                "monitoring": item["monitoring"]["state"],
                "collector": item["monitoring"]["collector"],
                "cpu_percent": item["hardware"]["cpu"]["percent"],
                "memory_percent": item["hardware"]["memory"]["percent"],
                "hardware": item["hardware"]["state"],
                "uptime_seconds": item["uptime"]["computer_seconds"],
                "last_restart": item["uptime"]["last_restart"],
                "warnings": item["warnings"]["count"],
                "ai_agents": [{"id": a["id"], "presence": a["presence"], "current_assignment": a["current_assignment"], "stale_assignments": a["stale_assignments"]} for a in item["ai_agents"]],
            }
            for item in report["computers"]
        ],
    }
