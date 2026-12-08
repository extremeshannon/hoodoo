"""Command Center notification feed (mobile-friendly supervision)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.forge.command_center import assignment_view
from app.forge.models import ForgeCommandAssignment


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def build_notifications(db: Session, session: dict[str, Any], *, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    extra = extra or {}
    items: list[dict[str, Any]] = []
    now = datetime.now(UTC)
    rows = db.scalars(select(ForgeCommandAssignment).order_by(ForgeCommandAssignment.updated_at.desc()).limit(80)).all()
    for row in rows:
        view = assignment_view(row, session=session)
        key = view["key"]
        life = view.get("lifecycle_state")
        if life == "AWAITING_REVIEW":
            items.append({"tone": "amber", "code": "review_required", "assignment": key, "title": view.get("title"), "message": "Awaiting ChatGPT review"})
        if view.get("execution_failed") or view.get("status") == "failed":
            items.append({"tone": "red", "code": "assignment_failed", "assignment": key, "title": view.get("title"), "message": "Execution failed — inspect attempts"})
        if life in {"COMPLETED", "ACCEPTED"} and view.get("status") == "done":
            items.append({"tone": "green", "code": "assignment_completed", "assignment": key, "title": view.get("title"), "message": f"Lifecycle {life}"})

    dg = session.get("development_grant") or {}
    exp = _parse_iso(dg.get("expires_at"))
    if dg.get("active") and exp and (exp - now).total_seconds() < 900:
        items.append({"tone": "amber", "code": "authorization_expiring", "message": "Development grant expiring soon", "expires_at": dg.get("expires_at")})

    sg = session.get("submission_grant") or {}
    exp = _parse_iso(sg.get("expires_at"))
    if sg.get("active") and exp and (exp - now).total_seconds() < 900:
        items.append({"tone": "amber", "code": "authorization_expiring", "message": "Submission grant expiring soon", "expires_at": sg.get("expires_at")})

    for card in (session.get("developers") or []):
        if card.get("presence") == "offline" and card.get("enabled"):
            items.append({"tone": "gray", "code": "agent_offline", "participant": card.get("id"), "message": f"{card.get('id')} offline"})

    for computer in (extra.get("computers") or []):
        if computer.get("registered") and computer.get("connection_state") not in {"online", "connected"}:
            items.append({"tone": "gray", "code": "workstation_offline", "computer": computer.get("name"), "message": f"{computer.get('name')} offline"})

    owner = extra.get("owner_actions") or {}
    if owner.get("open_count"):
        items.append({"tone": "amber", "code": "owner_decision_required", "message": f"{owner.get('open_count')} owner action(s) open"})

    budget = extra.get("ai_budget") or {}
    for threshold in budget.get("alerts") or []:
        items.append({"tone": "red" if threshold.get("level") == "critical" else "amber", "code": "ai_budget_threshold", "message": threshold.get("message")})

    backup = extra.get("backup") or {}
    if backup.get("state") == "degraded":
        items.append({"tone": "red", "code": "backup_failure", "message": backup.get("detail") or "Backup health degraded"})

    return {"schema": "forge.command.notifications.v1", "generated_at": now.replace(microsecond=0).isoformat(), "items": items[:40]}