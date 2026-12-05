"""Forge Command owner session controls (no AI, no Dropbox)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from app.forge.bridge_session import DEFAULT_SESSION_DURATION_S, DevelopmentSession
from app.forge.command_session_store import load_session, save_session
from app.security import create_access_token, hash_password


def test_session_defaults_and_expiration():
    session = DevelopmentSession.defaults()
    assert session.mode == "stopped"
    assert session.automated_communication is False
    assert session.poll_interval_s == 30
    assert session.session_duration_s == DEFAULT_SESSION_DURATION_S
    assert session.poll_inbox_allowed() is False

    started_at = datetime(2026, 1, 1, 12, tzinfo=UTC)
    session.start(started_at)
    assert session.poll_inbox_allowed(started_at) is True
    assert session.dispatch_allowed(started_at) is True

    session.expires_at = (started_at + timedelta(hours=4)).isoformat()
    assert session.apply_expiration(started_at + timedelta(hours=5)) is True
    assert session.mode == "expired"
    assert session.poll_inbox_allowed() is False


def test_pause_stop_and_check_now():
    session = DevelopmentSession.defaults()
    session.start()
    session.pause()
    assert session.mode == "paused"
    assert session.dispatch_allowed() is False
    assert session.accept_new_ai_assignment() is False

    session.request_check_now()
    assert session.single_inbox_scan_allowed() is True

    session.stop()
    assert session.mode == "stopped"
    assert session.check_now_pending is False


def test_bridge_daemon_does_not_call_a_model():
    from app.forge.bridge_daemon import should_dispatch, should_scan_inbox
    from pathlib import Path
    import app.forge.bridge_daemon as daemon

    text = Path(daemon.__file__).read_text(encoding="utf-8")
    assert "openai" not in text.lower()
    assert "subprocess" not in text
    stopped = {"enable_chatgpt": True, "poll_inbox_allowed": False, "check_now_pending": False, "dispatch_allowed": False}
    assert should_scan_inbox(stopped) is False
    assert should_dispatch(stopped) is False
    check = dict(stopped, check_now_pending=True)
    assert should_scan_inbox(check) is True
    assert should_dispatch(check) is False
    running = {"enable_chatgpt": True, "poll_inbox_allowed": True, "check_now_pending": False, "dispatch_allowed": True, "enable_cursor": True}
    assert should_scan_inbox(running) is True
    assert should_dispatch(running) is True


def test_participants_use_separate_adapters():
    from app.forge.adapters import plan_delivery

    cursor = plan_delivery(
        recipient="cursor",
        dispatch_allowed=True,
        recipient_enabled=True,
        already_invoked=False,
        depends_on=(),
        completed_ids=set(),
        cursor_key_present=False,
        cursor_cli_present=False,
    )
    claude = plan_delivery(
        recipient="claude",
        dispatch_allowed=True,
        recipient_enabled=True,
        already_invoked=False,
        depends_on=("fc-readonly-001",),
        completed_ids=set(),
        cursor_key_present=True,
        cursor_cli_present=True,
    )
    ready = plan_delivery(
        recipient="claude",
        dispatch_allowed=True,
        recipient_enabled=True,
        already_invoked=False,
        depends_on=("fc-readonly-001",),
        completed_ids={"fc-readonly-001"},
        cursor_key_present=True,
        cursor_cli_present=True,
    )
    assert cursor.adapter == "cursor_cli"
    assert cursor.invoke_cursor is False
    assert cursor.queue == "cursor"
    assert claude.stage == "blocked"
    assert claude.invoke_cursor is False
    assert ready.adapter == "claude_queue"
    assert ready.reason == "queued_for_claude"
    assert ready.queue == "claude"


def test_dispatch_requires_a_real_cursor_process(tmp_path):
    from app.forge.cursor_delivery import decide_delivery, start_cursor_cli

    stopped = decide_delivery(
        dispatch_allowed=False,
        assignee_enabled=True,
        assignee="cursor",
        already_invoked=False,
        key_present=True,
        cli_present=True,
    )
    assert stopped.invoke is False
    assert stopped.stage == "registered"

    waiting = decide_delivery(
        dispatch_allowed=True,
        assignee_enabled=True,
        assignee="cursor",
        already_invoked=False,
        key_present=False,
        cli_present=False,
    )
    assert waiting.invoke is False
    assert waiting.stage == "queued"
    assert waiting.reason == "cursor_invocation_not_enabled"

    again = decide_delivery(
        dispatch_allowed=True,
        assignee_enabled=True,
        assignee="cursor",
        already_invoked=True,
        key_present=True,
        cli_present=True,
    )
    assert again.invoke is False
    assert again.reason == "already_invoked"

    flag = tmp_path / "ran"
    agent = tmp_path / "agent"
    agent.write_text(f"#!/bin/sh\ntouch {flag}\n", encoding="utf-8")
    agent.chmod(0o755)
    key = tmp_path / "cursor-api.key"
    key.write_text("not-a-live-key\n", encoding="utf-8")
    ready = decide_delivery(
        dispatch_allowed=True,
        assignee_enabled=True,
        assignee="cursor",
        already_invoked=False,
        key_present=True,
        cli_present=True,
    )
    assert ready.invoke is True
    from app.forge.cursor_limits import allow_cursor_run, scrubbed_environment, CursorLimits

    refused, reason = allow_cursor_run(CursorLimits(), "fc-auto-002", 0)
    assert refused is False
    assert reason == "historical_evidence"
    disabled, why = allow_cursor_run(CursorLimits(enabled=False), "fc-new-readonly", 0)
    assert disabled is False and why == "cursor_cli_disabled_by_owner"
    env = scrubbed_environment(str(tmp_path), "/usr/bin")
    assert "DATABASE_URL" not in env
    assert "XAI_API_KEY" not in env
    process = start_cursor_cli(
        "assignment fc-test",
        cwd=str(tmp_path),
        agent_bin=str(agent),
        env=env,
        model="composer-2.5",
        timeout_s=60,
    )
    process.wait(timeout=5)
    assert flag.exists()
    assert process.returncode == 0


def test_assignee_switches():
    session = DevelopmentSession.defaults()
    session.start()
    session.enable_cursor = False
    assert session.assignee_enabled("cursor") is False
    assert session.assignee_enabled("claude") is True


def test_restart_loads_stopped_not_running(monkeypatch, tmp_path):
    monkeypatch.setattr("app.forge.command_session_store.session_file_path", lambda: tmp_path / "session.json")
    saved = DevelopmentSession.defaults()
    saved.stop()
    save_session(saved)

    loaded = load_session()
    assert loaded.mode == "stopped"
    assert loaded.poll_inbox_allowed() is False


def _staff_token(client: TestClient, *, mfg: str) -> str:
    from sqlalchemy import select

    from app.database import SessionLocal
    from app.mfg.models import MfgRole, MfgUserRole
    from app.models import User

    db = SessionLocal()
    try:
        email = f"fc-{uuid4().hex[:8]}@example.com"
        user = User(
            email=email,
            username=email.split("@")[0][:24],
            hashed_password=hash_password("test-pass-123"),
            role="admin" if mfg == "mfg_admin" else "staff",
            full_name="Forge Command",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        role = db.scalar(select(MfgRole).where(MfgRole.code == mfg))
        assert role is not None
        db.add(MfgUserRole(user_id=user.id, role_id=role.id))
        db.commit()
        return create_access_token(user.id, {"cv": int(user.credential_version or 0)})
    finally:
        db.close()


def test_session_api_start_pause_stop(client: TestClient, monkeypatch, tmp_path):
    monkeypatch.setattr("app.forge.command_session_store.session_file_path", lambda: tmp_path / "session.json")

    reader = {"Authorization": f"Bearer {_staff_token(client, mfg='mfg_reader')}"}
    admin = {"Authorization": f"Bearer {_staff_token(client, mfg='mfg_admin')}"}

    initial = client.get("/api/v1/forge/command/bridge/session", headers=reader)
    assert initial.status_code == 200
    assert initial.json()["display_status"] == "stopped"

    denied = client.post("/api/v1/forge/command/bridge/session/start", headers=reader)
    assert denied.status_code == 404

    started = client.post("/api/v1/forge/command/bridge/session/start", headers=admin)
    assert started.status_code == 200
    body = started.json()
    assert body["display_status"] == "running"
    assert body["poll_inbox_allowed"] is True

    paused = client.post("/api/v1/forge/command/bridge/session/pause", headers=admin)
    assert paused.json()["display_status"] == "paused"
    assert paused.json()["poll_inbox_allowed"] is False

    check = client.post("/api/v1/forge/command/bridge/session/check-now", headers=admin)
    assert check.json()["check_now_pending"] is True

    stopped = client.post("/api/v1/forge/command/bridge/session/stop", headers=admin)
    assert stopped.json()["display_status"] == "stopped"

    heartbeat = client.post(
        "/api/v1/forge/command/bridge/heartbeat",
        headers=reader,
        json={"pending_count": 2, "cleared_check_now": True},
    )
    assert heartbeat.status_code == 200
    assert heartbeat.json()["bridge_pending_count"] == 2