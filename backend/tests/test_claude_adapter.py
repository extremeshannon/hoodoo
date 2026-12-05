"""Offline Claude adapter. These tests do not install or call Claude Code."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "forge-command-bridge"))

from forge_claude_adapter import (
    claude_command_argv,
    model_execution_allowed,
    poll_once,
    write_registration,
)


def test_registration_and_heartbeat_do_not_request_a_model(tmp_path: Path):
    assignment = {
        "id": "fc-live-011",
        "sender": "chatgpt",
        "recipient": "claude",
        "operation": "heartbeat",
        "text": "Register HOODOO-NORTH and write a heartbeat. Do not call a model.",
    }
    queue = tmp_path / "queue"
    queue.mkdir()
    (queue / "fc-live-011.json").write_text(json.dumps(assignment), encoding="utf-8")
    first = poll_once(tmp_path, now="2026-12-05T15:30:00Z")
    assert first == [{"id": "fc-live-011", "stage": "completed", "reason": "heartbeat", "model": "not_called"}]
    heartbeat = json.loads((tmp_path / "heartbeat.json").read_text(encoding="utf-8"))
    assert heartbeat["agent"] == "forge-agent-51982cd23578"
    assert heartbeat["workstation"] == "HOODOO-NORTH"
    assert heartbeat["model"] == "not_called"
    result = json.loads((tmp_path / "results" / "fc-live-011.json").read_text(encoding="utf-8"))
    assert result["usage"] is None
    assert "FORGE-LIVE-011-OK" in result["result"]
    second = poll_once(tmp_path, now="2026-12-05T15:31:00Z")
    assert second == [{"id": "fc-live-011", "stage": "duplicate", "reason": "duplicate_execution", "model": "not_called"}]


def test_model_assignment_stays_held_while_execution_is_stopped(tmp_path: Path):
    assert model_execution_allowed({}) is False
    assert model_execution_allowed({"model_execution": True, "session": "stopped"}) is False
    assignment = {
        "id": "fc-live-012",
        "sender": "chatgpt",
        "recipient": "claude",
        "operation": "read_only",
        "text": "Read the contract.",
    }
    queue = tmp_path / "queue"
    queue.mkdir()
    (queue / "fc-live-012.json").write_text(json.dumps(assignment), encoding="utf-8")
    outcome = poll_once(tmp_path, now="2026-12-05T15:32:00Z")
    assert outcome[0]["stage"] == "held"
    assert outcome[0]["reason"] == "model_execution_stopped"
    argv = claude_command_argv("claude", "read only", str(tmp_path))
    assert "--bare" not in argv
    assert "bypassPermissions" not in argv
    assert argv[argv.index("--permission-mode") + 1] == "dontAsk"
    assert argv[argv.index("--tools") + 1] == "Read"
    assert "Bash" in argv
    registration = write_registration(tmp_path, "2026-12-05T15:32:00Z")
    assert registration["model"] == "not_called"
