"""ChatGPT supervisory check-in validation and bridge ingest."""

import json

from app.forge import bridge_daemon as bd
from app.forge.bridge_session import DevelopmentSession
from app.forge.chatgpt_supervision_checkin import CHECKIN_SCHEMA, authorize_checkin, validate_checkin

ROOT = bd.ROOT


class FakeDropbox:
    def __init__(self):
        self.files: dict[str, bytes] = {}

    def upload(self, path, body, mode="add"):
        self.files[path] = body if isinstance(body, bytes) else json.dumps(body).encode()


def test_validate_checkin_envelope():
    data = validate_checkin(
        {
            "schema": CHECKIN_SCHEMA,
            "id": "chatgpt-checkin-20261208-01",
            "sender": "chatgpt",
            "at": "2026-12-08T12:00:00Z",
            "note": "Supervision ok",
        }
    )
    assert data["sender"] == "chatgpt"


def test_heartbeat_form_accepted():
    data = validate_checkin(
        {"schema": "forge.command.heartbeat.v1", "id": "chatgpt", "at": "2026-12-08T12:00:00Z", "note": "ping"}
    )
    assert data["schema"] == CHECKIN_SCHEMA


def test_authorize_when_session_running():
    sess = DevelopmentSession()
    sess.start()
    verdict, code, _ = authorize_checkin(session=sess.to_dict())
    assert verdict == "allow" and code == "supervised_session"


def test_bridge_writes_chatgpt_heartbeat():
    dbx = FakeDropbox()
    state: dict = {"seen": {}}
    sess = DevelopmentSession()
    sess.start()
    session = sess.to_dict()
    payload = {
        "schema": CHECKIN_SCHEMA,
        "id": "chatgpt-checkin-test-001",
        "sender": "chatgpt",
        "at": "2026-12-08T12:00:00Z",
        "note": "Operational supervision",
    }
    raw = json.dumps(payload).encode()
    digest = "abc"
    bd.handle_supervision_checkin(dbx, session, state, "inbox.json", payload, digest, None, "inbox.json")
    hb_path = f"{ROOT}/Queues/chatgpt/heartbeat.json"
    assert hb_path in dbx.files
    hb = json.loads(dbx.files[hb_path])
    assert hb["id"] == "chatgpt"
    assert state["seen"]["inbox.json"]["phase"] == "acknowledged"