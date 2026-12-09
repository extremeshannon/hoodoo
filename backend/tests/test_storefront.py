"""Public storefront: live page data, uploads and contact / quote / project intake."""

from __future__ import annotations

import json
import uuid

import pytest

from app.routers.storefront import reset_limits


@pytest.fixture(autouse=True)
def _fresh_limits():
    reset_limits()
    yield
    reset_limits()


def _script_json(text: str, var: str) -> dict:
    prefix = f"window.{var} = "
    body = text[text.index(prefix) + len(prefix):].rstrip().rstrip(";")
    return json.loads(body)


def test_catalog_script_is_public_and_live(client):
    r = client.get("/js/catalog.js")
    assert r.status_code == 200
    assert "javascript" in r.headers["content-type"]
    data = _script_json(r.text, "HAK")
    assert data["live"] is True
    assert {"pickup", "checkout", "zones"} <= set(data["shipping"])
    for p in data["products"]:
        assert {"id", "name", "base", "groups", "addons", "img", "href"} <= set(p)


def test_mfg_script_hides_internal_equipment_fields(client):
    r = client.get("/js/mfg-data.js")
    assert r.status_code == 200
    data = _script_json(r.text, "HAK_MFG")
    assert "pricing" in data and "embroidery" in data["pricing"]
    for e in data["equipment"]:
        assert set(e) == {"name", "make", "model", "category"}


def _contact(**kw):
    body = {"kind": "contact", "name": "Test Person", "email": "Test@Example.com", "topic": "product", "message": "Hello"}
    body.update(kw)
    return body


def test_contact_inquiry_is_saved_and_idempotent(client):
    key = str(uuid.uuid4())
    r1 = client.post("/api/store/inquiries", json=_contact(), headers={"Idempotency-Key": key})
    assert r1.status_code == 201, r1.text
    r2 = client.post("/api/store/inquiries", json=_contact(), headers={"Idempotency-Key": key})
    assert r2.status_code == 201
    assert r1.json()["reference"] == r2.json()["reference"]
    r3 = client.post("/api/store/inquiries", json=_contact(message="Different"), headers={"Idempotency-Key": key})
    assert r3.status_code == 409


def test_inquiry_validation_and_honeypot(client):
    assert client.post("/api/store/inquiries", json=_contact(kind="spam")).status_code == 422
    assert client.post("/api/store/inquiries", json=_contact(email="not-an-email")).status_code == 422
    r = client.post("/api/store/inquiries", json=_contact(website="http://bot"))
    assert r.status_code == 201  # bots get a normal-looking answer


def test_inquiry_rate_limit(client):
    codes = [client.post("/api/store/inquiries", json=_contact(message=f"m{i}")).status_code for i in range(8)]
    assert codes[:6] == [201] * 6
    assert codes[-1] == 429


def test_upload_rules(client):
    bad = client.post("/api/store/uploads", files={"file": ("x.exe", b"MZ", "application/octet-stream")})
    assert bad.status_code == 400
    empty = client.post("/api/store/uploads", files={"file": ("x.png", b"", "image/png")})
    assert empty.status_code == 400
    ok = client.post("/api/store/uploads", files={"file": ("../logo final.png", b"\x89PNG data", "image/png")})
    assert ok.status_code == 201, ok.text
    up = ok.json()
    assert up["name"] == "logo final.png" and up["size"] == 9
    r = client.post("/api/store/inquiries", json=_contact(kind="project", attachments=[up["token"]], details={"roster": [{"name": "A", "number": "1", "size": "M"}]}))
    assert r.status_code == 201, r.text
    missing = client.post("/api/store/inquiries", json=_contact(attachments=["0" * 32]))
    assert missing.status_code == 400


def test_staff_only_inquiry_list(client):
    assert client.get("/api/store/inquiries").status_code == 401


def test_forge_web_inquiries_page_lists_submissions(client):
    from tests.test_forge_north_live import _FORGE_HOST, _sign_in, _staff_user

    r = client.post("/api/store/inquiries", json=_contact(name="Page Check", message="Shown in Forge"))
    ref = r.json()["reference"]
    _sign_in(client, _staff_user())
    page = client.get("/forge/customers/web-inquiries", headers=_FORGE_HOST)
    assert page.status_code == 200, page.text[:400]
    assert ref in page.text and "Page Check" in page.text
    lst = client.get("/api/store/inquiries")
    assert lst.status_code == 200
    item = next(i for i in lst.json()["items"] if i["reference"] == ref)
    p = client.patch(f"/api/store/inquiries/{item['id']}", json={"status": "replied", "staff_note": "Called back"})
    assert p.status_code == 200 and p.json()["status"] == "replied"


def test_forge_web_orders_page_and_status(client):
    from tests.test_forge_north_live import _FORGE_HOST, _sign_in, _staff_user

    _sign_in(client, _staff_user())
    page = client.get("/forge/orders/web", headers=_FORGE_HOST)
    assert page.status_code == 200, page.text[:400]
    assert "Web Orders" in page.text
    bad = client.patch(f"/api/store/orders/{uuid.uuid4()}", json={"status": "nope"})
    assert bad.status_code == 400
    missing = client.patch(f"/api/store/orders/{uuid.uuid4()}", json={"status": "confirmed"})
    assert missing.status_code == 404
