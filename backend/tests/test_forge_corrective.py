"""Corrective checks for file download, sync metadata, and Forge links. Disposable database only."""

from __future__ import annotations

import subprocess
import sys
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import get_settings
from app.database import SessionLocal
from app.mfg.linking import public_sync_error
from app.mfg.models import MfgSyncRun
from app.mfg.storage import safe_storage_path, storage_root
from app.models import User
from tests.test_mfg_dropbox import _auth, _grant, _login


def _upload(client: TestClient) -> tuple[str, str]:
    _admin_email, admin_password = _grant("staff", "mfg_admin")
    token = _login(client, _admin_email, admin_password)
    uploaded = client.post(
        "/api/mfg/files",
        headers=_auth(token),
        data={"category_id": "5", "description": "TEST cuff", "tags": ""},
        files=[("files", ("Cuffs-Adult-18.lbrn2", b"lightburn-test", "application/octet-stream"))],
    )
    assert uploaded.status_code == 201, uploaded.text
    item = uploaded.json()["items"][0]
    next_version = client.post(
        f"/api/mfg/files/{item['id']}/versions",
        headers=_auth(token),
        files={"file": ("Cuffs-Adult-18.lbrn2", b"lightburn-test-revision-two", "application/octet-stream")},
    )
    assert next_version.status_code == 201, next_version.text
    client.cookies.clear()
    return item["latest"]["id"], next_version.json()["id"]


def test_session_download_keeps_permission_and_filename(client: TestClient):
    version_id, newest = _upload(client)
    email, _password = _grant("staff", "mfg_reader")
    path = f"/api/mfg/file-versions/{version_id}/content"
    client.cookies.clear()
    anonymous = client.get(path)
    assert anonymous.status_code == 401
    assert anonymous.json()["detail"] == "Not authenticated"

    _login(client, email, "test-pass-123")
    saved = client.get(path)
    assert saved.status_code == 200, saved.text
    assert saved.content == b"lightburn-test"
    assert 'filename="Cuffs-Adult-18.lbrn2"' in saved.headers["content-disposition"]
    assert "dropbox" not in saved.headers.get("content-disposition", "").lower()
    revision_two = client.get(f"/api/mfg/file-versions/{newest}/content")
    assert revision_two.status_code == 200
    assert revision_two.content == b"lightburn-test-revision-two"
    assert 'filename="Cuffs-Adult-18.lbrn2"' in revision_two.headers["content-disposition"]

    denied_email, _password = _grant("staff", "mfg_viewer")
    client.cookies.clear()
    _login(client, denied_email, "test-pass-123")
    denied = client.get(path)
    assert denied.status_code == 404

    customer_email, _password = _grant("customer", None)
    client.cookies.clear()
    _login(client, customer_email, "test-pass-123")
    customer = client.get(path)
    assert customer.status_code == 404

    client.cookies.clear()
    _login(client, email, "test-pass-123")
    db = SessionLocal()
    try:
        version = db.get(__import__("app.mfg.models", fromlist=["MfgFileVersion"]).MfgFileVersion, version_id)
        stored = safe_storage_path(storage_root(get_settings().mfg_storage_root), version.storage_key)
        stored.unlink()
    finally:
        db.close()
    missing = client.get(path)
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Stored file is missing"

    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == email))
        user.credential_version += 1
        db.commit()
    finally:
        db.close()
    expired = client.get(path)
    assert expired.status_code == 401


def test_sync_error_is_operator_text_and_users_table_is_registered():
    raw = "Foreign key associated with column 'mfg_files.created_by' could not find table 'users' with which to generate a foreign key to target column 'id'"
    shown = public_sync_error(raw)
    assert "file author" in shown
    assert "users" not in shown
    probe = subprocess.run(
        [sys.executable, "-c", "import app.mfg.linking\nfrom app.database import Base\nassert 'users' in Base.metadata.tables"],
        capture_output=True,
        text=True,
        cwd="/repo/backend" if __import__("os").path.isdir("/repo/backend") else ".",
    )
    assert probe.returncode == 0, probe.stderr


def test_storage_settings_translate_the_stored_sync_error(client: TestClient):
    email, password = _grant("staff", "mfg_admin")
    headers = _auth(_login(client, email, password))
    db = SessionLocal()
    try:
        db.add(MfgSyncRun(status="failed", error="Foreign key associated with column 'mfg_files.created_by' could not find table 'users'"))
        db.commit()
    finally:
        db.close()
    settings = client.get("/api/mfg/settings/storage", headers=headers)
    assert settings.status_code == 200, settings.text
    assert any("file author" in item for item in settings.json()["errors"])
    assert not any("mfg_files.created_by" in item for item in settings.json()["errors"])


def test_dashboard_actions_use_forge_routes(client: TestClient):
    email, password = _grant("staff", "mfg_reader")
    headers = _auth(_login(client, email, password))
    home = client.get("/api/v1/forge/home", headers=headers)
    assert home.status_code == 200, home.text
    sections = home.json()["sections"]
    assert sections["production"]["href"] == "/forge/production"
    assert sections["orders"]["href"] == "/forge/orders"
    assert sections["products"]["href"] == "/forge/products"
    page = client.get("/forge/products.js", headers=headers)
    assert 'href="#recorded-actions"' in page.text
    assert "Templates · Not available" in page.text
    assert 'href="/manufacturing#products"' not in page.text
    home_js = client.get("/forge/home.js", headers=headers)
    assert '"/forge/products"' in home_js.text
    assert '"/forge/production"' in home_js.text
    assert "Agent process" in home_js.text
    assert "Integration capability" in home_js.text
    suffix = uuid4().hex[:6]
    assert suffix
