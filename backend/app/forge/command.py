"""Forge Command mailbox. ChatGPT posts an assignment. Cursor posts the result."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.forge.command_center import CLOSED_WITHOUT_EXECUTION, assignment_view
from app.forge.command_lifecycle import HISTORICAL_ASSIGNMENT_KEYS, finished_assignment
from app.forge.command_session_store import load_session, save_session, session_file_path
from app.forge.models import ForgeCommandAssignment
from app.forge.router import _staff
from app.models import User

router = APIRouter(prefix="/v1/forge/command", tags=["forge-command"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/token", auto_error=False)
KEY_RE = re.compile(r"^[A-Za-z0-9._:-]{8,80}$")
MAX_TEXT = 8000


class AssignmentIn(BaseModel):
    key: str
    assignment: str = Field(min_length=1, max_length=MAX_TEXT)


class ResultIn(BaseModel):
    result: str = Field(min_length=1, max_length=MAX_TEXT)
    outcome: str = Field(default="completed", pattern="^(completed|failed)$")
    execution: dict | None = None


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _check_key(key: str) -> str:
    cleaned = key.strip()
    if not KEY_RE.fullmatch(cleaned):
        raise HTTPException(status_code=422, detail="Assignment key must be 8 to 80 letters, numbers, or . _ : -")
    return cleaned


def _upsert_execution_attempt(attempts: list[dict], new: dict) -> list[dict]:
    """Merge duplicate publishes for the same attempt_id (preserve distinct stages)."""
    aid = str(new.get("attempt_id") or "")
    if not aid:
        attempts.append(new)
        return attempts
    for index, item in enumerate(attempts):
        if str(item.get("attempt_id") or "") != aid:
            continue
        if item.get("stage") == new.get("stage"):
            attempts[index] = {**item, **new}
            return attempts
    attempts.append(new)
    return attempts


def _out(row: ForgeCommandAssignment, *, session: dict | None = None, bridge_meta: dict | None = None) -> dict:
    return assignment_view(row, session=session, bridge_meta=bridge_meta)


def _bridge_tracked() -> dict:
    import json

    from app.forge.command_session_store import session_file_path

    path = session_file_path().parent / "bridge-state.json"
    if not path.is_file():
        return {}
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    tracked = state.get("tracked") if isinstance(state, dict) else {}
    return tracked if isinstance(tracked, dict) else {}


def staff_user(
    request: Request,
    db: Session = Depends(get_db),
    token: str | None = Depends(oauth2_scheme),
) -> User:
    return _staff(db, request, token, "mfg.view")


def admin_user(
    request: Request,
    db: Session = Depends(get_db),
    token: str | None = Depends(oauth2_scheme),
) -> User:
    return _staff(db, request, token, "mfg.admin")


class SessionConfigIn(BaseModel):
    poll_interval_s: int | None = Field(default=None, ge=5, le=3600)
    session_duration_s: int | None = Field(default=None, ge=60, le=86400)
    enable_chatgpt: bool | None = None
    enable_cursor: bool | None = None
    enable_claude: bool | None = None


class GrantIn(BaseModel):
    operations: list[str] | None = None
    assignees: list[str] | None = None
    duration_s: int = Field(default=3600, ge=60, le=86400)
    max_open: int = Field(default=2, ge=1, le=10)


class BridgeHeartbeatIn(BaseModel):
    pending_count: int = Field(default=0, ge=0, le=10000)
    cleared_check_now: bool = False


@router.post("/assignments", status_code=status.HTTP_201_CREATED)
def submit_assignment(
    body: AssignmentIn,
    db: Session = Depends(get_db),
    user: User = Depends(staff_user),
):
    key = _check_key(body.key)
    if key in HISTORICAL_ASSIGNMENT_KEYS:
        raise HTTPException(status_code=409, detail="Historical assignments cannot be replayed.")
    digest = _sha(body.assignment)
    existing = db.scalar(select(ForgeCommandAssignment).where(ForgeCommandAssignment.key == key))
    if existing is not None:
        if existing.assignment_sha256 != digest:
            raise HTTPException(status_code=409, detail="This assignment key was already used for different text.")
        return _out(existing)
    row = ForgeCommandAssignment(
        id=uuid4(),
        key=key,
        assignment=body.assignment,
        assignment_sha256=digest,
        status="open",
        created_by=user.id,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _out(row)


@router.get("/assignments/{key}")
def read_assignment(
    key: str,
    db: Session = Depends(get_db),
    _: User = Depends(staff_user),
):
    cleaned = _check_key(key)
    row = db.scalar(select(ForgeCommandAssignment).where(ForgeCommandAssignment.key == cleaned))
    if row is None:
        raise HTTPException(status_code=404, detail="Assignment not found")
    session = _session_payload(db)
    tracked = _bridge_tracked()
    return _out(row, session=session, bridge_meta=tracked.get(cleaned) or {})


@router.get("/assignments")
def list_assignments(
    view: str = "all",
    db: Session = Depends(get_db),
    _: User = Depends(staff_user),
):
    from app.forge.command_center import assignment_filter_counts

    session = _session_payload(db)
    tracked = _bridge_tracked()
    stmt = select(ForgeCommandAssignment).order_by(
        ForgeCommandAssignment.updated_at.desc(),
        ForgeCommandAssignment.created_at.desc(),
    )
    rows = db.scalars(stmt).all()
    assignments = [_out(row, session=session, bridge_meta=tracked.get(row.key) or {}) for row in rows]
    return {"assignments": assignments, "filter_counts": assignment_filter_counts(assignments)}


@router.post("/assignments/{key}/result")
def submit_result(
    key: str,
    body: ResultIn,
    db: Session = Depends(get_db),
    _: User = Depends(staff_user),
):
    cleaned = _check_key(key)
    if cleaned in HISTORICAL_ASSIGNMENT_KEYS:
        raise HTTPException(status_code=409, detail="Historical assignments cannot be replayed.")
    row = db.scalar(select(ForgeCommandAssignment).where(ForgeCommandAssignment.key == cleaned))
    if row is None:
        raise HTTPException(status_code=404, detail="Assignment not found")
    digest = _sha(body.result)
    replaceable = row.status in {"failed", "open"} or getattr(row, "lifecycle_state", None) in {
        "FAILED",
        "RETRY_PENDING",
    }
    if row.result_sha256 is not None and row.result_sha256 != digest and not replaceable:
        raise HTTPException(status_code=409, detail="This assignment already has a different result.")
    if (
        row.result is not None
        and row.result_sha256 != digest
        and not replaceable
        and not (row.status == "done" and body.outcome == "completed")
    ):
        raise HTTPException(status_code=409, detail="This assignment already has a different result.")
    row.result = body.result
    row.result_sha256 = digest
    if body.outcome == "failed":
        row.status = "failed"
        row.lifecycle_state = "FAILED"
    else:
        row.status = "done"
        if getattr(row, "lifecycle_state", None) == "ACCEPTED":
            row.lifecycle_state = "COMPLETED"
        else:
            row.lifecycle_state = "AWAITING_REVIEW"
    meta = dict(row.lifecycle_meta or {})
    if body.execution:
        attempts = list(meta.get("execution_attempts") or [])
        attempts = _upsert_execution_attempt(attempts, body.execution)
        meta["execution_attempts"] = attempts[-20:]
        meta["last_execution"] = body.execution
    row.lifecycle_meta = meta
    row.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(row)
    return _out(row)


@router.post("/assignments/{key}/retry")
def retry_assignment_execution(
    key: str,
    db: Session = Depends(get_db),
    user: User = Depends(staff_user),
):
    """Bounded retry for a recoverable failed execution. Preserves assignment id and GitHub provenance."""
    cleaned = _check_key(key)
    row = db.scalar(select(ForgeCommandAssignment).where(ForgeCommandAssignment.key == cleaned))
    if row is None:
        raise HTTPException(status_code=404, detail="Assignment not found")
    if cleaned in HISTORICAL_ASSIGNMENT_KEYS:
        raise HTTPException(status_code=409, detail="Historical assignments cannot be retried.")
    session = _session_payload(db)
    who = user.email if getattr(user, "email", None) else str(user.id)
    try:
        from app.forge.execution_retry import request_retry

        payload = request_retry(db, row, actor=who, session=session)
    except ValueError as exc:
        code = str(exc)
        status_code = 409 if code.startswith(("grant_blocked", "runner_blocked", "retry_limit", "not_recoverable")) else 400
        raise HTTPException(status_code=status_code, detail=code) from exc
    except Exception as exc:
        import logging

        logging.getLogger(__name__).exception("assignment retry failed for %s", cleaned)
        raise HTTPException(status_code=500, detail="retry_internal_error") from exc
    return {"key": cleaned, **payload}


@router.post("/assignments/{key}/close")
def close_historical_assignment(
    key: str,
    db: Session = Depends(get_db),
    _: User = Depends(admin_user),
):
    """Close a historical open assignment without dispatching or replaying it."""
    cleaned = _check_key(key)
    if cleaned not in HISTORICAL_ASSIGNMENT_KEYS:
        raise HTTPException(status_code=409, detail="Only a historical assignment can be closed without execution.")
    row = db.scalar(select(ForgeCommandAssignment).where(ForgeCommandAssignment.key == cleaned))
    if row is None:
        raise HTTPException(status_code=404, detail="Assignment not found")
    if row.status == "open":
        row.status = "closed"
        row.result = CLOSED_WITHOUT_EXECUTION
        row.result_sha256 = _sha(CLOSED_WITHOUT_EXECUTION)
        row.updated_at = datetime.now(UTC)
        db.commit()
        db.refresh(row)
    return _out(row)


def _storage_compact() -> dict:
    from app.forge.storage_monitor import compact, load_snapshot

    return compact(load_snapshot())


def _session_payload(db: Session | None = None) -> dict:
    from app.forge.operational_mode import recent_events, snapshot

    session = load_session()
    session.apply_expiration()
    save_session(session)
    payload = session.to_dict()
    if db is not None:
        payload["operational_mode"] = snapshot(db)
        payload["operational_mode_history"] = recent_events(db, limit=8)
    else:
        payload["operational_mode"] = {"mode": "STANDBY", "allows_session_start": False}
    from app.forge.cursor_execution import load_activity

    root = session_file_path().parent
    activity = load_activity(root / "cursor-activity.json")
    payload["cursor_execution"] = activity
    from app.forge.developer_status import developer_cards, load_heartbeat

    tracked: dict = {}
    queues: dict = {}
    state_path = root / "bridge-state.json"
    if state_path.is_file():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            state = {}
        if isinstance(state, dict):
            tracked = state.get("tracked") if isinstance(state.get("tracked"), dict) else {}
            queues = state.get("queues") if isinstance(state.get("queues"), dict) else {}
    claude_heartbeat = load_heartbeat(root / "claude-heartbeat.json")
    claude_source = "bridge" if claude_heartbeat else None
    claude_progress: dict = {}
    chatgpt_heartbeat: dict = {}
    if db is not None:
        from app.forge.dropbox_heartbeat import claude_progress_report, dropbox_heartbeat

        if not claude_heartbeat:
            # Nothing copies the heartbeat while the bridge is stopped: read the one Dropbox file, read-only.
            claude_heartbeat = dropbox_heartbeat(db, "claude")
            claude_source = "dropbox" if claude_heartbeat else None
        claude_progress = claude_progress_report(db) or {}
        chatgpt_heartbeat = dropbox_heartbeat(db, "chatgpt") or {}
    payload["developers"] = developer_cards(
        session=payload,
        activity=activity,
        queues=queues,
        tracked=tracked,
        cursor_heartbeat=load_heartbeat(root / "cursor-heartbeat.json"),
        claude_heartbeat=claude_heartbeat,
        claude_progress=claude_progress if db is not None else {},
        chatgpt_heartbeat=chatgpt_heartbeat if db is not None else {},
    )
    for card in payload["developers"]:
        card["heartbeat_source"] = claude_source if card["id"] == "claude" else None
    from app.forge.status_document import RUNNING_STAGES

    payload["running_work"] = sorted(
        key
        for key, meta in tracked.items()
        if not finished_assignment(meta) and (meta.get("running") or meta.get("stage") in RUNNING_STAGES)
    )
    payload["pause_stop_interrupts_running_work"] = False
    payload["pause_stop_note"] = (
        "Pause and Stop block new dispatch. A running Cursor CLI process finishes or reaches its timeout; "
        "an attended Claude session is not interrupted."
    )
    return payload


@router.get("/bridge/session")
def get_bridge_session(db: Session = Depends(get_db), _: User = Depends(staff_user)):
    return _session_payload(db)


@router.get("/overview")
def command_overview(db: Session = Depends(get_db), user: User = Depends(staff_user)):
    from app.forge.command_center import assignment_counts, computers, participants, physical_computer_inventory
    from app.forge.service import dashboard

    session = _session_payload(db)
    rows = [assignment_view(row) for row in db.scalars(select(ForgeCommandAssignment).order_by(ForgeCommandAssignment.updated_at.desc())).all()]
    monitor = dashboard(db, user)
    owner = monitor.get("owner_actions") or {"state": "not_reported", "open_count": None, "items": []}
    inventory = physical_computer_inventory(db)
    part_rows = participants(session)
    enabled = sum(1 for item in part_rows if not item["standby"] and item["enabled"])
    inventory = {
        **inventory,
        "connected_ai_participants": sum(
            1
            for item in part_rows
            if not item["standby"] and (item.get("presence") == "online" or item.get("enabled"))
        ),
    }
    computer_rows = computers(db, monitor.get("workstations") or [], session.get("developers"))
    backup_row = _backup_compact(db)
    ai_budget_row = _ai_budget_compact(db)
    return {
        "operational_mode": session.get("operational_mode"),
        "session": session,
        "participants": part_rows,
        "enabled_participants": enabled,
        "computers": computer_rows,
        "inventory": inventory,
        "connected_computers": inventory["physical_computers_online"],
        "assignments": assignment_counts(rows),
        "assignment_rows": rows[:12],
        "owner_actions": owner,
        "recent_events": (monitor.get("events") or [])[:8],
        "roadmap": monitor.get("roadmap") or {"state": "not_reported", "phases": [], "plan": []},
        "phase": monitor.get("phase"),
        "milestone": monitor.get("milestone"),
        "alerts": monitor.get("alerts") or {"state": "not_reported", "items": []},
        "screenshots": (monitor.get("screenshots") or [])[:6],
        "storage": _storage_compact(),
        "backup": backup_row,
        "development_queue": _queue_compact(db),
        "supervision": _safe_overview_extra("supervision", lambda: _supervision_compact(db, session)),
        "notifications": _safe_overview_extra(
            "notifications",
            lambda: _notifications_compact(
                db,
                session,
                {"owner_actions": owner, "computers": computer_rows, "backup": backup_row, "ai_budget": ai_budget_row},
            ),
        ),
        "development_roadmap": _safe_overview_extra("development_roadmap", lambda: _roadmap_compact(db)),
        "ai_budget": ai_budget_row,
    }


def _safe_overview_extra(label: str, factory):
    try:
        return factory()
    except Exception:
        return {"state": "degraded", "section": label, "items": []}


def _queue_compact(db: Session) -> dict:
    from app.forge.development_queue import queue_snapshot

    data = queue_snapshot(db, limit=50)
    return {
        "counts": data.get("counts"),
        "counts_detail": data.get("counts_detail"),
        "schema": data.get("schema"),
    }


def _roadmap_compact(db: Session) -> dict:
    from app.forge.development_roadmap import load_roadmap

    data = load_roadmap(db=db)
    return {
        "schema": data.get("schema"),
        "state": data.get("state"),
        "overall_priority": data.get("overall_priority"),
        "item_count": len(data.get("items") or []),
        "items": (data.get("items") or [])[:12],
    }


def _notifications_compact(db: Session, session: dict, monitor: dict) -> dict:
    from app.forge.command_notifications import build_notifications

    return build_notifications(db, session, extra=monitor)


def _supervision_compact(db: Session, session: dict) -> dict:
    from app.forge.dropbox_heartbeat import dropbox_heartbeat
    from app.forge.scheduled_supervision import snapshot as supervision_snapshot, supervision_package

    data = supervision_snapshot(db, session=session, state={})
    pkg = supervision_package(db, session=session, state={}, extra={})
    chatgpt = dropbox_heartbeat(db, "chatgpt") or {}
    return {
        "operational_mode": data.get("operational_mode"),
        "supervision_active": data.get("supervision_active"),
        "claude_last_heartbeat": data.get("claude_last_heartbeat"),
        "last_chatgpt_supervisory_checkin": {
            "at": chatgpt.get("at"),
            "checkin_id": chatgpt.get("checkin_id"),
            "note": (chatgpt.get("note") or "")[:240] or None,
        }
        if chatgpt.get("at")
        else None,
        "assignments_awaiting_review": pkg.get("assignments_awaiting_review") or [],
        "assignments_awaiting_review_historical": pkg.get("assignments_awaiting_review_historical") or [],
        "roadmap": pkg.get("roadmap"),
        "recommended_next_assignments": (pkg.get("recommended_next_assignments") or [])[:5],
        "chatgpt_supervision_due": next(
            (w.get("due") for w in (data.get("windows") or []) if w.get("id") == "chatgpt_status_poll"),
            None,
        ),
    }


def _ai_budget_compact(db: Session) -> dict:
    from app.forge.ai_budget import compact, snapshot as budget_snapshot

    data = budget_snapshot(db)
    out = compact(data)
    out["reporting"] = data.get("reporting")
    return out


def _backup_compact(db: Session) -> dict:
    from app.forge.backup_status import compact, snapshot

    return compact(snapshot(db))


@router.get("/backup-status")
def command_backup_status(db: Session = Depends(get_db), _: User = Depends(staff_user)):
    from app.forge.backup_status import snapshot

    return snapshot(db)


@router.get("/queue")
def command_queue(db: Session = Depends(get_db), _: User = Depends(staff_user)):
    from app.forge.development_queue import queue_snapshot

    return queue_snapshot(db)


@router.get("/supervision")
def command_supervision(db: Session = Depends(get_db), _: User = Depends(staff_user)):
    import json

    from app.forge.command_session_store import session_file_path
    from app.forge.scheduled_supervision import supervision_package

    session = _session_payload(db)
    state_path = session_file_path().parent / "bridge-state.json"
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        state = {}
    return supervision_package(db, session=session, state=state, extra={})


@router.get("/roadmap")
def command_roadmap(db: Session = Depends(get_db), _: User = Depends(staff_user)):
    from app.forge.development_roadmap import load_roadmap

    return load_roadmap(db=db)


@router.get("/ai-budget")
def command_ai_budget(db: Session = Depends(get_db), _: User = Depends(staff_user)):
    from app.forge.ai_budget import snapshot as budget_snapshot

    return budget_snapshot(db)


class AiUsageIn(BaseModel):
    provider: str = Field(min_length=1, max_length=40)
    application: str = Field(min_length=1, max_length=40)
    model: str | None = Field(default=None, max_length=80)
    assignment_key: str | None = Field(default=None, max_length=80)
    workstation: str | None = Field(default=None, max_length=40)
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)
    cost_usd: str | None = Field(default=None, max_length=24)


@router.post("/ai-budget/entries", status_code=status.HTTP_201_CREATED)
def record_ai_usage(body: AiUsageIn, db: Session = Depends(get_db), _: User = Depends(admin_user)):
    from app.forge.ai_budget import record_usage

    row = record_usage(
        db,
        provider=body.provider,
        application=body.application,
        model=body.model,
        assignment_key=body.assignment_key,
        workstation=body.workstation,
        input_tokens=body.input_tokens,
        output_tokens=body.output_tokens,
        total_tokens=body.total_tokens,
        cost_usd=body.cost_usd,
    )
    return {
        "id": str(row.id),
        "provider": row.provider,
        "application": row.application,
        "cost_usd": row.cost_usd,
        "recorded_at": row.recorded_at.isoformat().replace("+00:00", "Z"),
    }


class LifecycleIn(BaseModel):
    lifecycle_state: str = Field(min_length=4, max_length=32)
    note: str = Field(default="", max_length=500)


class ReviewIngestIn(BaseModel):
    envelope: dict
    digest: str = Field(min_length=64, max_length=64)
    origin: dict | None = None


@router.post("/reviews/ingest")
def ingest_chatgpt_review(
    body: ReviewIngestIn,
    db: Session = Depends(get_db),
    _: User = Depends(staff_user),
):
    from app.forge.chatgpt_review import ReviewValidationError, apply_chatgpt_review, validate_review_envelope

    from app.forge.chatgpt_review import review_digest

    try:
        envelope = validate_review_envelope(body.envelope)
        if review_digest(envelope) != body.digest:
            raise HTTPException(status_code=409, detail="digest_mismatch")
        return apply_chatgpt_review(db, envelope, digest=body.digest, actor=envelope.get("originator") or "chatgpt")
    except ReviewValidationError as exc:
        raise HTTPException(status_code=409, detail=exc.code) from exc


@router.post("/assignments/{key}/lifecycle")
def transition_assignment_lifecycle(
    key: str,
    body: LifecycleIn,
    db: Session = Depends(get_db),
    user: User = Depends(admin_user),
):
    from app.forge.assignment_lifecycle import apply_transition

    row = db.scalar(select(ForgeCommandAssignment).where(ForgeCommandAssignment.key == _check_key(key)))
    if row is None:
        raise HTTPException(status_code=404, detail="Assignment not found.")
    who = user.email if getattr(user, "email", None) else str(user.id)
    try:
        apply_transition(row, body.lifecycle_state, actor=who, note=body.note)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    row.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(row)
    return _out(row)


class CheckpointIssueIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    product_id: str = Field(default="", max_length=120)


@router.post("/checkpoints/issue")
def issue_checkpoint_route(body: CheckpointIssueIn, _: User = Depends(admin_user)):
    from app.forge.checkpoint_inbox import issue_checkpoint

    return issue_checkpoint(title=body.title, product_id=body.product_id)


class CheckpointFileIn(BaseModel):
    name: str
    sha256: str | None = None


class CheckpointCompleteIn(BaseModel):
    files: list[CheckpointFileIn] = Field(min_length=1)


@router.post("/checkpoints/{checkpoint_id}/complete")
def complete_checkpoint_with_id(
    checkpoint_id: str,
    body: CheckpointCompleteIn,
    db: Session = Depends(get_db),
    _: User = Depends(admin_user),
):
    from app.forge.checkpoint_inbox import complete_checkpoint

    try:
        return complete_checkpoint(db, checkpoint_id=checkpoint_id, files=[f.model_dump() for f in body.files])
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/storage")
def command_storage(_: User = Depends(staff_user)):
    from app.forge.storage_monitor import load_snapshot

    return load_snapshot()


@router.get("/activity")
def command_activity(
    page: int = 1,
    page_size: int = 20,
    participant: str = "",
    computer: str = "",
    event_type: str = "",
    day: str = "",
    db: Session = Depends(get_db),
    _: User = Depends(staff_user),
):
    from app.forge.command_center import activity

    safe_page = min(max(page, 1), 1000)
    safe_size = min(max(page_size, 1), 50)
    return activity(
        db,
        _session_payload(),
        page=safe_page,
        page_size=safe_size,
        participant=participant[:80],
        computer=computer[:80],
        event_type=event_type[:40],
        day=day[:10],
    )


@router.put("/bridge/session")
def update_bridge_session(body: SessionConfigIn, _: User = Depends(admin_user)):
    session = load_session()
    session.merge_config(body.model_dump(exclude_none=True))
    save_session(session)
    return session.to_dict()


@router.post("/bridge/session/start")
def start_bridge_session(db: Session = Depends(get_db), _: User = Depends(admin_user)):
    from app.forge.operational_mode import snapshot

    op = snapshot(db)
    if not op.get("allows_session_start"):
        raise HTTPException(status_code=409, detail=f"Development cannot start while operational mode is {op.get('mode')}.")
    session = load_session()
    session.start()
    save_session(session)
    return _session_payload(db)


@router.post("/bridge/session/pause")
def pause_bridge_session(_: User = Depends(admin_user)):
    session = load_session()
    session.pause()
    save_session(session)
    return session.to_dict()


@router.post("/bridge/session/stop")
def stop_bridge_session(_: User = Depends(admin_user)):
    session = load_session()
    session.stop()
    save_session(session)
    return session.to_dict()


@router.post("/bridge/session/check-now")
def check_now_bridge_session(_: User = Depends(admin_user)):
    session = load_session()
    session.request_check_now()
    save_session(session)
    return session.to_dict()


@router.post("/bridge/submission-grant")
def grant_submissions(body: GrantIn, user: User = Depends(admin_user)):
    """Owner action. Dropbox write access alone never authorizes work; this grant does, for a limited time."""
    from app.forge.submission import DEFAULT_GRANT_OPERATIONS, GRANTABLE_ASSIGNEES, GRANTABLE_OPERATIONS

    operations = body.operations if body.operations is not None else list(DEFAULT_GRANT_OPERATIONS)
    assignees = body.assignees if body.assignees is not None else list(GRANTABLE_ASSIGNEES)
    bad = [item for item in operations if item not in GRANTABLE_OPERATIONS]
    bad_assignees = [item for item in assignees if item not in GRANTABLE_ASSIGNEES]
    if bad or bad_assignees or not operations or not assignees:
        raise HTTPException(status_code=422, detail="Unsupported grant operations or assignees.")
    session = load_session()
    session.grant(
        operations=operations,
        assignees=assignees,
        duration_s=body.duration_s,
        max_open=body.max_open,
        granted_by=user.email if hasattr(user, "email") and user.email else str(user.id),
    )
    save_session(session)
    from app.forge import audit

    audit.record("grant_issued", grant_kind="read_only", actor=session.submission_grant["granted_by"], scopes=operations, assignees=assignees, max_open=body.max_open, expires_at=session.submission_grant["expires_at"])
    return session.to_dict()


class DevelopmentGrantIn(BaseModel):
    scopes: list[str] | None = None
    assignees: list[str] | None = None
    duration_s: int = Field(default=3600, ge=60, le=4 * 3600)
    max_open: int = Field(default=1, ge=1, le=3)


@router.post("/bridge/development-grant")
def grant_development(body: DevelopmentGrantIn, db: Session = Depends(get_db), user: User = Depends(admin_user)):
    """Owner action. Separate from the read-only grant. Never authorizes deployment, restarts, termination,
    destructive operations or manufacturing release; those have no grant at all."""
    from app.forge import audit
    from app.forge.operational_mode import snapshot
    from app.forge.submission import DEVELOPMENT_SCOPES, SCOPE_ASSIGNEE

    op = snapshot(db)
    if op.get("mode") != "ACTIVE":
        raise HTTPException(
            status_code=409,
            detail=f"Development grants require ACTIVE operational mode (current: {op.get('mode')}).",
        )
    scopes = body.scopes if body.scopes is not None else ["scratch"]
    bad = [item for item in scopes if item not in DEVELOPMENT_SCOPES]
    if bad or not scopes:
        raise HTTPException(status_code=422, detail="Unsupported development scopes.")
    allowed = sorted({SCOPE_ASSIGNEE[item] for item in scopes})
    assignees = body.assignees if body.assignees is not None else allowed
    if not assignees or any(item not in allowed for item in assignees):
        raise HTTPException(status_code=422, detail="Assignees must match the granted scopes (scratch is for cursor, workstream for claude).")
    session = load_session()
    who = user.email if getattr(user, "email", None) else str(user.id)
    session.grant_development(scopes=scopes, assignees=assignees, duration_s=body.duration_s, max_open=body.max_open, granted_by=who)
    save_session(session)
    audit.record("grant_issued", grant_kind="development", actor=who, scopes=scopes, assignees=assignees, max_open=body.max_open, expires_at=session.development_grant["expires_at"])
    return session.to_dict()


@router.post("/bridge/development-grant/revoke")
def revoke_development(user: User = Depends(admin_user)):
    from app.forge import audit

    session = load_session()
    session.revoke_development_grant()
    save_session(session)
    audit.record("grant_revoked", grant_kind="development", actor=user.email if getattr(user, "email", None) else str(user.id))
    return session.to_dict()


class OperationalModeIn(BaseModel):
    mode: str = Field(min_length=4, max_length=32)
    reason: str = Field(default="", max_length=2000)
    resume_authorized: bool = False


@router.get("/operational-mode")
def get_operational_mode(db: Session = Depends(get_db), _: User = Depends(staff_user)):
    from app.forge.operational_mode import recent_events, snapshot

    return {"current": snapshot(db), "history": recent_events(db)}


@router.post("/operational-mode")
def set_operational_mode(body: OperationalModeIn, db: Session = Depends(get_db), user: User = Depends(admin_user)):
    from app.forge import audit
    from app.forge.operational_mode import ALL_MODES, apply_emergency_effects, set_mode

    if body.mode not in ALL_MODES:
        raise HTTPException(status_code=422, detail="Unsupported operational mode.")
    checkpoint = apply_emergency_effects() if body.mode == "EMERGENCY_STOP" else None
    who = user.email if getattr(user, "email", None) else str(user.id)
    try:
        current = set_mode(
            db,
            body.mode,
            changed_by=who,
            reason=body.reason,
            resume_authorized=body.resume_authorized,
            checkpoint=checkpoint or {},
        )
    except PermissionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    audit.record("operational_mode_changed", mode=body.mode, actor=who, reason=body.reason[:240])
    if body.mode != "ACTIVE":
        session = load_session()
        session.stop()
        save_session(session)
    return current


@router.post("/operational-mode/ack")
def ack_operational_mode(db: Session = Depends(get_db), user: User = Depends(staff_user)):
    from app.forge.operational_mode import acknowledge

    who = user.email if getattr(user, "email", None) else str(user.id)
    return acknowledge(db, actor=who)


@router.post("/bridge/operational-mode/ack")
def bridge_ack_operational_mode(db: Session = Depends(get_db), _: User = Depends(staff_user)):
    from app.forge.operational_mode import acknowledge

    return acknowledge(db, actor="forge-command-bridge")


@router.get("/audit")
def command_audit(assignment: str = "", limit: int = 100, _: User = Depends(staff_user)):
    from app.forge import audit

    return {"schema": audit.SCHEMA, "entries": audit.recent(min(max(limit, 1), 200), assignment=assignment[:80] or None)}


@router.post("/bridge/submission-grant/revoke")
def revoke_submissions(_: User = Depends(admin_user)):
    session = load_session()
    session.revoke_grant()
    save_session(session)
    return session.to_dict()


@router.get("/status-document")
def status_document(db: Session = Depends(get_db), _: User = Depends(staff_user)):
    """The same consolidated document the bridge publishes to Dropbox, built from stored records."""
    from app.forge.developer_status import load_heartbeat
    from app.forge.status_document import build_status_document

    session = _session_payload(db)
    root = session_file_path().parent
    state_path = root / "bridge-state.json"
    state: dict = {}
    if state_path.is_file():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            state = {}
    claude = next((c for c in session.get("developers") or [] if c["id"] == "claude"), {})
    keys = list((state.get("tracked") or {}).keys())
    rows = {
        row.key: assignment_view(row)
        for row in db.scalars(select(ForgeCommandAssignment).where(ForgeCommandAssignment.key.in_(keys))).all()
    } if keys else {}
    from app.forge.dropbox_heartbeat import claude_progress_report, dropbox_heartbeat

    return build_status_document(
        session=session,
        state=state if isinstance(state, dict) else {},
        activity=session.get("cursor_execution"),
        cursor_heartbeat=load_heartbeat(root / "cursor-heartbeat.json"),
        claude_heartbeat=load_heartbeat(root / "claude-heartbeat.json") or dropbox_heartbeat(db, "claude") or {"at": claude.get("last_heartbeat")},
        claude_report=claude_progress_report(db),
        rows=rows,
    )


@router.post("/bridge/heartbeat")
def bridge_heartbeat(body: BridgeHeartbeatIn, _: User = Depends(staff_user)):
    session = load_session()
    session.apply_expiration()
    session.bridge_last_seen_at = datetime.now(UTC).replace(microsecond=0).isoformat()
    session.bridge_pending_count = body.pending_count
    if body.cleared_check_now:
        session.consume_check_now()
    save_session(session)
    return session.to_dict()
