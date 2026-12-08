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
    assert can_transition("AWAITING_REVIEW", "ACCEPTED")
    assert can_transition("ACCEPTED", "COMPLETED")


def test_ai_budget_reporting_states():
    from app.forge.ai_budget import snapshot
    from unittest.mock import MagicMock

    db = MagicMock()
    db.scalars.return_value.all.return_value = []
    data = snapshot(db)
    assert data["reporting"]["state"] == "unavailable"
    assert data["spent_usd"] == "0.00"


def test_queue_counts_detail_separates_historical():
    from app.forge.development_queue import queue_snapshot
    from unittest.mock import MagicMock

    class Row:
        def __init__(self, key, historical=False, status="open", life="QUEUED"):
            self.key = key
            self.assignment = "{}"
            self.result = None
            self.status = status
            self.assignment_sha256 = "a" * 64
            self.created_at = None
            self.updated_at = None
            self.lifecycle_state = life
            self.queue_category = "documentation"
            self.priority = 50
            self.workstation = None
            self.agent_target = None
            self.lifecycle_meta = {}

    db = MagicMock()
    hist_key = "fc-auto-002"
    from app.forge.command_lifecycle import HISTORICAL_ASSIGNMENT_KEYS

    assert hist_key in HISTORICAL_ASSIGNMENT_KEYS
    db.scalars.return_value.all.return_value = [Row(hist_key), Row("fc-new", life="QUEUED")]
    snap = queue_snapshot(db)
    assert snap["counts_detail"]["open_historical"] >= 0
    assert "queued_executable" in snap["counts_detail"]