"""Controlled assignment execution retries (preserve id and provenance)."""

from __future__ import annotations

import json
import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.forge.cursor_limits import CursorLimits, allow_cursor_run, write_launch_request
from app.forge.execution_profiles import resolve_profile
from app.forge.models import ForgeCommandAssignment

_ACTIVE_STAGES = frozenset({"launching", "initialized", "running", "dispatched", "retry_pending", "queued"})
_MAX_RETRIES = 2


def _state_paths() -> tuple[Path, Path]:
    from app.forge.command_session_store import session_file_path

    root = session_file_path().parent
    return root / "bridge-state.json", root / "cursor-launch"


def load_bridge_state() -> dict[str, Any]:
    path, _ = _state_paths()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        data = {}
    return data if isinstance(data, dict) else {}


def save_bridge_state(state: dict[str, Any]) -> None:
    path, _ = _state_paths()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def active_cursor_count(state: dict[str, Any], *, exclude_key: str | None = None) -> int:
    tracked = state.get("tracked") or {}
    count = 0
    for key, meta in tracked.items():
        if exclude_key and key == exclude_key:
            continue
        if not isinstance(meta, dict):
            continue
        if meta.get("completed_at"):
            continue
        if meta.get("running") or meta.get("stage") in _ACTIVE_STAGES:
            count += 1
    return count


def _failure_text(row: ForgeCommandAssignment, bridge_meta: dict[str, Any] | None = None) -> str:
    meta = bridge_meta or {}
    return str(row.result or meta.get("reason") or "")


def _failed_assignment(row: ForgeCommandAssignment, bridge_meta: dict[str, Any] | None = None) -> bool:
    text = _failure_text(row, bridge_meta).lower()
    if row.status == "failed":
        return True
    if row.status == "done" and "max turns" in text:
        return True
    if row.lifecycle_state == "RETRY_PENDING" and row.result is None:
        attempts = (row.lifecycle_meta or {}).get("execution_attempts") or []
        return bool(attempts)
    return False


def _unstick_retry_pending(state: dict[str, Any], row: ForgeCommandAssignment, meta: dict[str, Any]) -> None:
    """Revert bridge row left in retry_pending when no launch file was written."""
    if meta.get("stage") != "retry_pending" or meta.get("running"):
        return
    _, launch_dir = _state_paths()
    if (launch_dir / f"{row.key}.json").is_file():
        return
    last = (row.lifecycle_meta or {}).get("last_execution")
    meta["stage"] = "failed"
    meta["running"] = False
    if isinstance(last, dict):
        meta["completed_at"] = last.get("at") or meta.get("completed_at")
        meta["reason"] = last.get("failure_reason") or meta.get("reason")
    meta.pop("retry_attempt_id", None)
    state.setdefault("tracked", {})[row.key] = meta
    save_bridge_state(state)


def assignment_retry_status(
    row: ForgeCommandAssignment,
    session: dict[str, Any],
    *,
    bridge_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Read-only retry eligibility for Command Center."""
    from app.forge.dropbox_schema import parse_assignment_body, validate_message_payload
    from app.forge.execution_profiles import is_recoverable_failure
    from app.forge.submission import authorize_development

    attempts = list((row.lifecycle_meta or {}).get("execution_attempts") or [])
    retries_remaining = max(0, _MAX_RETRIES + 1 - len(attempts))
    blockers: list[str] = []
    envelope = parse_assignment_body(row.assignment) or {}
    meta = bridge_meta or {}
    failed_row = _failed_assignment(row, meta)
    if not failed_row:
        blockers.append("not_failed")
    last = (row.lifecycle_meta or {}).get("last_execution") or (attempts[-1] if attempts else {})
    profile_key = (last or {}).get("profile_key") or meta.get("profile_key") or "scratch_simple"
    exit_code = (last or {}).get("exit_code")
    if exit_code is None:
        exit_code = meta.get("exit_code")
    recoverable = failed_row and is_recoverable_failure(_failure_text(row, meta), exit_code, profile_key)
    if failed_row and not recoverable:
        blockers.append("not_recoverable")
    if len(attempts) >= _MAX_RETRIES + 1:
        blockers.append("retry_limit")
        retries_remaining = 0
    if envelope.get("operation") != "assignment":
        blockers.append("only_development_assignments")
    op_mode = (session.get("operational_mode") or {}).get("mode") or "STANDBY"
    try:
        msg = validate_message_payload({**envelope, "schema": envelope.get("schema", "forge.command.assignment.v2")})
        verdict, code, detail = authorize_development(
            msg,
            session.get("development_grant") or {},
            open_assignments=0,
            assignee=msg.assignee or "cursor",
            operational_mode=op_mode,
        )
        if verdict != "allow":
            blockers.append(f"grant_blocked:{code}:{detail}")
    except Exception as exc:
        blockers.append(f"grant_blocked:{exc}")
    state = load_bridge_state()
    limits = CursorLimits.load()
    active = active_cursor_count(state, exclude_key=row.key)
    allowed, reason_code = allow_cursor_run(limits, row.key, active)
    if not allowed:
        blockers.append(f"runner_blocked:{reason_code}")
    if meta.get("running"):
        blockers.append("already_running")
    eligible = failed_row and recoverable and not blockers
    return {
        "retry_eligible": eligible,
        "retries_remaining": retries_remaining,
        "authorization_blockers": blockers,
        "execution_attempts": attempts,
    }


def request_retry(db: Session, row: ForgeCommandAssignment, *, actor: str, session: dict[str, Any]) -> dict[str, Any]:
    """Queue a new execution attempt for an existing assignment key."""
    from app.forge.dropbox_schema import parse_assignment_body, validate_message_payload
    from app.forge.execution_profiles import is_recoverable_failure
    from app.forge.submission import authorize_development
    from app.forge.command_session_store import session_file_path

    envelope = parse_assignment_body(row.assignment) or {}
    if envelope.get("operation") != "assignment":
        raise ValueError("only_development_assignments")
    state = load_bridge_state()
    meta = (state.get("tracked") or {}).get(row.key)
    if not meta:
        raise ValueError("not_tracked")
    if meta.get("running"):
        raise ValueError("already_running")
    _unstick_retry_pending(state, row, meta)
    meta = (state.get("tracked") or {}).get(row.key) or meta

    attempts = list((row.lifecycle_meta or {}).get("execution_attempts") or [])
    failed_row = _failed_assignment(row, meta)
    if failed_row and not attempts and meta.get("exit_code") is not None:
        bridge_attempt = {
            "attempt_id": str(meta.get("invocation_id") or meta.get("registered_at") or "attempt-1"),
            "stage": "failed" if meta.get("exit_code") not in (0, None) else str(meta.get("stage") or "failed"),
            "exit_code": meta.get("exit_code"),
            "duration_s": meta.get("duration_s"),
            "profile_key": meta.get("profile_key") or "scratch_simple",
            "model": meta.get("model"),
            "failure_reason": meta.get("reason"),
            "at": meta.get("completed_at"),
        }
        attempts = [bridge_attempt]
        meta_db = dict(row.lifecycle_meta or {})
        meta_db["execution_attempts"] = attempts
        meta_db["last_execution"] = bridge_attempt
        row.lifecycle_meta = meta_db
        if row.status in {"done", "open"}:
            row.status = "failed"
            row.lifecycle_state = "FAILED"
            if not row.result:
                row.result = bridge_attempt.get("failure_reason")
        row.updated_at = datetime.now(UTC)
        db.commit()
        failed_row = True

    if row.lifecycle_state == "RETRY_PENDING" and row.result is None and attempts:
        row.status = "failed"
        row.lifecycle_state = "FAILED"
        last_fail = attempts[-1].get("failure_reason") if attempts else meta.get("reason")
        if last_fail and not row.result:
            row.result = last_fail
        row.updated_at = datetime.now(UTC)
        db.commit()
        failed_row = True

    if not failed_row and row.status != "open":
        raise ValueError("not_failed")
    if meta.get("result_published") or failed_row:
        last = (row.lifecycle_meta or {}).get("last_execution") or (attempts[-1] if attempts else {})
        profile_key = last.get("profile_key") or meta.get("profile_key") or "scratch_simple"
        exit_code = last.get("exit_code")
        if exit_code is None:
            exit_code = meta.get("exit_code")
        if not is_recoverable_failure(_failure_text(row, meta), exit_code, profile_key):
            raise ValueError("not_recoverable")
    if len(attempts) >= _MAX_RETRIES + 1:
        raise ValueError("retry_limit")

    op_mode = (session.get("operational_mode") or {}).get("mode") or "STANDBY"
    msg = validate_message_payload({**envelope, "schema": envelope.get("schema", "forge.command.assignment.v2")})
    verdict, code, detail = authorize_development(
        msg,
        session.get("development_grant") or {},
        open_assignments=0,
        assignee=msg.assignee or "cursor",
        operational_mode=op_mode,
    )
    if verdict != "allow":
        raise ValueError(f"grant_blocked:{code}:{detail}")

    limits = CursorLimits.load()
    active = active_cursor_count(state, exclude_key=row.key)
    allowed, reason = allow_cursor_run(limits, row.key, active)
    if not allowed:
        raise ValueError(f"runner_blocked:{reason}")

    attempt_id = f"att-{uuid.uuid4().hex[:12]}"
    run_dir = session_file_path().parent / "cursor-runs"
    old_run = run_dir / f"{row.key}.json"
    if old_run.is_file():
        archive_dir = run_dir / "archive"
        archive_dir.mkdir(parents=True, exist_ok=True)
        archive = archive_dir / f"{row.key}.{attempt_id}.json"
        shutil.copy2(old_run, archive)
        old_run.unlink(missing_ok=True)
    scope = envelope.get("scope") or {}
    profile_key, profile_cfg = resolve_profile("assignment", scope.get("kind"), retry=True)

    meta["result_published"] = False
    meta["api_published"] = False
    meta["dropbox_published"] = False
    meta["report_published"] = False
    meta["monitor_published"] = False
    meta["published_attempt_id"] = None
    meta["completed_at"] = None
    meta["running"] = False
    meta["stage"] = "retry_pending"
    meta["retry_attempt_id"] = attempt_id
    state.setdefault("tracked", {})[row.key] = meta
    save_bridge_state(state)

    row.status = "open"
    row.result = None
    row.result_sha256 = None
    row.lifecycle_state = "RETRY_PENDING"
    meta_db = dict(row.lifecycle_meta or {})
    meta_db["execution_attempts"] = attempts
    meta_db["pending_retry_attempt_id"] = attempt_id
    row.lifecycle_meta = meta_db
    row.updated_at = datetime.now(UTC)
    db.commit()

    _, launch_dir = _state_paths()
    write_launch_request(
        launch_dir,
        {
            "id": row.key,
            "attempt_id": attempt_id,
            "model": "composer-2.5",
            "timeout_s": min(profile_cfg["timeout_s"], int(limits.timeout_s or 900)),
            "max_retries": 0,
            "workspace": limits.workspace,
            "operation": "assignment",
            "category": "development",
            "scope": scope,
            "profile": profile_cfg["base_profile"],
            "profile_key": profile_key,
            "max_turns": profile_cfg["max_turns"],
            "allowed_operations": envelope.get("allowed_operations") or [],
            "text": envelope.get("text") or "",
            "retry": True,
        },
    )
    meta["stage"] = "queued"
    state["tracked"][row.key] = meta
    save_bridge_state(state)
    return {"attempt_id": attempt_id, "profile_key": profile_key, "actor": actor}