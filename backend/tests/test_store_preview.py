"""Preview Customer Store Product: the real store page for any product, staff only, and nothing changes."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.database import SessionLocal
from app.mfg.models import MfgProduct, MfgProductAudit
from app.storefront_models import StoreListing
from tests.test_forge_in_work import pair  # noqa: F401
from tests.test_forge_north_live import _FORGE_HOST, _sign_in, _staff_user
from tests.test_storefront import _customer, _forge_product, _script_json


def _page(client, code):
    return client.get(f"/product-preview.html?id={code}", headers=_FORGE_HOST, follow_redirects=False)


def _entry(client, code):
    data = _script_json(client.get(f"/product-preview.js?id={code}", headers=_FORGE_HOST).text, "HAK")
    return next(p for p in data["products"] if p["id"] == code)


def _edit(code, **values):
    with SessionLocal() as db:
        p = db.scalar(select(MfgProduct).where(MfgProduct.code == code))
        listing = db.get(StoreListing, p.id)
        for k, v in values.items():
            setattr(listing if listing is not None and hasattr(listing, k) else p, k, v)
        db.commit()
        return str(p.id)


def test_signed_out_and_customers_are_refused(client: TestClient):
    code = _forge_product(in_store=False)
    for host in (_FORGE_HOST, {}):
        for path in ("/product-preview.html", "/product-preview.js"):
            r = client.get(f"{path}?id={code}", headers=host, follow_redirects=False)
            assert r.status_code == 302 and r.headers["location"].startswith("/login?next=")
            assert code not in r.text
    _, h = _customer(client)
    for path in ("/product-preview.html", "/product-preview.js"):
        r = client.get(f"{path}?id={code}", headers=h, follow_redirects=False)
        assert r.status_code in (302, 401, 403, 404) and code not in r.text


def test_unlisted_product_uses_the_store_page_and_stays_unlisted(client: TestClient, pair):  # noqa: F811
    _, code = pair  # In Work, no store listing
    _sign_in(client, _staff_user())

    def counts():
        with SessionLocal() as db:
            return [db.scalar(select(func.count()).select_from(t)) for t in (StoreListing, MfgProductAudit)]

    before = counts()
    r = _page(client, code)
    assert r.status_code == 200, r.text[:300]
    assert r.headers["cache-control"] == "no-store" and "noindex" in r.headers["x-robots-tag"]
    assert "connect-src 'none'; form-action 'none'" in r.headers["content-security-policy"]
    bar = r.text[r.text.index('<div id="staff-preview"'):r.text.index('<a class="skip"')]
    for words in ("Preview only.", "Not in the store", f'href="/forge/products/{code}"', "No price.", "No photos.", "No store section picked"):
        assert words in bar
    assert "No price yet" in r.text
    # Apart from the added parts, it is the store's own page.
    store = client.get("/product.html").text
    assert store[store.index('<a class="skip"'):store.index('<script src="js/catalog.js">')] in r.text
    assert '<script src="js/store.js"></script>' in r.text and 'src="js/catalog.js"' not in r.text
    assert _entry(client, code)["img"].startswith("img/store/")
    assert code not in client.get("/js/catalog.js").text
    assert counts() == before


def test_listed_product_shows_exactly_the_store_data(client: TestClient):
    code = _forge_product()
    _sign_in(client, _staff_user())
    live = next(p for p in _script_json(client.get("/js/catalog.js").text, "HAK")["products"] if p["id"] == code)
    assert _entry(client, code) == live
    page = _page(client, code).text
    assert "In the store now" in page and "No price" not in page


def test_unlisted_listing_matches_what_the_store_will_show(client: TestClient):
    code = _forge_product(in_store=False)
    _edit(code, status="inactive")
    _sign_in(client, _staff_user())
    before = _entry(client, code)
    _edit(code, in_store=True)
    assert before == next(p for p in _script_json(client.get("/js/catalog.js").text, "HAK")["products"] if p["id"] == code)


def test_notes_never_reach_the_page(client: TestClient):
    code = _forge_product(in_store=False)
    _edit(code, notes="SECRET-NOTE-77")
    _sign_in(client, _staff_user())
    assert "SECRET-NOTE-77" not in _page(client, code).text + client.get(f"/product-preview.js?id={code}", headers=_FORGE_HOST).text


@pytest.mark.parametrize("slot,file", [("paw-covers", "paw-covers.html"), ("skydiving-suit", "skydiving-suit.html"), ("studio-jersey", "product.html")])
def test_special_page_listing_previews_that_page(client: TestClient, slot, file):
    code = _forge_product(in_store=False)
    _edit(code, page_slot=slot)
    _sign_in(client, _staff_user())
    title = re.search(r"<title>.*?</title>", client.get("/" + file).text).group(0)
    r = _page(client, code)
    assert r.status_code == 200 and title in r.text
    _edit(code, page_slot=None)


def test_record_id_and_case_go_to_the_sku_and_unknown_is_404(client: TestClient):
    code = _forge_product(in_store=False)
    pid = _edit(code)
    _sign_in(client, _staff_user())
    for other in (pid, code.lower()):
        r = _page(client, other)
        assert r.status_code == 302 and r.headers["location"] == f"/product-preview.html?id={code}"
    for bad in ("NOPE-1", ""):
        assert _page(client, bad).status_code == 404


def test_works_while_the_store_is_closed(client: TestClient):
    from app import storefront_mode

    code = _forge_product()
    _sign_in(client, _staff_user())
    with SessionLocal() as db:
        storefront_mode.save(db, True, "", None)
    try:
        r = _page(client, code)
        assert r.status_code == 200 and "still closed to the public" in r.text
    finally:
        with SessionLocal() as db:
            storefront_mode.save(db, False, "", None)


def test_button_is_on_every_product_tab(client: TestClient, pair):  # noqa: F811
    _, code = pair
    _sign_in(client, _staff_user())
    for tab in ("", "/variants", "/files"):
        html = client.get(f"/forge/products/{code}{tab}", headers=_FORGE_HOST).text
        assert f'href="/product-preview.html?id={code}"' in html and "Preview Customer Store Product" in html
