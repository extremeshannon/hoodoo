"""The registry role: narrow authority, duplicate prevention, transactional allocation and audit actors."""

from hashlib import sha256
from uuid import uuid4

from sqlalchemy import text

from app.database import SessionLocal
from tests.test_mfg_dropbox import _auth, _grant, _login

ROOT = "/api/mfg/registry"


def _actor(email):
    with SessionLocal() as db:
        return str(db.execute(text("SELECT id FROM users WHERE email=:email"), {"email": email}).scalar_one())


def _number(identifier):
    return int(identifier.rsplit("-", 1)[1])


def test_registry_role_has_only_registry_authority(client):
    with SessionLocal() as db:
        codes = set(db.execute(text("""SELECT p.code FROM mfg_roles r JOIN mfg_role_permissions rp ON rp.role_id=r.id
            JOIN mfg_permissions p ON p.id=rp.permission_id WHERE r.code='mfg_registry'""")).scalars())
    assert codes == {"mfg.view", "mfg.registry"}

    email, password = _grant("staff", "mfg_registry")
    registry = _auth(_login(client, email, password))
    me = client.get("/api/mfg/me", headers=registry).json()
    assert set(me["permissions"]) == {"mfg.view", "mfg.registry"}
    assert me["sections"]["products"] is True
    for closed in ("sales", "purchasing", "inventory", "reports", "settings"):
        assert me["sections"][closed] is False

    # Reads that the development pages need.
    for path in ("/terms", "/allocations", "/development", "/apparel-development", "/provisional", "/allocations.csv"):
        assert client.get(ROOT + path, headers=registry).status_code == 200, path

    # Everything else stays closed: governance, retirement, products, storage, sales, security.
    term = {"dimension": "category", "code": "APP", "label": "x", "source": "x"}
    assert client.post(ROOT + "/terms", headers=registry, json=term).status_code == 404
    assert client.post(ROOT + "/allocations/HF-APP-TSH-001/retire", headers=registry).status_code == 404
    assert client.post(ROOT + "/allocations/HF-APP-TSH-001/colorways", headers=registry, json={
        "label": "x", "regions": {"front": "HF-CLR-99999"}, "source": "x"}).status_code == 404
    assert client.post("/api/mfg/products", headers=registry, json={}).status_code in (403, 404, 422)
    assert client.get("/api/mfg/products", headers=registry).status_code == 404
    assert client.post("/api/mfg/dropbox/roots", headers=registry, json={"paths": ["/x"], "replace": True}).status_code == 404
    assert client.post("/api/mfg/dropbox/sync", headers=registry).status_code == 404
    assert client.post("/api/mfg/dropbox/manufacturing/disconnect", headers=registry).status_code == 404
    assert client.get("/api/mfg/settings/storage", headers=registry).status_code == 404
    assert client.get("/api/mfg/sales/customers", headers=registry).status_code in (403, 404)
    assert client.get("/api/admin/accounts", headers=registry).status_code in (401, 403, 404)
    # No other role has silently gained it: an ordinary reader cannot allocate or import.
    reader = _auth(_login(client, *_grant("staff", "mfg_reader")))
    assert client.post(ROOT + "/allocations", headers=reader, json={}).status_code == 404
    assert client.put(ROOT + "/provisional/TEST-1", headers=reader, json={}).status_code == 404


def test_registry_identity_allocates_once_rolls_back_cleanly_and_is_audited(client):
    admin = _auth(_login(client, *_grant("staff", "mfg_admin")))
    email, password = _grant("staff", "mfg_registry")
    registry = _auth(_login(client, email, password))
    actor = _actor(email)
    suffix = uuid4().hex[:7]
    category = client.get("/api/mfg/products/categories", headers=admin).json()[0]["id"]

    def body(index, **extra):
        return {"contract": "R001", "intake_id": f"TEST-RP-{suffix}-{index}", "name": f"TEST registry shirt {suffix} {index}",
                "classification": {"category": "APP", "product_type": "JKT", "fit": "UR"}, "legacy_category_id": category,
                "legacy_aliases": [f"Reg-{suffix}-{index}"], **extra}

    first = client.post(ROOT + "/allocations", headers=registry, json=body(1))
    assert first.status_code == 200, first.text
    # A failure after the counter moved (no workspace category) must not burn a number.
    broken = {k: v for k, v in body(2).items() if k != "legacy_category_id"}
    assert client.post(ROOT + "/allocations", headers=registry, json=broken).status_code == 409
    unknown = body(3, classification={"category": "APP", "product_type": "ZZZ"})
    assert client.post(ROOT + "/allocations", headers=registry, json=unknown).status_code == 409
    second = client.post(ROOT + "/allocations", headers=registry, json=body(4))
    assert second.status_code == 200, second.text
    assert _number(second.json()["permanent_id"]) == _number(first.json()["permanent_id"]) + 1

    # Duplicate prevention: same body is idempotent; a different body or a reused alias is refused.
    again = client.post(ROOT + "/allocations", headers=registry, json=body(1))
    assert again.status_code == 200 and again.json()["permanent_id"] == first.json()["permanent_id"]
    assert client.post(ROOT + "/allocations", headers=registry, json=body(1, priority=9)).status_code == 409
    reused = body(5, legacy_aliases=body(1)["legacy_aliases"])
    assert client.post(ROOT + "/allocations", headers=registry, json=reused).status_code == 409

    # Audit: the registry actor is recorded on the identity, the product and the manifest.
    identifier = first.json()["permanent_id"]
    with SessionLocal() as db:
        row = db.execute(text("SELECT allocated_by, product_id FROM mfg_registry_products WHERE permanent_id=:id"),
                         {"id": identifier}).mappings().one()
        assert str(row["allocated_by"]) == actor
        audit = db.execute(text("SELECT count(*) FROM mfg_product_audit WHERE product_id=:id AND actor_id=:actor"),
                           {"id": row["product_id"], "actor": actor}).scalar()
        assert audit >= 1

    stored = client.post("/api/mfg/files", headers=admin, data={"category_id": "5"}, files=[
        ("files", (f"TEST-RP-{suffix}.lbrn2", f"TEST {suffix}".encode(), "application/octet-stream")),
    ])
    assert stored.status_code == 201, stored.text
    version = stored.json()["items"][0]["latest"]["id"]
    manifest = {"contract": "R001", "sequence": 1, "product_revision": 1,
                "files": [{"version_id": version, "role": "lightburn", "sha256": sha256(f"TEST {suffix}".encode()).hexdigest()}]}
    path = ROOT + "/allocations/" + identifier + "/manifests/development"
    assert client.put(path, headers=registry, json=manifest).status_code == 200
    assert client.put(path, headers=registry, json=manifest).status_code == 200
    assert client.put(path, headers=registry, json={**manifest, "note": "different"}).status_code == 409
    with SessionLocal() as db:
        importer = db.execute(text("SELECT importer_id FROM mfg_registry_manifests WHERE permanent_id=:id"),
                              {"id": identifier}).scalar_one()
        assert str(importer) == actor

    # Administrators keep the same authority.
    admin_allocation = client.post(ROOT + "/allocations", headers=admin, json=body(6))
    assert admin_allocation.status_code == 200, admin_allocation.text


def test_provisional_records_are_append_only_and_never_allocate(client):
    email, password = _grant("staff", "mfg_registry")
    registry = _auth(_login(client, email, password))
    actor = _actor(email)
    suffix = uuid4().hex[:7]
    intake = f"TEST-PROV-{suffix}"
    path = f"{ROOT}/provisional/{intake}"
    record = {"name": "TEST provisional", "category": "APP", "status": "duplicate candidate"}
    before = client.get(ROOT + "/allocations", headers=registry).json()["allocations"]

    created = client.put(path, headers=registry, json={"register_revision": 1, "record_class": "PROVISIONAL_DUPLICATE", "record": record})
    assert created.status_code == 200 and created.json()["unchanged"] is False
    same = client.put(path, headers=registry, json={"register_revision": 1, "record_class": "PROVISIONAL_DUPLICATE", "record": record})
    assert same.status_code == 200 and same.json()["unchanged"] is True
    changed = {"register_revision": 1, "record_class": "PROVISIONAL_DUPLICATE", "record": {**record, "name": "other"}}
    assert client.put(path, headers=registry, json=changed).status_code == 409
    assert client.put(path, headers=registry, json={**changed, "register_revision": 2}).status_code == 200
    # Replaying the identical older revision is a harmless retry; new content may not reuse an old revision.
    replay = client.put(path, headers=registry, json={**changed, "register_revision": 1, "record": record})
    assert replay.status_code == 200 and replay.json()["unchanged"] is True
    assert client.put(path, headers=registry, json={**changed, "register_revision": 1}).status_code == 409
    assert client.put(path, headers=registry, json={"register_revision": 3, "record_class": "bad class", "record": {}}).status_code == 422

    shown = {item["intake_id"]: item for item in client.get(ROOT + "/provisional", headers=registry).json()["records"]}
    assert shown[intake]["register_revision"] == 2 and shown[intake]["record"]["name"] == "other"
    assert shown[intake]["permanent_id"] is None
    assert client.get(ROOT + "/allocations", headers=registry).json()["allocations"] == before

    with SessionLocal() as db:
        assert str(db.execute(text("SELECT imported_by FROM mfg_registry_provisional WHERE intake_id=:id AND register_revision=1"),
                              {"id": intake}).scalar_one()) == actor
        for statement in ("UPDATE mfg_registry_provisional SET record='{}'::jsonb WHERE intake_id=:id",
                          "DELETE FROM mfg_registry_provisional WHERE intake_id=:id"):
            try:
                db.execute(text(statement), {"id": intake})
                raise AssertionError("history must be append-only")
            except Exception as exc:
                assert "append-only" in str(exc)
                db.rollback()
