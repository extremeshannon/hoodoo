"""Forge Command Dropbox envelope validation. Transport-only; no executable fields."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

FORBIDDEN_KEYS = frozenset({"command", "shell", "cmd", "script", "argv", "exec"})
ALLOWED_SENDERS = frozenset({"chatgpt", "cursor", "claude"})
ALLOWED_OPERATIONS = frozenset(
    {
        "read_only",
        "assignment",
        "question",
        "blocker",
        "review",
        "handoff",
        "completion",
        "acceptance",
        "scratch_test",
        "heartbeat",
    }
)
LOCK_OPERATIONS = frozenset({"assignment", "question", "blocker", "review", "handoff", "acceptance"})
ALLOWED_ASSIGNEES = frozenset({"cursor", "claude"})
ALLOWED_RECIPIENTS = frozenset({"chatgpt", "cursor", "claude"})
KEY_RE = re.compile(r"^[A-Za-z0-9._:-]{8,80}$")
WORKSTREAM_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
MAX_TEXT = 8000
SCHEMA_NAME = "forge.command.dropbox.v1"


class DropboxSchemaError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class ValidatedForgeCommandMessage:
    id: str
    sender: str
    operation: str
    text: str
    assignee: str | None
    workstream: str | None
    recipient: str | None = None
    depends_on: tuple[str, ...] = ()

    def to_public_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "schema": SCHEMA_NAME,
            "id": self.id,
            "sender": self.sender,
            "operation": self.operation,
            "text": self.text,
        }
        if self.assignee:
            payload["assignee"] = self.assignee
        if self.recipient:
            payload["recipient"] = self.recipient
        if self.workstream:
            payload["workstream"] = self.workstream
        if self.depends_on:
            payload["depends_on"] = list(self.depends_on)
        return payload


def forbidden_keys_present(value: Any, *, _path: str = "") -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            lowered = str(key).lower()
            here = f"{_path}.{key}" if _path else str(key)
            if lowered in FORBIDDEN_KEYS:
                found.append(here)
            found.extend(forbidden_keys_present(child, _path=here))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            found.extend(forbidden_keys_present(child, _path=f"{_path}[{index}]"))
    return found


def validate_message_payload(data: Any) -> ValidatedForgeCommandMessage:
    if not isinstance(data, dict):
        raise DropboxSchemaError("not_object", "Assignment must be a JSON object.")

    blocked = forbidden_keys_present(data)
    if blocked:
        raise DropboxSchemaError("forbidden_keys", f"Forbidden keys: {', '.join(blocked)}")

    raw_id = data.get("id")
    if not isinstance(raw_id, str) or not KEY_RE.fullmatch(raw_id.strip()):
        raise DropboxSchemaError("invalid_id", "Field id must be 8–80 letters, numbers, or . _ : -")
    message_id = raw_id.strip()

    sender = data.get("sender")
    if not isinstance(sender, str) or sender.strip().lower() not in ALLOWED_SENDERS:
        raise DropboxSchemaError("invalid_sender", "Field sender must be chatgpt, cursor, or claude.")

    operation = data.get("operation")
    if not isinstance(operation, str) or operation.strip() not in ALLOWED_OPERATIONS:
        raise DropboxSchemaError(
            "invalid_operation",
            "Field operation must be one of: " + ", ".join(sorted(ALLOWED_OPERATIONS)),
        )
    op = operation.strip()

    text = data.get("text")
    if not isinstance(text, str) or not text.strip():
        raise DropboxSchemaError("invalid_text", "Field text must be a non-empty string.")
    if len(text) > MAX_TEXT:
        raise DropboxSchemaError("text_too_long", f"Field text must be at most {MAX_TEXT} characters.")
    body = text

    assignee: str | None = None
    if "assignee" in data and data["assignee"] is not None:
        raw_assignee = data["assignee"]
        if not isinstance(raw_assignee, str) or raw_assignee.strip().lower() not in ALLOWED_ASSIGNEES:
            raise DropboxSchemaError("invalid_assignee", "Field assignee must be cursor or claude.")
        assignee = raw_assignee.strip().lower()

    workstream: str | None = None
    if "workstream" in data and data["workstream"] is not None:
        raw_workstream = data["workstream"]
        if not isinstance(raw_workstream, str) or not WORKSTREAM_RE.fullmatch(raw_workstream.strip()):
            raise DropboxSchemaError("invalid_workstream", "Field workstream has an invalid format.")
        workstream = raw_workstream.strip()

    if op == "completion" and not workstream:
        raise DropboxSchemaError("completion_requires_workstream", "completion messages require workstream.")

    recipient: str | None = None
    if "recipient" in data and data["recipient"] is not None:
        raw_recipient = data["recipient"]
        if not isinstance(raw_recipient, str) or raw_recipient.strip().lower() not in ALLOWED_RECIPIENTS:
            raise DropboxSchemaError("invalid_recipient", "Field recipient must be chatgpt, cursor, or claude.")
        recipient = raw_recipient.strip().lower()
    if assignee and recipient and assignee != recipient:
        raise DropboxSchemaError("recipient_mismatch", "Field recipient must match assignee.")
    if recipient is None:
        recipient = assignee

    depends_on: tuple[str, ...] = ()
    if "depends_on" in data and data["depends_on"] is not None:
        raw_depends = data["depends_on"]
        if not isinstance(raw_depends, list) or len(raw_depends) > 8:
            raise DropboxSchemaError("invalid_depends_on", "Field depends_on must be a list of up to 8 ids.")
        cleaned = []
        for item in raw_depends:
            if not isinstance(item, str) or not KEY_RE.fullmatch(item.strip()):
                raise DropboxSchemaError("invalid_depends_on", "Each depends_on id must match the assignment id format.")
            cleaned.append(item.strip())
        depends_on = tuple(cleaned)

    if op == "handoff" and not recipient:
        raise DropboxSchemaError("handoff_requires_recipient", "handoff messages require recipient.")

    extra = set(data.keys()) - {"id", "sender", "operation", "text", "assignee", "workstream", "recipient", "depends_on"}
    if extra:
        raise DropboxSchemaError("unknown_fields", f"Unknown fields: {', '.join(sorted(extra))}")

    return ValidatedForgeCommandMessage(
        id=message_id,
        sender=sender.strip().lower(),
        operation=op,
        text=body,
        assignee=assignee,
        workstream=workstream,
        recipient=recipient,
        depends_on=depends_on,
    )


def assignment_body(message: ValidatedForgeCommandMessage) -> str:
    return json.dumps(message.to_public_dict(), separators=(",", ":"), sort_keys=True)


def parse_assignment_body(text: str) -> dict[str, Any] | None:
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict) or parsed.get("schema") != SCHEMA_NAME:
        return None
    return parsed


def operation_acquires_workstream_lock(operation: str) -> bool:
    return operation in LOCK_OPERATIONS


def operation_releases_workstream_lock(operation: str) -> bool:
    return operation == "completion"