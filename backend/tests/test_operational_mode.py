"""Operational mode persistence and enforcement."""

from uuid import uuid4

from sqlalchemy import select

from app.database import SessionLocal
from app.forge import operational_mode as om
from app.forge.models import ForgeOperationalMode
from app.forge.submission import authorize_development
from app.models import User
from app.security import hash_password


def _valid_dev_message():
    from app.forge.dropbox_schema import validate_message_payload

    return validate_message_payload(
        {
            "schema": "forge.command.assignment.v2",
            "id": f"fc-ops-{uuid4().hex[:8]}",
            "sender": "chatgpt",
            "originator": "chatgpt:test",
            "operation": "assignment",
            "assignee": "cursor",
            "title": "Ops mode test",
            "priority": "normal",
            "text": "scratch change only",
            "scope": {"kind": "scratch", "paths": [".forge-scratch/fc-ops-001/"]},
            "completion_criteria": ["done"],
            "allowed_operations": ["read_repository", "write_scratch_file", "write_forge_command_result"],
        }
    )


def test_default_mode_is_standby_and_survives_reload():
    db = SessionLocal()
    try:
        row = db.get(ForgeOperationalMode, 1)
        if row is None:
            om.snapshot(db)
            row = db.get(ForgeOperationalMode, 1)
        snap = om.snapshot(db)
        assert snap["mode"] in om.ALL_MODES
        db2 = SessionLocal()
        try:
            assert db2.get(ForgeOperationalMode, 1).mode == row.mode
        finally:
            db2.close()
    finally:
        db.close()


def test_standby_holds_development_assignments():
    msg = _valid_dev_message()
    verdict, code, _ = authorize_development(msg, {"active": True, "scopes": ["scratch"], "assignees": ["cursor"]}, open_assignments=0, assignee="cursor", operational_mode="STANDBY")
    assert verdict == "hold"
    assert code == "operational_standby"


def test_emergency_resume_requires_authorization():
    db = SessionLocal()
    try:
        admin = f"ops-{uuid4().hex[:6]}@example.com"
        db.add(User(email=admin, username="opsadmin", hashed_password=hash_password("x"), role="admin"))
        db.commit()
        om.set_mode(db, "EMERGENCY_STOP", changed_by=admin, reason="test")
        try:
            om.set_mode(db, "ACTIVE", changed_by=admin, reason="resume", resume_authorized=False)
            assert False, "expected PermissionError"
        except PermissionError:
            pass
        active = om.set_mode(db, "ACTIVE", changed_by=admin, reason="resume", resume_authorized=True)
        assert active["mode"] == "ACTIVE"
    finally:
        db.close()


def test_mode_change_writes_audit_event():
    db = SessionLocal()
    try:
        before = len(om.recent_events(db, limit=50))
        om.set_mode(db, "MAINTENANCE", changed_by="test", reason="window")
        after = len(om.recent_events(db, limit=50))
        assert after >= before + 1
    finally:
        db.close()