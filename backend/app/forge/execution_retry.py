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


def request_retry(db: Session, row: ForgeCommandAssignment, *, actor: str, session: dict[str, Any]) -> dict[str, Any]:
    """Queue a new execution attempt for an existing assignment key."""
    from app.forge.dropbox_schema import parse_assignment_body
    from app.forge.execution_profiles import is_recoverable_failure
    from app.forge.submission import authorize_development

    envelope = parse_assignment_body(row.assignment) or {}
    if envelope.get("operation") != "assignment":
        raise ValueError("only_development_assignments")
    state = load_bridge_state()
    meta = (state.get("tracked") or {}).get(row.key)
    if not meta:
        raise ValueError("not_tracked")
    if meta.get("running"):
        raise ValueError("already_running")
    attempts = list((row.lifecycle_meta or {}).get("execution_attempts") or [])
    failed_row = row.status == "failed" or (
        row.status == "done" and "max turns" in str(row.result or "").lower()
    )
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
        if row.status == "done":
            row.status = "failed"
            row.lifecycle_state = "FAILED"
        row.updated_at = datetime.now(UTC)
        db.commit()
    if not failed_row and row.status != "open":
        raise ValueError("not_failed")
    if meta.get("result_published") or failed_row:
        last = (row.lifecycle_meta or {}).get("last_execution") or (attempts[-1] if attempts else {})
        profile_key = last.get("profile_key") or meta.get("profile_key") or "scratch_simple"
        exit_code = last.get("exit_code")
        if exit_code is None:
            exit_code = meta.get("exit_code")
        if not is_recoverable_failure(str(row.result or ""), exit_code, profile_key):
            raise ValueError("not_recoverable")
    max_retries = 2
    if len(attempts) >= max_retries + 1:
        raise ValueError("retry_limit")
    op_mode = (session.get("operational_mode") or {}).get("mode") or "STANDBY"
    from app.forge.dropbox_schema import validate_message_payload
    from app.forge.command_session_store import session_file_path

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
    attempt_id = f"att-{uuid.uuid4().hex[:12]}"
    run_dir = session_file_path().parent / "cursor-runs"  # noqa: already imported
    old_run = run_dir / f"{row.key}.json"
    if old_run.is_file():
        archive = run_dir / f"{row.key}.{attempt_id}.json"
        shutil.copy2(old_run, archive)
        old_run.unlink(missing_ok=True)
    scope = envelope.get("scope") or {}
    profile_key, profile_cfg = resolve_profile("assignment", scope.get("kind"), retry=True)
    meta["result_published"] = False
    meta["completed_at"] = None
    meta["running"] = False
    meta["stage"] = "retry_pending"
    meta["retry_attempt_id"] = attempt_id
    state["tracked"][row.key] = meta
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
    limits = CursorLimits.load()
    active = sum(
        1
        for m in (state.get("tracked") or {}).values()
        if m.get("stage") in {"launching", "initialized", "running", "dispatched", "retry_pending"}
        and not m.get("completed_at")
    )
    allowed, reason = allow_cursor_run(limits, row.key, active)
    if not allowed:
        raise ValueError(f"runner_blocked:{reason}")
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