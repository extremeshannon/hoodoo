"""Separate readiness layers: computer, agent, connector, execution (Phase 5)."""

from __future__ import annotations

from typing import Any

CLAUDE_PROGRESS_SCHEMA = "hoodoo-forge.claude-progress.v1"


def _layer(state: str, detail: str = "", source: str = "not_reported", evidence: dict | None = None) -> dict[str, Any]:
    return {"state": state, "detail": detail, "source": source, "evidence": evidence or {}}


def build_readiness_layers(
    computer_name: str,
    *,
    conn: dict[str, Any],
    mon: dict[str, Any],
    ai_agents: list[dict[str, Any]],
    capabilities: list[dict[str, Any]],
    claude_report: dict[str, Any] | None,
    operational_mode: str,
) -> dict[str, Any]:
    conn_state = conn.get("state") or "unregistered"
    comp = "verified" if conn_state in {"online", "restarting"} else ("unavailable" if conn_state == "offline" else "stale" if conn_state == "stale" else "unknown")
    computer_layer = _layer(comp, conn.get("reason") or "", "forge_monitor_heartbeat")

    agent_layer = _layer("unknown", "No AI agent heartbeat for this workstation.", "not_reported")
    for card in ai_agents:
        if card.get("id") == "claude" and computer_name == "HOODOO-BASE":
            pres = card.get("presence") or "not_reported"
            agent_layer = _layer(
                "verified" if pres == "online" else ("stale" if pres == "scheduled_checkins" else "unavailable" if pres == "offline" else "unknown"),
                f"Claude Forge Command presence: {pres}",
                "dropbox_heartbeat",
                {"workstation": card.get("workstation"), "last_heartbeat": card.get("last_heartbeat")},
            )
        elif card.get("id") == "cursor" and computer_name in {"HOODOO-FORGE", "HOODOO-LAPTOP"}:
            pres = card.get("presence") or "not_reported"
            agent_layer = _layer(
                "verified" if pres == "online" else "unknown",
                f"Cursor Forge Command presence: {pres}",
                "forge_command",
            )

    connector_layer = _layer("unknown", "Connectors not reported for this workstation.", "not_reported")
    if computer_name == "HOODOO-BASE" and claude_report:
        if (claude_report.get("computer") or "").upper() != "HOODOO-BASE":
            connector_layer = _layer("unavailable", "Claude progress report is not scoped to HOODOO-BASE; ignored.", "claude_progress_mismatch")
        else:
            stage = claude_report.get("development_stage") or claude_report.get("activity") or ""
            blockers = claude_report.get("blockers") or []
            app = (claude_report.get("application") or "").lower()
            states = {}
            for key in ("clo3d", "illustrator", "photoshop", "indesign"):
                if key in app:
                    states[key] = "available"
            if "clo3d" in stage.lower() or "clo3d" in app:
                states["clo3d"] = "available"
            if blockers:
                connector_layer = _layer("degraded", "; ".join(str(b)[:120] for b in blockers[:3]), "claude_progress", {"connectors": states})
            elif states:
                connector_layer = _layer("available", f"Claude reports manufacturing activity ({stage or 'active'})", "claude_progress", {"connectors": states})
            else:
                connector_layer = _layer("available", "Claude manufacturing environment reported on BASE.", "claude_progress", {"connectors": states})
    elif computer_name == "HOODOO-NORTH":
        connector_layer = _layer("unknown", "NORTH connectors are local to NORTH; never inherited from BASE Claude reports.", "workstation_scope")

    exec_state = "blocked" if operational_mode != "ACTIVE" else "unknown"
    exec_detail = f"Operational mode {operational_mode}." if operational_mode != "ACTIVE" else "Assignment dispatch not evaluated on this host."
    if operational_mode == "ACTIVE":
        shell = next((c for c in capabilities if c.get("id") == "local_shell"), None)
        if computer_name == "HOODOO-BASE" and claude_report and claude_report.get("computer") == "HOODOO-BASE":
            if any("shell" in str(b).lower() for b in (claude_report.get("blockers") or [])):
                exec_state, exec_detail = "blocked", "Claude reports local shell unavailable."
            else:
                exec_state, exec_detail = "available", "Claude reports manufacturing work in progress."
        elif shell and shell.get("state") == "verified":
            exec_state, exec_detail = "available", shell.get("detail") or ""
    execution_layer = _layer(exec_state, exec_detail, "operational_mode_and_agents")

    return {
        "schema": "forge.readiness_layers.v1",
        "computer_connectivity": computer_layer,
        "agent_availability": agent_layer,
        "connector_availability": connector_layer,
        "assignment_execution_readiness": execution_layer,
    }