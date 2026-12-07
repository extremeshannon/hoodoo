"""Assignment lifecycle states and valid transitions (Forge Command Phase 5)."""

from __future__ import annotations

from typing import Any

LIFECYCLE_STATES = (
    "DRAFT",
    "QUEUED",
    "AUTHORIZED",
    "DISPATCHED",
    "ACKNOWLEDGED",
    "RUNNING",
    "BLOCKED",
    "PAUSED",
    "AWAITING_REVIEW",
    "REVISION_REQUIRED",
    "ACCEPTED",
    "COMPLETED",
    "FAILED",
    "CANCELLED",
)

TRANSITIONS: dict[str, set[str]] = {
    "DRAFT": {"QUEUED", "CANCELLED"},
    "QUEUED": {"AUTHORIZED", "CANCELLED", "BLOCKED"},
    "AUTHORIZED": {"DISPATCHED", "CANCELLED", "PAUSED"},
    "DISPATCHED": {"ACKNOWLEDGED", "FAILED", "CANCELLED", "BLOCKED"},
    "ACKNOWLEDGED": {"RUNNING", "FAILED", "CANCELLED"},
    "RUNNING": {"PAUSED", "BLOCKED", "AWAITING_REVIEW", "FAILED", "COMPLETED"},
    "BLOCKED": {"QUEUED", "AUTHORIZED", "CANCELLED", "PAUSED"},
    "PAUSED": {"AUTHORIZED", "RUNNING", "CANCELLED"},
    "AWAITING_REVIEW": {"ACCEPTED", "REVISION_REQUIRED", "FAILED"},
    "REVISION_REQUIRED": {"QUEUED", "AUTHORIZED", "CANCELLED"},
    "ACCEPTED": {"COMPLETED"},
    "COMPLETED": set(),
    "FAILED": {"QUEUED", "CANCELLED"},
    "CANCELLED": set(),
}

QUEUE_CATEGORIES = (
    "website",
    "command_center",
    "manufacturing",
    "product",
    "clo3d",
    "illustrator",
    "photoshop",
    "indesign",
    "laser",
    "dyesub",
    "infrastructure",
    "testing",
    "documentation",
    "quality_control",
)


def can_transition(current: str, new: str) -> bool:
    if current == new:
        return True
    return new in TRANSITIONS.get(current, set())


def apply_transition(row: Any, new_state: str, *, actor: str = "", note: str = "") -> None:
    cur = getattr(row, "lifecycle_state", None) or "QUEUED"
    if not can_transition(cur, new_state):
        raise ValueError(f"invalid_transition:{cur}->{new_state}")
    row.lifecycle_state = new_state
    meta = dict(getattr(row, "lifecycle_meta", None) or {})
    hist = list(meta.get("history") or [])
    hist.append({"from": cur, "to": new_state, "actor": actor[:120], "note": (note or "")[:500]})
    meta["history"] = hist[-40:]
    row.lifecycle_meta = meta