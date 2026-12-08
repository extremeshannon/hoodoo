"""ChatGPT supervisory check-in (heartbeat) ingest."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

CHECKIN_SCHEMA = "forge.command.supervision_checkin.v1"
HEARTBEAT_SCHEMA = "forge.command.heartbeat.v1"
KEY_RE = re.compile(r"^[A-Za-z0-9._:-]{8,80}$")


class CheckinValidationError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def validate_checkin(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise CheckinValidationError("not_object", "Check-in must be a JSON object.")
    schema = data.get("schema")
    if schema == HEARTBEAT_SCHEMA:
        if data.get("id") != "chatgpt":
            raise CheckinValidationError("invalid_id", "heartbeat id must be chatgpt for supervision check-in")
        at = str(data.get("at") or "").strip()
        if not at:
            raise CheckinValidationError("invalid_at", "at is required")
        return {
            "schema": CHECKIN_SCHEMA,
            "id": str(data.get("checkin_id") or f"chatgpt-checkin-{at[:10]}"),
            "sender": "chatgpt",
            "at": at,
            "note": str(data.get("note") or data.get("state") or "heartbeat")[:2000],
            "status_document_read": bool(data.get("status_document_read", True)),
        }
    if schema != CHECKIN_SCHEMA:
        raise CheckinValidationError("invalid_schema", f"schema must be {CHECKIN_SCHEMA}")
    if data.get("sender") != "chatgpt":
        raise CheckinValidationError("invalid_sender", "sender must be chatgpt")
    cid = str(data.get("id") or "").strip()
    if not KEY_RE.fullmatch(cid):
        raise CheckinValidationError("invalid_id", "id must match assignment key format")
    at = str(data.get("at") or "").strip()
    if not at:
        at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "schema": CHECKIN_SCHEMA,
        "id": cid,
        "sender": "chatgpt",
        "at": at,
        "note": str(data.get("note") or "")[:8000],
        "status_document_read": bool(data.get("status_document_read", True)),
        "roadmap_acknowledged": bool(data.get("roadmap_acknowledged", False)),
    }


def to_heartbeat_record(envelope: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema": HEARTBEAT_SCHEMA,
        "id": "chatgpt",
        "at": envelope["at"],
        "state": "supervising",
        "note": envelope.get("note"),
        "checkin_id": envelope.get("id"),
        "status_document_read": envelope.get("status_document_read"),
    }


def authorize_checkin(*, session: dict[str, Any]) -> tuple[str, str, str]:
    """Read-only supervision check-ins do not dispatch work."""
    if not session.get("enable_chatgpt", True):
        return "reject", "chatgpt_disabled", "ChatGPT is disabled for this session."
    grant = session.get("submission_grant") or {}
    if grant.get("active"):
        ops = grant.get("operations") or []
        if "heartbeat" in ops or "read_only" in ops or "review" in ops:
            return "allow", "granted", "Within submission grant."
    status = str(session.get("display_status") or session.get("mode") or "").upper()
    if status in {"RUNNING", "PAUSED", "STARTING"}:
        return "allow", "supervised_session", "Session running; read-only check-in allowed."
    return "hold", "session_not_supervising", "Start a supervised session or issue a submission grant with heartbeat/read_only."