"""Read-only Command Center views. Counts come from stored rows."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.forge.command_lifecycle import HISTORICAL_ASSIGNMENT_KEYS
from app.forge.models import ForgeActionResolution, ForgeAgent, ForgeCommandAssignment, ForgeEvent, ForgeScreenshot
from app.forge.participants import PARTICIPANTS
from app.forge.service import _alerts, _list_state

CLOSED_WITHOUT_EXECUTION = "Closed without execution. This historical assignment was not replayed."
EXPECTED_COMPUTERS = ("HOODOO-NORTH", "HOODOO-BASE", "HOODOO-LAPTOP", "HOODOO-FORGE")


def _display_lifecycle(row: ForgeCommandAssignment, *, execution_failed: bool) -> str:
    life = getattr(row, "lifecycle_state", None) or "QUEUED"
    if execution_failed and life in {"QUEUED", "COMPLETED", "AWAITING_REVIEW"}:
        return "FAILED"
    if row.status == "done" and not execution_failed:
        if life in {"COMPLETED", "ACCEPTED"}:
            return life
        return "AWAITING_REVIEW"
    if row.lifecycle_state == "RETRY_PENDING":
        return "RETRY_PENDING"
    return life


def _assignment_buckets(
    *,
    historical: bool,
    status: str,
    lifecycle_state: str,
    execution_failed: bool,
) -> list[str]:
    buckets = ["all"]
    if historical:
        buckets.append("historical")
    if lifecycle_state == "BLOCKED":
        buckets.append("blocked")
    if execution_failed or status == "failed":
        buckets.append("failed")
    if lifecycle_state == "ACCEPTED":
        buckets.append("accepted")
    if lifecycle_state == "COMPLETED":
        buckets.append("completed")
    if lifecycle_state == "AWAITING_REVIEW" or (
        status == "done" and not execution_failed and lifecycle_state not in {"COMPLETED", "ACCEPTED", "FAILED"}
    ):
        buckets.append("awaiting_review")
    if not historical and (
        status == "open"
        or lifecycle_state in {"QUEUED", "AUTHORIZED", "DISPATCHED", "RUNNING", "RETRY_PENDING", "ACKNOWLEDGED"}
    ):
        buckets.append("active")
    return buckets


def assignment_filter_counts(rows: list[dict]) -> dict[str, int]:
    keys = ("all", "active", "awaiting_review", "accepted", "completed", "failed", "blocked", "historical")
    counts = {key: 0 for key in keys}
    for row in rows:
        for bucket in row.get("filter_buckets") or []:
            if bucket in counts:
                counts[bucket] += 1
    counts["all"] = len(rows)
    return counts


def assignment_view(
    row: ForgeCommandAssignment,
    *,
    session: dict | None = None,
    bridge_meta: dict | None = None,
) -> dict:
    historical = row.key in HISTORICAL_ASSIGNMENT_KEYS
    finished = row.status in {"done", "closed"}
    result_text = str(row.result or "")
    failed = row.status == "failed" or (row.status == "done" and "max turns" in result_text.lower())
    from app.forge.dropbox_schema import parse_assignment_body

    envelope = parse_assignment_body(row.assignment) or {}
    meta_bridge = bridge_meta or {}
    lifecycle_state = _display_lifecycle(row, execution_failed=failed)
    buckets = _assignment_buckets(
        historical=historical,
        status=row.status,
        lifecycle_state=lifecycle_state,
        execution_failed=failed,
    )
    retry_info = {}
    if session is not None:
        from app.forge.execution_retry import assignment_retry_status

        retry_info = assignment_retry_status(row, session, bridge_meta=meta_bridge)
    return {
        "key": row.key,
        "assignment": row.assignment,
        "assignment_text": envelope.get("text"),
        "result": row.result,
        "status": row.status,
        "historical": historical,
        "dispatchable": False if historical or row.status != "open" or failed else True,
        "execution_failed": failed,
        "execution_attempts": retry_info.get("execution_attempts")
        or (row.lifecycle_meta or {}).get("execution_attempts")
        or [],
        "last_execution": (row.lifecycle_meta or {}).get("last_execution"),
        "retry_eligible": retry_info.get("retry_eligible", False),
        "retries_remaining": retry_info.get("retries_remaining"),
        "authorization_blockers": retry_info.get("authorization_blockers") or [],
        "filter_buckets": buckets,
        "participant": envelope.get("recipient") or envelope.get("assignee"),
        "priority": envelope.get("priority"),
        "title": envelope.get("title"),
        "originator": envelope.get("originator") or envelope.get("sender"),
        "operation": envelope.get("operation"),
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "completed_at": row.updated_at.isoformat() if finished and row.updated_at else None,
        "lifecycle_state": lifecycle_state,
        "queue_category": getattr(row, "queue_category", None) or "documentation",
        "workstation": getattr(row, "workstation", None),
        "agent_target": getattr(row, "agent_target", None),
        "lifecycle_meta": getattr(row, "lifecycle_meta", None) or {},
        "bridge_stage": meta_bridge.get("stage"),
    }


def assignment_rows(db: Session) -> list[ForgeCommandAssignment]:
    return list(db.scalars(select(ForgeCommandAssignment).order_by(ForgeCommandAssignment.created_at.desc())).all())


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat()


def _reported(name: str, developers: list[dict] | None) -> dict | None:
    """A computer with no Forge Monitor agent can still be named by a developer's own heartbeat."""
    for card in developers or []:
        if str(card.get("workstation") or "").upper() == name and card.get("last_heartbeat"):
            return card
    return None


def computers(db: Session, workstations: list[dict], developers: list[dict] | None = None) -> list[dict]:
    agents = list(db.scalars(select(ForgeAgent).where(ForgeAgent.revoked_at.is_(None))).all())
    shots = list(db.scalars(select(ForgeScreenshot).order_by(ForgeScreenshot.received_at.desc()).limit(60)).all())
    by_agent: dict = {}
    for shot in shots:
        by_agent.setdefault(shot.agent_pk, []).append(shot)
    listed = []
    seen = set()
    for name in EXPECTED_COMPUTERS:
        agent = next((item for item in agents if name in item.name.upper()), None)
        item = _computer(db, name, agent, workstations, by_agent)
        card = _reported(name, developers) if agent is None else None
        if card is not None:
            who = str(card["id"]).title()
            item.update({
                "connection_state": card["presence"],
                "last_heartbeat": card["last_heartbeat"],
                "activity": {"text": f"{who} is {card['activity']}" + (f" on {card['current_assignment']}" if card.get("current_assignment") else "")},
                "reported_by": f"{who} heartbeat from Forge Command (attended session, no Forge Monitor agent)",
            })
        listed.append(item)
        if agent is not None:
            seen.add(agent.id)
    from app.forge.infrastructure import COMPUTERS

    registered_ids = {aid for item in COMPUTERS for aid in item["agent_ids"]}

    def _belongs_to_registry(agent: ForgeAgent) -> bool:
        if agent.agent_id in registered_ids:
            return True
        return any(agent.name.upper() == item["name"] for item in COMPUTERS)

    for agent in agents:
        if agent.id in seen:
            continue
        if _belongs_to_registry(agent):
            continue
        listed.append(_computer(db, agent.name, agent, workstations, by_agent))
        seen.add(agent.id)
    return listed


def physical_computer_inventory(db: Session) -> dict:
    """Four registered physical computers; credentials and agents are counted separately."""
    from app.forge.infrastructure import build

    infra = build(db)
    summary = infra.get("summary") or {}
    states = {item["name"]: item.get("state") for item in infra.get("computers") or []}
    credentials = list(db.scalars(select(ForgeAgent).where(ForgeAgent.revoked_at.is_(None))).all())
    return {
        "physical_computers": int(summary.get("computers") or len(EXPECTED_COMPUTERS)),
        "physical_computers_online": int(summary.get("online") or 0),
        "physical_computer_states": states,
        "active_credentials": len(credentials),
        "agent_identities": len(PARTICIPANTS) + 1,
        "monitor_registrations": len(credentials),
    }


def _computer(db: Session, name: str, agent: ForgeAgent | None, workstations: list[dict], shots: dict) -> dict:
    if agent is None:
        return {
            "name": name,
            "registered": False,
            "agent_id": None,
            "connection_state": "not_registered",
            "last_heartbeat": None,
            "activity": None,
            "applications": {"state": "not_reported", "items": []},
            "resource_utilization": None,
            "warnings": {"state": "not_reported", "items": []},
            "screenshots": [],
        }
    station = next((item for item in workstations if item.get("agent_id") == agent.agent_id), None)
    from app.forge.service import _latest_document

    status = _latest_document(db, "status", agent.id)
    body = status.body if status is not None and isinstance(status.body, dict) else {}
    applications = _list_state(body, "applications")
    if applications["state"] == "reported":
        applications["items"] = [
            {"name": str(item.get("name") or item.get("id") or "Unnamed")[:80], "state": str(item.get("state") or "not reported")[:80]}
            for item in applications["items"]
            if isinstance(item, dict)
        ]
    resources = body.get("resources") if isinstance(body.get("resources"), dict) else None
    return {
        "name": name if name else agent.name,
        "registered": True,
        "agent_id": agent.agent_id,
        "connection_state": None if station is None else station.get("connection_state"),
        "last_heartbeat": None if station is None else station.get("generated_at_utc"),
        "activity": None if station is None else station.get("task"),
        "applications": applications,
        "resource_utilization": resources,
        "warnings": _alerts(body),
        "screenshots": [
            {
                "id": str(shot.id),
                "kind": shot.kind,
                "app": shot.app_name,
                "captured_at": _iso(shot.captured_at),
                "url": f"/api/v1/forge/screenshots/{shot.id}",
            }
            for shot in shots.get(agent.id, [])[:8]
        ],
    }


def participants(session: dict) -> list[dict]:
    cards = {card.get("id"): card for card in session.get("developers") or []}
    rows = []
    for key, meta in PARTICIPANTS.items():
        card = cards.get(key) or {}
        heartbeat = card.get("last_heartbeat")
        rows.append(
            {
                "id": key,
                "standby": False,
                "role": meta["owns"],
                "enabled": bool(session.get(f"enable_{key}", True)),
                "communication": "automated" if session.get("automated_communication") and session.get("dispatch_allowed") else "manual",
                "telemetry": "heartbeat" if heartbeat else "unavailable",
                "presence": card.get("presence"),
                "activity": card.get("activity"),
                "current_assignment": card.get("current_assignment"),
                "last_heartbeat": heartbeat,
                "last_result": card.get("last_result"),
                "error": card.get("error"),
                "pending": card.get("pending") or [],
                "blockers": card.get("dependencies") or [],
                "completed_assignments": None,
            }
        )
    rows.append(
        {
            "id": "codex",
            "standby": True,
            "role": "Standby. Not an active participant.",
            "enabled": False,
            "communication": "unavailable",
            "telemetry": "unavailable",
            "presence": None,
            "activity": None,
            "current_assignment": None,
            "last_heartbeat": None,
            "last_result": None,
            "error": None,
            "pending": [],
            "blockers": [],
            "completed_assignments": None,
        }
    )
    return rows


def assignment_counts(rows: list[dict]) -> dict:
    dispatchable = sum(1 for row in rows if row.get("dispatchable"))
    historical_open = sum(1 for row in rows if row["status"] == "open" and row["historical"])
    executable_open = sum(1 for row in rows if row["status"] == "open" and not row["historical"])
    return {
        "active": executable_open,
        "dispatchable_open": dispatchable,
        "completed": sum(1 for row in rows if row["status"] == "done"),
        "closed": sum(1 for row in rows if row["status"] == "closed"),
        "historical_open": historical_open,
        "blocked": None,
        "note": "active and dispatchable_open exclude historical keys; historical_open is not executable.",
    }


def activity(
    db: Session,
    session: dict,
    *,
    page: int,
    page_size: int,
    participant: str,
    computer: str,
    event_type: str,
    day: str,
) -> dict:
    items: list[dict] = []
    event_rows = db.execute(
        select(ForgeEvent, ForgeAgent)
        .join(ForgeAgent, ForgeEvent.agent_pk == ForgeAgent.id)
        .order_by(ForgeEvent.received_at.desc())
        .limit(200)
    ).all()
    for event, agent in event_rows:
        items.append(
            {
                "at": _iso(event.ts_utc or event.received_at),
                "type": "event",
                "event_type": event.event_type,
                "participant": event.source,
                "computer": agent.name,
                "summary": event.message or event.event_type,
            }
        )
    for row in assignment_rows(db):
        items.append(
            {
                "at": row.updated_at.isoformat() if row.updated_at else None,
                "type": "assignment",
                "event_type": row.status,
                "participant": None,
                "computer": None,
                "summary": row.key + " · " + row.status,
            }
        )
    resolutions = db.execute(
        select(ForgeActionResolution, ForgeAgent)
        .join(ForgeAgent, ForgeActionResolution.agent_pk == ForgeAgent.id)
        .order_by(ForgeActionResolution.resolved_at.desc())
        .limit(100)
    ).all()
    for resolution, agent in resolutions:
        items.append(
            {
                "at": _iso(resolution.resolved_at),
                "type": "resolution",
                "event_type": resolution.state,
                "participant": None,
                "computer": agent.name,
                "summary": resolution.client_id + " · " + resolution.state,
            }
        )
    screenshots = db.execute(
        select(ForgeScreenshot, ForgeAgent)
        .join(ForgeAgent, ForgeScreenshot.agent_pk == ForgeAgent.id)
        .order_by(ForgeScreenshot.received_at.desc())
        .limit(40)
    ).all()
    for shot, agent in screenshots:
        items.append(
            {
                "at": _iso(shot.captured_at or shot.received_at),
                "type": "screenshot",
                "event_type": shot.kind,
                "participant": None,
                "computer": agent.name,
                "summary": (shot.app_name or shot.kind) + " screenshot",
                "url": f"/api/v1/forge/screenshots/{shot.id}",
            }
        )
    items.append(
        {
            "at": session.get("updated_at") or None,
            "type": "session",
            "event_type": session.get("mode") or "stopped",
            "participant": None,
            "computer": None,
            "summary": "Current session is " + str(session.get("display_status") or session.get("mode") or "stopped") + ". Earlier session changes are not stored.",
        }
    )
    participant_q = participant.strip().lower()
    computer_q = computer.strip().lower()
    type_q = event_type.strip().lower()
    filtered = []
    for item in items:
        if participant_q and participant_q not in str(item.get("participant") or "").lower():
            continue
        if computer_q and computer_q not in str(item.get("computer") or "").lower():
            continue
        if type_q and type_q not in {str(item.get("type") or "").lower(), str(item.get("event_type") or "").lower()}:
            continue
        if day and not str(item.get("at") or "").startswith(day):
            continue
        filtered.append(item)
    filtered.sort(key=lambda item: item.get("at") or "", reverse=True)
    start = max(0, (page - 1) * page_size)
    return {"total": len(filtered), "page": page, "page_size": page_size, "items": filtered[start : start + page_size]}
