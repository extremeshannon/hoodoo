"""Unified development queue view for Forge Command."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.forge.command_center import assignment_view
from app.forge.models import ForgeCommandAssignment


def queue_snapshot(db: Session, *, limit: int = 100) -> dict[str, Any]:
    rows = list(
        db.scalars(
            select(ForgeCommandAssignment).order_by(
                ForgeCommandAssignment.priority.asc(),
                ForgeCommandAssignment.updated_at.desc(),
            ).limit(limit)
        ).all()
    )
    items = []
    buckets: dict[str, list] = {state: [] for state in ("active", "queued", "review", "blocked", "done")}
    for row in rows:
        view = assignment_view(row)
        life = view.get("lifecycle_state") or "QUEUED"
        if life in {"COMPLETED", "ACCEPTED", "CANCELLED", "FAILED"} and view.get("status") != "open":
            buckets["done"].append(view)
        elif life in {"AWAITING_REVIEW", "REVISION_REQUIRED"}:
            buckets["review"].append(view)
        elif life in {"BLOCKED", "PAUSED"}:
            buckets["blocked"].append(view)
        elif life in {"RUNNING", "DISPATCHED", "ACKNOWLEDGED"}:
            buckets["active"].append(view)
        else:
            buckets["queued"].append(view)
        items.append(view)
    return {
        "schema": "forge.development_queue.v1",
        "items": items,
        "buckets": {key: vals for key, vals in buckets.items()},
        "counts": {key: len(vals) for key, vals in buckets.items()},
    }