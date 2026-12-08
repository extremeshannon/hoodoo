"""Command Center notification feed (mobile-friendly supervision)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.forge.command_center import assignment_view
from app.forge.command_lifecycle import is_historical_acceptance_key
from app.forge.models import ForgeCommandAssignment


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _dedupe(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple] = set()
    out: list[dict[str, Any]] = []
    for item in items:
        key = (
            item.get("code"),
            item.get("assignment"),
            item.get("computer"),
            item.get("participant"),
            item.get("message"),
        )
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def build_notifications(db: Session, session: dict[str, Any], *, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    extra = extra or {}
    items: list[dict[str, Any]] = []
    now = datetime.now(UTC)
    developer_presence = {card.get("id"): card.get("presence") for card in (session.get("developers") or []) if card.get("id")}
    rows = db.scalars(select(ForgeCommandAssignment).order_by(ForgeCommandAssignment.updated_at.desc()).limit(80)).all()
    for row in rows:
        view = assignment_view(row, session=session)
        key = view["key"]
        life = view.get("lifecycle_state")
        historical = view.get("historical") or is_historical_acceptance_key(key)
        if life == "AWAITING_REVIEW" and not historical:
            items.append({"tone": "amber", "code": "review_required", "assignment": key, "title": view.get("title"), "message": "Awaiting ChatGPT review"})
        if view.get("execution_failed") or view.get("status") == "failed":
            items.append({"tone": "red", "code": "assignment_failed", "assignment": key, "title": view.get("title"), "message": "Execution failed — inspect attempts"})

    dg = session.get("development_grant") or {}
    exp = _parse_iso(dg.get("expires_at"))
    if dg.get("active") and exp and (exp - now).total_seconds() < 900:
        items.append(
            {
                "tone": "amber",
                "code": "authorization_expiring",
                "message": "Development grant expiring soon",
                "expires_at": dg.get("expires_at"),
                "grant_kind": "development",
            }
        )

    sg = session.get("submission_grant") or {}
    exp = _parse_iso(sg.get("expires_at"))
    if sg.get("active") and exp and (exp - now).total_seconds() < 900:
        items.append(
            {
                "tone": "amber",
                "code": "authorization_expiring",
                "message": "Submission grant expiring soon",
                "expires_at": sg.get("expires_at"),
                "grant_kind": "submission",
            }
        )

    sess_exp = _parse_iso(session.get("expires_at"))
    sess_on = str(session.get("display_status") or "").upper() in {"RUNNING", "PAUSED", "STARTING"}
    if sess_on and sess_exp and (sess_exp - now).total_seconds() < 900:
        items.append(
            {
                "tone": "amber",
                "code": "session_expiring",
                "message": "Development session expiring soon",
                "expires_at": session.get("expires_at"),
            }
        )

    for card in session.get("developers") or []:
        pid = card.get("id")
        presence = card.get("presence")
        if presence in {"online", "scheduled_checkins"}:
            continue
        if not card.get("enabled"):
            continue
        items.append({"tone": "gray", "code": "agent_offline", "participant": pid, "message": f"{pid} offline"})

    for computer in extra.get("computers") or []:
        name = computer.get("name") or ""
        if name == "HOODOO-NORTH" and developer_presence.get("cursor") == "offline":
            continue
        if computer.get("registered") and computer.get("connection_state") not in {"online", "connected"}:
            items.append({"tone": "gray", "code": "workstation_offline", "computer": name, "message": f"{name} offline"})

    owner = extra.get("owner_actions") or {}
    if owner.get("open_count"):
        items.append({"tone": "amber", "code": "owner_decision_required", "message": f"{owner.get('open_count')} owner action(s) open"})

    budget = extra.get("ai_budget") or {}
    for threshold in budget.get("alerts") or []:
        items.append(
            {
                "tone": "red" if threshold.get("level") == "critical" else "amber",
                "code": "ai_budget_threshold",
                "message": threshold.get("message"),
            }
        )

    backup = extra.get("backup") or {}
    if backup.get("state") == "degraded":
        items.append({"tone": "red", "code": "backup_failure", "message": backup.get("detail") or "Backup health degraded"})

    items = _dedupe(items)
    return {"schema": "forge.command.notifications.v1", "generated_at": now.replace(microsecond=0).isoformat(), "items": items[:40]}