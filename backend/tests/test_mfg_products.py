"""Manufacturing products. Dropbox is mocked and the database is disposable."""

from __future__ import annotations

import json
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.mfg.connections import set_transport
from app.models import Product, User
from app.security import create_access_token, hash_password
from tests.test_mfg_dropbox import PNG, _auth, _configure, _grant, _login


class ProductFake:
    def __init__(self):
        self.folders = {"/Apps/Hoodoo"}
        self.fail_on_create = 0
        self.creates = 0
        self.uploads = []
        self.files = {}

    def __call__(self, method, url, headers, body):
        if url.endswith("/oauth2/token"):
            return 200, {}, json.dumps({"access_token": "access-should-not-leak", "refresh_token": "refresh-token-should-not-leak"}).encode()
        if url.endswith("/users/get_current_account"):
            return 200, {}, json.dumps({"account_id": "dbid:owner", "name": {"display_name": "Hoodoo Owner"}}).encode()
        if url.endswith("/users/get_space_usage"):
            return 200, {}, json.dumps({"used": 10, "allocation": {"allocated": 100}}).encode()
        if url.endswith("/files/get_metadata"):
            path = json.loads(body.decode())["path"]
            if path in self.files:
                return 200, {}, json.dumps(self.files[path]).encode()
            if path in self.folders:
                return 200, {}, json.dumps({".tag": "folder", "name": path.split("/")[-1], "path_display": path, "id": "id:" + path.split("/")[-1][:20]}).encode()
            return 409, {}, b'{"error_summary": "path/not_found/"}'
        if url.endswith("/files/create_folder_v2"):
            self.creates += 1
            path = json.loads(body.decode())["path"]
            if self.creates == self.fail_on_create:
                return 500, {}, b'{"error_summary": "internal"}'
            self.folders.add(path)
            return 200, {}, json.dumps({"metadata": {".tag": "folder", "name": path.split("/")[-1], "path_display": path, "id": "id:folder"}}).encode()
        if url.endswith("/files/list_folder") or url.endswith("/files/list_folder/continue"):
            return 200, {}, json.dumps({"entries": [], "has_more": False}).encode()
        if url.endswith("/files/download"):
            return 200, {}, PNG
        if url.endswith("/files/upload"):
            arg = json.loads(headers.get("Dropbox-API-Arg") or "{}")
            path = arg["path"]
            self.uploads.append(path)
            metadata = {".tag": "file", "id": "id:uploaded-" + uuid4().hex[:8], "rev": "rev-up", "path_display": path, "content_hash": "up", "size": len(body or b"")}
            self.files[path] = metadata
            return 200, {}, json.dumps(metadata).encode()
        return 500, {}, b'{"error_summary": "unhandled"}'


def _customer_token() -> str:
    db = SessionLocal()
    try:
        email = f"shop-{uuid4().hex[:8]}@example.com"
        user = User(email=email, username=email.split("@")[0][:32], hashed_password=hash_password("test-pass-123"), role="customer", full_name="Shop")
        db.add(user)
        db.commit()
        return create_access_token(user.id, {"role": user.role})
    finally:
        db.close()


def _connect(client: TestClient, headers: dict) -> ProductFake:
    fake = ProductFake()
    set_transport(fake)
    connected = client.post("/api/mfg/dropbox/manufacturing/connect", headers=headers)
    assert connected.status_code == 200, connected.text
    state = connected.json()["authorize_url"].split("state=")[1].split("&")[0]
    callback = client.get("/api/mfg/dropbox/manufacturing/callback?state=" + state + "&code=oauth-code")
    assert callback.status_code == 200, callback.text
    roots = client.post("/api/mfg/dropbox/roots", headers=headers, json={"paths": ["/Apps/Hoodoo"], "replace": True})
    assert roots.status_code == 200, roots.text
    return fake


def _reset_provider() -> None:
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


def test_manufacturing_products_variants_and_revisions(client: TestClient, tmp_path):
    _configure(tmp_path)
    email, password = _grant("staff", "mfg_admin")
    headers = _auth(_login(client, email, password))
    assert client.get("/api/mfg/products", headers=_auth(_customer_token())).status_code == 404
    fake = _connect(client, headers)

    categories = client.get("/api/mfg/products/categories", headers=headers)
    assert categories.status_code == 200, categories.text
    names = {row["name"] for row in categories.json()}
    assert {"Dog Products", "Skydiving Products", "Apparel", "Bags & Accessories", "Custom Manufactured Products", "Research & Development"} <= names
    apparel = next(row for row in categories.json() if row["code"] == "APPAREL")
    edited = client.patch(f"/api/mfg/products/categories/{apparel['id']}", headers=headers, json={"sort_order": 3, "name": "Apparel"})
    assert edited.status_code == 200, edited.text
    added = client.post(
        "/api/mfg/products/categories",
        headers=headers,
        json={"code": "LAB" + uuid4().hex[:4].upper(), "name": "Lab Samples", "sort_order": 20, "template_code": "product"},
    )
    assert added.status_code == 201, added.text

    preview = client.get(f"/api/mfg/products/template?category_id={apparel['id']}", headers=headers)
    assert preview.status_code == 200, preview.text
    paths = {item["path"]: item["required"] for item in preview.json()["directories"]}
    assert paths["01 - Product Specifications"] is True
    assert paths["19 - Approved Releases"] is True
    assert paths["12 - Variants"] is False
    assert paths["17 - Costing & Pricing"] is True

    code = "PW" + uuid4().hex[:6].upper()
    created = client.post(
        "/api/mfg/products",
        headers=headers,
        json={
            "category_id": apparel["id"],
            "code": code,
            "name": "Trail Hoodie",
            "description": "Mid layer",
            "specifications": {"fabric": "fleece"},
            "product_type": "manufactured",
            "fulfillment_type": "made_to_order",
            "notes": "First sample",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["published_to_store"] is False
    assert body["dropbox_path"] is None
    assert body["variants"] == []
    assert body["revisions"][0]["status"] == "draft"
    product_id = body["id"]
    duplicate = client.post(
        "/api/mfg/products",
        headers=headers,
        json={
            "category_id": apparel["id"],
            "code": code,
            "name": "Copy",
            "product_type": "manufactured",
            "fulfillment_type": "stocked",
        },
    )
    assert duplicate.status_code == 409

    bare = client.post(
        "/api/mfg/products",
        headers=headers,
        json={
            "category_id": apparel["id"],
            "code": "BARE" + uuid4().hex[:4].upper(),
            "name": "Unsized panel",
            "product_type": "subassembly",
            "fulfillment_type": "stocked",
        },
    )
    assert bare.status_code == 201, bare.text
    assert bare.json()["variants"] == []

    size = client.post(f"/api/mfg/products/{product_id}/options", headers=headers, json={"code": "SIZE", "name": "Size"})
    color = client.post(f"/api/mfg/products/{product_id}/options", headers=headers, json={"code": "COLOR", "name": "Colorway"})
    assert size.status_code == 201 and color.status_code == 201
    medium = client.post(f"/api/mfg/products/{product_id}/options/{size.json()['id']}/values", headers=headers, json={"code": "M", "label": "Medium"})
    navy = client.post(f"/api/mfg/products/{product_id}/options/{color.json()['id']}/values", headers=headers, json={"code": "NAVY", "label": "Navy"})
    red = client.post(f"/api/mfg/products/{product_id}/options/{color.json()['id']}/values", headers=headers, json={"code": "RED", "label": "Red"})
    assert medium.status_code == 201 and navy.status_code == 201 and red.status_code == 201
    first_sku = "HDY" + uuid4().hex[:4].upper()
    variant = client.post(
        f"/api/mfg/products/{product_id}/variants",
        headers=headers,
        json={"sku": first_sku, "description": "Navy medium", "option_value_ids": [medium.json()["id"], navy.json()["id"]]},
    )
    assert variant.status_code == 201, variant.text
    assert len(variant.json()["options"]) == 2
    second = client.post(
        f"/api/mfg/products/{product_id}/variants",
        headers=headers,
        json={"sku": "HDY" + uuid4().hex[:4].upper(), "option_value_ids": [medium.json()["id"], red.json()["id"]]},
    )
    assert second.status_code == 201, second.text
    same_combo = client.post(
        f"/api/mfg/products/{product_id}/variants",
        headers=headers,
        json={"sku": "HDY" + uuid4().hex[:4].upper(), "option_value_ids": [navy.json()["id"], medium.json()["id"]]},
    )
    assert same_combo.status_code == 409
    same_sku = client.post(
        f"/api/mfg/products/{product_id}/variants",
        headers=headers,
        json={"sku": first_sku, "option_value_ids": [medium.json()["id"], red.json()["id"]]},
    )
    assert same_sku.status_code == 409

    fake.fail_on_create = fake.creates + 3
    partial = client.post(f"/api/mfg/products/{product_id}/folders", headers=headers, json={"mode": "create"})
    assert partial.status_code >= 400, partial.text
    recovered = client.post(f"/api/mfg/products/{product_id}/folders", headers=headers, json={"mode": "create"})
    assert recovered.status_code == 200, recovered.text
    assert recovered.json()["dropbox_id"].startswith("id:")
    assert recovered.json()["path"].startswith("/Apps/Hoodoo/02 - Products/Apparel/")
    assert all(not item.endswith("/12 - Variants") for item in recovered.json()["created"])
    again = client.post(f"/api/mfg/products/{product_id}/folders", headers=headers, json={"mode": "create"})
    assert again.status_code == 200, again.text
    assert again.json()["created"] == []
    optional = client.post(
        f"/api/mfg/products/{product_id}/folders/optional",
        headers=headers,
        json={"path": "12 - Variants"},
    )
    assert optional.status_code == 200, optional.text

    linked_product = client.post(
        "/api/mfg/products",
        headers=headers,
        json={
            "category_id": apparel["id"],
            "code": "LNK" + uuid4().hex[:4].upper(),
            "name": "Linked shell",
            "product_type": "purchased",
            "fulfillment_type": "stocked",
        },
    )
    assert linked_product.status_code == 201
    existing = "/Apps/Hoodoo/02 - Products/Already There"
    fake.folders.add(existing)
    creates_before = fake.creates
    linked = client.post(
        f"/api/mfg/products/{linked_product.json()['id']}/folders",
        headers=headers,
        json={"mode": "link", "path": existing},
    )
    assert linked.status_code == 200, linked.text
    assert linked.json()["created"] == []
    assert fake.creates == creates_before
    outside = client.post(
        f"/api/mfg/products/{linked_product.json()['id']}/folders",
        headers=headers,
        json={"mode": "link", "path": "/Secret/product"},
    )
    assert outside.status_code == 403

    uploaded = client.post(
        f"/api/mfg/products/{product_id}/files",
        headers=headers,
        data={"folder": "04 - Patterns/Master Patterns", "role": "pattern", "category_id": "9", "description": "pattern"},
        files=[("upload", ("pattern.png", PNG, "image/png"))],
    )
    assert uploaded.status_code == 201, uploaded.text
    assert uploaded.json()["title"]
    assert any(path.endswith("/04 - Patterns/Master Patterns/pattern.png") for path in fake.uploads)
    shared = client.get(f"/api/mfg/products/{product_id}/files?q=pattern", headers=headers)
    assert shared.status_code == 200, shared.text
    assert shared.json()["shared"][0]["role"] == "pattern"
    variant_id = variant.json()["id"]
    inherited = client.get(f"/api/mfg/products/{product_id}/files?variant_id={variant_id}", headers=headers)
    assert inherited.json()["effective"][0]["inherited"] is True
    other = client.post(
        f"/api/mfg/products/{product_id}/files",
        headers=headers,
        data={"folder": "04 - Patterns/Master Patterns", "role": "artwork", "category_id": "9"},
        files=[("upload", ("override.png", PNG, "image/png"))],
    )
    assert other.status_code == 201, other.text
    override = client.post(
        f"/api/mfg/products/{product_id}/variants/{variant_id}/files",
        headers=headers,
        json={"file_id": other.json()["id"], "role": "pattern"},
    )
    assert override.status_code == 201, override.text
    effective = client.get(f"/api/mfg/products/{product_id}/files?variant_id={variant_id}", headers=headers)
    pattern_files = [item for item in effective.json()["effective"] if item["role"] == "pattern"]
    assert len(pattern_files) == 1
    assert pattern_files[0]["id"] == other.json()["id"]
    assert pattern_files[0]["inherited"] is False
    assert any(item["id"] == uploaded.json()["id"] for item in effective.json()["shared"])

    profile = client.get(f"/api/mfg/products/{product_id}", headers=headers)
    draft = next(item for item in profile.json()["revisions"] if item["status"] == "draft")
    approve_path = f"/api/mfg/products/{product_id}/revisions/{draft['id']}/approve"
    blocked = client.post(approve_path, headers=headers)
    assert blocked.status_code == 409, blocked.text

    versions = {item["id"]: item["version_id"] for item in shared.json()["shared"]}
    pattern_version = versions[uploaded.json()["id"]]
    for file_id in {uploaded.json()["id"], other.json()["id"]}:
        file_detail = client.get(f"/api/mfg/files/{file_id}", headers=headers).json()
        endpoint = f"/api/mfg/file-versions/{file_detail['latest']['id']}/status"
        for status in ("in_review", "approved"):
            result = client.post(endpoint, headers=headers, json={"status": status})
            assert result.status_code == 200, result.text
    replacement = client.post(
        f"/api/mfg/files/{uploaded.json()['id']}/versions",
        headers=headers,
        files={"file": ("pattern-next.png", PNG, "image/png")},
    )
    assert replacement.status_code == 201, replacement.text
    assert replacement.json()["status"] == "draft"

    approved = client.post(f"/api/mfg/products/{product_id}/revisions/{draft['id']}/approve", headers=headers)
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    pins = client.get(f"/api/mfg/products/{product_id}", headers=headers).json()
    approved_row = next(item for item in pins["revisions"] if item["id"] == draft["id"])
    assert approved_row["snapshot"]["name"] == "Trail Hoodie"
    assert any(pin["role"] == "pattern" and pin["file_version_id"] == pattern_version for pin in approved_row["pins"])
    assert replacement.json()["id"] not in {pin["file_version_id"] for pin in approved_row["pins"]}
    pin_ids = {pin["file_version_id"] for pin in approved_row["pins"]}
    frozen = client.patch(
        f"/api/mfg/products/{product_id}/revisions/{draft['id']}",
        headers=headers,
        json={"description": "Changed after approval"},
    )
    assert frozen.status_code == 409
    changed = client.patch(f"/api/mfg/products/{product_id}", headers=headers, json={"notes": "Second sample"})
    assert changed.status_code == 200, changed.text
    drafts = [item for item in changed.json()["revisions"] if item["status"] == "draft"]
    assert drafts
    still = next(item for item in changed.json()["revisions"] if item["id"] == draft["id"])
    assert still["status"] == "approved"
    assert still["snapshot"]["notes"] == "First sample"
    assert {pin["file_version_id"] for pin in still["pins"]} == pin_ids

    retail = client.get("/api/mfg/products/retail", headers=headers)
    assert retail.status_code == 200, retail.text
    assert retail.json(), "The disposable shop catalog should contain a retail product"
    retail_product = retail.json()[0]
    db = SessionLocal()
    try:
        before = db.get(Product, retail_product["id"])
        price = before.base_price
        inventory = before.variants[0].inventory if before.variants else None
    finally:
        db.close()
    link = client.post(
        f"/api/mfg/products/{product_id}/retail",
        headers=headers,
        json={"retail_product_id": retail_product["id"]},
    )
    assert link.status_code == 201, link.text
    db = SessionLocal()
    try:
        after = db.get(Product, retail_product["id"])
        assert after.base_price == price
        if inventory is not None:
            assert after.variants[0].inventory == inventory
        assert after.slug == retail_product["slug"]
    finally:
        db.close()
    if retail_product["variants"]:
        variant_link = client.post(
            f"/api/mfg/products/{product_id}/variants/{variant_id}/retail",
            headers=headers,
            json={"retail_variant_id": retail_product["variants"][0]["id"]},
        )
        assert variant_link.status_code == 201, variant_link.text

    customer = client.post(
        "/api/mfg/branding/customers",
        headers=headers,
        json={"code": "BR" + uuid4().hex[:4].upper(), "display_name": "Northwind", "customer_type": "business"},
    )
    assert customer.status_code == 201, customer.text
    associated = client.post(
        f"/api/mfg/products/{product_id}/customers",
        headers=headers,
        json={"customer_id": customer.json()["id"], "notes": "Navy logo"},
    )
    assert associated.status_code == 201, associated.text

    archived = client.post(f"/api/mfg/products/{product_id}/archive", headers=headers)
    assert archived.status_code == 200
    hidden = client.get(f"/api/mfg/products?q={code}", headers=headers)
    assert hidden.json() == []
    visible = client.get(f"/api/mfg/products?q={code}&status=archived&include_archived=true", headers=headers)
    assert len(visible.json()) == 1
    _reset_provider()
