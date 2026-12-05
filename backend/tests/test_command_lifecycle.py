"""Finished Forge Command assignments leave the queue. These tests do not call a model."""

from datetime import UTC, datetime

from app.forge.command_lifecycle import finished_assignment, without_queued
from app.forge.developer_status import developer_cards
from app.forge.dropbox_schema import validate_message_payload


def test_deterministic_completion_is_not_rewritten_as_queued():
    meta = {
        "stage": "result_published",
        "invocation_id": "",
        "result_published": True,
        "category": "deterministic",
        "exit_code": 0,
    }
    assert finished_assignment(meta) is True
    queues = without_queued({"cursor": ["fc-live-009", "fc-live-010", "fc-next"]}, "fc-live-010")
    assert queues["cursor"] == ["fc-live-009", "fc-next"]


def test_unfinished_assignment_can_still_be_corrected():
    assert finished_assignment({"stage": "queued", "invocation_id": "", "ack_corrected": False}) is False


def test_developer_cards_hide_finished_work_and_keep_claude_offline_without_a_heartbeat():
    now = datetime(2026, 12, 5, 15, 12, tzinfo=UTC)
    cards = developer_cards(
        session={"enable_cursor": True, "enable_claude": True},
        activity={"assignment_id": "fc-live-010", "stage": "completed", "running": False},
        queues={"cursor": ["fc-live-010"], "claude": []},
        tracked={"fc-live-010": {"recipient": "cursor", "result_published": True, "exit_code": 0, "usage": None}},
        cursor_heartbeat={"id": "cursor", "at": "2026-12-05T15:11:50Z", "state": "idle"},
        claude_heartbeat={},
        now=now,
    )
    cursor, claude = cards
    assert cursor["presence"] == "online"
    assert cursor["activity"] == "idle"
    assert cursor["pending"] == []
    assert cursor["start_pause_stop"] == "owner_session"
    assert claude["presence"] == "offline"
    assert claude["usage"] is None


def test_claude_heartbeat_operation_has_no_shell_key():
    message = validate_message_payload(
        {
            "id": "fc-live-011",
            "sender": "chatgpt",
            "recipient": "claude",
            "operation": "heartbeat",
            "text": "Register HOODOO-NORTH and write a heartbeat. Do not call a model.",
        }
    )
    assert message.operation == "heartbeat"
    assert message.recipient == "claude"
