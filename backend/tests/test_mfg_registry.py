"""Disposable registry, reconciliation and import contract checks."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from uuid import uuid4

from sqlalchemy import text

from app.database import SessionLocal
from tests.test_mfg_dropbox import _auth, _grant, _login


def test_registry_allocates_and_imports_without_publishing(client):
    admin = _auth(_login(client, *_grant("staff", "mfg_admin")))
    restricted = _auth(_login(client, *_grant("staff", "mfg_viewer")))
    root = "/api/mfg/registry"
    suffix = uuid4().hex[:7]
    category = client.get("/api/mfg/products/categories", headers=admin).json()[0]["id"]
    term = {"dimension": "category", "code": "APP", "label": "TEST apparel", "source": "Disposable R001 fixture"}
    assert client.post(root + "/terms", headers=restricted, json=term).status_code == 404
    assert client.post(root + "/terms", headers=admin, json={**term, "code": "DOG"}).status_code == 400
    terms = client.get(root + "/terms", headers=admin).json()["terms"]
    assert {(row["dimension"], row["code"]) for row in terms if row["source"] == "HF-STD-001 R001"} >= {
        ("category", "APP"), ("product_type", "TSH"), ("fit", "ML"), ("size", "M"), ("collection", "UDC"),
    }
    assert client.post(root + "/terms", headers=admin, json={**term, "dimension": "color", "code": "HF-CLR-99999"}).status_code == 201

    def body(index):
        return {"contract": "R001", "intake_id": f"TEST-{suffix}-{index}", "name": f"TEST shirt {suffix} {index}",
                "classification": {"category": "APP", "product_type": "TSH", "fit": "UR"}, "legacy_category_id": category,
                "legacy_aliases": [f"Old-{suffix}-{index}"]}

    def acquire(index):
        response = client.post(root + "/allocations", headers=admin, json=body(index))
        assert response.status_code == 200, response.text
        return response.json()

    unapproved = {**body(5), "classification": {"category": "APP", "product_type": "ZZZ"}}
    assert client.post(root + "/allocations", headers=admin, json=unapproved).status_code == 409
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(acquire, [1, 1, 2, 3]))
    first = results[0]
    assert first == results[1]
    assert {result["permanent_id"] for result in results} == {"HF-APP-TSH-001", "HF-APP-TSH-002", "HF-APP-TSH-003"}
    route = root + "/allocations/" + first["permanent_id"]
    assert client.get(root + "/allocations", headers=admin, params={"q": f"old-{suffix}-1"}).json()["allocations"][0]["product_id"] == first["product_id"]
    assert client.post(root + "/allocations", headers=admin, json={**body(10), "legacy_aliases": body(1)["legacy_aliases"]}).status_code == 409
    colorway = {"label": "TEST colorway", "regions": {"front": "HF-CLR-99999"}, "source": "Disposable fixture"}
    assert client.post(route + "/colorways", headers=admin, json=colorway).json()["code"] == "C001"
    sku = {"fit": "UR", "size": "M", "colorway": "C001"}
    assert client.post(route + "/sku", headers=admin, json=sku).json()["sku"] == first["permanent_id"] + "-UR-M-C001"
    assert client.post(route + "/sku", headers=admin, json={**sku, "colorway": "C000"}).status_code == 409

    invalid = {"contract": "R001", "sequence": 1, "product_revision": 1,
               "files": [{"version_id": str(uuid4()), "role": "artwork"}]}
    path = route + "/manifests/development"
    assert client.put(path, headers=admin, json=invalid).status_code == 404
    assert client.get(route + "/manifests", headers=admin).json()["manifests"] == []
    stored = client.post("/api/mfg/files", headers=admin, data={"category_id": "5"}, files=[
        ("files", (f"TEST-{suffix}.lbrn2", f"TEST {suffix}".encode(), "application/octet-stream")),
    ])
    assert stored.status_code == 201, stored.text
    file = stored.json()["items"][0]
    manifest = {**invalid, "sequence": 2, "work_state": "active", "blocker": "TEST material pending",
                "files": [{"version_id": file["latest"]["id"], "role": "lightburn"}]}
    mismatched = {**manifest, "files": [{**manifest["files"][0], "sha256": "0" * 64}]}
    assert client.put(path, headers=admin, json=mismatched).status_code == 409
    manifest["files"][0]["sha256"] = sha256(f"TEST {suffix}".encode()).hexdigest()
    assert client.put(path, headers=admin, json=manifest).status_code == 200
    assert client.put(path, headers=admin, json=manifest).status_code == 200
    assert client.put(path, headers=admin, json={**manifest, "sequence": 1}).status_code == 409
    history = client.get(route + "/manifests", headers=admin).json()
    assert len(history["manifests"]) == len(history["files"]) == 1
    assert history["files"][0]["original_filename"] == f"TEST-{suffix}.lbrn2"
    filename = {"file_version_id": file["latest"]["id"], "size": "ALL", "asset_type": "ARTWORK",
                "description": "TEST-cut", "extension": "lbrn2"}
    assert client.post(route + "/filename", headers=admin, json=filename).json()["filename"] == (
        first["permanent_id"] + "_R001_ALL_ARTWORK-TEST-cut.lbrn2"
    )
    development = client.get(root + "/apparel-development", headers=admin).json()["products"]
    record = next(row for row in development if row["id"] == first["product_id"])
    assert record["work_state"] == "active" and record["blocker"] == "TEST material pending"
    assert not record["ready"]
    release = client.post(f"/api/mfg/products/{first['product_id']}/releases/manufacturing", headers=admin, json={})
    assert release.status_code == 409 and "Approve the current revision" in release.json()["detail"]
    non_apparel = client.post(root + "/allocations", headers=admin, json={
        **body(20), "classification": {"category": "SKY", "product_type": "JMP"},
    }).json()
    all_products = client.get(root + "/development", headers=admin).json()["products"]
    assert non_apparel["product_id"] in {item["id"] for item in all_products}
    assert non_apparel["product_id"] not in {item["id"] for item in development}
    assert client.get(root + "/development", headers=restricted).status_code == 404
    assert client.get(root + "/apparel-development", headers=restricted).status_code == 404
    with SessionLocal() as db:
        assert db.execute(text("SELECT count(*) FROM mfg_product_retail_links WHERE product_id=:id"),
                          {"id": first["product_id"]}).scalar() == 0
    assert client.post(route + "/retire", headers=admin).status_code == 200
    assert client.post(root + "/allocations", headers=admin, json=body(1)).status_code == 409
    assert acquire(4)["permanent_id"] == "HF-APP-TSH-004"
    legacy = client.post("/api/mfg/products", headers=admin, json={
        "category_id": category, "code": f"OLD-{suffix}", "name": f"TEST legacy {suffix}",
        "product_type": "manufactured", "fulfillment_type": "made_to_order",
    })
    assert legacy.status_code == 201, legacy.text
    legacy_row = legacy.json()
    reconciled = client.post(root + "/allocations", headers=admin, json={
        "contract": "R001", "intake_id": f"TEST-{suffix}-legacy", "name": legacy_row["name"],
        "classification": {"category": "APP", "product_type": "TSH"}, "existing_product_id": legacy_row["id"],
        "legacy_aliases": [legacy_row["code"]], "work_state": "queued",
    })
    assert reconciled.status_code == 200, reconciled.text
    shown = client.get(f"/api/mfg/products/{legacy_row['id']}", headers=admin).json()
    assert shown["code"] == legacy_row["code"]
    assert shown["permanent_id"] == reconciled.json()["permanent_id"]
    assert shown["permanent_id"] != shown["code"]
    listed = client.get("/api/mfg/products", headers=admin).json()
    listed_row = next(item for item in listed if item["id"] == legacy_row["id"])
    assert listed_row["code"] == legacy_row["code"] and listed_row["permanent_id"] == shown["permanent_id"]
    with SessionLocal.begin() as db:
        db.execute(text("UPDATE mfg_registry_counters SET last_number=999 WHERE category='APP' AND product_type='TSH'"))
    assert acquire(6)["permanent_id"] == "HF-APP-TSH-1000"


def test_registry_evidence_upload_is_private_and_validated(client):
    admin = _auth(_login(client, *_grant("staff", "mfg_admin")))
    root = "/api/mfg/files"
    category = {"category_id": "17"}
    for name, payload in (("test.json", b"not json"), ("test.csv", b"size,body\0")):
        assert client.post(root, headers=admin, data=category, files={"files": (name, payload)}).status_code == 400
    payload = b"size,body\nM,40\n"
    stored = client.post(root, headers=admin, data=category, files={"files": ("TEST-sizing.csv", payload)})
    assert stored.status_code == 201, stored.text
    version = stored.json()["items"][0]["latest"]["id"]
    route = f"/api/mfg/file-versions/{version}/content"
    download = client.get(route, headers=admin)
    assert download.content == payload
    assert download.headers["content-disposition"] == 'attachment; filename="TEST-sizing.csv"'
    restricted = _auth(_login(client, *_grant("staff", "mfg_viewer")))
    assert client.get(route, headers=restricted).status_code == 404
    client.cookies.clear()
    assert client.get(route).status_code == 401


def test_export_timestamp_matches_production_receipt_format():
    from datetime import UTC, datetime

    from app.mfg.registry import export_timestamp

    dt = datetime(2026, 12, 7, 0, 46, 40, 925873, tzinfo=UTC)
    value = export_timestamp(dt)
    assert value == "2026-12-07T00:46:40.925873+00:00"
    assert value.startswith("2026-12-07T") and " 00:46:40" not in value
