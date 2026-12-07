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
SCHEMA_V2 = "forge.command.assignment.v2"
ACCEPTED_SCHEMAS = frozenset({SCHEMA_NAME, SCHEMA_V2})
PRIORITIES = ("low", "normal", "high", "urgent")
# Declarative constraints a participant must stay inside. They are never executed.
CAPABILITIES = (
    "read_repository",
    "read_dropbox_forge_command",
    "read_website_api",
    "write_forge_command_result",
    "write_scratch_file",
)
ORIGINATOR_RE = re.compile(r"^[a-z0-9][a-z0-9._:@-]{1,63}$")
MAX_LIST_ITEMS = 10
MAX_ITEM_TEXT = 400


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
    structured: tuple[tuple[str, Any], ...] = ()

    def extra(self) -> dict[str, Any]:
        return {key: value for key, value in self.structured}

    def to_public_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "schema": SCHEMA_V2 if self.structured else SCHEMA_NAME,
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
        for key, value in self.structured:
            payload[key] = list(value) if isinstance(value, tuple) else value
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


STRUCTURED_FIELDS = (
    "title",
    "originator",
    "priority",
    "allowed_operations",
    "deliverables",
    "completion_criteria",
    "owner_actions",
    "scope",
)
SCOPE_KINDS = ("scratch", "workstream")
SCRATCH_ROOT = ".forge-scratch"
MAX_SCOPE_PATHS = 5


def _text_list(data: dict[str, Any], key: str) -> tuple[str, ...]:
    raw = data.get(key)
    if raw is None:
        return ()
    if not isinstance(raw, list) or len(raw) > MAX_LIST_ITEMS:
        raise DropboxSchemaError(f"invalid_{key}", f"Field {key} must be a list of at most {MAX_LIST_ITEMS} strings.")
    out = []
    for item in raw:
        if not isinstance(item, str) or not item.strip() or len(item) > MAX_ITEM_TEXT:
            raise DropboxSchemaError(f"invalid_{key}", f"Each {key} entry must be 1 to {MAX_ITEM_TEXT} characters.")
        out.append(item.strip())
    return tuple(out)


def _scope(raw: Any) -> dict[str, Any]:
    """Declared limits of a development assignment. Shape only; authorization decides what is allowed."""
    if not isinstance(raw, dict) or set(raw) - {"kind", "paths"}:
        raise DropboxSchemaError(
            "invalid_scope",
            'Field scope must be an object, for example {"kind": "scratch", "paths": [".forge-scratch/<assignment id>/<file>"]}. '
            "A bare string such as \"scratch\" is not accepted; only kind and paths are allowed keys.",
        )
    kind = raw.get("kind")
    if kind not in SCOPE_KINDS:
        raise DropboxSchemaError("invalid_scope", "scope.kind must be one of: " + ", ".join(SCOPE_KINDS))
    paths = raw.get("paths", [])
    if not isinstance(paths, list) or len(paths) > MAX_SCOPE_PATHS:
        raise DropboxSchemaError("invalid_scope", f"scope.paths must be a list of at most {MAX_SCOPE_PATHS} relative paths.")
    cleaned = []
    for item in paths:
        if not isinstance(item, str) or not item.strip() or len(item) > 200 or "\\" in item or "\x00" in item:
            raise DropboxSchemaError("invalid_scope", "Each scope path must be a short relative POSIX path.")
        text = item.strip()
        parts = text.split("/")
        if text.startswith("/") or ".." in parts or "" in parts[:-1] or text.startswith("~"):
            raise DropboxSchemaError("invalid_scope", "Scope paths must be relative and may not contain .. or start with / or ~.")
        cleaned.append(text)
    if kind == "workstream" and cleaned:
        raise DropboxSchemaError("invalid_scope", "A workstream scope names no paths.")
    if kind == "scratch" and not cleaned:
        raise DropboxSchemaError("invalid_scope", "A scratch scope must name its paths.")
    return {"kind": kind, "paths": cleaned}


def _structured(data: dict[str, Any]) -> tuple[tuple[str, Any], ...]:
    out: list[tuple[str, Any]] = []
    if data.get("scope") is not None:
        out.append(("scope", _scope(data["scope"])))
    title = data.get("title")
    if title is not None:
        if not isinstance(title, str) or not title.strip() or len(title) > 120:
            raise DropboxSchemaError("invalid_title", "Field title must be 1 to 120 characters.")
        out.append(("title", title.strip()))
    originator = data.get("originator")
    if originator is not None:
        if not isinstance(originator, str) or not ORIGINATOR_RE.fullmatch(originator.strip().lower()):
            raise DropboxSchemaError("invalid_originator", "Field originator must be a short lowercase identifier.")
        out.append(("originator", originator.strip().lower()))
    priority = data.get("priority")
    if priority is not None:
        if priority not in PRIORITIES:
            raise DropboxSchemaError("invalid_priority", "Field priority must be one of: " + ", ".join(PRIORITIES))
        out.append(("priority", priority))
    capabilities = _text_list(data, "allowed_operations")
    unknown = [item for item in capabilities if item not in CAPABILITIES]
    if unknown:
        raise DropboxSchemaError(
            "invalid_allowed_operations",
            "Unsupported allowed_operations: " + ", ".join(unknown) + ". Supported: " + ", ".join(CAPABILITIES),
        )
    if capabilities:
        out.append(("allowed_operations", tuple(dict.fromkeys(capabilities))))
    for key in ("deliverables", "completion_criteria", "owner_actions"):
        values = _text_list(data, key)
        if values:
            out.append((key, values))
    return tuple(out)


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

    declared = data.get("schema")
    if declared is not None and declared not in ACCEPTED_SCHEMAS:
        raise DropboxSchemaError("invalid_schema", "Field schema must be " + " or ".join(sorted(ACCEPTED_SCHEMAS)))
    extra = set(data.keys()) - {
        "schema", "id", "sender", "operation", "text", "assignee", "workstream", "recipient", "depends_on",
        *STRUCTURED_FIELDS,
    }
    if extra:
        raise DropboxSchemaError("unknown_fields", f"Unknown fields: {', '.join(sorted(extra))}")
    structured = _structured(data)
    if structured:
        listed = sum(len(item) for key, value in structured if isinstance(value, tuple) for item in value)
        if len(body) + listed + 900 > MAX_TEXT:
            raise DropboxSchemaError("assignment_too_long", "Instructions plus lists must fit in 7,000 characters.")
    if declared == SCHEMA_V2 and "title" not in dict(structured):
        raise DropboxSchemaError("v2_requires_title", "A v2 assignment needs a title.")
    if declared == SCHEMA_V2 and not assignee:
        raise DropboxSchemaError("v2_requires_assignee", "A v2 assignment needs assignee cursor or claude.")

    return ValidatedForgeCommandMessage(
        id=message_id,
        sender=sender.strip().lower(),
        operation=op,
        text=body,
        assignee=assignee,
        workstream=workstream,
        recipient=recipient,
        depends_on=depends_on,
        structured=structured,
    )


def assignment_body(message: ValidatedForgeCommandMessage) -> str:
    return json.dumps(message.to_public_dict(), separators=(",", ":"), sort_keys=True)


def parse_assignment_body(text: str) -> dict[str, Any] | None:
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict) or parsed.get("schema") not in ACCEPTED_SCHEMAS:
        return None
    return parsed


def operation_acquires_workstream_lock(operation: str) -> bool:
    return operation in LOCK_OPERATIONS


def operation_releases_workstream_lock(operation: str) -> bool:
    return operation == "completion"