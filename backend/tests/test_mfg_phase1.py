"""Phase 1 manufacturing tests. Uses the disposable database named by DATABASE_URL."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.database import SessionLocal
from app.mfg.bootstrap import bootstrap_mfg_owner
from app.mfg.models import MfgRole, MfgUserRole
from app.mfg.storage import StorageError, safe_storage_path, storage_root, write_upload
from app.models import Cart, Order, User
from app.security import create_access_token, hash_password
from app.config import get_settings


PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de"
    "0000000c4944415408d763f8cfff1f0005fe02fea0a5d1e80000000049454e44ae426082"
)
UPLOAD_PNG = PNG + b"\x00hoodoo-upload"


def _user(role: str, mfg_code: str | None = None, email: str | None = None) -> str:
    db = SessionLocal()
    try:
        address = email or f"{role}-{mfg_code or 'none'}-{uuid4().hex[:8]}@example.com"
        user = User(
            email=address,
            username=address.split("@")[0][:32],
            hashed_password=hash_password("test-pass-123"),
            role=role,
            full_name="Test",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        if mfg_code:
            mfg_role = db.scalar(select(MfgRole).where(MfgRole.code == mfg_code))
            assert mfg_role is not None
            db.add(MfgUserRole(user_id=user.id, role_id=mfg_role.id))
            db.commit()
        return create_access_token(user.id, {"role": user.role})
    finally:
        db.close()


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_customer_and_staff_without_grant_are_hidden(client: TestClient):
    customer = _user("customer")
    staff = _user("staff")
    for token in (customer, staff):
        response = client.get("/api/mfg/me", headers=_auth(token))
        assert response.status_code == 404
        denied = client.get(
            f"/api/mfg/file-versions/{uuid4()}/content",
            headers=_auth(token),
        )
        assert denied.status_code == 404


def test_shop_catalog_and_order_still_work(client: TestClient):
    staff = _user("staff")
    catalog = client.get("/api/catalog", headers=_auth(staff))
    assert catalog.status_code == 200
    assert any(item["id"] == "apparel" for item in catalog.json()["categories"])
    customer = _user("customer")
    payload = {
        "lines": [
            {
                "product_slug": "tee-premium",
                "quantity": 1,
                "configuration": {"option_selections": {"size": "m", "color": "black"}, "addon_ids": []},
            }
        ],
        "customer_note": "phase 1 regression",
        "fulfillment": {"method": "pickup"},
    }
    headers = {**_auth(customer), "Idempotency-Key": str(uuid4())}
    created = client.post("/api/orders", headers=headers, json=payload)
    retry = client.post("/api/orders", headers=headers, json=payload)
    assert retry.status_code == 201, retry.text
    assert retry.json()["id"] == created.json()["id"]
    conflict = client.post("/api/orders", headers=headers, json={**payload, "customer_note": "changed"})
    assert conflict.status_code == 409, conflict.text
    orders = client.get("/api/orders", headers=headers)
    assert [order["id"] for order in orders.json()] == [created.json()["id"]]
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["status"] == "submitted"
    assert body["fulfillment"]["method"] == "pickup"
    assert Decimal(body["total"]) >= Decimal(body["subtotal"])


def test_fulfillment_columns_round_trip():
    db = SessionLocal()
    try:
        user = User(
            email=f"orm-{uuid4().hex[:8]}@example.com",
            username=f"orm{uuid4().hex[:8]}",
            hashed_password=hash_password("test-pass-123"),
            role="customer",
        )
        db.add(user)
        db.flush()
        cart = Cart(fulfillment={"method": "pickup", "rate_label": "Pickup", "shipping_amount": "0.00", "quoted": True})
        db.add(cart)
        order = Order(
            user_id=user.id,
            status="submitted",
            subtotal=Decimal("10.00"),
            shipping_amount=Decimal("4.00"),
            total=Decimal("14.00"),
            fulfillment={"method": "shipping", "rate_label": "Ground", "shipping_amount": "4.00", "quoted": True},
        )
        db.add(order)
        db.commit()
        db.refresh(cart)
        db.refresh(order)
        assert cart.fulfillment["method"] == "pickup"
        assert order.shipping_amount == Decimal("4.00")
        assert order.total == Decimal("14.00")
        assert order.fulfillment["method"] == "shipping"
    finally:
        db.close()


def test_upload_download_duplicate_version_and_search(client: TestClient):
    token = _user("staff", "mfg_admin")
    headers = _auth(token)
    first = client.post(
        "/api/mfg/files",
        headers=headers,
        data={"category_id": "13", "description": "red swatch photo", "tags": "red, swatch"},
        files=[("files", ("dot.png", UPLOAD_PNG, "image/png"))],
    )
    assert first.status_code == 201, first.text
    item = first.json()["items"][0]
    assert item["duplicate"] is False
    assert item["tags"] == ["red", "swatch"]
    file_id = item["id"]
    version_id = item["latest"]["id"]

    again = client.post(
        "/api/mfg/files",
        headers=headers,
        data={"category_id": "13", "description": "", "tags": ""},
        files=[("files", ("copy.png", UPLOAD_PNG, "image/png"))],
    )
    assert again.status_code == 201, again.text
    assert again.json()["items"][0]["duplicate"] is True
    assert again.json()["items"][0]["id"] == file_id

    listed = client.get("/api/mfg/files?q=swatch&unassigned=true", headers=headers)
    assert listed.status_code == 200
    assert any(row["id"] == file_id for row in listed.json())

    downloaded = client.get(f"/api/mfg/file-versions/{version_id}/content", headers=headers)
    assert downloaded.status_code == 200
    assert downloaded.content == UPLOAD_PNG
    assert "nosniff" in downloaded.headers["x-content-type-options"]

    version = client.post(
        f"/api/mfg/files/{file_id}/versions",
        headers=headers,
        files={"file": ("dot-v2.png", PNG, "image/png")},
    )
    assert version.status_code == 201, version.text
    assert version.json()["version_number"] == 2

    viewer = _user("staff", "mfg_viewer")
    hidden = client.get(f"/api/mfg/file-versions/{version_id}/content", headers=_auth(viewer))
    assert hidden.status_code == 404
    viewer_sections = client.get("/api/mfg/me", headers=_auth(viewer)).json()["sections"]
    assert viewer_sections["files"] is True
    assert viewer_sections["products"] is False
    visible = client.get("/api/mfg/files", headers=_auth(viewer))
    assert visible.status_code == 200


def test_invalid_extension_svg_policy_and_oversize(client: TestClient):
    token = _user("staff", "mfg_admin")
    headers = _auth(token)
    rejected = client.post(
        "/api/mfg/files",
        headers=headers,
        data={"category_id": "13", "description": "", "tags": ""},
        files=[("files", ("run.exe", b"MZ\x00\x00", "application/octet-stream"))],
    )
    assert rejected.status_code == 400

    stitch = client.post(
        "/api/mfg/files",
        headers=headers,
        data={"category_id": "6", "description": "", "tags": ""},
        files=[("files", ("logo.dst", b"MZ\x00binary", "application/octet-stream"))],
    )
    assert stitch.status_code == 400

    svg = b"<svg xmlns='http://www.w3.org/2000/svg'><text>cut</text></svg>"
    stored = client.post(
        "/api/mfg/files",
        headers=headers,
        data={"category_id": "3", "description": "pattern", "tags": "svg"},
        files=[("files", ("../../etc/passwd.svg", svg, "image/svg+xml"))],
    )
    assert stored.status_code == 201, stored.text
    latest = stored.json()["items"][0]["latest"]
    assert latest["original_filename"] == "passwd.svg"
    assert latest["storage_key"].count("/") == 1
    body = client.get(f"/api/mfg/file-versions/{latest['id']}/content", headers=headers)
    assert body.status_code == 200
    assert body.headers["content-type"].startswith("application/octet-stream")
    assert body.headers["content-disposition"].startswith("attachment")

    limited = client.patch("/api/mfg/file-categories/13", headers=headers, json={"max_bytes": 8})
    assert limited.status_code == 200
    oversized = client.post(
        "/api/mfg/files",
        headers=headers,
        data={"category_id": "13", "description": "", "tags": ""},
        files=[("files", ("big.png", PNG, "image/png"))],
    )
    assert oversized.status_code == 413
    client.patch("/api/mfg/file-categories/13", headers=headers, json={"max_bytes": 33554432})


def test_associations_protect_referenced_and_approved_records(client: TestClient):
    token = _user("staff", "mfg_admin")
    headers = _auth(token)
    supplier = client.post("/api/mfg/suppliers", headers=headers, json={"name": "Thread Co", "code": f"tc-{uuid4().hex[:6]}"})
    assert supplier.status_code == 201, supplier.text
    supplier_id = supplier.json()["id"]
    uploaded = client.post(
        "/api/mfg/files",
        headers=headers,
        data={"category_id": "4", "description": "spec", "tags": ""},
        files=[("files", ("spec.pdf", b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n", "application/pdf"))],
    )
    assert uploaded.status_code == 201, uploaded.text
    version_id = uploaded.json()["items"][0]["latest"]["id"]
    missing = client.post(
        "/api/mfg/file-associations",
        headers=headers,
        json={
            "file_version_id": version_id,
            "subject_type": "supplier",
            "subject_id": str(uuid4()),
            "relationship": "reference",
        },
    )
    assert missing.status_code == 409
    linked = client.post(
        "/api/mfg/file-associations",
        headers=headers,
        json={
            "file_version_id": version_id,
            "subject_type": "supplier",
            "subject_id": supplier_id,
            "relationship": "reference",
        },
    )
    assert linked.status_code == 201, linked.text
    blocked = client.delete(f"/api/mfg/suppliers/{supplier_id}", headers=headers)
    assert blocked.status_code == 409
    listed = client.get("/api/mfg/files?unassigned=true", headers=headers)
    assert all(row["id"] != uploaded.json()["items"][0]["id"] for row in listed.json())

    submitted = client.post(f"/api/mfg/file-versions/{version_id}/status", headers=headers, json={"status": "in_review"})
    assert submitted.status_code == 200, submitted.text
    approved = client.post(f"/api/mfg/file-versions/{version_id}/status", headers=headers, json={"status": "approved"})
    assert approved.status_code == 200, approved.text
    removed = client.delete(f"/api/mfg/file-associations/{linked.json()['id']}", headers=headers)
    assert removed.status_code == 409


def test_storage_path_and_interrupted_upload(tmp_path):
    root = storage_root(str(tmp_path))
    with pytest.raises(StorageError):
        safe_storage_path(root, "../etc/passwd")
    with pytest.raises(StorageError):
        safe_storage_path(root, "aa/../../etc/passwd")

    class Interrupted:
        def __init__(self):
            self.sent = False

        async def read(self, _size):
            if not self.sent:
                self.sent = True
                return b"\x89PNG\r\n\x1a\npartial"
            raise ConnectionError("client gone")

    with pytest.raises(ConnectionError):
        asyncio.run(write_upload(root, Interrupted(), 100000, "png"))
    assert list((root / "incoming").glob("*")) == []


def test_owner_bootstrap_grants_only_the_named_account(client):
    db = SessionLocal()
    try:
        email = f"owner-{uuid4().hex[:8]}@example.com"
        other = User(
            email=f"other-{uuid4().hex[:8]}@example.com",
            username=f"other{uuid4().hex[:6]}",
            hashed_password=hash_password("test-pass-123"),
            role="admin",
        )
        owner = User(
            email=email,
            username=f"owner{uuid4().hex[:6]}",
            hashed_password=hash_password("test-pass-123"),
            role="admin",
        )
        db.add_all([other, owner])
        db.commit()
        settings = get_settings()
        settings.mfg_owner_email = email
        bootstrap_mfg_owner(db, settings)
        owner_roles = db.scalars(select(MfgUserRole).where(MfgUserRole.user_id == owner.id)).all()
        other_roles = db.scalars(select(MfgUserRole).where(MfgUserRole.user_id == other.id)).all()
        assert len(owner_roles) == 2
        assert other_roles == []
    finally:
        db.close()


def test_mfg_migration_can_reverse_without_dropping_shop_tables(client: TestClient):
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.downgrade(cfg, "f9b8ce54fd23")
    db = SessionLocal()
    try:
        assert db.execute(text("SELECT to_regclass('public.mfg_files')")).scalar() is None
        assert db.execute(text("SELECT to_regclass('public.products')")).scalar() == "products"
        assert db.execute(text("SELECT to_regclass('public.orders')")).scalar() == "orders"
    finally:
        db.close()
    command.upgrade(cfg, "head")
    db = SessionLocal()
    try:
        assert db.execute(text("SELECT to_regclass('public.mfg_files')")).scalar() == "mfg_files"
    finally:
        db.close()
    health = client.get("/api/health")
    assert health.status_code == 401
