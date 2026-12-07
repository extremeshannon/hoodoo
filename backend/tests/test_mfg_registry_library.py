"""The unified product library: one list for registry-only staff, HF-STD-001 labels, per-product thumbnails."""

from hashlib import sha256
from uuid import uuid4

from sqlalchemy import text

from app.database import SessionLocal
from tests.test_mfg_dropbox import _auth, _grant, _login

ROOT = "/api/mfg/registry"


def _setup(client):
    admin = _auth(_login(client, *_grant("staff", "mfg_admin")))
    registry = _auth(_login(client, *_grant("staff", "mfg_registry")))
    suffix = uuid4().hex[:7]
    category = client.get("/api/mfg/products/categories", headers=admin).json()[0]["id"]
    allocated = client.post(ROOT + "/allocations", headers=registry, json={
        "contract": "R001", "intake_id": f"TEST-LIB-{suffix}", "name": f"TEST library bag {suffix}",
        "classification": {"category": "PWR", "product_type": "JKT"}, "legacy_category_id": category,
        "legacy_aliases": [f"Lib-{suffix}"]})
    assert allocated.status_code == 200, allocated.text
    record = {"ref": f"TEST-LIB-P-{suffix}", "name": f"TEST provisional {suffix}", "category": "APP", "product_type": "TSH",
              "development_status": "QUEUED", "source_location": "Manufacturing/x", "outstanding_decisions": ["Fit?"]}
    imported = client.put(ROOT + f"/provisional/TEST-LIB-P-{suffix}", headers=registry, json={
        "register_revision": 1, "record_class": "PROVISIONAL_UNRESOLVED", "record": record})
    assert imported.status_code == 200, imported.text
    return admin, registry, suffix, allocated.json()


def test_library_lists_every_record_with_standard_labels_to_a_registry_only_account(client):
    admin, registry, suffix, allocated = _setup(client)
    reader = _auth(_login(client, *_grant("staff", "mfg_reader")))
    assert client.get(ROOT + "/library", headers=reader).status_code == 404

    body = client.get(ROOT + "/library", headers=registry).json()
    assert set(body["counts"]) == {"permanent", "provisional", "planned", "asset"}
    by_key = {row["key"]: row for row in body["records"]}
    permanent = by_key[allocated["permanent_id"]]
    assert permanent["kind"] == "permanent" and permanent["category"] == "Powersports"
    assert "Dog" not in str(permanent) and "CUSTOM" not in str(permanent)
    provisional = by_key[f"TEST-LIB-P-{suffix}"]
    assert provisional["kind"] == "provisional" and provisional["permanent_id"] is None and provisional["product_id"] is None
    assert provisional["category"] == "Apparel" and provisional["has_thumbnail"] is False
    assert client.get(ROOT + "/library", headers=admin).status_code == 200

    # A product page can be opened by permanent id, intake id or the manufacturing product id.
    for key in (permanent["permanent_id"], permanent["intake_id"], str(permanent["product_id"])):
        item = client.get(ROOT + f"/library/{key}", headers=registry)
        assert item.status_code == 200 and item.json()["permanent_id"] == permanent["permanent_id"], key
    detail = client.get(ROOT + f"/library/TEST-LIB-P-{suffix}", headers=registry).json()
    assert detail["detail"]["outstanding_decisions"] == ["Fit?"]
    assert client.get(ROOT + "/library/NOT-A-RECORD", headers=registry).status_code == 404
    assert client.get(ROOT + "/library/not%20valid!", headers=registry).status_code in (404, 422)


def _thumbnail(intake, mime="image/jpeg", folder="thumbnails"):
    """A linked thumbnail the way the sync records one: file, version and remote path."""
    with SessionLocal() as db:
        category = db.execute(text("SELECT id FROM mfg_file_categories ORDER BY id LIMIT 1")).scalar_one()
        file_id, version_id = uuid4(), uuid4()
        db.execute(text("INSERT INTO mfg_files (id,category_id,title) VALUES (:f,:c,:t)"), {"f": file_id, "c": category, "t": f"{intake}.jpg"})
        db.execute(text("""INSERT INTO mfg_file_versions (id,file_id,version_number,revision_label,status,file_role,original_filename,
            storage_key,mime_type,byte_size,sha256) VALUES (:v,:f,1,'A','approved','master_source',:n,:k,:m,3,:h)"""),
            {"v": version_id, "f": file_id, "n": f"{intake}.jpg", "k": uuid4().hex, "m": mime, "h": sha256(b"abc").hexdigest()})
        db.execute(text("""INSERT INTO mfg_remote_files (id,file_version_id,provider,remote_id,path,rev)
            VALUES (:i,:v,'dropbox',:r,:p,'r1')"""), {"i": uuid4(), "v": version_id, "r": f"id:{uuid4().hex}",
            "p": f"/Hoodoo Forge/Development Status/Product Library/{folder}/{intake}.jpg"})
        db.commit()
        return file_id, version_id


def test_thumbnail_is_per_product_images_only_and_sets_the_photograph(client):
    admin, registry, suffix, allocated = _setup(client)
    assert client.get(ROOT + f"/library/{allocated['permanent_id']}/thumbnail", headers=registry).status_code == 204
    assert client.get(ROOT + "/library/NOT-A-RECORD/thumbnail", headers=registry).status_code == 404
    assert client.put(ROOT + f"/library/{allocated['permanent_id']}/photograph", headers=registry).status_code == 404

    file_id, _ = _thumbnail(f"TEST-LIB-{suffix}")
    row = {r["key"]: r for r in client.get(ROOT + "/library", headers=registry).json()["records"]}[allocated["permanent_id"]]
    assert row["has_thumbnail"] is True
    first = client.put(ROOT + f"/library/{allocated['permanent_id']}/photograph", headers=registry)
    assert first.status_code == 200 and first.json()["file_id"] == str(file_id)
    assert client.put(ROOT + f"/library/{allocated['permanent_id']}/photograph", headers=registry).status_code == 200  # idempotent
    with SessionLocal() as db:
        links = db.execute(text("SELECT count(*) FROM mfg_product_files WHERE product_id=:p AND role='photograph'"),
                           {"p": allocated["product_id"]}).scalar()
    assert links == 1
    # Provisional records have no product to hold a photograph.
    assert client.put(ROOT + f"/library/TEST-LIB-P-{suffix}/photograph", headers=registry).status_code in (404, 409)
    reader = _auth(_login(client, *_grant("staff", "mfg_reader")))
    assert client.put(ROOT + f"/library/{allocated['permanent_id']}/photograph", headers=reader).status_code == 404

    # Anything that is not a plain image is never served through the thumbnail route.
    _thumbnail(f"TEST-LIB-P-{suffix}", "application/pdf")
    assert client.get(ROOT + f"/library/TEST-LIB-P-{suffix}/thumbnail", headers=registry).status_code == 204


def test_a_whole_contact_sheet_is_never_the_product_photograph(client):
    admin, registry, suffix, allocated = _setup(client)
    sheet, _ = _thumbnail("thumbs_2", folder="evidence")
    with SessionLocal() as db:
        db.execute(text("INSERT INTO mfg_product_files (id,product_id,file_id,role) VALUES (:i,:p,:f,'photograph')"),
                   {"i": uuid4(), "p": allocated["product_id"], "f": sheet})
        db.commit()
    mine = f"/api/mfg/registry/development"

    def developed():
        rows = client.get(mine, headers=registry).json()["products"]
        return next(row for row in rows if row["permanent_id"] == allocated["permanent_id"])

    assert developed()["photograph"]["file_id"] is None and developed()["has_thumbnail"] is False
    own, _ = _thumbnail(f"TEST-LIB-{suffix}")
    assert client.put(ROOT + f"/library/{allocated['permanent_id']}/photograph", headers=registry).status_code == 200
    assert developed()["photograph"]["file_id"] == str(own) and developed()["has_thumbnail"] is True
