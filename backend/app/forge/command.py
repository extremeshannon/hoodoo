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
from app.forge.command_lifecycle import HISTORICAL_ASSIGNMENT_KEYS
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


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _check_key(key: str) -> str:
    cleaned = key.strip()
    if not KEY_RE.fullmatch(cleaned):
        raise HTTPException(status_code=422, detail="Assignment key must be 8 to 80 letters, numbers, or . _ : -")
    return cleaned


def _out(row: ForgeCommandAssignment) -> dict:
    return assignment_view(row)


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
    return _out(row)


@router.get("/assignments")
def list_assignments(
    view: str = "open",
    db: Session = Depends(get_db),
    _: User = Depends(staff_user),
):
    stmt = select(ForgeCommandAssignment).order_by(ForgeCommandAssignment.created_at)
    if view != "all":
        stmt = stmt.where(ForgeCommandAssignment.status == "open")
    rows = db.scalars(stmt).all()
    return {"assignments": [_out(row) for row in rows]}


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
    if row.result_sha256 is not None and row.result_sha256 != digest:
        raise HTTPException(status_code=409, detail="This assignment already has a different result.")
    if row.result is None:
        row.result = body.result
        row.result_sha256 = digest
        row.status = "done"
        row.updated_at = datetime.now(UTC)
        db.commit()
        db.refresh(row)
    return _out(row)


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


def _session_payload(db: Session | None = None) -> dict:
    session = load_session()
    session.apply_expiration()
    save_session(session)
    payload = session.to_dict()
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
    if not claude_heartbeat and db is not None:
        # Nothing copies the heartbeat while the bridge is stopped: read the one Dropbox file, read-only.
        from app.forge.dropbox_heartbeat import dropbox_heartbeat

        claude_heartbeat = dropbox_heartbeat(db, "claude")
        claude_source = "dropbox" if claude_heartbeat else None
    payload["developers"] = developer_cards(
        session=payload,
        activity=activity,
        queues=queues,
        tracked=tracked,
        cursor_heartbeat=load_heartbeat(root / "cursor-heartbeat.json"),
        claude_heartbeat=claude_heartbeat,
    )
    for card in payload["developers"]:
        card["heartbeat_source"] = claude_source if card["id"] == "claude" else None
    return payload


@router.get("/bridge/session")
def get_bridge_session(_: User = Depends(staff_user)):
    return _session_payload()


@router.get("/overview")
def command_overview(db: Session = Depends(get_db), user: User = Depends(staff_user)):
    from app.forge.command_center import assignment_counts, computers, participants
    from app.forge.service import dashboard

    session = _session_payload(db)
    rows = [assignment_view(row) for row in db.scalars(select(ForgeCommandAssignment).order_by(ForgeCommandAssignment.updated_at.desc())).all()]
    monitor = dashboard(db, user)
    owner = monitor.get("owner_actions") or {"state": "not_reported", "open_count": None, "items": []}
    online = sum(1 for item in monitor.get("workstations") or [] if item.get("connection_state") == "online")
    enabled = sum(1 for item in participants(session) if not item["standby"] and item["enabled"])
    return {
        "session": session,
        "participants": participants(session),
        "enabled_participants": enabled,
        "computers": computers(db, monitor.get("workstations") or [], session.get("developers")),
        "connected_computers": online,
        "assignments": assignment_counts(rows),
        "assignment_rows": rows[:12],
        "owner_actions": owner,
        "recent_events": (monitor.get("events") or [])[:8],
        "roadmap": monitor.get("roadmap") or {"state": "not_reported", "phases": [], "plan": []},
        "phase": monitor.get("phase"),
        "milestone": monitor.get("milestone"),
        "alerts": monitor.get("alerts") or {"state": "not_reported", "items": []},
        "screenshots": (monitor.get("screenshots") or [])[:6],
    }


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
def start_bridge_session(_: User = Depends(admin_user)):
    session = load_session()
    session.start()
    save_session(session)
    return session.to_dict()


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
