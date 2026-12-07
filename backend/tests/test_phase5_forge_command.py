"""Phase 5 Forge Command: readiness layers, lifecycle, queue."""

from app.forge.assignment_lifecycle import can_transition
from app.forge.readiness_layers import build_readiness_layers


def test_north_connectors_not_from_base_claude():
    claude = {"computer": "HOODOO-BASE", "application": "clo3d", "development_stage": "clo3d grading"}
    layers = build_readiness_layers(
        "HOODOO-NORTH",
        conn={"state": "online"},
        mon={},
        ai_agents=[],
        capabilities=[],
        claude_report=claude,
        operational_mode="STANDBY",
    )
    assert "never inherited from BASE" in layers["connector_availability"]["detail"]


def test_base_claude_scoped_connectors():
    claude = {"computer": "HOODOO-BASE", "application": "clo3d", "development_stage": "pattern"}
    layers = build_readiness_layers(
        "HOODOO-BASE",
        conn={"state": "online"},
        mon={},
        ai_agents=[{"id": "claude", "presence": "online"}],
        capabilities=[],
        claude_report=claude,
        operational_mode="STANDBY",
    )
    assert layers["connector_availability"]["state"] in {"available", "degraded"}
    assert layers["assignment_execution_readiness"]["state"] == "blocked"


def test_lifecycle_transition_guard():
    assert can_transition("QUEUED", "AUTHORIZED")
    assert not can_transition("QUEUED", "COMPLETED")