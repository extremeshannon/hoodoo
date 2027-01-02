"""Edit Product opens a form for that product inside Forge, and saves it."""

from __future__ import annotations

import re
from html import unescape

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.mfg.models import MfgProduct, MfgProductAudit
from tests.test_forge_in_work import pair  # noqa: F401
from tests.test_forge_north_actions import H, _post
from tests.test_forge_north_live import _FORGE_HOST, _sign_in, _staff_user


def _form(code: str, **over) -> dict:
    with SessionLocal() as db:
        p = db.scalar(select(MfgProduct).where(MfgProduct.code == code))
        data = {k: getattr(p, k) or "" for k in ("name", "status", "manufacturing_status", "product_type", "fulfillment_type", "description", "notes")}
        data["category_id"] = str(p.category_id)
    return data | over


def test_edit_buttons_open_this_product(client: TestClient, pair):  # noqa: F811
    _, code = pair
    _sign_in(client, _staff_user("mfg_admin"))
    for tab in ("", "/variants", "/files"):
        html = client.get(f"/forge/products/{code}{tab}", headers=_FORGE_HOST).text
        assert f'href="/forge/products/{code}/edit"' in html
        assert "/manufacturing#products" not in html
    page = client.get(f"/forge/products/{code}/edit", headers=_FORGE_HOST)
    assert page.status_code == 200 and f'value="AA {code}"' in page.text


def test_save_changes_only_what_was_edited(client: TestClient, pair):  # noqa: F811
    _, code = pair
    _sign_in(client, _staff_user("mfg_admin"))
    text = '\nline one\r\n<b>two</b> "x"'
    loc, _ = _post(client, f"/forge/actions/products/{code}/edit", _form(code, name="New & name", description=text, status="inactive"), f"{code} saved.")
    assert loc == f"/forge/products/{code}"
    with SessionLocal() as db:
        p = db.scalar(select(MfgProduct).where(MfgProduct.code == code))
        assert (p.name, p.status, p.description) == ("New & name", "inactive", 'line one\n<b>two</b> "x"')
        logs = db.scalars(select(MfgProductAudit).where(MfgProductAudit.product_id == p.id, MfgProductAudit.action == "updated")).all()
        assert [sorted(x.detail["fields"]) for x in logs] == [["description", "name", "status"]]
    html = client.get(f"/forge/products/{code}/edit", headers=_FORGE_HOST).text
    assert "<b>two</b>" not in html
    shown = re.search(r'<textarea name="description"[^>]*>\n?(.*?)</textarea>', html, re.S).group(1)
    assert unescape(shown) == 'line one\n<b>two</b> "x"'
    _post(client, f"/forge/actions/products/{code}/edit", _form(code), "Nothing was changed.")


def test_bad_values_go_back_to_the_form(client: TestClient, pair):  # noqa: F811
    _, code = pair
    _sign_in(client, _staff_user("mfg_admin"))
    for bad in ({"name": " "}, {"name": "x" * 201}, {"status": "archived"}, {"category_id": "nope"}):
        loc, _ = _post(client, f"/forge/actions/products/{code}/edit", _form(code) | bad, "nflash-err")
        assert loc == f"/forge/products/{code}/edit"
    with SessionLocal() as db:
        assert db.scalar(select(MfgProduct.name).where(MfgProduct.code == code)) == f"AA {code}"


def test_reader_cannot_edit(client: TestClient, pair):  # noqa: F811
    _, code = pair
    _sign_in(client, _staff_user())
    assert client.get(f"/forge/products/{code}/edit", headers=_FORGE_HOST).status_code == 404
    resp = client.post(f"/forge/actions/products/{code}/edit", data=_form(code, name="No"), headers=H, follow_redirects=False)
    assert resp.status_code in (401, 403, 404)
