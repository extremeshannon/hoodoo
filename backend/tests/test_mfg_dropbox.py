"""Dropbox and backup tests. Dropbox HTTP is mocked. The database is the disposable test instance."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.backup.crypto import decrypt_file, encrypt_file
from app.backup.retention import Generation, removable_points
from app.backup.runner import restore_check, run_archive, verify_generation
from app.backup.service import BackupBusy, JobLock
from app.config import get_settings
from app.database import SessionLocal
from app.mfg.connections import set_transport
from app.mfg.dropbox_api import DropboxClient, content_hash
from app.mfg.dropbox_paths import PathRejected, enforce_roots
from app.mfg.models import MfgFile, MfgFileVersion, MfgRemoteFile, MfgRole, MfgStoragePolicy, MfgUserRole
from app.models import User
from app.security import hash_password

PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de"
    "0000000c4944415408d763f8cfff1f0005fe02fea0a5d1e80000000049454e44ae426082"
)


class FakeDropbox:
    def __init__(self):
        self.calls = []
        self.deleted = []
        self.download_revisions = {}
        self.download_requests = []
        self.entry = {
            ".tag": "file",
            "name": "dot.png",
            "path_display": "/Manufacturing/dot.png",
            "id": "id:dot",
            "rev": "rev1",
            "content_hash": "hash1",
        }
        self.payload = PNG

    def __call__(self, method, url, headers, body):
        self.calls.append(url)
        if url.endswith("/oauth2/token"):
            text = (body or b"").decode()
            refresh = "refresh-token-should-not-leak" if "authorization_code" in text else "refresh-token-should-not-leak"
            return 200, {}, json.dumps({"access_token": "access-should-not-leak", "refresh_token": refresh}).encode()
        if url.endswith("/users/get_current_account"):
            return 200, {}, json.dumps({"account_id": "dbid:owner", "name": {"display_name": "Hoodoo Owner"}}).encode()
        if url.endswith("/users/get_space_usage"):
            return 200, {}, json.dumps({"used": 10, "allocation": {"allocated": 100}}).encode()
        if url.endswith("/files/get_metadata"):
            data = json.loads(body.decode())
            if data["path"].endswith(".png"):
                current = dict(self.entry)
                current["path_display"] = data["path"]
                return 200, {}, json.dumps(current).encode()
            return 200, {}, json.dumps({".tag": "folder", "name": "Manufacturing", "path_display": data["path"], "id": "id:root"}).encode()
        if url.endswith("/files/list_folder") or url.endswith("/files/list_folder/continue"):
            return 200, {}, json.dumps({"entries": [self.entry], "has_more": False}).encode()
        if url.endswith("/files/download"):
            path = json.loads(headers["Dropbox-API-Arg"])["path"]
            self.download_requests.append(path)
            return 200, {}, self.download_revisions.get(path, self.payload)
        if "upload_session/start" in url:
            return 200, {}, json.dumps({"session_id": "sess"}).encode()
        if "upload_session/append" in url:
            return 200, {}, b""
        if url.endswith("/files/upload") or "upload_session/finish" in url:
            return 200, {}, json.dumps(
                {
                    ".tag": "file",
                    "id": "id:uploaded",
                    "rev": "rev-up",
                    "path_display": "/Manufacturing/inbox/dot.png",
                    "content_hash": "up",
                    "size": len(body or b""),
                }
            ).encode()
        if url.endswith("/files/delete_v2"):
            self.deleted.append(json.loads(body.decode())["path"])
            return 200, {}, b"{}"
        return 500, {}, b'{"error_summary": "unhandled"}'


def _auth(token):
    return {"Authorization": "Bearer " + token}


def _grant(role, code):
    db = SessionLocal()
    try:
        email = f"{role}-{uuid4().hex[:8]}@example.com"
        password = "test-pass-123"
        user = User(
            email=email,
            username=email.split("@")[0][:32],
            hashed_password=hash_password(password),
            role=role,
            full_name="Dropbox",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        if code:
            mfg_role = db.scalar(select(MfgRole).where(MfgRole.code == code))
            db.add(MfgUserRole(user_id=user.id, role_id=mfg_role.id))
            db.commit()
        return email, password
    finally:
        db.close()


def _login(client, email, password):
    response = client.post("/api/auth/token", data={"username": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def _configure(tmp_path):
    key = tmp_path / "token.key"
    key.write_bytes(b"k" * 32)
    settings = get_settings()
    settings.mfg_dropbox_app_key = "manufacturing-app-key"
    settings.mfg_dropbox_app_secret = "app-secret-should-not-leak"
    settings.mfg_backup_dropbox_app_key = "backup-app-key"
    settings.mfg_backup_dropbox_app_secret = "backup-secret-should-not-leak"
    settings.mfg_token_key_file = str(key)
    settings.mfg_dropbox_redirect_base = "https://www.hoodooak.com"
    settings.mfg_backup_key_file = ""


def test_paths_chunks_and_retention():
    try:
        enforce_roots("/Manufacturing/../Secret", ["/Manufacturing"])
        raise AssertionError("path traversal was accepted")
    except PathRejected:
        pass
    transport = FakeDropbox()
    client = DropboxClient("key", "secret", "refresh", transport=transport, allowed_roots=["/Manufacturing"], chunk_size=4)
    client._access = "access"
    uploaded = client.upload("/Manufacturing/inbox/a.bin", b"0123456789")
    assert uploaded["id"] == "id:uploaded"
    assert any("upload_session/start" in url for url in transport.calls)
    assert any("upload_session/append_v2" in url for url in transport.calls)
    assert any("upload_session/finish" in url for url in transport.calls)
    try:
        client.upload("/Secret/a.bin", b"nope")
        raise AssertionError("root restriction was skipped")
    except PathRejected:
        pass
    start = datetime(2026, 11, 2, tzinfo=timezone.utc)
    generations = [Generation(f"HAK-{index}", start + timedelta(days=index), True) for index in range(8)]
    removable = removable_points(generations)
    assert removable == {"HAK-0"}
    assert "HAK-7" not in removable


def test_dropbox_link_sync_and_permissions(client: TestClient, tmp_path: Path):
    db = SessionLocal()
    try:
        policy = db.get(MfgStoragePolicy, 1)
        if policy is not None:
            policy.default_provider = "local"
            db.commit()
    finally:
        db.close()
    fake = FakeDropbox()
    fake.entry["id"] = "id:" + uuid4().hex
    set_transport(fake)
    _configure(tmp_path)
    email, password = _grant("staff", "mfg_admin")
    token = _login(client, email, password)
    assert client.get("/api/mfg/settings/backup", headers=_auth(token)).status_code == 404
    customer_email, customer_password = _grant("customer", None)
    customer = _login(client, customer_email, customer_password)
    assert client.get("/api/mfg/settings/storage", headers=_auth(customer)).status_code == 404
    token = _login(client, email, password)

    connected = client.post("/api/mfg/dropbox/manufacturing/connect", headers=_auth(token))
    assert connected.status_code == 200, connected.text
    assert "app-secret-should-not-leak" not in connected.text
    assert "refresh-token-should-not-leak" not in connected.text
    assert connected.json()["callback_url"] == "https://www.hoodooak.com/api/mfg/dropbox/manufacturing/callback"
    state = connected.json()["authorize_url"].split("state=")[1].split("&")[0]
    callback = client.get("/api/mfg/dropbox/manufacturing/callback?state=" + state + "&code=oauth-code")
    assert callback.status_code == 200, callback.text
    assert "refresh-token-should-not-leak" not in callback.text
    status = client.get("/api/mfg/settings/storage", headers=_auth(token))
    assert status.status_code == 200, status.text
    assert "refresh-token-should-not-leak" not in status.text
    assert status.json()["account"] == "Hoodoo Owner"
    assert status.json()["quota"]["available"] == 90
    assert status.json()["default_provider"] == "local"

    roots = client.post("/api/mfg/dropbox/roots", headers=_auth(token), json={"paths": ["/Manufacturing"], "replace": True})
    assert roots.status_code == 200, roots.text
    outside = client.post(
        "/api/mfg/dropbox/link",
        headers=_auth(token),
        json={"paths": ["/Secret/dot.png"], "category_id": 13, "description": "nope", "tags": ["hidden"], "recursive": False},
    )
    assert outside.status_code == 200
    assert outside.json()["linked"] == 0
    linked = client.post(
        "/api/mfg/dropbox/link",
        headers=_auth(token),
        json={"paths": ["/Manufacturing/dot.png"], "category_id": 13, "description": "pattern photo", "tags": ["jacket"], "recursive": False},
    )
    assert linked.status_code == 200, linked.text
    assert linked.json()["linked"] == 1, linked.text

    fake.entry["path_display"] = "/Manufacturing/renamed.png"
    renamed = client.post("/api/mfg/dropbox/sync", headers=_auth(token))
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["renamed"] == 1
    assert renamed.json()["drafts_created"] == 0

    db = SessionLocal()
    try:
        version = db.scalar(select(MfgFileVersion).join(MfgRemoteFile).where(MfgRemoteFile.remote_id == fake.entry["id"]))
        version_id = version.id
        approved_sha = version.sha256.strip()
    finally:
        db.close()
    assert client.post("/api/mfg/file-versions/" + str(version_id) + "/status", headers=_auth(token), json={"status": "in_review"}).status_code == 200
    approved = client.post("/api/mfg/file-versions/" + str(version_id) + "/status", headers=_auth(token), json={"status": "approved"})
    assert approved.status_code == 200, approved.text

    fake.entry["rev"] = "rev2"
    fake.entry["content_hash"] = "hash2"
    fake.payload = PNG + b"\x00\x00"
    changed = client.post("/api/mfg/dropbox/sync", headers=_auth(token))
    assert changed.status_code == 200, changed.text
    assert changed.json()["drafts_created"] == 1
    db = SessionLocal()
    try:
        original = db.get(MfgFileVersion, version_id)
        assert original.status == "approved"
        assert original.sha256.strip() == approved_sha
        drafts = db.scalars(
            select(MfgFileVersion).where(MfgFileVersion.file_id == original.file_id, MfgFileVersion.status == "draft")
        ).all()
        assert len(drafts) == 1
        removed = client.delete("/api/mfg/dropbox/links/" + str(drafts[0].id), headers=_auth(token))
        assert removed.status_code == 200
        assert removed.json()["dropbox_deleted"] is False
        blocked = client.delete("/api/mfg/dropbox/links/" + str(version_id), headers=_auth(token))
        assert blocked.status_code == 409
    finally:
        db.close()
    assert fake.deleted == []
    fake.entry.update(id="id:storage-new", name="new.png", path_display="/Manufacturing/new.png", rev="new-1")
    fresh = client.post("/api/mfg/dropbox/sync", headers=_auth(token))
    assert fresh.status_code == 200, fresh.text
    assert fresh.json()["linked"] == 1
    with SessionLocal() as db:
        file = db.scalar(select(MfgFile).where(MfgFile.title == "new.png"))
        actor = db.scalar(select(User).where(User.id == file.created_by))
        assert actor.email == email
    storage = client.get("/api/mfg/settings/storage", headers=_auth(token))
    assert storage.status_code == 200
    # Historical sync errors remain visible. The fresh run above must succeed.
    assert storage.json()["connection"] == "connected"
    recovered = "Cuffs-Adult-18.lbrn2"
    fake.entry.update(id="id:cuffs-" + uuid4().hex, name=recovered, path_display="/Manufacturing/" + recovered, rev="cuff-1")
    fake.download_revisions = {"rev:cuff-1": b"TEST remote LightBurn one", "rev:cuff-2": b"TEST remote LightBurn two"}
    assert client.post("/api/mfg/dropbox/sync", headers=_auth(token)).json()["linked"] == 1
    fake.entry.update(rev="cuff-2", content_hash="cuff-2")
    assert client.post("/api/mfg/dropbox/sync", headers=_auth(token)).json()["drafts_created"] == 1
    with SessionLocal() as db:
        versions = dict(db.execute(select(MfgRemoteFile.rev, MfgRemoteFile.file_version_id).where(
            MfgRemoteFile.remote_id == fake.entry["id"]
        )).all())
    reader = _login(client, *_grant("staff", "mfg_reader"))
    restricted = _login(client, *_grant("staff", "mfg_viewer"))
    for revision, version in versions.items():
        url = f"/api/mfg/file-versions/{version}/content"
        result = client.get(url, headers=_auth(reader))
        assert result.status_code == 200
        assert f'filename="{recovered}"' in result.headers["content-disposition"]
        assert result.content == fake.download_revisions["rev:" + revision]
        assert fake.download_requests[-1] == "rev:" + revision
        count = len(fake.download_requests)
        assert client.get(url, headers=_auth(restricted)).status_code == 404
        assert client.get(url, headers=_auth(customer)).status_code == 404
        assert len(fake.download_requests) == count
    db = SessionLocal()
    try:
        row = db.get(MfgStoragePolicy, 1)
        row.default_provider = "local"
        db.commit()
    finally:
        db.close()
    set_transport(None)


def test_backup_archive_restore_and_lock(tmp_path: Path, client: TestClient):
    key = b"b" * 32
    source = tmp_path / "plain.bin"
    source.write_bytes(b"database-bytes")
    stored = {}

    def produce(dest: Path):
        dest.write_bytes(source.read_bytes())

    def upload(remote, payload: bytes):
        stored[remote] = payload
        return {"size": len(payload), "content_hash": content_hash(payload), "path_display": remote}

    db = SessionLocal()
    try:
        point = "HAK-20261129T020000"
        for kind in ("database", "website", "configuration", "manufacturing"):
            row = run_archive(db, kind=kind, point=point, work=tmp_path, key=key, produce=produce, upload=upload)
            assert row.status == "succeeded", row.error
            assert row.sha256
        verified = verify_generation(
            db,
            point,
            lambda remote: {"size": len(stored[remote]), "content_hash": content_hash(stored[remote])},
        )
        assert verified.verified is True
        restored = restore_check(db, point, lambda remote: stored[remote], key, tmp_path)
        assert restored.verified is True
        cipher = tmp_path / "round.hbak"
        plain = tmp_path / "round.bin"
        plain.write_bytes(b"restore-me")
        digest = encrypt_file(plain, cipher, key)
        assert decrypt_file(cipher, tmp_path / "out.bin", key) == digest
    finally:
        db.close()

    lock = tmp_path / "backup.lock"
    with JobLock(lock):
        try:
            with JobLock(lock):
                raise AssertionError("overlap was allowed")
        except BackupBusy:
            pass

    email, password = _grant("staff", "mfg_backup")
    token = _login(client, email, password)
    allowed = client.get("/api/mfg/settings/backup", headers=_auth(token))
    assert allowed.status_code == 200, allowed.text
    assert "backup-secret-should-not-leak" not in allowed.text
    assert client.get("/api/mfg/settings/storage", headers=_auth(token)).status_code == 404
    manual = client.post("/api/mfg/backups/run", headers=_auth(token), json={"kind": "verify"})
    assert manual.status_code == 409
    assert "backup-secret-should-not-leak" not in manual.text
    assert "encryption key" in manual.text
