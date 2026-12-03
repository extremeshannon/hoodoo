"""Product and file organizational stages stay separate from lifecycle and approval."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.mfg.models import MfgFile, MfgFileCategory, MfgFileVersion, MfgProduct, MfgProductAudit, MfgProductFile, MfgProductRelease, MfgProductRevision, MfgRevisionFile
from tests.test_mfg_dropbox import _auth, _grant, _login


def _product(client: TestClient, headers: dict) -> dict:
    categories = client.get("/api/mfg/products/categories", headers=headers)
    assert categories.status_code == 200, categories.text
    apparel = next(row for row in categories.json() if row["code"] == "APPAREL")
    created = client.post(
        "/api/mfg/products",
        headers=headers,
        json={
            "category_id": apparel["id"],
            "code": "ST" + uuid4().hex[:6].upper(),
            "name": "Stage Sample",
            "product_type": "manufactured",
            "fulfillment_type": "made_to_order",
        },
    )
    assert created.status_code == 201, created.text
    return created.json()


def test_product_stage_does_not_approve_or_delete(client: TestClient):
    email, password = _grant("staff", "mfg_admin")
    headers = _auth(_login(client, email, password))
    body = _product(client, headers)
    assert body["organization_stage"] is None
    assert body["revisions"][0]["status"] == "draft"

    parked = client.patch(
        f"/api/mfg/products/{body['id']}/organization-stage",
        headers=headers,
        json={"stage": "in_work", "notes": "Owner assigned this"},
    )
    assert parked.status_code == 200, parked.text
    assert parked.json()["organization_stage"] == "in_work"
    assert parked.json()["lifecycle_stage"] == body["lifecycle_stage"]

    archived = client.patch(
        f"/api/mfg/products/{body['id']}/organization-stage",
        headers=headers,
        json={"stage": "archive"},
    )
    assert archived.status_code == 200, archived.text
    assert archived.json()["status"] == "active"
    assert archived.json()["organization_stage"] == "archive"

    restored = client.patch(
        f"/api/mfg/products/{body['id']}/organization-stage",
        headers=headers,
        json={"stage": "production"},
    )
    assert restored.status_code == 200, restored.text
    assert restored.json()["organization_stage"] == "production"

    db = SessionLocal()
    try:
        revision = db.scalar(select(MfgProductRevision).where(MfgProductRevision.product_id == body["id"]))
        assert revision.status == "draft"
        product = db.get(MfgProduct, body["id"])
        assert product.status == "active"
        audit = db.scalar(
            select(MfgProductAudit).where(MfgProductAudit.product_id == body["id"], MfgProductAudit.action == "organization_stage")
        )
        assert audit.detail["previous"] is None
        assert audit.actor_id is not None
    finally:
        db.close()

    catalog = client.get("/api/mfg/products/dashboard?organization=production", headers=headers)
    assert catalog.status_code == 200, catalog.text
    assert any(row["id"] == body["id"] for row in catalog.json()["products"])
    assert "stage_counts" in catalog.json()


def test_file_stage_is_per_association_and_starts_unassigned(client: TestClient):
    email, password = _grant("staff", "mfg_admin")
    headers = _auth(_login(client, email, password))
    first = _product(client, headers)
    second = _product(client, headers)
    db = SessionLocal()
    try:
        category = db.scalar(select(MfgFileCategory).where(MfgFileCategory.code == "lightburn"))
        assert category is not None
        stored = MfgFile(category_id=category.id, title="Cuffs-Adult-18.lbrn2")
        db.add(stored)
        db.flush()
        left = MfgProductFile(product_id=first["id"], file_id=stored.id, role="cutting")
        right = MfgProductFile(product_id=second["id"], file_id=stored.id, role="lightburn")
        db.add(left)
        db.add(right)
        db.commit()
        left_id = left.id
        right_id = right.id
        remote_before = stored.id
    finally:
        db.close()

    board = client.get(f"/api/mfg/products/{first['id']}/file-dashboard?stage=production", headers=headers)
    assert board.status_code == 200, board.text
    payload = board.json()
    assert payload["counts"]["production"] == 0
    assert any(item["title"] == "Cuffs-Adult-18.lbrn2" and item["subject"] == "lightburn" for item in payload["unassigned"])
    cut = next(subject for subject in payload["subjects"] if subject["role"] == "lightburn")
    assert cut["count"] == 0
    assert cut["folder"] == "05 - Cutting/Cut Files"

    moved = client.patch(
        f"/api/mfg/products/{first['id']}/file-links/{left_id}/stage",
        headers=headers,
        json={"stage": "in_work", "scope": "product", "notes": "Ready to review"},
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["organization_stage"] == "in_work"
    working = client.get(f"/api/mfg/products/{first['id']}/file-dashboard?stage=in_work", headers=headers).json()
    assert working["subject_counts"]["lightburn"] == {"production": 0, "in_work": 1, "archive": 0}
    cut = next(subject for subject in working["subjects"] if subject["role"] == "lightburn")
    assert [item["title"] for item in cut["files"]] == ["Cuffs-Adult-18.lbrn2"]


    db = SessionLocal()
    try:
        other = db.get(MfgProductFile, right_id)
        assert other.organization_stage is None
        kept = db.get(MfgFile, remote_before)
        assert kept.title == "Cuffs-Adult-18.lbrn2"
    finally:
        db.close()

    bulk = client.post(
        f"/api/mfg/products/{first['id']}/file-links/stages",
        headers=headers,
        json={"stage": "archive", "items": [{"link_id": str(left_id), "scope": "product"}]},
    )
    assert bulk.status_code == 200, bulk.text
    assert bulk.json()["changed"][0]["organization_stage"] == "archive"
    assert bulk.json()["failures"] == []

    removed = client.delete(f"/api/mfg/products/{first['id']}/file-links/{left_id}", headers=headers)
    assert removed.status_code == 200, removed.text
    db = SessionLocal()
    try:
        assert db.get(MfgProductFile, left_id) is None
        assert db.get(MfgFile, remote_before) is not None
    finally:
        db.close()

def test_cutting_list_uses_released_version_and_omits_archived_links(client: TestClient):
    email, password = _grant("staff", "mfg_admin")
    headers = _auth(_login(client, email, password))
    product = _product(client, headers)
    path = f"/api/mfg/products/{product['id']}"
    with SessionLocal() as db:
        category = db.scalar(select(MfgFileCategory).where(MfgFileCategory.code == "lightburn"))
        stored = MfgFile(category_id=category.id, title="Cuffs-Adult-18.lbrn2")
        db.add(stored)
        db.flush()
        link = MfgProductFile(product_id=product["id"], file_id=stored.id, role="lightburn", organization_stage="production")
        db.add(link)
        for number, status in [(1, "approved"), (2, "draft")]:
            version = MfgFileVersion(
                file_id=stored.id, version_number=number, revision_label=str(number), status=status,
                original_filename=stored.title, storage_key=f"a{number}/" + str(number) * 64,
                sha256=str(number) * 64, byte_size=10, mime_type="application/octet-stream",
                approved_at=datetime.now(UTC) if number == 1 else None,
            )
            db.add(version)
        db.commit()
        link_id = link.id

    assert client.get(path + "/cut-files", headers=headers).json()["files"] == []
    revision_id = product["revisions"][0]["id"]
    approved = client.post(path + f"/revisions/{revision_id}/approve", headers=headers)
    assert approved.status_code == 200, approved.text
    assert client.get(path + "/cut-files", headers=headers).json()["files"] == []

    # Stand in for release after checklist sign-off, independently tested by development tests.
    with SessionLocal() as db:
        db.add(MfgProductRelease(product_id=product["id"], revision_id=revision_id, approved_at=datetime.now(UTC)))
        db.commit()
    released = client.get(path + "/cut-files", headers=headers).json()["files"]
    assert [(file["title"], file["version_number"]) for file in released] == [("Cuffs-Adult-18.lbrn2", 1)]

    archived = client.patch(path + f"/file-links/{link_id}/stage", headers=headers, json={"stage": "archive"})
    assert archived.status_code == 200, archived.text
    assert client.get(path + "/cut-files", headers=headers).json()["files"] == []
    with SessionLocal() as db:
        pin = db.scalar(select(MfgRevisionFile).where(MfgRevisionFile.revision_id == revision_id))
        assert str(pin.file_version_id) == released[0]["version_id"]
