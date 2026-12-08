"""Queue and acknowledgment rules. A finished assignment must not stay queued."""

from __future__ import annotations

TERMINAL_ACK_STAGES = frozenset(
    {"completed", "failed", "cancelled", "timed_out", "result_published", "startup_failed"}
)
HISTORICAL_ASSIGNMENT_KEYS = frozenset(
    {
        "fc-readonly-001",
        "fc-auto-002",
        "fc-base-001",
        "fc-live-003",
        "fc-live-004",
        "fc-live-005",
        "fc-live-006",
        "fc-live-007",
        "fc-live-009",
        "fc-live-010",
        "fc-chatgpt-dev-002",
        "fc-chatgpt-gh-002",
        "fc-chatgpt-gh-003",
        "fc-e2e-phase5-accept-01",
        "fc-phase6-mode-verify-01",
    }
)


def is_historical_acceptance_key(key: str) -> bool:
    """Acceptance / legacy test assignments — preserve history, not actionable review queue."""
    if key in HISTORICAL_ASSIGNMENT_KEYS:
        return True
    if key.startswith("fc-live-"):
        return True
    if key.startswith("fc-chatgpt-gh-"):
        return True
    if key.startswith("fc-chatgpt-dev-"):
        return True
    return False


def finished_assignment(meta: dict | None) -> bool:
    """A deterministic completion has no process id. That must not look uninvoked."""
    if not isinstance(meta, dict):
        return False
    if meta.get("result_published") or meta.get("completed_at"):
        return True
    return str(meta.get("stage") or "") in TERMINAL_ACK_STAGES


def without_queued(queues: dict, key: str) -> dict:
    cleaned: dict = {}
    for name, items in (queues or {}).items():
        if isinstance(items, list):
            cleaned[name] = [item for item in items if item != key]
        else:
            cleaned[name] = items
    return cleaned
