"""Branding customers. Dropbox is mocked. The database is the disposable test instance."""

from __future__ import annotations

import json
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.mfg.connections import set_transport
from app.models import User
from app.security import create_access_token, hash_password
from tests.test_mfg_dropbox import PNG, _auth, _configure, _grant, _login


class BrandingFake:
    def __init__(self):
        self.folders = {"/Apps/Hoodoo"}
        self.fail_on_create = 0
        self.creates = 0
        self.uploads = []
        self.file_rev = "rev1"

    def __call__(self, method, url, headers, body):
        if url.endswith("/oauth2/token"):
            return 200, {}, json.dumps({"access_token": "access-should-not-leak", "refresh_token": "refresh-token-should-not-leak"}).encode()
        if url.endswith("/users/get_current_account"):
            return 200, {}, json.dumps({"account_id": "dbid:owner", "name": {"display_name": "Hoodoo Owner"}}).encode()
        if url.endswith("/users/get_space_usage"):
            return 200, {}, json.dumps({"used": 10, "allocation": {"allocated": 100}}).encode()
        if url.endswith("/files/get_metadata"):
            path = json.loads(body.decode())["path"]
            if path in self.folders:
                return 200, {}, json.dumps({".tag": "folder", "name": path.split("/")[-1], "path_display": path, "id": "id:folder"}).encode()
            if path.endswith(".png"):
                return 200, {}, json.dumps({".tag": "file", "name": "mark.png", "path_display": path, "id": "id:mark", "rev": self.file_rev, "content_hash": "hash1"}).encode()
            return 409, {}, b'{"error_summary": "path/not_found/"}'
        if url.endswith("/files/create_folder_v2"):
            self.creates += 1
            path = json.loads(body.decode())["path"]
            if self.creates == self.fail_on_create:
                return 500, {}, b'{"error_summary": "internal"}'
            self.folders.add(path)
            return 200, {}, json.dumps({"metadata": {".tag": "folder", "name": path.split("/")[-1], "path_display": path, "id": "id:folder"}}).encode()
        if url.endswith("/files/list_folder") or url.endswith("/files/list_folder/continue"):
            path = ""
            if body:
                path = json.loads(body.decode()).get("path") or ""
            entry = {".tag": "file", "name": "mark.png", "path_display": path + "/mark.png", "id": "id:mark", "rev": self.file_rev, "content_hash": "hash1"}
            return 200, {}, json.dumps({"entries": [entry], "has_more": False}).encode()
        if url.endswith("/files/download"):
            return 200, {}, PNG
        if url.endswith("/files/upload"):
            arg = json.loads(headers.get("Dropbox-API-Arg") or "{}")
            self.uploads.append(arg.get("path"))
            self.folders.add(arg.get("path"))
            return 200, {}, json.dumps({".tag": "file", "id": "id:uploaded-" + uuid4().hex[:8], "rev": "rev-up", "path_display": arg.get("path"), "content_hash": "up", "size": len(body or b"")}).encode()
        return 500, {}, b'{"error_summary": "unhandled"}'


def _customer_token() -> str:
    db = SessionLocal()
    try:
        email = f"shop-{uuid4().hex[:8]}@example.com"
        user = User(email=email, username=email.split("@")[0][:32], hashed_password=hash_password("test-pass-123"), role="customer", full_name="Shop")
        db.add(user)
        db.commit()
        db.refresh(user)
        return create_access_token(user.id, {"role": user.role}), user.id
    finally:
        db.close()


def _connect(client: TestClient, headers: dict) -> BrandingFake:
    fake = BrandingFake()
    set_transport(fake)
    _configure(client if False else __import__("pathlib").Path("/tmp"))
    connected = client.post("/api/mfg/dropbox/manufacturing/connect", headers=headers)
    assert connected.status_code == 200, connected.text
    state = connected.json()["authorize_url"].split("state=")[1].split("&")[0]
    callback = client.get("/api/mfg/dropbox/manufacturing/callback?state=" + state + "&code=oauth-code")
    assert callback.status_code == 200, callback.text
    roots = client.post("/api/mfg/dropbox/roots", headers=headers, json={"paths": ["/Apps/Hoodoo"], "replace": True})
    assert roots.status_code == 200, roots.text
    return fake


def test_branding_customers_folders_and_permissions(client: TestClient, tmp_path):
    _configure(tmp_path)
    email, password = _grant("staff", "mfg_admin")
    headers = _auth(_login(client, email, password))
    shop_token, shop_id = _customer_token()
    assert client.get("/api/mfg/branding/customers", headers=_auth(shop_token)).status_code == 404
    fake = _connect(client, headers)
    code = "nw" + uuid4().hex[:6]

    created = client.post(
        "/api/mfg/branding/customers",
        headers=headers,
        json={
            "code": code,
            "display_name": "Northwind",
            "legal_name": "Northwind LLC",
            "customer_type": "business",
            "notes": "Prefers navy",
            "user_id": str(shop_id),
            "contacts": [{"name": "Ada", "email": "ada@northwind.test", "phone": "555-0100", "is_primary": True}],
            "addresses": [{"kind": "billing", "line1": "1 Harbor", "city": "Wasilla", "region": "AK", "postal_code": "99654", "country": "US"}],
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["dropbox_path"] == f"/Apps/Hoodoo/01 - Branding/{code.upper()}"
    assert created.json()["sync_status"] == "ready"
    assert created.json()["dropbox_id"].startswith("id:")
    assert created.json()["user_id"] == str(shop_id)
    customer_id = created.json()["id"]
    no_login = client.post(
        "/api/mfg/branding/customers",
        headers=headers,
        json={"code": "in" + uuid4().hex[:6], "display_name": "Hoodoo", "customer_type": "internal"},
    )
    assert no_login.status_code == 201, no_login.text
    assert no_login.json()["user_id"] is None
    assert no_login.json()["web_access"] is False
    assert no_login.json()["address"] is None
    granted = client.patch(
        f"/api/mfg/branding/customers/{no_login.json()['id']}",
        headers=headers,
        json={"address": "10 Main, Wasilla, AK", "web_access": True},
    )
    assert granted.status_code == 200, granted.text
    assert granted.json()["address"] == "10 Main, Wasilla, AK"
    assert granted.json()["web_access"] is True
    duplicate_account = client.post(
        "/api/mfg/branding/customers",
        headers=headers,
        json={"code": "ot" + uuid4().hex[:6], "display_name": "Other", "customer_type": "individual", "user_id": str(shop_id)},
    )
    assert duplicate_account.status_code == 409

    edited = client.patch(f"/api/mfg/branding/customers/{customer_id}", headers=headers, json={"display_name": "Northwind Co"})
    assert edited.status_code == 200, edited.text
    assert edited.json()["display_name"] == "Northwind Co"

    preview = client.get("/api/mfg/branding/template", headers=headers)
    assert preview.status_code == 200
    assert any(item["path"] == "01 - Artwork" for item in preview.json()["directories"])
    assert client.get("/api/mfg/branding/suggest?path=/Apps/Hoodoo/01%20-%20Branding/NORTHWIND/02%20-%20Embroidery/Native%20Design%20Files", headers=headers).json()["category_code"] == "embroidery_design"

    fake.fail_on_create = fake.creates + 2
    partial_code = "pt" + uuid4().hex[:6]
    partial = client.post(
        "/api/mfg/branding/customers",
        headers=headers,
        json={"code": partial_code, "display_name": "Partial", "customer_type": "business"},
    )
    assert partial.status_code == 201, partial.text
    assert partial.json()["sync_status"] == "error"
    fake.fail_on_create = 0
    recovered = client.post(f"/api/mfg/branding/customers/{partial.json()['id']}/folders", headers=headers, json={"mode": "create"})
    assert recovered.status_code == 200, recovered.text + client.get("/api/mfg/settings/storage", headers=headers).text
    assert recovered.json()["dropbox_id"].startswith("id:")
    again = client.post(f"/api/mfg/branding/customers/{customer_id}/folders", headers=headers, json={"mode": "create"})
    assert again.status_code == 200, again.text
    assert again.json()["created"] == []
    outside = client.post(
        f"/api/mfg/branding/customers/{no_login.json()['id']}/folders",
        headers=headers,
        json={"mode": "link", "path": "/Secret/customer"},
    )
    assert outside.status_code == 403

    uploaded = client.post(
        f"/api/mfg/branding/customers/{customer_id}/files",
        headers=headers,
        data={"folder": "01 - Artwork/Logos", "category_id": "9", "description": "logo"},
        files=[("upload", ("logo.png", PNG, "image/png"))],
    )
    assert uploaded.status_code == 201, uploaded.text
    assert any("01 - Artwork/Logos" in (path or "") for path in fake.uploads)
    found = client.get(f"/api/mfg/branding/customers/{customer_id}/files?q=logo", headers=headers)
    assert found.status_code == 200
    assert found.json()[0]["title"] == "logo.png"
    other_files = client.get(f"/api/mfg/branding/customers/{no_login.json()['id']}/files", headers=headers)
    assert other_files.json() == []

    artwork = f"/Apps/Hoodoo/01 - Branding/{code.upper()}/02 - Embroidery/mark.png"
    linked = client.post(
        f"/api/mfg/branding/customers/{customer_id}/files/link",
        headers=headers,
        json={"paths": [artwork], "category_id": 13},
    )
    assert linked.status_code == 200, linked.text
    assert linked.json()["linked"] == 1, linked.text

    design = client.post(
        f"/api/mfg/branding/customers/{customer_id}/designs",
        headers=headers,
        json={"name": "Chest mark", "design_code": "chest"},
    )
    assert design.status_code == 201, design.text
    assert design.json()["approval_status"] == "draft"
    attached = client.post(
        f"/api/mfg/branding/customers/{customer_id}/designs/{design.json()['id']}/files",
        headers=headers,
        json={"file_id": uploaded.json()["id"], "role": "original_artwork"},
    )
    assert attached.status_code == 201, attached.text

    synced = client.post(f"/api/mfg/branding/customers/{customer_id}/sync", headers=headers)
    assert synced.status_code == 200, synced.text
    assert synced.json()["status"] == "succeeded"

    archived = client.post(f"/api/mfg/branding/customers/{customer_id}/archive", headers=headers)
    assert archived.status_code == 200
    assert archived.json()["status"] == "archived"
    hidden = client.get(f"/api/mfg/branding/customers?q={code}", headers=headers)
    assert hidden.json() == []
    visible = client.get(f"/api/mfg/branding/customers?q={code}&status=archived&include_archived=true", headers=headers)
    assert len(visible.json()) == 1
    db = SessionLocal()
    try:
        from app.mfg.models import MfgStoragePolicy

        policy = db.get(MfgStoragePolicy, 1)
        if policy is not None:
            policy.default_provider = "local"
            db.commit()
    finally:
        db.close()
    set_transport(None)
