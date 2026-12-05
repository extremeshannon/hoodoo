"""Developer delivery adapters. The bridge selects one adapter per recipient.

Cursor uses the Cursor CLI. Claude uses a queue file Claude can read on HOODOO-NORTH.
Those interfaces are not the same, and this module does not install software on HOODOO-NORTH.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.forge.participants import participant


@dataclass(frozen=True)
class DeliveryPlan:
    recipient: str
    adapter: str
    queue: str
    stage: str
    invoke_cursor: bool
    write_queue: bool
    reason: str


def plan_delivery(
    *,
    recipient: str,
    dispatch_allowed: bool,
    recipient_enabled: bool,
    already_invoked: bool,
    depends_on: tuple[str, ...],
    completed_ids: set[str],
    cursor_key_present: bool,
    cursor_cli_present: bool,
) -> DeliveryPlan:
    identity = participant(recipient)
    waiting = [item for item in depends_on if item not in completed_ids]
    if waiting:
        return DeliveryPlan(
            identity["id"],
            identity["adapter"],
            identity["queue"],
            "blocked",
            False,
            False,
            "waiting_on_dependency",
        )
    if already_invoked:
        return DeliveryPlan(
            identity["id"],
            identity["adapter"],
            identity["queue"],
            "dispatched",
            False,
            False,
            "already_invoked",
        )
    if not dispatch_allowed or not recipient_enabled:
        return DeliveryPlan(
            identity["id"],
            identity["adapter"],
            identity["queue"],
            "registered",
            False,
            False,
            "development_not_running",
        )
    if identity["adapter"] == "cursor_cli":
        if not cursor_key_present or not cursor_cli_present:
            return DeliveryPlan(
                identity["id"],
                "cursor_cli",
                "cursor",
                "queued",
                False,
                True,
                "cursor_invocation_not_enabled",
            )
        return DeliveryPlan(identity["id"], "cursor_cli", "cursor", "queued", True, True, "ready")
    if identity["adapter"] == "claude_queue":
        return DeliveryPlan(
            identity["id"],
            "claude_queue",
            "claude",
            "queued",
            False,
            True,
            "queued_for_claude",
        )
    return DeliveryPlan(
        identity["id"],
        identity["adapter"],
        identity["queue"],
        "queued",
        False,
        True,
        "queued_for_review",
    )
