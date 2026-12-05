"""Queue and acknowledgment rules. A finished assignment must not stay queued."""

from __future__ import annotations

TERMINAL_ACK_STAGES = frozenset(
    {"completed", "failed", "cancelled", "timed_out", "result_published", "startup_failed"}
)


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
