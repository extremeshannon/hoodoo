"""Extensible per-computer capability reporting (verified vs inferred vs unknown)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from app.forge.models import ForgeAgent

STALE_AFTER = timedelta(hours=4)
CAPABILITY_IDS = (
    "computer_connectivity",
    "agent_connectivity",
    "agent_session_identity",
    "assigned_workstation",
    "local_shell",
    "github",
    "dropbox",
    "clo3d",
    "clo3d_bridge",
    "illustrator",
    "photoshop",
    "indesign",
    "cursor_cli",
    "current_ai_model",
    "active_assignment",
    "last_checkpoint",
    "blocking_conditions",
)


def _cap(
    capability_id: str,
    state: str,
    *,
    detail: str = "",
    verified_at: str | None = None,
    source: str = "not_reported",
    evidence: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "id": capability_id,
        "state": state,
        "detail": detail,
        "verified_at": verified_at,
        "source": source,
        "evidence": evidence or {},
    }


def _conn_state(state: str) -> str:
    if state in {"online", "restarting"}:
        return "verified"
    if state in {"stale", "offline"}:
        return "unavailable"
    if state == "unverified":
        return "unknown"
    return "unavailable"


def build_computer_capabilities(
    computer: dict[str, Any],
    *,
    agents: list[ForgeAgent],
    ai_agents: list[dict[str, Any]],
    conn: dict[str, Any],
    mon: dict[str, Any],
    applications: dict[str, Any],
    now: datetime,
    claude_report: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    caps: list[dict[str, Any]] = []
    conn_state = conn.get("state") or "unregistered"
    hb = conn.get("last_heartbeat", {}).get("utc")
    caps.append(
        _cap(
            "computer_connectivity",
            _conn_state(conn_state),
            detail=conn.get("reason") or "",
            verified_at=hb if conn_state in {"online", "restarting"} else None,
            source="forge_monitor_heartbeat",
        )
    )
    mon_state = mon.get("state") or "not_installed"
    agent_cap = "verified" if mon_state == "healthy" else ("unavailable" if mon_state in {"silent", "not_installed"} else "stale" if mon_state == "degraded" else "unknown")
    caps.append(_cap("agent_connectivity", agent_cap, detail=mon.get("reason") or "", source="forge_monitor"))
    creds = []
    for agent in agents:
        if agent.revoked_at:
            continue
        creds.append({"agent_id": agent.agent_id, "name": agent.name, "last_seen": agent.last_seen_at.isoformat().replace("+00:00", "Z") if agent.last_seen_at else None})
    caps.append(
        _cap(
            "agent_session_identity",
            "verified" if creds else "unknown",
            detail=f"{len(creds)} active credential(s) on {computer['name']}",
            source="forge_agents",
            evidence={"credentials": creds},
        )
    )
    caps.append(_cap("assigned_workstation", "verified", detail=computer["name"], source="infrastructure_registry"))
    shell_state, shell_detail = "unknown", "Not probed remotely; report via workstation agent when available."
    if claude_report and computer["name"] == "HOODOO-BASE" and claude_report.get("computer") == "HOODOO-BASE":
        if any("shell" in str(b).lower() for b in (claude_report.get("blockers") or [])):
            shell_state, shell_detail = "unavailable", "Claude reports local shell unavailable in the current session."
        else:
            shell_state, shell_detail = "available", "Claude progress does not list shell as a blocker."
    caps.append(_cap("local_shell", shell_state, detail=shell_detail, source="claude_progress" if claude_report else "not_reported"))
    for cid in ("github", "dropbox", "clo3d_bridge"):
        caps.append(_cap(cid, "unknown", detail="Awaiting explicit capability probe from manufacturing environment.", source="not_reported"))
    apps = {item.get("name", "").lower(): item for item in (applications.get("items") or []) if isinstance(item, dict)}
    claude_app = (claude_report or {}).get("application", "").lower() if claude_report and computer["name"] == "HOODOO-BASE" else ""
    for cid, needle in (
        ("clo3d", "clo"),
        ("illustrator", "illustrator"),
        ("photoshop", "photoshop"),
        ("indesign", "indesign"),
    ):
        hit = next((apps[k] for k in apps if needle in k), None)
        if computer["name"] == "HOODOO-NORTH" and cid in {"clo3d", "illustrator", "photoshop", "indesign"}:
            caps.append(_cap(cid, "unknown", detail="Use NORTH monitor telemetry only; never inherited from BASE.", source="workstation_scope"))
            continue
        base_hit = computer["name"] == "HOODOO-BASE" and (needle in claude_app or (cid == "clo3d" and "clo3d" in claude_app))
        if base_hit:
            caps.append(_cap(cid, "available", detail="Reported in Claude BASE progress.", source="claude_progress"))
        elif hit:
            running = (hit.get("state") or "").lower() == "running"
            caps.append(_cap(cid, "verified" if running else "unavailable", detail=hit.get("state") or "", source=hit.get("source") or "monitor"))
        else:
            caps.append(_cap(cid, "unknown", detail="No application record from monitor telemetry.", source="not_reported"))
    cursor_card = next((a for a in ai_agents if a.get("id") == "cursor"), None)
    if cursor_card and cursor_card.get("presence") == "online":
        caps.append(_cap("cursor_cli", "stale", detail="Forge Command reports Cursor presence; CLI availability is not verified.", source="forge_command_heartbeat"))
    else:
        caps.append(_cap("cursor_cli", "unknown", detail="No recent Cursor Forge Command heartbeat.", source="forge_command"))
    model = (cursor_card or {}).get("activity") or (cursor_card or {}).get("current_assignment")
    caps.append(_cap("current_ai_model", "unknown", detail="Model identity is not reported by connectors yet.", source="not_reported"))
    open_keys = (cursor_card or {}).get("open_assignments") or []
    caps.append(
        _cap(
            "active_assignment",
            "verified" if open_keys else "unavailable",
            detail=", ".join(open_keys) if open_keys else "No open assignment",
            source="forge_command",
        )
    )
    caps.append(_cap("last_checkpoint", "unknown", detail="Checkpoint reporting will be supplied by manufacturing agents.", source="not_reported"))
    blockers = []
    if mon_state == "degraded" and mon.get("upload_error"):
        blockers.append(mon["upload_error"])
    for agent in ai_agents:
        blockers.extend(agent.get("stale_assignments") or [])
    caps.append(
        _cap(
            "blocking_conditions",
            "verified" if blockers else "unavailable",
            detail="; ".join(blockers[:5]) if blockers else "None reported",
            source="monitoring_and_assignments",
        )
    )
    return caps