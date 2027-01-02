"""In Work products: hidden from the normal list, shown by the toggle, changed from the product page."""

from __future__ import annotations

import re
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.mfg.models import MfgProduct, MfgProductAudit, MfgProductCategory
from tests.test_forge_north_actions import H, _post
from tests.test_forge_north_live import _FORGE_HOST, _sign_in, _staff_user


@pytest.fixture
def pair():
    sfx = uuid4().hex[:6].upper()
    with SessionLocal() as db:
        cat = MfgProductCategory(code=f"iw-{sfx.lower()}", name=f"In work test {sfx}")
        db.add(cat)
        db.flush()
        for code, stage in ((f"AAW-{sfx}", "in_work"), (f"ZZN-{sfx}", None)):
            db.add(MfgProduct(category_id=cat.id, code=code, name=f"AA {code}", product_type="manufactured",
                              fulfillment_type="made_to_order", organization_stage=stage))
        db.commit()
    return f"AAW-{sfx}", f"ZZN-{sfx}"


def _row(html: str, code: str) -> str:
    m = re.search(rf'<tr [^>]*data-sku="{code}"[^>]*>', html)
    assert m, f"{code} is not on the page"
    return m.group(0)


def _stage(code: str):
    with SessionLocal() as db:
        return db.scalar(select(MfgProduct.organization_stage).where(MfgProduct.code == code))


def test_list_hides_in_work_until_asked(client: TestClient, pair):
    work, normal = pair
    _sign_in(client, _staff_user())
    html = client.get("/forge/products", headers=_FORGE_HOST).text
    assert " hidden " in _row(html, work)
    assert " hidden " not in _row(html, normal)
    assert re.search(r"Show In Work \(\d+\)", html)
    html = client.get("/forge/products?in_work=1", headers=_FORGE_HOST).text
    assert " hidden " not in _row(html, work)
    assert re.search(r"Hide In Work \(\d+\)", html)


def test_direct_link_and_badge(client: TestClient, pair):
    work, normal = pair
    _sign_in(client, _staff_user())
    page = client.get(f"/forge/products/{work}", headers=_FORGE_HOST)
    assert page.status_code == 200 and "pill-lg\">In Work</span>" in page.text
    assert "pill-lg\">In Work</span>" not in client.get(f"/forge/products/{normal}", headers=_FORGE_HOST).text


def test_change_stage_is_logged_and_keeps_status(client: TestClient, pair):
    _, normal = pair
    _sign_in(client, _staff_user("mfg_admin"))
    _post(client, f"/forge/actions/products/{normal}/stage", {"stage": "in_work"}, "is now In Work")
    with SessionLocal() as db:
        row = db.scalar(select(MfgProduct).where(MfgProduct.code == normal))
        assert row.organization_stage == "in_work" and row.status == "active"
        log = db.scalar(select(MfgProductAudit).where(MfgProductAudit.product_id == row.id, MfgProductAudit.action == "organization_stage"))
        assert log.detail["previous"] is None and log.detail["stage"] == "in_work" and log.actor_id
    _post(client, f"/forge/actions/products/{normal}/stage", {"stage": "production"}, "is now Production")
    _post(client, f"/forge/actions/products/{normal}/stage", {"stage": "nonsense"}, "nflash-err")
    assert _stage(normal) == "production"


def test_reader_cannot_change_stage(client: TestClient, pair):
    work, _ = pair
    _sign_in(client, _staff_user())
    resp = client.post(f"/forge/actions/products/{work}/stage", data={"stage": "production"}, headers=H, follow_redirects=False)
    assert resp.status_code in (401, 403, 404)
    assert _stage(work) == "in_work"


def test_pickers_and_new_order(pair):
    from app.forge import north_adapters_p002 as p002
    from app.forge import north_forms

    work, normal = pair
    with SessionLocal() as db:
        labels = [label for _, label in north_forms.options(db, "products")["FORM_PRODUCTS"]]
        names = [name for _, name in p002.order_new_page(db)["CO_PRODUCTS"]]
    w = next(i for i, x in enumerate(labels) if x.startswith(work))
    n = next(i for i, x in enumerate(labels) if x.startswith(normal))
    assert labels[w].endswith("(In Work)") and n < w
    assert f"AA {work}" not in names
