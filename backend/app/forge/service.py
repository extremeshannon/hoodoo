"""Accept forge.monitor.v1 documents and build the read-only dashboard."""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import threading
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.forge.errors import ForgeReject
from app.forge.models import (
    ForgeActionResolution,
    ForgeAgent,
    ForgeDocument,
    ForgeEvent,
    ForgeNotificationPref,
    ForgeScreenshot,
)
from app.mfg.storage import StorageError, storage_root
from app.models import User

SCHEMA = "forge.monitor.v1"
PRIMARY_AGENT_ID = "forge-agent-51982cd23578"
AGENT_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{3,80}$")
REVISION_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._:-]{0,62})-([0-9]{1,12})$")
EVENT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{7,79}$")
SHA_RE = re.compile(r"^[a-f0-9]{64}$")
STORAGE_KEY_RE = re.compile(r"^forge-monitor/[0-9a-f]{32}\.(jpg|png|webp)$")
IMAGE_KINDS = {"screenshot", "3d", "2d", "artwork"}
MAX_DOCUMENT_BYTES = 1_000_000
MAX_IMAGE_BYTES = 8 * 1024 * 1024
FRESH_PAST = timedelta(minutes=15)
FRESH_FUTURE = timedelta(minutes=2)
EVENT_PAST = timedelta(days=7)
SCREENSHOT_STALE = timedelta(seconds=180)
DEFAULT_OFFLINE_AFTER = 120

_INTERVALS = {
    "heartbeat": 3,
    "status": 10,
    "events": 1,
    "tests": 1,
    "milestones": 1,
    "owner_actions": 1,
    "notifications": 1,
    "alert": 1,
    "screenshot": 2,
}
_limit_lock = threading.Lock()
_next_allowed: dict[tuple[str, str], float] = {}


def reset_limits() -> None:
    with _limit_lock:
        _next_allowed.clear()


def _reserve(agent_id: str, kind: str) -> None:
    wait = _INTERVALS.get(kind, 1)
    now = time.monotonic()
    with _limit_lock:
        key = (agent_id, kind)
        until = _next_allowed.get(key, 0.0)
        if now < until:
            retry = max(1, int(until - now + 0.999))
            raise ForgeReject(429, "rate_limited", "This report arrived faster than the accepted interval.", retry)
        _next_allowed[key] = now + wait


def _sha(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def document_sha(body: dict) -> str:
    raw = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    if len(raw) > MAX_DOCUMENT_BYTES:
        raise ForgeReject(400, "document_too_large", "The document is larger than 1 MB.")
    return _sha(raw)


def parse_revision(value: Any) -> tuple[str, int]:
    if not isinstance(value, str) or not REVISION_RE.fullmatch(value):
        raise ForgeReject(400, "invalid_revision", "Revision must look like instance-counter and increase for each new document.")
    instance, counter = value.rsplit("-", 1)
    return instance, int(counter)


def parse_time(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ForgeReject(400, "invalid_timestamp", f"{field} must be an ISO-8601 timestamp.")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ForgeReject(400, "invalid_timestamp", f"{field} must be an ISO-8601 timestamp.") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _require_fresh(when: datetime, *, limit: timedelta) -> None:
    now = datetime.now(UTC)
    if when > now + FRESH_FUTURE or now - when > limit:
        raise ForgeReject(400, "stale_timestamp", "The report timestamp is outside the accepted window.")


def _text(value: Any, limit: int) -> str:
    if value is None:
        return ""
    text = str(value).replace("\x00", "").strip()
    return text[:limit]


def _schema(body: dict) -> None:
    if body.get("schema_version") != SCHEMA:
        raise ForgeReject(400, "unsupported_schema", "schema_version must be forge.monitor.v1.")


def _matching_agent(body: dict, agent: ForgeAgent) -> None:
    if body.get("agent_id") != agent.agent_id:
        raise ForgeReject(403, "agent_mismatch", "agent_id does not match this credential.")


def issue_token(db: Session, user: User, agent_id: str, name: str) -> dict:
    agent_id = (agent_id or "").strip()
    name = _text(name, 120)
    if not AGENT_ID_RE.fullmatch(agent_id):
        raise ForgeReject(400, "invalid_agent_id", "agent_id must be 3–80 letters, digits, or . _ : -.")
    if not name:
        raise ForgeReject(400, "invalid_name", "Give the computer a display name.")
    raw = "hfm_" + secrets.token_urlsafe(32)
    digest = _sha(raw.encode())
    row = db.scalar(select(ForgeAgent).where(ForgeAgent.agent_id == agent_id))
    if row is None:
        row = ForgeAgent(
            agent_id=agent_id,
            name=name,
            token_hash=digest,
            token_prefix=raw[:12],
            created_by=user.id,
        )
        db.add(row)
    elif row.revoked_at is None:
        raise ForgeReject(409, "agent_exists", "This agent already has an active credential. Revoke it before issuing another.")
    else:
        row.name = name
        row.token_hash = digest
        row.token_prefix = raw[:12]
        row.revoked_at = None
        row.created_by = user.id
    db.commit()
    return {
        "agent_id": row.agent_id,
        "name": row.name,
        "token": raw,
        "token_prefix": row.token_prefix,
        "token_shown_once": True,
    }


def revoke_token(db: Session, agent_id: str) -> dict:
    row = db.scalar(select(ForgeAgent).where(ForgeAgent.agent_id == agent_id))
    if row is None:
        raise ForgeReject(404, "unknown_agent", "No agent is registered with that id.")
    if row.revoked_at is None:
        row.revoked_at = datetime.now(UTC)
        db.commit()
    return {"agent_id": row.agent_id, "revoked": True}


def rotate_token(db: Session, user: User, agent_id: str) -> dict:
    """New credential for an active agent. The registration, history and agent id are unchanged; the old
    credential stops working at once. The new one is shown once."""
    row = db.scalar(select(ForgeAgent).where(ForgeAgent.agent_id == agent_id))
    if row is None:
        raise ForgeReject(404, "unknown_agent", "No agent is registered with that id.")
    if row.revoked_at is not None:
        raise ForgeReject(409, "agent_revoked", "This agent is revoked. Generate a credential to re-enable it.")
    raw = "hfm_" + secrets.token_urlsafe(32)
    row.token_hash = _sha(raw.encode())
    row.token_prefix = raw[:12]
    db.commit()
    return {"agent_id": row.agent_id, "name": row.name, "token": raw, "token_prefix": row.token_prefix, "token_shown_once": True, "rotated": True}


def verify_agent(db: Session, agent_id: str, *, now: datetime | None = None) -> dict:
    """Has this agent's credential actually been used? Reads recorded heartbeats only."""
    moment = now or datetime.now(UTC)
    row = db.scalar(select(ForgeAgent).where(ForgeAgent.agent_id == agent_id))
    if row is None:
        raise ForgeReject(404, "unknown_agent", "No agent is registered with that id.")
    beat = db.scalar(
        select(ForgeDocument).where(ForgeDocument.agent_pk == row.id, ForgeDocument.kind == "heartbeat")
        .order_by(ForgeDocument.generated_at.desc().nullslast(), ForgeDocument.received_at.desc())
        .limit(1)
    )
    body = beat.body if beat is not None and isinstance(beat.body, dict) else {}
    seen = row.last_seen_at
    if seen is not None and seen.tzinfo is None:
        seen = seen.replace(tzinfo=UTC)
    age = int((moment - seen).total_seconds()) if seen else None
    if row.revoked_at is not None:
        state, note = "revoked", "The credential is revoked. Nothing it sends is accepted."
    elif seen is None:
        state, note = "never_connected", "No heartbeat has arrived with this credential yet. Install the collector, then verify again."
    elif age is not None and age <= 180:
        state, note = "connected", "A heartbeat arrived within the last three minutes."
    else:
        state, note = "silent", "This credential was used before, but nothing has arrived for over three minutes."
    return {
        "agent_id": row.agent_id,
        "state": state,
        "note": note,
        "credential_prefix": row.token_prefix,
        "last_seen_at": _iso(row.last_seen_at),
        "seconds_since_last_seen": age,
        "heartbeat_recorded": beat is not None,
        "telemetry_in_heartbeat": isinstance(body.get("telemetry"), dict),
        "computer_reported": str(body.get("computer") or "")[:80] or None,
    }


def list_agents(db: Session) -> dict:
    rows = db.scalars(select(ForgeAgent).order_by(ForgeAgent.created_at)).all()
    return {
        "agents": [
            {
                "agent_id": row.agent_id,
                "name": row.name,
                "token_prefix": row.token_prefix,
                "revoked": row.revoked_at is not None,
                "last_seen_at": _iso(row.last_seen_at),
                "created_at": _iso(row.created_at),
            }
            for row in rows
        ]
    }


def agent_from_token(db: Session, token: str) -> ForgeAgent:
    if not token.startswith("hfm_"):
        raise ForgeReject(401, "unauthorized", "An agent credential is required.")
    row = db.scalar(select(ForgeAgent).where(ForgeAgent.token_hash == _sha(token.encode())))
    if row is None or row.revoked_at is not None:
        raise ForgeReject(401, "unauthorized", "This agent credential is unknown or revoked.")
    return row


def touch(db: Session, agent: ForgeAgent) -> None:
    agent.last_seen_at = datetime.now(UTC)


def accept_document(db: Session, agent: ForgeAgent, kind: str, body: dict, *, when: datetime, revision: str) -> dict:
    _schema(body)
    _matching_agent(body, agent)
    instance, counter = parse_revision(revision)
    digest = document_sha(body)
    existing = db.scalar(
        select(ForgeDocument).where(
            ForgeDocument.agent_pk == agent.id,
            ForgeDocument.kind == kind,
            ForgeDocument.revision == revision,
        ).limit(1)  # unique per (agent, kind, revision); the limit keeps the guard honest
    )
    if existing is not None:
        if existing.body_sha256 != digest:
            raise ForgeReject(409, "revision_conflict", "This revision was already used for a different document.")
        return {"accepted": True, "duplicate": True, "revision": revision}
    previous = db.scalar(
        select(ForgeDocument)
        .where(
            ForgeDocument.agent_pk == agent.id,
            ForgeDocument.kind == kind,
            ForgeDocument.instance == instance,
        )
        .order_by(ForgeDocument.counter.desc())
        .limit(1)
    )
    if previous is not None and counter <= previous.counter:
        raise ForgeReject(409, "revision_not_increasing", "A newer revision from this agent instance is already stored.")
    _reserve(agent.agent_id, kind)
    row = ForgeDocument(
        agent_pk=agent.id,
        kind=kind,
        revision=revision,
        instance=instance,
        counter=counter,
        body=body,
        body_sha256=digest,
        generated_at=when,
        publisher=_text(body.get("publisher"), 40) or None,
        demonstration=bool(body.get("demonstration")),
    )
    db.add(row)
    touch(db, agent)
    db.flush()
    return {"accepted": True, "duplicate": False, "revision": revision}


def accept_heartbeat(db: Session, agent: ForgeAgent, body: dict) -> dict:
    when = parse_time(body.get("ts_utc") or body.get("generated_at_utc"), "ts_utc")
    _require_fresh(when, limit=FRESH_PAST)
    revision = body.get("revision")
    if not isinstance(revision, str):
        raise ForgeReject(400, "invalid_revision", "Heartbeat revision is required.")
    previous = db.scalar(
        select(ForgeDocument)
        .where(ForgeDocument.agent_pk == agent.id, ForgeDocument.kind == "heartbeat")
        .order_by(ForgeDocument.generated_at.desc().nullslast(), ForgeDocument.received_at.desc())
        .limit(1)
    )
    previous_body = dict(previous.body) if previous is not None and isinstance(previous.body, dict) else None
    previous_at = previous.generated_at if previous is not None else None
    result = accept_document(db, agent, "heartbeat", body, when=when, revision=revision)
    if not result["duplicate"]:
        from app.forge import infrastructure

        if previous_at is not None and when > previous_at:
            infrastructure.observe(db, agent, body, previous_body, previous_at, when)
        db.commit()
    return result


def accept_status(db: Session, agent: ForgeAgent, body: dict, idempotency_key: str | None) -> dict:
    when = parse_time(body.get("generated_at_utc"), "generated_at_utc")
    _require_fresh(when, limit=FRESH_PAST)
    revision = body.get("revision")
    if not isinstance(revision, str):
        raise ForgeReject(400, "invalid_revision", "Status revision is required.")
    if idempotency_key and idempotency_key != revision:
        raise ForgeReject(400, "idempotency_mismatch", "Idempotency-Key must match revision.")
    result = accept_document(db, agent, "status", body, when=when, revision=revision)
    if not result["duplicate"]:
        _capture_embedded(db, agent, body)
        db.commit()
    return result


def accept_events(db: Session, agent: ForgeAgent, body: dict, default_type: str | None = None) -> dict:
    _schema(body)
    _matching_agent(body, agent)
    events = body.get("events")
    if not isinstance(events, list) or not events:
        raise ForgeReject(400, "invalid_events", "events must be a non-empty list.")
    created = 0
    duplicates = 0
    for item in events:
        if not isinstance(item, dict):
            raise ForgeReject(400, "invalid_events", "Each event must be an object.")
        state = _upsert_event(db, agent, item, default_type=default_type)
        if state == "created":
            created += 1
        else:
            duplicates += 1
    if created:
        _reserve(agent.agent_id, "events" if default_type is None else default_type)
        touch(db, agent)
    db.commit()
    return {"accepted": True, "created": created, "duplicates": duplicates}


def _capture_embedded(db: Session, agent: ForgeAgent, body: dict) -> None:
    for item in body.get("owner_actions") or []:
        if isinstance(item, dict) and item.get("id"):
            _skip_bad_event(db, agent, {**item, "type": item.get("type") or "action"}, "action")
    for item in body.get("notifications") or []:
        if isinstance(item, dict) and item.get("id"):
            _skip_bad_event(db, agent, item, "alert")


def _skip_bad_event(db: Session, agent: ForgeAgent, item: dict, default_type: str) -> None:
    try:
        _upsert_event(db, agent, item, default_type=default_type)
    except ForgeReject:
        return


def _upsert_event(db: Session, agent: ForgeAgent, item: dict, default_type: str | None) -> str:
    client_id = item.get("id")
    if not isinstance(client_id, str) or not EVENT_ID_RE.fullmatch(client_id):
        raise ForgeReject(400, "invalid_event_id", "Each event id must be 8–80 letters, digits, _ or -.")
    when = None
    if item.get("ts_utc"):
        when = parse_time(item.get("ts_utc"), "ts_utc")
        _require_fresh(when, limit=EVENT_PAST)
    message = _text(item.get("message"), 500)
    alert = default_type == "alert"
    if alert:
        event_type = "alert"
        severity = _normalize_severity(item.get("severity") or item.get("type"))
    else:
        event_type = _text(item.get("type") or default_type or "activity", 40) or "activity"
        severity = None
    source = _text(item.get("source") or "claude", 80) or "claude"
    stored = {
        "id": client_id,
        "ts_utc": item.get("ts_utc"),
        "type": event_type,
        "source": source,
        "message": message,
        "session_id": _text(item.get("session_id"), 80) or None,
    }
    if severity is not None:
        stored["severity"] = severity
    digest = document_sha(stored)
    existing = db.scalar(
        select(ForgeEvent).where(ForgeEvent.agent_pk == agent.id, ForgeEvent.client_id == client_id)
    )
    if existing is not None:
        # Status notifications and POST /alerts share one id. The same message is a retry.
        if alert and existing.message == message:
            return "duplicate"
        if existing.body_sha256 != digest:
            raise ForgeReject(409, "event_conflict", "This event id was already used for a different event.")
        return "duplicate"
    db.add(
        ForgeEvent(
            agent_pk=agent.id,
            client_id=client_id,
            session_id=stored["session_id"],
            ts_utc=when,
            event_type=event_type,
            source=source,
            message=message,
            body=stored,
            body_sha256=digest,
        )
    )
    if event_type in {"owner_action_done", "action_done"}:
        _resolve(db, agent, client_id, origin="agent", user=None)
    return "created"


def _resolve(db: Session, agent: ForgeAgent, client_id: str, *, origin: str, user: User | None) -> None:
    row = db.scalar(
        select(ForgeActionResolution).where(
            ForgeActionResolution.agent_pk == agent.id,
            ForgeActionResolution.client_id == client_id,
        )
    )
    if row is None:
        db.add(
            ForgeActionResolution(
                agent_pk=agent.id,
                client_id=client_id,
                state="resolved",
                resolved_by=None if user is None else user.id,
                origin=origin,
            )
        )
    else:
        row.state = "resolved"
        row.origin = origin
        row.resolved_by = None if user is None else user.id
        row.resolved_at = datetime.now(UTC)


def resolve_owner_action(db: Session, user: User, client_id: str) -> dict:
    if not EVENT_ID_RE.fullmatch(client_id or ""):
        raise ForgeReject(400, "invalid_event_id", "Unknown owner action.")
    event = db.scalar(select(ForgeEvent).where(ForgeEvent.client_id == client_id))
    if event is None or event.event_type not in {"action", "owner", "owner_action"}:
        raise ForgeReject(404, "unknown_action", "That owner action has not been reported.")
    agent = db.get(ForgeAgent, event.agent_pk)
    if agent is None:
        raise ForgeReject(404, "unknown_action", "That owner action has not been reported.")
    _resolve(db, agent, client_id, origin="staff", user=user)
    db.commit()
    return {"id": client_id, "state": "resolved", "origin": "staff"}


def save_pref(db: Session, user: User, in_app: bool) -> dict:
    row = db.get(ForgeNotificationPref, user.id)
    if row is None:
        row = ForgeNotificationPref(user_id=user.id, in_app=in_app)
        db.add(row)
    else:
        row.in_app = in_app
        row.updated_at = datetime.now(UTC)
    db.commit()
    return {"in_app": row.in_app, "push_available": False}


def pref_for(db: Session, user: User) -> dict:
    row = db.get(ForgeNotificationPref, user.id)
    return {"in_app": True if row is None else row.in_app, "push_available": False}


def _image_type(blob: bytes) -> tuple[str, str]:
    if blob.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", "jpg"
    if blob.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", "png"
    if len(blob) >= 12 and blob.startswith(b"RIFF") and blob[8:12] == b"WEBP":
        return "image/webp", "webp"
    raise ForgeReject(400, "unsupported_image", "Screenshots must be JPEG, PNG, or WebP.")


def save_screenshot(
    db: Session,
    agent: ForgeAgent,
    *,
    blob: bytes,
    kind: str,
    app_name: str,
    captured_at_utc: str,
    source: str,
    sha256: str,
) -> dict:
    if kind not in IMAGE_KINDS:
        raise ForgeReject(400, "invalid_kind", "kind must be screenshot, 3d, 2d, or artwork.")
    if not SHA_RE.fullmatch(sha256 or ""):
        raise ForgeReject(400, "invalid_sha256", "sha256 must be 64 lowercase hex characters.")
    if len(blob) > MAX_IMAGE_BYTES:
        raise ForgeReject(400, "image_too_large", "Screenshots must be 8 MB or smaller.")
    content_type, ext = _image_type(blob)
    actual = _sha(blob)
    if actual != sha256:
        raise ForgeReject(400, "sha256_mismatch", "sha256 does not match the image bytes.")
    when = parse_time(captured_at_utc, "captured_at_utc")
    _require_fresh(when, limit=EVENT_PAST)
    existing = db.scalar(
        select(ForgeScreenshot).where(ForgeScreenshot.agent_pk == agent.id, ForgeScreenshot.sha256 == sha256)
    )
    if existing is not None:
        return {"accepted": True, "duplicate": True, "id": str(existing.id)}
    _reserve(agent.agent_id, "screenshot")
    try:
        root = storage_root(get_settings().mfg_storage_root)
    except StorageError as exc:
        raise ForgeReject(exc.status_code, "storage_unavailable", str(exc)) from exc
    key = f"forge-monitor/{uuid.uuid4().hex}.{ext}"
    path = _screenshot_path(root, key)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".part")
    temporary.write_bytes(blob)
    os.replace(temporary, path)
    try:
        os.chmod(path, 0o640)
    except OSError:
        pass
    row = ForgeScreenshot(
        agent_pk=agent.id,
        kind=kind,
        app_name=_text(app_name, 80),
        captured_at=when,
        source=_text(source, 120),
        sha256=sha256,
        storage_key=key,
        content_type=content_type,
        byte_size=len(blob),
    )
    db.add(row)
    touch(db, agent)
    db.commit()
    return {"accepted": True, "duplicate": False, "id": str(row.id)}


def screenshot_file(db: Session, shot_id: str) -> tuple[Path, str]:
    try:
        parsed = uuid.UUID(shot_id)
    except ValueError as exc:
        raise ForgeReject(404, "unknown_screenshot", "That screenshot has not been reported.") from exc
    row = db.get(ForgeScreenshot, parsed)
    if row is None:
        raise ForgeReject(404, "unknown_screenshot", "That screenshot has not been reported.")
    try:
        root = storage_root(get_settings().mfg_storage_root)
    except StorageError as exc:
        raise ForgeReject(exc.status_code, "storage_unavailable", str(exc)) from exc
    return _screenshot_path(root, row.storage_key), row.content_type


def _screenshot_path(root: Path, key: str) -> Path:
    if not STORAGE_KEY_RE.fullmatch(key or ""):
        raise ForgeReject(400, "invalid_storage_key", "Invalid screenshot location.")
    root = root.resolve()
    path = (root / key).resolve()
    try:
        path.relative_to(root / "forge-monitor")
    except ValueError as exc:
        raise ForgeReject(400, "invalid_storage_key", "Invalid screenshot location.") from exc
    return path


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _age(value: datetime | None, now: datetime) -> int | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return max(0, int((now - value.astimezone(UTC)).total_seconds()))


def _latest_document(db: Session, kind: str, agent_pk: uuid.UUID | None = None) -> ForgeDocument | None:
    stmt = select(ForgeDocument).where(ForgeDocument.kind == kind)
    if agent_pk is not None:
        stmt = stmt.where(ForgeDocument.agent_pk == agent_pk)
    return db.scalar(stmt.order_by(ForgeDocument.generated_at.desc().nullslast(), ForgeDocument.received_at.desc()).limit(1))


def _primary_agent(db: Session) -> ForgeAgent | None:
    agents = list(db.scalars(select(ForgeAgent).order_by(ForgeAgent.created_at.asc())).all())
    active = [agent for agent in agents if agent.revoked_at is None]
    for agent in active:
        if agent.agent_id == PRIMARY_AGENT_ID:
            return agent
    for agent in active:
        if _latest_document(db, "status", agent.id) is not None or _latest_document(db, "heartbeat", agent.id) is not None:
            return agent
    return active[0] if active else None


def _freshness(status: ForgeDocument | None, heartbeat: ForgeDocument | None, body: dict, now: datetime) -> tuple[datetime | None, int, int | None, str]:
    stamp = status.generated_at if status is not None else None
    if heartbeat is not None and heartbeat.generated_at is not None and (stamp is None or heartbeat.generated_at > stamp):
        beat_stamp = heartbeat.generated_at
    else:
        beat_stamp = stamp
    offline_after = DEFAULT_OFFLINE_AFTER
    reported_after = _number((heartbeat.body or {}).get("offline_if_older_than_s")) if heartbeat is not None else None
    if reported_after is None:
        reported_after = _number(body.get("offline_after_s"))
    if reported_after is not None and reported_after > 0:
        offline_after = int(reported_after)
    age = _age(beat_stamp, now)
    if age is None:
        connection_state = "not_reported"
    elif age <= offline_after:
        connection_state = "online"
    else:
        connection_state = "stale"
    return beat_stamp, offline_after, age, connection_state


def _parse_optional_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return parse_time(value, "task_time")
    except ForgeReject:
        return None


def _current_task(body: dict, development: dict, status: ForgeDocument | None, connection_state: str, now: datetime, offline_after: int) -> dict:
    text = _text(development.get("task"), 240) or None
    operation = body.get("operation")
    has_operation = (isinstance(operation, str) and bool(operation.strip())) or isinstance(operation, dict)
    if status is None and not text:
        return {"state": "unknown", "text": None, "at": None}
    stamp = _parse_optional_time(development.get("task_started")) or _parse_optional_time(development.get("updated"))
    if stamp is None and status is not None:
        stamp = status.generated_at
    at = _iso(stamp)
    if not text and not has_operation:
        return {"state": "idle", "text": None, "at": at}
    age = _age(stamp, now)
    stale = connection_state == "stale" or (age is not None and age > offline_after)
    return {"state": "last_known" if stale else "current", "text": text, "at": at}


def _workstation(db: Session, agent: ForgeAgent, now: datetime, primary_id: uuid.UUID | None) -> dict:
    status = _latest_document(db, "status", agent.id)
    heartbeat = _latest_document(db, "heartbeat", agent.id)
    body = status.body if status is not None else {}
    development = body.get("development") if isinstance(body.get("development"), dict) else {}
    beat_stamp, _offline_after, age, connection_state = _freshness(status, heartbeat, body, now)
    return {
        "agent_id": agent.agent_id,
        "name": agent.name,
        "primary": agent.id == primary_id,
        "connection_state": connection_state,
        "generated_at_utc": _iso(beat_stamp),
        "age_seconds": age,
        "task": _current_task(body, development, status, connection_state, now, _offline_after),
    }


def _normalize_severity(value: Any) -> str:
    text = _text(value, 40).lower()
    if text in {"critical", "error", "fatal", "severe", "high"}:
        return "critical"
    if text in {"warning", "warn", "medium"}:
        return "warning"
    return "info"


def _number(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value)


def _count_block(value: Any) -> dict:
    if not isinstance(value, dict):
        return {"state": "not_reported", "passed": None, "failed": None, "running": None, "total": None}
    present = {key: _number(value.get(key)) for key in ("passed", "failed", "running") if key in value and _number(value.get(key)) is not None}
    if not present:
        return {"state": "not_reported", "passed": None, "failed": None, "running": None, "total": None}
    total = sum(present.values())
    return {
        "state": "reported",
        "passed": present.get("passed"),
        "failed": present.get("failed"),
        "running": present.get("running"),
        "total": total,
    }


def _progress(value: Any) -> int | None:
    if isinstance(value, dict):
        value = value.get("percent")
    number = _number(value)
    if number is None:
        return None
    return max(0, min(100, number))


def dashboard(db: Session, user: User) -> dict:
    now = datetime.now(UTC)
    primary = _primary_agent(db)
    status = _latest_document(db, "status", None if primary is None else primary.id)
    heartbeat = _latest_document(db, "heartbeat", None if primary is None else primary.id)
    body = status.body if status is not None else {}
    development = body.get("development") if isinstance(body.get("development"), dict) else {}
    beat_stamp, offline_after, age, connection_state = _freshness(status, heartbeat, body, now)
    publisher = status.publisher if status is not None else None
    demonstration = bool(status.demonstration) if status is not None else False
    tests = _count_block(development.get("tests") if "tests" in development else None)
    operation = body.get("operation")
    progress_text = _text(body.get("progress"), 240) if isinstance(body.get("progress"), str) else None
    if isinstance(operation, str):
        operation_view = {"state": "reported", "application": _text(development.get("application"), 80) or None, "summary": _text(operation, 240), "detail": _text(development.get("next_operation"), 240), "progress": _progress(body.get("progress")), "progress_text": progress_text}
    elif isinstance(operation, dict):
        operation_view = {
            "state": "reported",
            "application": _text(operation.get("application") or operation.get("app") or development.get("application"), 80) or None,
            "summary": _text(operation.get("summary") or operation.get("task") or operation.get("name"), 240),
            "detail": _text(operation.get("detail") or development.get("next_operation"), 400),
            "progress": _progress(operation.get("progress") if "progress" in operation else body.get("progress")),
            "progress_text": progress_text,
        }
    elif status is None:
        operation_view = {"state": "not_reported", "application": None, "summary": "", "detail": "", "progress": None, "progress_text": None}
    else:
        operation_view = {
            "state": "reported" if progress_text or development.get("task") else "not_reported",
            "application": _text(development.get("application"), 80) or None,
            "summary": progress_text or _text(development.get("task"), 240),
            "detail": _text(development.get("next_operation"), 240),
            "progress": None,
            "progress_text": progress_text,
        }
    applications = _list_state(body, "applications")
    if applications["state"] == "reported":
        applications["items"] = [_application(item) for item in applications["items"] if isinstance(item, dict)]
    roadmap = _roadmap(body, development)
    owner = _owner_actions(db, body, status.agent_pk if status is not None else None)
    alerts = _alerts(body)
    shot_query = select(ForgeScreenshot)
    if primary is not None:
        shot_query = shot_query.where(ForgeScreenshot.agent_pk == primary.id)
    shots = db.scalars(shot_query.order_by(ForgeScreenshot.captured_at.desc().nullslast()).limit(24)).all()
    event_rows = db.execute(
        select(ForgeEvent, ForgeAgent)
        .join(ForgeAgent, ForgeEvent.agent_pk == ForgeAgent.id)
        .order_by(ForgeEvent.ts_utc.desc().nullslast(), ForgeEvent.received_at.desc())
        .limit(80)
    ).all()
    current_task = _current_task(body, development, status, connection_state, now, offline_after)
    workstations = [_workstation(db, agent, now, primary.id if primary is not None else None) for agent in db.scalars(select(ForgeAgent).where(ForgeAgent.revoked_at.is_(None)).order_by(ForgeAgent.created_at.asc())).all()]
    uptime = _number((heartbeat.body or {}).get("uptime_s")) if heartbeat is not None else None
    if uptime is None:
        uptime = _number(body.get("monitor_uptime_s"))
    return {
        "schema_version": "forge.monitor.dashboard.v1",
        "reported": status is not None or heartbeat is not None,
        "connection": {
            "state": connection_state,
            "generated_at_utc": _iso(beat_stamp),
            "age_seconds": age,
            "offline_after_seconds": offline_after if age is not None else None,
            "publisher": publisher,
            "reported_state": _text(body.get("computer_state"), 40) or None,
            "agent_id": None if primary is None else primary.agent_id,
            "workstation_name": None if primary is None else primary.name,
            "session_id": _text(body.get("session_id") or development.get("session") or development.get("session_id"), 80) or None,
            "demonstration": demonstration,
            "uptime_seconds": uptime,
        },
        "phase": _text(development.get("phase"), 80) or None,
        "milestone": _text(development.get("milestone"), 120) or None,
        "task": current_task["text"],
        "current_task": current_task,
        "workstations": workstations,
        "operation": operation_view,
        "tests": tests,
        "applications": applications,
        "bridges": _list_state(body, "bridges"),
        "events": [
            {
                "id": row.client_id,
                "ts_utc": _iso(row.ts_utc),
                "type": row.event_type,
                "source": row.source,
                "message": row.message,
                "agent_id": agent.agent_id,
                "agent_name": agent.name,
            }
            for row, agent in event_rows
        ],
        "screenshots": [
            {
                "id": str(row.id),
                "kind": row.kind,
                "app": row.app_name,
                "captured_at_utc": _iso(row.captured_at),
                "age_seconds": _age(row.captured_at, now),
                "stale": (_age(row.captured_at, now) or 0) > int(SCREENSHOT_STALE.total_seconds()),
                "source": row.source,
                "url": f"/api/v1/forge/screenshots/{row.id}",
            }
            for row in shots
        ],
        "owner_actions": owner,
        "alerts": alerts,
        "roadmap": roadmap,
        "commands": {"pull_enabled": False, "items": []},
        "notifications": pref_for(db, user),
    }


def _list_state(body: dict, key: str) -> dict:
    if key not in body or body.get(key) is None:
        return {"state": "not_reported", "items": []}
    items = body.get(key)
    if not isinstance(items, list):
        return {"state": "not_reported", "items": []}
    return {"state": "reported", "items": items}


def _application(item: dict) -> dict:
    return {
        "id": _text(item.get("id"), 80),
        "name": _text(item.get("name") or item.get("id"), 80) or "Unnamed",
        "module": _text(item.get("module"), 80),
        "state": _text(item.get("state"), 80) or "not reported",
        "detail": _text(item.get("detail"), 160),
    }


def _roadmap(body: dict, development: dict) -> dict:
    phases = body.get("roadmap")
    plan = development.get("plan") if isinstance(development.get("plan"), list) else None
    if plan is None and isinstance(development.get("remaining_tasks"), list):
        plan = development.get("remaining_tasks")
    if not isinstance(phases, list) and plan is None and not development:
        return {"state": "not_reported", "phases": [], "plan": []}
    clean_phases = []
    if isinstance(phases, list):
        for item in phases:
            if not isinstance(item, dict):
                continue
            clean_phases.append(
                {
                    "name": _text(item.get("name") or item.get("phase"), 80) or "Unnamed",
                    "status": _text(item.get("status"), 40) or "not reported",
                    "progress": _progress(item.get("progress")),
                }
            )
    return {
        "state": "reported" if clean_phases or plan is not None or development else "not_reported",
        "phases": clean_phases,
        "plan": [_text(item, 160) for item in plan] if plan is not None else [],
        "phase": _text(development.get("phase"), 80) or None,
        "milestone": _text(development.get("milestone"), 120) or None,
    }


def _owner_actions(db: Session, body: dict, agent_pk) -> dict:
    if "owner_actions" not in body or body.get("owner_actions") is None:
        return {"state": "not_reported", "open_count": None, "items": []}
    raw = body.get("owner_actions")
    if not isinstance(raw, list):
        return {"state": "not_reported", "open_count": None, "items": []}
    resolutions = {}
    if agent_pk is not None:
        for row in db.scalars(select(ForgeActionResolution).where(ForgeActionResolution.agent_pk == agent_pk)).all():
            resolutions[row.client_id] = row
    items = []
    open_count = 0
    for item in raw:
        if isinstance(item, str):
            item = {"message": item}
        if not isinstance(item, dict):
            continue
        client_id = _text(item.get("id"), 80)
        resolution = resolutions.get(client_id)
        agent_done = _text(item.get("state") or item.get("type"), 40) in {"done", "resolved", "owner_action_done"}
        resolved = agent_done or (resolution is not None and resolution.state == "resolved")
        if not resolved:
            open_count += 1
        items.append(
            {
                "id": client_id or None,
                "message": _text(item.get("message") or item.get("action"), 500) or "Owner action",
                "state": "resolved" if resolved else "open",
                "origin": None if resolution is None else resolution.origin,
            }
        )
    return {"state": "reported", "open_count": open_count, "items": items}


def _alerts(body: dict) -> dict:
    if not any(key in body for key in ("notifications", "warnings", "errors")):
        return {"state": "not_reported", "critical": None, "warning": None, "info": None, "items": []}
    items = []
    for item in body.get("notifications") or []:
        if isinstance(item, str):
            items.append({"id": None, "severity": "info", "reported_severity": None, "message": _text(item, 500), "ts_utc": None})
            continue
        if isinstance(item, dict):
            reported = _text(item.get("severity") or item.get("type"), 40).lower() or None
            items.append(
                {
                    "id": _text(item.get("id"), 80) or None,
                    "severity": _normalize_severity(reported),
                    "reported_severity": reported,
                    "message": _text(item.get("message"), 500),
                    "ts_utc": item.get("ts_utc") if isinstance(item.get("ts_utc"), str) else None,
                }
            )
    for item in body.get("warnings") or []:
        items.append({"id": None, "severity": "warning", "reported_severity": "warning", "message": _text(item, 500), "ts_utc": None})
    for item in body.get("errors") or []:
        items.append({"id": None, "severity": "critical", "reported_severity": "error", "message": _text(item, 500), "ts_utc": None})
    return {
        "state": "reported",
        "critical": sum(1 for item in items if item["severity"] == "critical"),
        "warning": sum(1 for item in items if item["severity"] == "warning"),
        "info": sum(1 for item in items if item["severity"] == "info"),
        "items": items[:40],
    }


def _count_rows(db: Session, model) -> int:
    from sqlalchemy import func

    return int(db.scalar(select(func.count()).select_from(model)) or 0)


def home_summary(db: Session, user: User) -> dict:
    """Staff home. Counts come from stored rows. Missing modules stay unavailable."""
    from sqlalchemy import func

    from app.mfg.equipment_models import MfgEquipment
    from app.mfg.models import MfgFile, MfgProduct, MfgRemoteFile
    from app.mfg.sales_models import MfgSalesOrder
    from app.mfg.setup import implementation_center
    from app.mfg.work_order_models import MfgWorkOrder
    from app.models import Order, Product

    center = implementation_center(db)
    by_key = {row["key"]: row for row in center["sections"]}
    stages = {"production": 0, "in_work": 0, "archive": 0}
    unstaged = 0
    for stage, total in db.execute(select(MfgProduct.organization_stage, func.count()).group_by(MfgProduct.organization_stage)).all():
        if stage in stages:
            stages[stage] = int(total)
        else:
            unstaged += int(total)
    work_orders = [
        {"status": str(status), "count": int(total)}
        for status, total in db.execute(select(MfgWorkOrder.status, func.count()).group_by(MfgWorkOrder.status)).all()
    ]
    monitor = dashboard(db, user)
    services = center["services"]
    requirements = center["checklist"]["by_status"]

    def stored(key: str, href: str, note: str) -> dict:
        row = by_key.get(key) or {}
        count = row.get("count")
        if count is None:
            return {"state": "not_available", "count": None, "href": href, "note": note}
        return {"state": "recorded" if count else "none_recorded", "count": int(count), "href": href, "note": note}

    shop_orders = _count_rows(db, Order)
    sales_orders = _count_rows(db, MfgSalesOrder)
    return {
        "schema_version": "forge.home.v1",
        "brand": {
            "name": "Hoodoo Forge",
            "descriptor": "Intelligent Design & Manufacturing",
            "tagline": "From imagination to manufacturing",
            "registered_trademark": False,
        },
        "modules": [
            {"id": "forge.monitor", "name": "Forge Monitor", "state": "available", "href": "/forge/monitor"},
            {"id": "forge.vault", "name": "Forge Vault", "state": "available", "href": "/forge/vault", "note": "Uses the existing product and file pages. There is no second filing system."},
            {"id": "forge.materials", "name": "Forge Materials", "state": "available", "href": "/forge/materials"},
            {"id": "forge.paw", "name": "Forge Paw", "state": "available", "href": "/forge/products?q=UPC-CFG", "note": "Ultimate Paw Covers are snowmachine handlebar gauntlets."},
            {"id": "forge.admin", "name": "Agent credential", "state": "available", "href": "/forge/agents"},
            {"id": "forge.config", "name": "Forge Config", "state": "available", "href": "/forge/config", "note": "Stored configurator and product options. No sizes were added."},
            {"id": "forge.fit", "name": "Forge Fit", "state": "available", "href": "/forge/fit", "note": "Stored measurements only. No size chart was added."},
            {"id": "forge.flow", "name": "Forge Flow", "state": "available", "href": "/forge/flow", "note": "Stored orders and work orders. Connectors are not operational."},
            {"id": "forge.connect", "name": "Forge Connect", "state": "not_available", "href": "/forge/connect", "note": "No connector jobs are stored. CLO3D and the other connectors are not operational."},
            {"id": "forge.patterns", "name": "Stored patterns", "state": "available", "href": "/forge/patterns", "note": "Stored pattern rows. This page does not approve patterns or add sizes."},
            {"id": "forge.suppliers", "name": "Suppliers", "state": "available", "href": "/forge/suppliers", "note": "Stored supplier rows. Missing contact fields stay not recorded."},
            {"id": "forge.requirements", "name": "Requirements", "state": "available", "href": "/forge/requirements", "note": "Stored checklist statuses. No completion percentage is calculated."},
            {"id": "forge.approve", "name": "Forge Approve", "state": "available", "href": "/forge/approve", "note": "Stored revisions and releases. This page does not approve anything."},
            {"id": "forge.cost", "name": "Forge Cost", "state": "available", "href": "/forge/cost", "note": "Stored BOM and cost rows. Unknown costs stay not configured."},
            {"id": "forge.qc", "name": "Forge QC", "state": "available", "href": "/forge/qc", "note": "Stored inspections. No pass rate is calculated."},
            {"id": "forge.stitch", "name": "Forge Stitch", "state": "not_available", "href": "/forge/stitch", "note": "Planned embroidery module. No Wilcom connector is operational."},
        ],
        "sections": {
            "orders": {
                "state": "recorded" if shop_orders or sales_orders else "none_recorded",
                "shop_orders": shop_orders,
                "sales_orders": sales_orders,
                "href": "/forge/orders",
                "note": "Stored shop orders and manufacturing sales orders.",
            },
            "production": {
                "state": "recorded" if sum(stages.values()) or work_orders else "none_recorded",
                "work_orders": work_orders,
                "organization": stages,
                "unstaged_products": unstaged,
                "href": "/forge/production",
                "note": "Stored work orders. Organization stages stay on the product list.",
            },
            "products": {
                "state": "recorded",
                "shop_products": _count_rows(db, Product),
                "manufacturing_products": int((by_key.get("products") or {}).get("count") or 0),
                "href": "/forge/products",
                "note": "Shop products and manufacturing products stay separate. No geometry was added.",
            },
            "files": {
                "state": "recorded" if _count_rows(db, MfgFile) or _count_rows(db, MfgRemoteFile) else "none_recorded",
                "stored_files": _count_rows(db, MfgFile),
                "linked_files": _count_rows(db, MfgRemoteFile),
                "href": "/forge/vault",
                "note": "Existing file records. Approved masters are not auto-approved from this page.",
            },
            "development": {
                "state": "recorded" if requirements else "none_recorded",
                "requirements_by_status": requirements,
                "href": "/forge/requirements",
                "note": "Stored requirement statuses. No completion percentage is calculated.",
            },
            "materials": stored("materials", "/forge/materials", "Material rows already stored. Missing cost or stock stays unknown."),
            "equipment": {
                **stored("equipment", "/forge/equipment", "Nothing is stored in the equipment library yet." if _count_rows(db, MfgEquipment) == 0 else "Stored equipment rows."),
                "stated": [
                    {"name": "Epson SureColor F6200", "known": "Nominal width 44 inches.", "unknown": "Cost, inventory, and calibration are not recorded."},
                    {"name": "Industrial CO2 laser", "known": "Nominal 80W. Bed 1600 × 1000 mm. Automatic feed.", "unknown": "Ruida controller model is unverified. Cost and calibration are not recorded."},
                    {"name": "Heat transfer", "known": None, "unknown": "Specifications are pending."},
                ],
            },
            "approvals": stored("releases", "/forge/orders?tab=approvals", "Product releases already stored. This page does not approve anything."),
            "quality": stored("quality", "/forge/qc", "Inspection rows already stored. No tolerances were added."),
            "scheduling": {"state": "not_available", "count": None, "href": None, "note": "No scheduling records are stored."},
        },
        "monitoring": {
            "state": monitor["connection"]["state"],
            "publisher": monitor["connection"]["publisher"],
            "demonstration": monitor["connection"]["demonstration"],
            "age_seconds": monitor["connection"]["age_seconds"],
            "agent_id": monitor["connection"]["agent_id"],
            "href": "/forge/monitor",
            "note": "Shows only what an agent has posted.",
        },
        "owner_actions": monitor["owner_actions"],
        "administration": {
            "public_storefront": services["public_storefront"],
            "live_payments_enabled": services["live_payments_enabled"],
            "email_delivery": services["email_delivery"],
            "settings_href": "/manufacturing#settings",
            "credential_href": "/forge/agents",
        },
        "connectors": {
            "state": "not_available",
            "href": "/forge/connect",
            "names": ["CLO3D", "Illustrator", "Photoshop", "InDesign", "Wasatch", "LightBurn", "vision", "nesting", "Wilcom"],
            "note": "These connectors are not operational on the website. No connector jobs are stored.",
        },
    }


def _decimal(value: Any) -> str | None:
    if value is None:
        return None
    return format(value, "f")


def vault_summary(db: Session) -> dict:
    """Read existing products and files. Does not create a second filing system."""
    from app.mfg.models import MfgFile, MfgFileVersion, MfgProduct, MfgProductFile, MfgRemoteFile

    stages = {"production": 0, "in_work": 0, "archive": 0, "unstaged": 0}
    products = []
    for product in db.scalars(select(MfgProduct).order_by(MfgProduct.code)).all():
        stage = product.organization_stage if product.organization_stage in {"production", "in_work", "archive"} else "unstaged"
        stages[stage] += 1
        products.append(
            {
                "id": str(product.id),
                "code": product.code,
                "name": product.name,
                "organization_stage": product.organization_stage,
                "href": f"/forge/products/{product.id}",
            }
        )
    latest: dict = {}
    for version in db.scalars(select(MfgFileVersion).order_by(MfgFileVersion.version_number.desc())).all():
        latest.setdefault(version.file_id, version)
    linked_versions = {row.file_version_id for row in db.scalars(select(MfgRemoteFile)).all()}
    links_by_file: dict = {}
    for link, product in db.execute(
        select(MfgProductFile, MfgProduct).join(MfgProduct, MfgProduct.id == MfgProductFile.product_id)
    ).all():
        links_by_file.setdefault(link.file_id, []).append(
            {
                "product_id": str(product.id),
                "product_code": product.code,
                "product_name": product.name,
                "role": link.role,
                "organization_stage": link.organization_stage,
                "href": f"/forge/products/{product.id}?tab=files",
            }
        )
    remote_by_version = {row.file_version_id: row for row in db.scalars(select(MfgRemoteFile)).all()}
    files = []
    for row in db.scalars(select(MfgFile).order_by(MfgFile.title)).all():
        version = latest.get(row.id)
        remote = None if version is None else remote_by_version.get(version.id)
        missing = bool(remote and (remote.missing or remote.deleted_remote))
        files.append(
            {
                "id": str(row.id),
                "title": row.title,
                "filename": None if version is None else version.original_filename,
                "version_id": None if version is None else str(version.id),
                "version_status": None if version is None else version.status,
                "byte_size": None if version is None else version.byte_size,
                "remote_linked": False if version is None else version.id in linked_versions,
                "missing": missing,
                "content_href": None if version is None or missing else f"/api/mfg/file-versions/{version.id}/content",
                "links": links_by_file.get(row.id, []),
            }
        )
    return {
        "schema_version": "forge.vault.v1",
        "note": "Existing product and file records. Production, In Work, and Archive are unchanged. This page does not approve files.",
        "stages": stages,
        "products": products,
        "files": files,
        "editor_href": "/forge/products",
    }


def materials_summary(db: Session) -> dict:
    """Read stored materials. Missing cost, size, and stock stay null."""
    from app.mfg.models import MfgFabricSpec, MfgMaterial, MfgMaterialCategory, MfgMaterialVariant

    items = []
    for material, category in db.execute(
        select(MfgMaterial, MfgMaterialCategory)
        .join(MfgMaterialCategory, MfgMaterialCategory.id == MfgMaterial.category_id)
        .order_by(MfgMaterial.name)
    ).all():
        variants = []
        for variant in db.scalars(select(MfgMaterialVariant).where(MfgMaterialVariant.material_id == material.id).order_by(MfgMaterialVariant.code)).all():
            spec = db.get(MfgFabricSpec, variant.id)
            variants.append(
                {
                    "code": variant.code,
                    "color": variant.color,
                    "width": _decimal(variant.width),
                    "width_unit": variant.width_unit,
                    "supplier_part_number": variant.supplier_part_number,
                    "content": None if spec is None else spec.content,
                    "weight": None if spec is None else _decimal(spec.weight),
                    "weight_unit": None if spec is None else spec.weight_unit,
                    "purchase_cost": None if spec is None else _decimal(spec.purchase_cost),
                }
            )
        items.append(
            {
                "code": material.code,
                "name": material.name,
                "status": material.status,
                "category": category.name,
                "description": material.description,
                "variants": variants,
            }
        )
    return {
        "schema_version": "forge.materials.v1",
        "count": len(items),
        "inventory": None,
        "note": "Stored material rows. Missing cost, size, content, and stock stay unknown.",
        "items": items,
        "editor_href": "/manufacturing#materials",
    }


def equipment_summary(db: Session) -> dict:
    """Read the equipment library. Stated machine facts are notes, not rows."""
    from app.mfg.equipment_models import MfgEquipment

    items = []
    for row in db.scalars(select(MfgEquipment).order_by(MfgEquipment.name)).all():
        items.append(
            {
                "code": row.code,
                "name": row.name,
                "category": row.category,
                "manufacturer": row.manufacturer,
                "model": row.model,
                "status": row.status,
                "purchase_cost": _decimal(row.purchase_cost),
                "notes": row.notes,
            }
        )
    return {
        "schema_version": "forge.equipment.v1",
        "count": len(items),
        "note": "Library rows are only what is stored. Stated facts are not rows and are not costs.",
        "items": items,
        "stated": [
            {"name": "Epson SureColor F6200", "known": "Nominal width 44 inches.", "unknown": "Cost, inventory, and calibration are not recorded."},
            {"name": "Industrial CO2 laser", "known": "Nominal 80W. Bed 1600 × 1000 mm. Automatic feed.", "unknown": "Ruida controller model is unverified. Cost and calibration are not recorded."},
            {"name": "Heat transfer", "known": None, "unknown": "Specifications are pending."},
        ],
        "editor_href": "/manufacturing#equipment",
    }


def _library(schema: str, note: str, sections: list[dict], editor_href: str | None, state: str | None = None) -> dict:
    recorded = any(section["items"] for section in sections)
    return {
        "schema_version": schema,
        "note": note,
        "state": state or ("recorded" if recorded else "none_recorded"),
        "sections": sections,
        "editor_href": editor_href,
    }


def _lines(title: str, items: list[str], empty: str) -> dict:
    return {"title": title, "items": items, "empty": empty}


def _configured(value: Any) -> str:
    shown = _decimal(value)
    return "not configured" if shown is None else shown


def config_summary(db: Session) -> dict:
    """Read stored configurator and product options. Does not add sizes or patterns."""
    from app.mfg.configurator_models import MfgConfigOption, MfgConfigProduct
    from app.mfg.models import MfgProduct, MfgProductOption, MfgProductOptionValue

    configs = []
    for config, product in db.execute(
        select(MfgConfigProduct, MfgProduct).join(MfgProduct, MfgProduct.id == MfgConfigProduct.product_id).order_by(MfgProduct.code)
    ).all():
        option_count = len(db.scalars(select(MfgConfigOption).where(MfgConfigOption.config_id == config.id)).all())
        configs.append(
            f"{product.code} {product.name} · mode {config.mode} · published {'yes' if config.published else 'no'} · base price {_configured(config.base_price)} · stored options {option_count}"
        )
    options = []
    for option, product in db.execute(
        select(MfgProductOption, MfgProduct).join(MfgProduct, MfgProduct.id == MfgProductOption.product_id).order_by(MfgProduct.code, MfgProductOption.sort_order)
    ).all():
        labels = [row.label for row in db.scalars(select(MfgProductOptionValue).where(MfgProductOptionValue.option_id == option.id).order_by(MfgProductOptionValue.sort_order)).all()]
        options.append(f"{product.code} {option.name}: {', '.join(labels) if labels else 'No values stored'}")
    return _library(
        "forge.config.v1",
        "Stored configurator and product options. No sizes, geometry, or patterns were added. Ultimate Paw Covers are snowmachine handlebar gauntlets.",
        [
            _lines("Configurator products", configs, "No configurator products are stored."),
            _lines("Product options", options, "No product options are stored."),
        ],
        "/manufacturing#products",
    )


def fit_summary(db: Session) -> dict:
    """Read stored measurements. Missing values stay unknown."""
    from app.mfg.configurator_models import MfgMeasurement

    items = []
    for row in db.scalars(select(MfgMeasurement).order_by(MfgMeasurement.name)).all():
        payload = row.payload if isinstance(row.payload, dict) else {}
        if not payload:
            detail = "No stored measurements"
        else:
            parts = []
            for key, value in list(payload.items())[:12]:
                parts.append(f"{key}: unknown" if value is None or value == "" else f"{key}: {value}")
            detail = "; ".join(parts)
        items.append(f"{row.name} · {detail}")
    return _library(
        "forge.fit.v1",
        "Stored measurement records only. No size chart or garment geometry was added.",
        [_lines("Measurements", items, "No measurements are stored.")],
        "/manufacturing#products",
    )


def flow_summary(db: Session) -> dict:
    """Read stored orders and work orders. Does not claim a connector is running."""
    from app.mfg.models import MfgProduct
    from app.mfg.sales_models import MfgSalesOrder
    from app.mfg.work_order_models import MfgWorkCenter, MfgWorkOrder
    from app.models import Order

    shop_orders = _count_rows(db, Order)
    sales_rows = list(db.scalars(select(MfgSalesOrder).order_by(MfgSalesOrder.number)).all())
    sales = [f"{row.number} · {row.status} · {row.fulfillment}" for row in sales_rows]
    work = []
    work_records = []
    for order, product in db.execute(
        select(MfgWorkOrder, MfgProduct).join(MfgProduct, MfgProduct.id == MfgWorkOrder.product_id).order_by(MfgWorkOrder.number)
    ).all():
        work.append(f"{order.number} · {product.code} · {order.status} · quantity {_decimal(order.quantity)}")
        work_records.append({"id": str(order.id), "number": order.number, "product_code": product.code, "status": order.status, "quantity": _decimal(order.quantity)})
    center_rows = list(db.scalars(select(MfgWorkCenter).order_by(MfgWorkCenter.code)).all())
    centers = [f"{row.code} {row.name} · {row.status}" for row in center_rows]
    shop_line = [] if shop_orders == 0 else [f"Shop orders stored: {shop_orders}"]
    body = _library(
        "forge.flow.v1",
        "Stored shop orders, sales orders, and work orders. CLO3D, Illustrator, and the other connectors are not operational.",
        [
            _lines("Shop orders", shop_line, "No shop orders are stored."),
            _lines("Sales orders", sales, "No manufacturing sales orders are stored."),
            _lines("Work orders", work, "No work orders are stored."),
            _lines("Work centers", centers, "No work centers are stored."),
        ],
        "/manufacturing#production",
    )
    body["records"] = {
        "sales_orders": [{"id": str(row.id), "number": row.number, "status": row.status, "fulfillment": row.fulfillment} for row in sales_rows],
        "work_orders": work_records,
        "work_centers": [{"id": str(row.id), "code": row.code, "name": row.name, "status": row.status} for row in center_rows],
    }
    return body


def approve_summary(db: Session) -> dict:
    """Read revision-bound approvals. Does not approve anything."""
    from app.mfg.models import MfgProduct, MfgProductRelease, MfgProductRevision, MfgRevisionRequirement

    revisions = []
    for revision, product in db.execute(
        select(MfgProductRevision, MfgProduct).join(MfgProduct, MfgProduct.id == MfgProductRevision.product_id).order_by(MfgProduct.code, MfgProductRevision.revision_number)
    ).all():
        approved = "not approved" if revision.approved_at is None else _iso(revision.approved_at)
        revisions.append(f"{product.code} revision {revision.revision_number} · {revision.status} · {approved}")
    releases = []
    for release, product, revision in db.execute(
        select(MfgProductRelease, MfgProduct, MfgProductRevision)
        .join(MfgProduct, MfgProduct.id == MfgProductRelease.product_id)
        .join(MfgProductRevision, MfgProductRevision.id == MfgProductRelease.revision_id)
        .order_by(MfgProductRelease.approved_at.desc())
    ).all():
        releases.append(f"{product.code} revision {revision.revision_number} · released {_iso(release.approved_at)}")
    pinned = [f"{row.item_code} {row.title} · {row.status}" for row in db.scalars(select(MfgRevisionRequirement).order_by(MfgRevisionRequirement.item_code).limit(40)).all()]
    return _library(
        "forge.approve.v1",
        "Stored product revisions, releases, and the checklist pinned to a revision. This page does not approve anything.",
        [
            _lines("Revisions", revisions, "No product revisions are stored."),
            _lines("Releases", releases, "No releases are stored."),
            _lines("Pinned requirements", pinned, "No revision-bound requirements are stored."),
        ],
        "/manufacturing#products",
    )


def cost_summary(db: Session) -> dict:
    """Read BOM and cost rows. A missing amount stays not configured."""
    from app.mfg.costing_models import MfgBom, MfgBomLine, MfgBomRevision, MfgCostSnapshot, MfgLaborRate
    from app.mfg.models import MfgProduct

    boms = []
    for bom, product in db.execute(select(MfgBom, MfgProduct).join(MfgProduct, MfgProduct.id == MfgBom.product_id).order_by(MfgProduct.code)).all():
        boms.append(f"{product.code} {bom.name}")
    lines = []
    for line, revision, bom in db.execute(
        select(MfgBomLine, MfgBomRevision, MfgBom).join(MfgBomRevision, MfgBomRevision.id == MfgBomLine.revision_id).join(MfgBom, MfgBom.id == MfgBomRevision.bom_id)
    ).all():
        lines.append(f"{bom.name} revision {revision.revision} · {line.description} · quantity {_decimal(line.quantity)} · {line.role}")
    snapshots = []
    for snap, product in db.execute(
        select(MfgCostSnapshot, MfgProduct).join(MfgProduct, MfgProduct.id == MfgCostSnapshot.product_id).order_by(MfgCostSnapshot.calculated_at.desc())
    ).all():
        snapshots.append(
            f"{product.code} · {snap.cost_state} · material {_configured(snap.material_cost)} · labor {_configured(snap.labor_cost)} · unit {_configured(snap.unit_cost)}"
        )
    rates = [f"{row.name} · hourly {_configured(row.hourly_rate)}" for row in db.scalars(select(MfgLaborRate).order_by(MfgLaborRate.code)).all()]
    return _library(
        "forge.cost.v1",
        "Stored bills of materials and cost snapshots. Unknown costs stay not configured and are not zero.",
        [
            _lines("Bills of materials", boms, "No bills of materials are stored."),
            _lines("BOM lines", lines, "No BOM lines are stored."),
            _lines("Cost snapshots", snapshots, "No cost snapshots are stored."),
            _lines("Labor rates", rates, "No labor rates are stored."),
        ],
        "/manufacturing#products",
    )


def qc_summary(db: Session) -> dict:
    """Read inspections and nonconformances. Does not calculate a pass rate."""
    from app.mfg.models import MfgProduct
    from app.mfg.work_order_models import MfgInspection, MfgNonconformance, MfgWorkOrder

    inspections = []
    inspection_records = []
    for row, order in db.execute(
        select(MfgInspection, MfgWorkOrder).join(MfgWorkOrder, MfgWorkOrder.id == MfgInspection.work_order_id).order_by(MfgWorkOrder.number, MfgInspection.seq)
    ).all():
        tolerance = "unknown" if not row.tolerance else row.tolerance
        inspections.append(f"{order.number} {row.name} · {row.result} · tolerance {tolerance}")
        inspection_records.append({"id": str(row.id), "work_order_id": str(order.id), "work_order": order.number, "name": row.name, "result": row.result, "seq": row.seq, "tolerance": None if not row.tolerance else row.tolerance})
    issues = []
    issue_records = []
    for row, order, product in db.execute(
        select(MfgNonconformance, MfgWorkOrder, MfgProduct)
        .join(MfgWorkOrder, MfgWorkOrder.id == MfgNonconformance.work_order_id)
        .join(MfgProduct, MfgProduct.id == MfgWorkOrder.product_id)
        .order_by(MfgWorkOrder.number)
    ).all():
        issues.append(f"{order.number} {product.code} · {row.disposition} · quantity {_decimal(row.quantity)}")
        issue_records.append({"id": str(row.id), "work_order_id": str(order.id), "work_order": order.number, "product_code": product.code, "disposition": row.disposition, "quantity": _decimal(row.quantity)})
    body = _library(
        "forge.qc.v1",
        "Stored inspections and nonconformances. No pass rate or tolerance was calculated.",
        [
            _lines("Inspections", inspections, "No inspections are stored."),
            _lines("Nonconformances", issues, "No nonconformances are stored."),
        ],
        "/forge/production",
    )
    body["records"] = {"inspections": inspection_records, "nonconformances": issue_records}
    return body


_PLANNED_CONNECTORS = (
    "CLO3D",
    "Illustrator",
    "Photoshop",
    "InDesign",
    "Wasatch",
    "LightBurn",
    "vision",
    "nesting",
    "Wilcom / Forge Stitch",
)


def connect_summary(db: Session) -> dict:
    """No connector job table exists. Do not invent running jobs."""
    del db
    planned = [f"{name} · not operational · no jobs stored" for name in _PLANNED_CONNECTORS]
    return _library(
        "forge.connect.v1",
        "No connector job table exists. Submit, retrieve, ack, progress, cancel, errors, file transfer, and results are a draft for Claude in the Cursor API notes. None of those routes are live.",
        [
            _lines("Connector jobs", [], "No connector jobs are stored."),
            _lines("Planned connectors", planned, "No connectors are listed."),
        ],
        None,
        state="not_available",
    )


def patterns_summary(db: Session) -> dict:
    """Read stored patterns. Does not approve them or add sizes."""
    from app.mfg.models import MfgPattern, MfgPatternSize

    items = []
    for pattern in db.scalars(select(MfgPattern).order_by(MfgPattern.code)).all():
        sizes = db.scalars(select(MfgPatternSize.name).where(MfgPatternSize.pattern_id == pattern.id).order_by(MfgPatternSize.sort_order, MfgPatternSize.name)).all()
        size_text = ", ".join(sizes) if sizes else "no stored size names"
        items.append(f"{pattern.code} {pattern.name} · {pattern.pattern_type} · {pattern.status} · {size_text}")
    return _library(
        "forge.patterns.v1",
        "Stored pattern records only. This page does not approve patterns and does not add sizes or geometry.",
        [_lines("Patterns", items, "No patterns are stored.")],
        "/manufacturing#products",
    )


def suppliers_summary(db: Session) -> dict:
    """Read stored suppliers. A blank contact field stays not recorded."""
    from app.mfg.models import MfgSupplier

    items = []
    for row in db.scalars(select(MfgSupplier).order_by(MfgSupplier.name)).all():
        code = row.code or "no code"
        active = "active" if row.active else "inactive"
        email = "email recorded" if row.email else "email not recorded"
        phone = "phone recorded" if row.phone else "phone not recorded"
        items.append(f"{code} {row.name} · {active} · {email} · {phone}")
    return _library(
        "forge.suppliers.v1",
        "Stored supplier rows. This page does not add prices, terms, or contact details.",
        [_lines("Suppliers", items, "No suppliers are stored.")],
        "/manufacturing",
    )


def requirements_summary(db: Session) -> dict:
    """Read stored requirement statuses. Does not calculate a completion percentage."""
    from app.mfg.models import MfgProductRequirement

    counts = db.execute(
        select(MfgProductRequirement.status, func.count()).group_by(MfgProductRequirement.status).order_by(MfgProductRequirement.status)
    ).all()
    statuses = [f"{status} · {count}" for status, count in counts]
    blocked = [
        f"{row.item_code} {row.title}"
        for row in db.scalars(select(MfgProductRequirement).where(MfgProductRequirement.status == "blocked").order_by(MfgProductRequirement.item_code).limit(40)).all()
    ]
    return _library(
        "forge.requirements.v1",
        "Stored checklist statuses. No completion percentage is calculated. Statuses with no rows are omitted rather than shown as zero.",
        [
            _lines("Statuses", statuses, "No requirements are stored."),
            _lines("Blocked", blocked, "No blocked requirements are stored."),
        ],
        "/manufacturing#products",
    )


def stitch_summary(db: Session) -> dict:
    """Planned module. No Wilcom jobs and no invented stitch data."""
    del db
    return _library(
        "forge.stitch.v1",
        "Forge Stitch is planned only. Wilcom EmbroideryStudio is not connected. No stitch counts, prices, hoop sizes, or thread brands are stored.",
        [_lines("Connector jobs", [], "No Wilcom connector jobs exist.")],
        None,
        state="not_available",
    )
