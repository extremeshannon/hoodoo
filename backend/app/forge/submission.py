"""Authorization and rendering for assignments submitted through the Dropbox Inbox.

Dropbox write access is transport only. An Inbox envelope is registered only while an
owner-issued submission grant is active, and only for the operations and recipients that
grant names. Nothing here executes text from an envelope.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.forge.command_lifecycle import HISTORICAL_ASSIGNMENT_KEYS
from app.forge.dropbox_schema import ValidatedForgeCommandMessage

# Operations an owner may put in a grant. `acceptance` and `scratch_test` run host-side
# profiles and are never grantable to an Inbox submission.
GRANTABLE_OPERATIONS = ("read_only", "question", "review", "blocker", "handoff", "completion", "heartbeat", "assignment")
DEFAULT_GRANT_OPERATIONS = ("read_only", "question", "review", "heartbeat")
GRANTABLE_ASSIGNEES = ("cursor", "claude")
READ_ONLY_OPERATIONS = frozenset({"read_only", "question", "review", "heartbeat", "blocker", "handoff", "completion"})
OPEN_STAGES_DONE = {"result_published", "completed", "failed", "startup_failed", "cancelled", "timed_out"}


def open_count(tracked: dict[str, dict]) -> int:
    return sum(
        1
        for key, meta in tracked.items()
        if key not in HISTORICAL_ASSIGNMENT_KEYS and not meta.get("completed_at") and meta.get("stage") not in OPEN_STAGES_DONE
    )


def authorize(
    message: ValidatedForgeCommandMessage,
    grant: dict[str, Any],
    *,
    open_assignments: int,
    assignee: str,
) -> tuple[str, str, str]:
    """Return (decision, code, detail). Decision is allow, hold, or reject.

    A hold keeps the Inbox file for a later scan (the owner can fix it). A reject is final.
    """
    if not grant.get("active"):
        state = grant.get("state") or "none"
        return "hold", "submission_grant_required", f"No active owner submission grant (state: {state})."
    if message.operation not in (grant.get("operations") or []):
        return "reject", "operation_not_granted", f"Operation {message.operation} is outside the owner grant."
    if assignee not in (grant.get("assignees") or []):
        return "reject", "assignee_not_granted", f"Assignee {assignee} is outside the owner grant."
    extra = message.extra()
    capabilities = set(extra.get("allowed_operations") or ())
    if message.operation in READ_ONLY_OPERATIONS and "write_scratch_file" in capabilities:
        return "reject", "capability_not_permitted", "write_scratch_file is not allowed for a read-only operation."
    limit = int(grant.get("max_open") or 1)
    if open_assignments >= limit:
        return "hold", "max_open_reached", f"The grant allows {limit} open assignment(s)."
    return "allow", "granted", "Within the owner grant."


CLAUDE_REPLY = (
    "Reply with the existing Forge Command files: Acknowledged/{id}-ack.json (stage acknowledged, running, waiting, "
    "completed or failed), then Results/{id}.json (forge.command.result.v1, participant claude) or "
    "Errors/{id}.json (forge.command.error.v1). Keep Queues/claude/heartbeat.json current."
)


def render_instructions(message: ValidatedForgeCommandMessage, *, claude: bool = False) -> str:
    """Plain-text instructions handed to a participant. Constraints are stated, never executed.

    A legacy envelope without structured fields keeps its original text unchanged.
    """
    if not message.structured:
        return message.text
    extra = message.extra()
    lines = []
    if extra.get("title"):
        lines.append(f"Assignment: {extra['title']}")
    lines.append(f"Id: {message.id}. Operation: {message.operation}. Priority: {extra.get('priority', 'normal')}.")
    lines.append("")
    lines.append(message.text.strip())
    for heading, key in (
        ("Required deliverables", "deliverables"),
        ("Completion criteria", "completion_criteria"),
        ("Permitted capabilities (stay inside these)", "allowed_operations"),
    ):
        values = extra.get(key) or ()
        if values:
            lines.append("")
            lines.append(f"{heading}:")
            lines.extend(f"- {item}" for item in values)
    lines.append("")
    lines.append("Do not run shell commands that this assignment did not name. Report blockers and any decision Shannon must make instead of guessing.")
    if claude:
        lines.append(CLAUDE_REPLY.format(id=message.id))
    return "\n".join(lines)


def note_event(meta: dict[str, Any], stage: str, detail: str = "", *, now: datetime | None = None) -> None:
    """Append a progress event once per distinct (stage, detail). History is capped."""
    events = meta.setdefault("events", [])
    if events and events[-1].get("stage") == stage and events[-1].get("detail") == detail:
        return
    at = (now or datetime.now(UTC)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    events.append({"at": at, "stage": stage, "detail": detail[:300]})
    del events[:-30]
