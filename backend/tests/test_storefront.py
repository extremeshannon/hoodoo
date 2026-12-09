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


# ---------------------------------------------------------------- store listings, accounts, measurements


def _forge_product(requires_measurements=False, in_store=True, price="40.00"):
    from decimal import Decimal

    from app.database import SessionLocal
    from app.mfg.models import MfgProduct, MfgProductCategory, MfgProductOption, MfgProductOptionValue
    from app.storefront_models import StoreListing

    db = SessionLocal()
    try:
        tag = uuid.uuid4().hex[:6].upper()
        cat = MfgProductCategory(code=f"TST{tag}", name="Test Apparel")
        db.add(cat)
        db.flush()
        p = MfgProduct(category_id=cat.id, code=f"HF-TST-{tag}", name=f"Test Shirt {tag}", product_type="manufactured", fulfillment_type="made_to_order")
        db.add(p)
        db.flush()
        opt = MfgProductOption(product_id=p.id, code="size", name="Size")
        db.add(opt)
        db.flush()
        db.add_all([MfgProductOptionValue(option_id=opt.id, code="m", label="M", sort_order=1),
                    MfgProductOptionValue(option_id=opt.id, code="xl", label="XL", sort_order=2)])
        db.add(StoreListing(product_id=p.id, in_store=in_store, price=Decimal(price) if price else None, section="apparel",
                            requires_measurements=requires_measurements, option_prices={"size": {"xl": "3.00"}},
                            addons=[{"code": "num", "label": "Number", "price": "5.00"}]))
        db.commit()
        return p.code
    finally:
        db.close()


def _customer(client, **kw):
    email = f"cust-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/store/account/register", json={"full_name": "Cus Tomer", "email": email, "password": "long-enough-pass", **kw})
    assert r.status_code == 201, r.text
    return email, {"Authorization": "Bearer " + r.json()["access_token"]}


def test_only_in_store_products_reach_the_catalog(client):
    shown = _forge_product()
    hidden = _forge_product(in_store=False)
    data = _script_json(client.get("/js/catalog.js").text, "HAK")
    ids = {p["id"]: p for p in data["products"]}
    assert shown in ids and hidden not in ids
    p = ids[shown]
    assert p["base"] == 40.0 and p["groups"][0]["choices"][1]["priceAdjust"] == 3.0 and p["addons"][0]["id"] == "num"


def test_order_priced_from_store_listing(client):
    code = _forge_product()
    _, h = _customer(client)
    body = {"lines": [{"product_slug": code, "quantity": 2, "configuration": {"option_selections": {"size": "xl"}, "addon_ids": ["num"]}}],
            "fulfillment": {"method": "pickup"}}
    r = client.post("/api/orders", json=body, headers=h)
    assert r.status_code == 201, r.text
    assert r.json()["subtotal"] == "96.00"  # (40 + 3 + 5) x 2
    missing = client.post("/api/orders", json={"lines": [{"product_slug": code, "quantity": 1, "configuration": {}}]}, headers=h)
    assert missing.status_code == 400 and "size" in missing.json()["detail"].lower()
    hidden = _forge_product(in_store=False)
    r2 = client.post("/api/orders", json={"lines": [{"product_slug": hidden, "quantity": 1, "configuration": {"option_selections": {"size": "m"}}}]}, headers=h)
    assert r2.status_code == 400


def test_custom_suit_needs_measurements(client):
    code = _forge_product(requires_measurements=True)
    _, h = _customer(client)
    body = {"lines": [{"product_slug": code, "quantity": 1, "configuration": {"option_selections": {"size": "m"}}}]}
    r = client.post("/api/orders", json=body, headers=h)
    assert r.status_code == 400 and "measurements" in r.json()["detail"]
    vals = {k: 30 for k in ("neck", "chest", "waist", "hips", "torso", "sleeve", "bicep", "thigh", "inseam", "outseam")}
    m = client.put("/api/store/account/measurements", json={"unit": "in", "fit": "regular", "values": vals}, headers=h)
    assert m.status_code == 200 and m.json()["measurements_complete"] is True
    assert client.post("/api/orders", json=body, headers=h).status_code == 201


def test_signup_profile_and_password_change(client):
    email, h = _customer(client, phone="907-555-0100", marketing=True)
    dup = client.post("/api/store/account/register", json={"full_name": "X", "email": email, "password": "long-enough-pass"})
    assert dup.status_code == 409
    short = client.post("/api/store/account/register", json={"full_name": "X", "email": "s@example.com", "password": "short"})
    assert short.status_code == 422
    acc = client.get("/api/store/account", headers=h).json()
    assert acc["phone"] == "907-555-0100" and acc["marketing"] is True and acc["email_confirmed"] is True
    upd = client.put("/api/store/account", json={"full_name": "New Name", "phone": "1", "company": "Team", "address": {"line1": "1 Main", "city": "Wasilla", "region": "AK", "postal": "99654", "country": "US"}, "marketing": False}, headers=h)
    assert upd.status_code == 200 and upd.json()["address"]["city"] == "Wasilla"
    bad = client.post("/api/store/account/password", json={"current": "wrong", "new": "another-long-pass"}, headers=h)
    assert bad.status_code == 400
    ok = client.post("/api/store/account/password", json={"current": "long-enough-pass", "new": "another-long-pass"}, headers=h)
    assert ok.status_code == 200
    assert client.get("/api/store/account", headers=h).status_code == 401  # old token is signed out
    assert client.get("/api/store/account", headers={"Authorization": "Bearer " + ok.json()["access_token"]}).status_code == 200


def test_email_verification_blocks_orders_when_mail_is_on(client, monkeypatch):
    import app.storefront_accounts as acc

    sent = []
    monkeypatch.setattr(acc, "mail_enabled", lambda: True)
    monkeypatch.setattr(acc, "send_mail", lambda *a, **k: sent.append(a) or True)
    code = _forge_product()
    _, h = _customer(client)
    assert sent, "verification email queued"
    link = sent[0][2]
    token = link.split("token=")[1].split()[0]
    body = {"lines": [{"product_slug": code, "quantity": 1, "configuration": {"option_selections": {"size": "m"}}}]}
    assert client.post("/api/orders", json=body, headers=h).status_code == 403
    assert client.post("/api/store/account/verify", json={"token": "nope-nope-nope"}).status_code == 400
    assert client.post("/api/store/account/verify", json={"token": token}).status_code == 200
    assert client.post("/api/orders", json=body, headers=h).status_code == 201


def test_forge_pricing_editor_feeds_the_store(client):
    from tests.test_forge_north_live import _FORGE_HOST, _sign_in, _staff_user

    _sign_in(client, _staff_user("mfg_admin"))
    page = client.get("/forge/pricing", headers=_FORGE_HOST)
    assert page.status_code == 200, page.text[:300]
    assert "p:embroidery.perPiece.8k.48" in page.text
    bad = client.post("/forge/actions/pricing", data={"p:embroidery.perPiece.8k.48": "abc"}, headers=_FORGE_HOST, follow_redirects=False)
    assert bad.status_code == 303
    ok = client.post("/forge/actions/pricing", data={"p:embroidery.perPiece.8k.48": "10.75", "p:dyeSub.setup": "45"}, headers=_FORGE_HOST, follow_redirects=False)
    assert ok.status_code == 303
    data = _script_json(client.get("/js/mfg-data.js").text, "HAK_MFG")
    assert data["pricing"]["embroidery"]["perPiece"]["8k"]["48"] == 10.75 and data["pricing"]["dyeSub"]["setup"] == 45
    from app.database import SessionLocal
    from app.decoration import clear_pricing_cache
    from app.storefront_models import StoreSetting

    with SessionLocal() as db:  # leave the shared test database on the file prices
        db.delete(db.get(StoreSetting, "decoration_pricing"))
        db.commit()
    clear_pricing_cache()


def test_forge_store_listing_form(client):
    from tests.test_forge_north_live import _FORGE_HOST, _sign_in, _staff_user

    code = _forge_product(in_store=False, price=None)
    _sign_in(client, _staff_user("mfg_admin"))
    page = client.get(f"/forge/products/{code}", headers=_FORGE_HOST)
    assert page.status_code == 200 and "Store listing" in page.text
    no_price = client.post(f"/forge/actions/products/{code}/store", data={"in_store": "on", "price": ""}, headers=_FORGE_HOST, follow_redirects=False)
    assert no_price.status_code == 303
    assert code not in {p["id"] for p in _script_json(client.get("/js/catalog.js").text, "HAK")["products"]}
    ok = client.post(f"/forge/actions/products/{code}/store", data={"in_store": "on", "price": "55", "section": "skydiving", "requires_measurements": "on",
                                                                    "opt__size__xl": "4", "addons": "cam | Camera mount | 20"}, headers=_FORGE_HOST, follow_redirects=False)
    assert ok.status_code == 303
    p = next(p for p in _script_json(client.get("/js/catalog.js").text, "HAK")["products"] if p["id"] == code)
    assert p["base"] == 55 and p["cat"] == "jumpsuits" and p["measurements"] is True and p["addons"][0]["price"] == 20


def test_maintenance_mode_hides_store_from_public_not_staff(client):
    from app import storefront_mode
    from app.database import SessionLocal
    from tests.test_forge_north_live import _FORGE_HOST, _sign_in, _staff_user

    with SessionLocal() as db:
        storefront_mode.save(db, True, "Back soon.", None)
    try:
        home = client.get("/")
        assert home.status_code == 503 and "Back soon." in home.text and home.headers["x-robots-tag"] == "noindex"
        assert client.get("/shop.html").status_code == 503
        assert client.get("/portal-login.html").status_code == 200
        assert client.get("/css/site.css").status_code == 200
        assert client.post("/api/store/inquiries", json=_contact()).status_code == 503
        assert client.post("/api/store/account/register", json={"full_name": "X", "email": "m@example.com", "password": "long-enough-pass"}).status_code == 503
        assert client.get("/forge/settings", headers=_FORGE_HOST, follow_redirects=False).status_code in (302, 303, 401)
        _sign_in(client, _staff_user("mfg_admin"))
        assert client.get("/shop.html").status_code == 200  # staff review the store
        page = client.get("/forge/settings", headers=_FORGE_HOST)
        assert page.status_code == 200 and "Maintenance mode" in page.text
        off = client.post("/forge/actions/settings/storefront", data={"message": "Opening soon"}, headers=_FORGE_HOST, follow_redirects=False)
        assert off.status_code == 303
        client.cookies.clear()
        assert client.get("/shop.html").status_code == 200
    finally:
        with SessionLocal() as db:
            storefront_mode.save(db, False, "", None)


def test_robots_and_favicon_follow_maintenance(client):
    from app import storefront_mode
    from app.database import SessionLocal

    assert "Disallow: /forge" in client.get("/robots.txt").text
    assert client.get("/favicon.ico").status_code == 200
    with SessionLocal() as db:
        storefront_mode.save(db, True, "", None)
    try:
        assert client.get("/robots.txt").text.strip().endswith("Disallow: /")
        assert _script_json(client.get("/js/catalog.js").text, "HAK")["maintenance"] is True
    finally:
        with SessionLocal() as db:
            storefront_mode.save(db, False, "", None)


def test_forge_options_editor_feeds_store_and_orders(client):
    from tests.test_forge_north_live import _FORGE_HOST, _sign_in, _staff_user

    code = _forge_product()
    _sign_in(client, _staff_user("mfg_admin"))
    act = lambda op, **d: client.post(f"/forge/actions/products/{code}/options/{op}", data=d, headers=_FORGE_HOST, follow_redirects=False)
    page = client.get(f"/forge/products/{code}", headers=_FORGE_HOST)
    assert page.status_code == 200 and "Options · sizes, colors, cuts" in page.text and "Adult sizes XS–5XL" in page.text
    assert act("preset", preset="adult").status_code == 303
    assert act("add-option", name="Color").status_code == 303
    assert act("add-values", option="COLOR", labels="Black, Hunter Orange\nNavy").status_code == 303
    assert act("move-value", option="COLOR", value="NAVY", dir="up").status_code == 303
    assert act("rename-value", option="COLOR", value="HUNTER-ORANGE", label="Blaze Orange").status_code == 303
    assert act("delete-value", option="size", value="m").status_code == 303
    assert act("add-option", name="Color").status_code == 303  # duplicate: error flash, no crash
    p = next(p for p in _script_json(client.get("/js/catalog.js").text, "HAK")["products"] if p["id"] == code)
    size, color = p["groups"]
    assert [c["id"] for c in size["choices"]] == ["xl", "xs", "s", "l", "2xl", "3xl", "4xl", "5xl"]
    assert size["choices"][0]["priceAdjust"] == 3.0
    assert [c["label"] for c in color["choices"]] == ["Black", "Navy", "Blaze Orange"]
    _, h = _customer(client)
    body = {"lines": [{"product_slug": code, "quantity": 1, "configuration": {"option_selections": {"size": "xl", "color": "navy"}}}]}
    r = client.post("/api/orders", json=body, headers=h)
    assert r.status_code == 201 and r.json()["subtotal"] == "43.00"
    _sign_in(client, _staff_user("mfg_admin"))
    assert act("delete-option", option="COLOR").status_code == 303
    p = next(p for p in _script_json(client.get("/js/catalog.js").text, "HAK")["products"] if p["id"] == code)
    assert [g["id"] for g in p["groups"]] == ["size"]


def test_section_listing_pages_exist(client):
    from app.storefront import SECTIONS

    for _, (_, _, page, _) in SECTIONS.items():
        r = client.get("/" + page)
        assert r.status_code == 200, page
    assert 'data-list="upc"' in client.get("/snowmachine.html").text
    assert 'data-list="other"' in client.get("/gear.html").text
