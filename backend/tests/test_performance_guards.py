"""Performance regression guards: bounded document queries, request budgets, asset-cache safety."""

from __future__ import annotations

import re
import time
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import event, select

from app import main as app_main
from app.database import SessionLocal, engine
from app.forge import infrastructure
from app.forge.models import ForgeAgent
from app.models import User
from app.security import hash_password

APP = Path(__file__).resolve().parents[1] / "app"
TEMPLATES = APP / "templates"


def _statements(run):
    seen: list[str] = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        seen.append(statement)

    event.listen(engine, "before_cursor_execute", capture)
    try:
        run()
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    return seen


def test_latest_document_lookup_is_limited_and_never_sorts_documents():
    db = SessionLocal()
    try:
        agent = db.scalar(select(ForgeAgent))
        pks = [agent.id] if agent else [uuid4()]
        statements = _statements(lambda: infrastructure._latest(db, "heartbeat", pks))
    finally:
        db.close()
    selects = [s for s in statements if "FROM forge_documents" in s]
    assert selects, "expected a forge_documents query"
    assert all("LIMIT" in s.upper() for s in selects), selects
    # the sort must run on the narrow id column, not the whole JSONB document
    assert not any("forge_documents.body" in s for s in selects if "ORDER BY" in s.upper() and "LIMIT" in s.upper() and "forge_documents.id," in s), selects


def test_no_unbounded_forge_document_scalar_queries_in_source():
    """db.scalar(select(ForgeDocument)...) fetches every matching row first; it must carry .limit(...)."""
    offenders = []
    for path in (APP / "forge").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        for match in re.finditer(r"db\.scalar\(", text):
            depth, index = 1, match.end()
            while depth and index < len(text):
                depth += {"(": 1, ")": -1}.get(text[index], 0)
                index += 1
            block = text[match.start():index]
            if "ForgeDocument" in block and "select(" in block and ".limit(" not in block:
                offenders.append(f"{path.name}:{text.count(chr(10), 0, match.start()) + 1}")
    assert not offenders, f"unbounded ForgeDocument scalar queries: {offenders}"


def test_manufacturing_page_loads_few_scripts_eagerly():
    html = (TEMPLATES / "mfg" / "index.html").read_text(encoding="utf-8")
    scripts = re.findall(r'<script src="([^"]+)"', html)
    assert len(scripts) <= 4, scripts
    app_js = (TEMPLATES / "mfg" / "app.js").read_text(encoding="utf-8")
    declared = set(re.findall(r"window\.(Hoodoo[A-Z]\w+)", app_js))
    lazy_names = set(re.findall(r'"([a-z]+)"\]', app_js.split("SECTION_SCRIPTS")[1].split("};")[0]))
    # every section script that exists must be reachable through the lazy loader
    for script in (TEMPLATES / "mfg").glob("*.js"):
        if script.stem in ("app", "branding"):
            continue
        assert script.stem in lazy_names, f"{script.name} is neither eager nor lazily loadable"
    assert declared


def test_forge_shell_dedupes_identical_inflight_requests():
    shell = (TEMPLATES / "forge" / "shell.js").read_text(encoding="utf-8")
    assert "inflight" in shell and "delete inflight[path]" in shell


def test_product_thumbnails_load_lazily():
    products = (TEMPLATES / "forge" / "products.js").read_text(encoding="utf-8")
    assert "IntersectionObserver" in products


def test_asset_cache_only_covers_static_code_paths(client):
    """No route under a cache-eligible prefix may be dynamic or serve user data."""
    risky = []
    for route in client.app.routes:
        path = getattr(route, "path", "")
        if path.startswith(app_main._ASSET_PREFIXES) and path.lower().endswith(app_main._ASSET_SUFFIXES) and "{" in path:
            risky.append(path)
    assert not risky, risky
    assert not any(suffix in app_main._ASSET_SUFFIXES for suffix in (".png", ".jpg", ".webp", ".json", ".pdf", ".zip", ".glb"))


def _staff(client):
    db = SessionLocal()
    try:
        address = f"perf-{uuid4().hex[:8]}@example.com"
        user = User(email=address, username=address.split("@")[0][:32], hashed_password=hash_password("test-pass-123"), role="admin", full_name="T")
        db.add(user)
        db.commit()
        db.refresh(user)
        uid = user.id
    finally:
        db.close()
    response = client.post("/api/auth/token", data={"username": address, "password": "test-pass-123"})
    assert response.status_code == 200
    return uid


def _revoke(uid):
    db = SessionLocal()
    try:
        user = db.get(User, uid)
        user.is_active = False
        db.commit()
    finally:
        db.close()


def test_session_revocation_reaches_pages_immediately_and_assets_within_ttl(client, monkeypatch):
    app_main._asset_role_cache.clear()
    uid = _staff(client)
    assert client.get("/forge/shell.js", follow_redirects=False).status_code == 200
    assert client.get("/forge/products", follow_redirects=False).status_code == 200
    _revoke(uid)
    # pages and APIs are never served from the asset cache
    page = client.get("/forge/products", follow_redirects=False)
    assert page.status_code in (302, 401), page.status_code
    api = client.get("/api/mfg/me")
    assert api.status_code in (401, 403)
    # protected files never use the cache
    assert client.get("/api/mfg/files").status_code in (401, 403)
    # code assets can lag by at most the TTL, then are denied
    monkeypatch.setattr(app_main, "_ASSET_ROLE_TTL", 0.0)
    time.sleep(0.01)
    denied = client.get("/forge/shell.js", follow_redirects=False)
    assert denied.status_code in (302, 401), denied.status_code


def test_denials_are_never_cached(client):
    app_main._asset_role_cache.clear()
    anonymous = client.get("/forge/shell.js", follow_redirects=False)
    assert anonymous.status_code in (302, 401)
    assert not app_main._asset_role_cache
    _staff(client)
    assert client.get("/forge/shell.js", follow_redirects=False).status_code == 200


def _register(client, headers, intake):
    record = {"ref": intake, "name": f"TEST perf {intake}", "category": "APP", "product_type": "TSH",
              "development_status": "QUEUED", "source_location": "Manufacturing/x", "outstanding_decisions": []}
    done = client.put(f"/api/mfg/registry/provisional/{intake}", headers=headers, json={
        "register_revision": 1, "record_class": "PROVISIONAL_UNRESOLVED", "record": record})
    assert done.status_code == 200, done.text


class _FakeDropbox:
    def __init__(self, payload: bytes):
        self.payload = payload
        self.calls = 0

    def download_id(self, remote_id, rev):
        self.calls += 1
        yield self.payload


def test_remote_thumbnails_are_fetched_once_then_served_locally(client, monkeypatch):
    from tests.test_mfg_dropbox import _auth, _grant, _login
    from tests.test_mfg_registry_library import ROOT, _thumbnail

    registry = _auth(_login(client, *_grant("staff", "mfg_registry")))
    intake = f"TEST-PERF-{uuid4().hex[:6]}"
    _register(client, registry, intake)
    _thumbnail(intake)  # a version whose bytes live only on Dropbox; its sha256 is that of b"abc"
    fake = _FakeDropbox(b"abc")
    monkeypatch.setattr("app.mfg.connections.client_for", lambda db, name, **kw: fake)
    monkeypatch.setattr("app.routers.mfg.safe_storage_path", lambda root, key: Path(root) / "absent" / key)  # not stored locally
    first = client.get(ROOT + f"/library/{intake}/thumbnail", headers=registry)
    second = client.get(ROOT + f"/library/{intake}/thumbnail", headers=registry)
    assert first.status_code == 200 and second.status_code == 200, (first.status_code, first.text)
    assert first.content == second.content == b"abc"
    assert fake.calls == 1, "the second request must not block on Dropbox again"


def test_remote_bytes_that_fail_the_hash_check_are_never_cached(client, monkeypatch):
    from tests.test_mfg_dropbox import _auth, _grant, _login
    from tests.test_mfg_registry_library import ROOT, _thumbnail

    registry = _auth(_login(client, *_grant("staff", "mfg_registry")))
    intake = f"TEST-PERF-{uuid4().hex[:6]}"
    _register(client, registry, intake)
    _thumbnail(intake)
    fake = _FakeDropbox(b"xyz")  # does not match the recorded sha256
    monkeypatch.setattr("app.mfg.connections.client_for", lambda db, name, **kw: fake)
    monkeypatch.setattr("app.routers.mfg.safe_storage_path", lambda root, key: Path(root) / "absent" / key)  # not stored locally
    client.get(ROOT + f"/library/{intake}/thumbnail", headers=registry)
    client.get(ROOT + f"/library/{intake}/thumbnail", headers=registry)
    assert fake.calls == 2
