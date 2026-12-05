"""Unit tests for Forge Command Dropbox schema validation."""

from __future__ import annotations

import json

import pytest

from app.forge.dropbox_schema import (
    DropboxSchemaError,
    assignment_body,
    forbidden_keys_present,
    validate_message_payload,
)


def _valid(**overrides):
    base = {
        "id": "fc-readonly-001",
        "sender": "chatgpt",
        "operation": "read_only",
        "text": "List open Forge Command assignments.",
    }
    base.update(overrides)
    return base


def test_acceptance_and_scratch_operations_are_valid():
    acceptance = validate_message_payload(_valid(id="fc-live-007", operation="acceptance", text="Prepare the scratch module."))
    scratch = validate_message_payload(_valid(id="fc-scratch-007", operation="scratch_test", text="Run the approved scratch tests."))
    assert acceptance.operation == "acceptance"
    assert scratch.operation == "scratch_test"


def test_valid_read_only_payload():
    msg = validate_message_payload(_valid())
    assert msg.id == "fc-readonly-001"
    assert msg.operation == "read_only"
    assert "schema" in json.loads(assignment_body(msg))


def test_rejects_forbidden_nested_key():
    payload = _valid(metadata={"command": "rm -rf /"})
    with pytest.raises(DropboxSchemaError) as exc:
        validate_message_payload(payload)
    assert exc.value.code == "forbidden_keys"
    assert forbidden_keys_present(payload) == ["metadata.command"]


def test_rejects_shell_top_level():
    with pytest.raises(DropboxSchemaError) as exc:
        validate_message_payload(_valid(shell="echo hi"))
    assert exc.value.code == "forbidden_keys"


def test_rejects_unknown_sender():
    with pytest.raises(DropboxSchemaError) as exc:
        validate_message_payload(_valid(sender="stranger"))
    assert exc.value.code == "invalid_sender"


def test_claude_can_send_a_handoff_to_cursor():
    msg = validate_message_payload(
        _valid(
            id="fc-handoff-claude1",
            sender="claude",
            operation="handoff",
            recipient="cursor",
            text="Website change is ready for review.",
            depends_on=["fc-readonly-001"],
        )
    )
    assert msg.sender == "claude"
    assert msg.recipient == "cursor"
    assert msg.depends_on == ("fc-readonly-001",)


def test_accepts_assignment_with_assignee_and_workstream():
    msg = validate_message_payload(
        _valid(
            id="fc-assign-vault-01",
            operation="assignment",
            assignee="cursor",
            workstream="vault",
            text="Review vault indexing notes.",
        )
    )
    assert msg.assignee == "cursor"
    assert msg.workstream == "vault"


def test_message_types_question_blocker_review():
    for operation in ("question", "blocker", "review"):
        msg = validate_message_payload(
            _valid(id=f"fc-{operation}-msg-01", operation=operation, text="Need context.")
        )
        assert msg.operation == operation


def test_completion_requires_workstream():
    with pytest.raises(DropboxSchemaError) as exc:
        validate_message_payload(_valid(id="fc-done-no-ws-1", operation="completion", text="done"))
    assert exc.value.code == "completion_requires_workstream"


def test_rejects_short_id():
    with pytest.raises(DropboxSchemaError) as exc:
        validate_message_payload(_valid(id="short"))
    assert exc.value.code == "invalid_id"


def test_rejects_unknown_top_level_field():
    with pytest.raises(DropboxSchemaError) as exc:
        validate_message_payload(_valid(extra_field=True))
    assert exc.value.code == "unknown_fields"