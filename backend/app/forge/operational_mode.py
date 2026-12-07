"""Persistent Forge Command operational mode (server-side).

Modes gate AI dispatch and scheduled token use. Passive infrastructure (website, DB,
Dropbox sync, telemetry) is unaffected except where explicitly noted for EMERGENCY_STOP.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.forge.models import ForgeOperationalMode, ForgeOperationalModeEvent

OperationalModeName = Literal["ACTIVE", "STANDBY", "MAINTENANCE", "EMERGENCY_STOP"]
MODE_ACTIVE: OperationalModeName = "ACTIVE"
MODE_STANDBY: OperationalModeName = "STANDBY"
MODE_MAINTENANCE: OperationalModeName = "MAINTENANCE"
MODE_EMERGENCY: OperationalModeName = "EMERGENCY_STOP"
ALL_MODES = (MODE_ACTIVE, MODE_STANDBY, MODE_MAINTENANCE, MODE_EMERGENCY)

SINGLETON_ID = 1


def _row(db: Session) -> ForgeOperationalMode:
    row = db.get(ForgeOperationalMode, SINGLETON_ID)
    if row is None:
        row = ForgeOperationalMode(
            id=SINGLETON_ID,
            mode=MODE_STANDBY,
            reason="Initial server default",
            resume_required=False,
            checkpoint={},
            changed_at=datetime.now(UTC),
            changed_by="system",
        )
        db.add(row)
        db.flush()
    return row


def snapshot(db: Session) -> dict[str, Any]:
    row = _row(db)
    return {
        "schema": "forge.operational_mode.v1",
        "mode": row.mode,
        "reason": row.reason or "",
        "resume_required": bool(row.resume_required),
        "checkpoint": row.checkpoint if isinstance(row.checkpoint, dict) else {},
        "changed_at": row.changed_at.isoformat().replace("+00:00", "Z") if row.changed_at else None,
        "changed_by": row.changed_by,
        "acknowledged_at": row.acknowledged_at.isoformat().replace("+00:00", "Z") if row.acknowledged_at else None,
        "acknowledged_by": row.acknowledged_by,
        "allows_new_ai_assignments": allows_new_ai_assignments(row.mode),
        "allows_scheduled_checkins": allows_scheduled_checkins(row.mode),
        "allows_cursor_dispatch": allows_cursor_dispatch(row.mode),
        "allows_session_start": row.mode == MODE_ACTIVE,
    }


def allows_new_ai_assignments(mode: str) -> bool:
    return mode == MODE_ACTIVE


def allows_scheduled_checkins(mode: str) -> bool:
    return mode == MODE_ACTIVE


def allows_cursor_dispatch(mode: str) -> bool:
    return mode == MODE_ACTIVE


def allows_inbox_scan(mode: str, *, manual_check_now: bool = False) -> bool:
    if mode == MODE_ACTIVE:
        return True
    # STANDBY / MAINTENANCE / EMERGENCY: no background polling; owner may still request one scan.
    return manual_check_now and mode in (MODE_STANDBY, MODE_MAINTENANCE)


def hold_code(mode: str) -> tuple[str, str]:
    if mode == MODE_EMERGENCY:
        return "emergency_stop", "Forge Command is in EMERGENCY STOP. Resume requires explicit owner authorization."
    if mode == MODE_MAINTENANCE:
        return "maintenance_mode", "Forge Command is in MAINTENANCE. New AI development assignments are paused."
    return "operational_standby", "Forge Command is in STANDBY. New AI development assignments and scheduled check-ins are off."


def set_mode(
    db: Session,
    mode: str,
    *,
    changed_by: str,
    reason: str = "",
    resume_authorized: bool = False,
    checkpoint: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if mode not in ALL_MODES:
        raise ValueError("invalid_mode")
    row = _row(db)
    previous = row.mode
    if previous == MODE_EMERGENCY and mode == MODE_ACTIVE and not resume_authorized:
        raise PermissionError("resume_authorization_required")
    row.mode = mode
    row.reason = (reason or "")[:2000]
    row.changed_at = datetime.now(UTC)
    row.changed_by = changed_by[:320]
    row.resume_required = mode == MODE_EMERGENCY
    row.acknowledged_at = None
    row.acknowledged_by = None
    if checkpoint is not None:
        row.checkpoint = checkpoint
    db.add(
        ForgeOperationalModeEvent(
            previous_mode=previous,
            mode=mode,
            reason=row.reason,
            changed_by=changed_by[:320],
            detail=checkpoint or {},
        )
    )
    db.commit()
    db.refresh(row)
    return snapshot(db)


def acknowledge(db: Session, *, actor: str) -> dict[str, Any]:
    row = _row(db)
    row.acknowledged_at = datetime.now(UTC)
    row.acknowledged_by = actor[:320]
    db.commit()
    return snapshot(db)


def recent_events(db: Session, limit: int = 20) -> list[dict[str, Any]]:
    rows = list(
        db.scalars(
            select(ForgeOperationalModeEvent).order_by(ForgeOperationalModeEvent.created_at.desc()).limit(limit)
        ).all()
    )
    return [
        {
            "mode": row.mode,
            "previous_mode": row.previous_mode,
            "reason": row.reason,
            "changed_by": row.changed_by,
            "created_at": row.created_at.isoformat().replace("+00:00", "Z"),
        }
        for row in rows
    ]


def apply_emergency_effects() -> dict[str, Any]:
    """Pause bridge session and revoke grants; record checkpoint on disk session."""
    from app.forge.command_session_store import load_session, save_session

    session = load_session()
    checkpoint = {
        "session_mode": session.mode,
        "automated_communication": session.automated_communication,
        "development_grant_active": session.development_grant_active(),
        "submission_grant_active": session.grant_active(),
    }
    session.stop()
    session.revoke_development_grant()
    session.revoke_grant()
    save_session(session)
    return checkpoint