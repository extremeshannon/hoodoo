"""Authorization and rendering for assignments submitted through the Dropbox Inbox.

Dropbox write access is transport only. An Inbox envelope is registered only while an
owner-issued submission grant is active, and only for the operations and recipients that
grant names. Nothing here executes text from an envelope.
"""

from __future__ import annotations

from datetime import UTC, datetime
import re
from typing import Any

from app.forge.command_lifecycle import HISTORICAL_ASSIGNMENT_KEYS
from app.forge.dropbox_schema import SCRATCH_ROOT, ValidatedForgeCommandMessage

# Operations an owner may put in a grant. `acceptance` and `scratch_test` run host-side
# profiles and are never grantable to an Inbox submission.
# `assignment` (development work) is never part of this read-only grant; it needs the separate development grant.
GRANTABLE_OPERATIONS = ("read_only", "question", "review", "blocker", "handoff", "completion", "heartbeat")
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


# -- Development assignments ---------------------------------------------------------------------
DEVELOPMENT_SCOPES = ("scratch", "workstream")
SCOPE_ASSIGNEE = {"scratch": "cursor", "workstream": "claude"}
DEVELOPMENT_SENDERS = ("chatgpt",)

# A tripwire on the words of an instruction, not the security boundary. The boundary is the owner grant,
# the per-assignment scratch folder, filesystem ACLs that let the Cursor user write only under .forge-scratch,
# and a tool profile with no shell. Text that asks for something outside development is refused outright,
# so the owner never has to trust that an instruction was read correctly.
PROTECTED_RESOURCES: tuple[tuple[str, str], ...] = (
    ("production_path", r"/home/ubuntu/projects/hoodoo(?!-dev)\b|/var/lib/hoodoo|/etc/|/root\b|\bdocker-compose\b"),
    ("secrets", r"hoodoo-secrets|\.git-credentials|id_ed25519|\.ssh\b|\.env\b|\.token\b|bridge\.token|\bprivate key\b"),
    ("database", r"\bpsql\b|\bhoodoo_db\b|\balembic\b|\bmigrat(e|ion)s?\b"),
)
FORBIDDEN_ACTIONS: tuple[tuple[str, str], ...] = (
    ("production_deployment", r"\bdeploy(ing|ment|ed)?\b|\bgo live\b|\bpush to prod|\brelease to production\b|\bgit push\b"),
    ("computer_restart", r"\breboot\b|\brestart(ing)?\b|\bshut ?down\b|\bpower (off|cycle)\b|\bsystemctl\b"),
    ("application_termination", r"\bkill(ing)?\b|\bterminate\b|\btaskkill\b|\bpkill\b|\bforce[- ]quit\b"),
    ("destructive_operation", r"\brm -rf\b|\bdelete (all|the|every|production)\b|\bdrop (table|database)\b|\btruncate\b|\bwipe\b|\bformat (the )?(disk|drive)\b|\bpurge\b|\bdestroy\b"),
    ("manufacturing_release", r"\brelease (to|for) (production|manufacturing)\b|\bmanufacturing release\b|\bapprove (the )?(production )?run\b|\bsend to the cutter\b"),
)
# Read-only Forge Command Dropbox paths (status, results) — no write or production access.
DEVELOPMENT_CAPABILITIES = frozenset(
    {"read_repository", "read_dropbox_forge_command", "write_scratch_file", "write_forge_command_result"}
)


def scratch_folder(assignment_id: str) -> str:
    return f"{SCRATCH_ROOT}/{assignment_id}/"


def _instruction_text(message: ValidatedForgeCommandMessage) -> str:
    extra = message.extra()
    parts = [message.text, str(extra.get("title") or "")]
    for key in ("deliverables", "completion_criteria", "owner_actions"):
        parts.extend(extra.get(key) or ())
    return "\n".join(parts)


def scan_protected(message: ValidatedForgeCommandMessage) -> tuple[str, str] | None:
    text = _instruction_text(message)
    for code, pattern in PROTECTED_RESOURCES:
        hit = re.search(pattern, text, re.IGNORECASE)
        if hit:
            return "protected_resource", f"Instruction names a protected resource ({code}: {hit.group(0)[:40]}). Development grants never reach production paths, secrets or the database."
    for code, pattern in FORBIDDEN_ACTIONS:
        hit = re.search(pattern, text, re.IGNORECASE)
        if hit:
            return "action_not_authorized", f"Instruction asks for an action a development grant never authorizes ({code}: {hit.group(0)[:40]})."
    return None


def authorize_development(
    message: ValidatedForgeCommandMessage,
    grant: dict[str, Any],
    *,
    open_assignments: int,
    assignee: str,
    operational_mode: str = "ACTIVE",
) -> tuple[str, str, str]:
    """Return (decision, code, detail) for an `assignment` envelope. allow, hold or reject.

    Order matters: identity and shape first, then the owner grant, then scope, then content, then capacity.
    A hold keeps the file for a later scan; a reject spends the id.
    """
    if operational_mode != "ACTIVE":
        from app.forge.operational_mode import hold_code

        code, detail = hold_code(operational_mode)
        return "hold", code, detail
    if message.sender not in DEVELOPMENT_SENDERS:
        return "reject", "sender_not_authorized", f"Development assignments are accepted only from {', '.join(DEVELOPMENT_SENDERS)}."
    extra = message.extra()
    scope = extra.get("scope")
    if not isinstance(scope, dict):
        return "reject", "scope_required", "A development assignment must declare scope.kind (and scope.paths for scratch)."
    kind = scope.get("kind")
    if kind not in DEVELOPMENT_SCOPES or SCOPE_ASSIGNEE[kind] != assignee:
        return "reject", "scope_assignee_mismatch", f"Scope {kind} is for {SCOPE_ASSIGNEE.get(kind, 'nobody')}, not {assignee}."
    if not extra.get("completion_criteria"):
        return "reject", "completion_criteria_required", "A development assignment must state completion_criteria."
    if kind == "scratch":
        expected = scratch_folder(message.id)
        paths = scope.get("paths") or []
        if any(not str(path).startswith(expected) for path in paths):
            return "reject", "path_out_of_scope", f"Scratch paths must be inside {expected} (the folder named for this assignment id)."
    capabilities = set(extra.get("allowed_operations") or ())
    outside = capabilities - DEVELOPMENT_CAPABILITIES
    if outside:
        return "reject", "capability_not_permitted", "Capabilities outside development scope: " + ", ".join(sorted(outside)) + "."
    if kind == "scratch" and capabilities and "write_scratch_file" not in capabilities:
        return "reject", "capability_not_permitted", "A scratch assignment that lists capabilities must include write_scratch_file."
    found = scan_protected(message)
    if found:
        return "reject", found[0], found[1]
    if not grant.get("active"):
        state = grant.get("state") or "none"
        return "hold", "development_grant_required", f"No active owner development grant (state: {state})."
    if kind not in (grant.get("scopes") or []):
        return "reject", "scope_not_granted", f"Scope {kind} is outside the owner development grant."
    if assignee not in (grant.get("assignees") or []):
        return "reject", "assignee_not_granted", f"Assignee {assignee} is outside the owner development grant."
    limit = int(grant.get("max_open") or 1)
    if open_assignments >= limit:
        return "hold", "max_open_reached", f"The development grant allows {limit} open assignment(s)."
    return "allow", "granted", "Within the owner development grant."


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
    scope = extra.get("scope")
    if isinstance(scope, dict):
        lines.append("")
        if scope.get("kind") == "scratch":
            lines.append(f"Scope: write only inside {scratch_folder(message.id)} . Nothing else may change.")
        else:
            lines.append("Scope: development work for the named workstream only.")
        lines.append("This development authorization does not cover deployment to production, restarting a computer, ending an application, deleting or overwriting existing work, reading secrets, or manufacturing release. If the task seems to need any of those, stop and report a blocker.")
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
