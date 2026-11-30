"""Configurator pricing, isolation, and the unpublished public gate."""

from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.models import Product
from tests.test_mfg_dropbox import _auth, _grant, _login
from tests.test_mfg_products import _customer_token


def test_configurator_does_not_publish_or_invent_assets(client: TestClient):
    denied = client.get("/api/mfg/configurator/products/00000000-0000-0000-0000-000000000000", headers=_auth(_customer_token()))
    assert denied.status_code == 404
    email, password = _grant("staff", "mfg_admin")
    headers = _auth(_login(client, email, password))
    suffix = uuid4().hex[:6]
    db = SessionLocal()
    try:
        prices = [(row.id, row.base_price) for row in db.scalars(select(Product)).all()]
    finally:
        db.close()
    category = client.post("/api/mfg/products/categories", headers=headers, json={"code": f"CF{suffix}", "name": "Config", "sort_order": 5, "template_code": "product"})
    product = client.post("/api/mfg/products", headers=headers, json={"category_id": category.json()["id"], "code": f"CFG-{suffix}", "name": "Configurable", "product_type": "custom", "fulfillment_type": "made_to_order"})
    config = client.post("/api/mfg/configurator", headers=headers, json={"product_id": product.json()["id"], "mode": "full_3d", "base_price": "100.00"})
    assert config.status_code == 201, config.text
    assert config.json()["published"] is False
    asset = client.post(f"/api/mfg/configurator/{config.json()['id']}/assets", headers=headers, json={"kind": "glb"})
    assert asset.json()["status"] == "missing"
    assert asset.json()["supported"] is False
    panel = client.post(f"/api/mfg/configurator/{config.json()['id']}/panels", headers=headers, json={"name": "Front"})
    assert panel.status_code == 400
    slotted = client.post(f"/api/mfg/configurator/{config.json()['id']}/panels", headers=headers, json={"name": "Front", "material_slot": "front_body"})
    assert slotted.status_code == 201, slotted.text
    left = client.post(f"/api/mfg/configurator/{config.json()['id']}/options", headers=headers, json={"code": "ZIP-A", "name": "Zipper A", "price_delta": "10"})
    right = client.post(f"/api/mfg/configurator/{config.json()['id']}/options", headers=headers, json={"code": "ZIP-B", "name": "Zipper B", "price_delta": "5"})
    client.post(f"/api/mfg/configurator/{config.json()['id']}/rules", headers=headers, json={"left_option_id": left.json()["id"], "right_option_id": right.json()["id"]})
    clash = client.post(f"/api/mfg/configurator/{config.json()['id']}/price", headers=headers, json={"option_ids": [left.json()["id"], right.json()["id"]], "client_price": "1"})
    assert clash.status_code == 409
    priced = client.post(f"/api/mfg/configurator/{config.json()['id']}/price", headers=headers, json={"option_ids": [left.json()["id"]], "client_price": "1"})
    assert priced.json()["total"] == "110.00"
    assert priced.json()["client_price_ignored"] is True
    owner = client.post("/api/mfg/inventory/customers", headers=headers, json={"name": f"Config {suffix}"})
    other = client.post("/api/mfg/inventory/customers", headers=headers, json={"name": f"Other {suffix}"})
    design = client.post("/api/mfg/configurator/designs", headers=headers, json={"config_id": config.json()["id"], "customer_id": owner.json()["id"], "name": "Test design", "option_ids": [left.json()["id"]], "client_price": "1"})
    assert design.status_code == 201, design.text
    hidden = client.get(f"/api/mfg/configurator/designs/{design.json()['id']}", headers=headers, params={"customer_id": other.json()["id"]})
    assert hidden.status_code == 404
    spec = client.get(f"/api/mfg/configurator/designs/{design.json()['id']}/specification", headers=headers).json()
    assert spec["production_ready"] is False
    assert "approved GLB asset" in spec["missing"]
    assert spec["inventory_consumed"] is False
    client.post(f"/api/mfg/configurator/designs/{design.json()['id']}/approve", headers=headers)
    locked = client.patch(f"/api/mfg/configurator/designs/{design.json()['id']}", headers=headers, params={"name": "Changed"})
    assert locked.status_code == 409
    published = client.post(f"/api/mfg/configurator/{config.json()['id']}/publish", headers=headers)
    assert published.status_code == 409
    quote = client.post(f"/api/mfg/configurator/designs/{design.json()['id']}/quote", headers=headers)
    assert quote.status_code == 201, quote.text
    assert quote.json()["sent"] is False
    assert quote.json()["priced_line"] is True
    quote_product = client.post("/api/mfg/products", headers=headers, json={"category_id": category.json()["id"], "code": f"QTE-{suffix}", "name": "Quote only product", "product_type": "custom", "fulfillment_type": "made_to_order"})
    unpriced_config = client.post("/api/mfg/configurator", headers=headers, json={"product_id": quote_product.json()["id"], "mode": "quote_only"})
    unpriced = client.post("/api/mfg/configurator/designs", headers=headers, json={"config_id": unpriced_config.json()["id"], "customer_id": owner.json()["id"], "name": "Quote only"})
    unpriced_quote = client.post(f"/api/mfg/configurator/designs/{unpriced.json()['id']}/quote", headers=headers)
    assert unpriced_quote.json()["price_state"] == "quote_required"
    assert unpriced_quote.json()["priced_line"] is False
    measure = client.post("/api/mfg/configurator/measurements", headers=headers, json={"customer_id": owner.json()["id"], "name": "Suit", "payload": {"chest": "42"}})
    private = client.get(f"/api/mfg/configurator/measurements/{measure.json()['id']}", headers=headers, params={"customer_id": other.json()["id"]})
    assert private.status_code == 404
    db = SessionLocal()
    try:
        after = [(row.id, row.base_price) for row in db.scalars(select(Product)).all()]
    finally:
        db.close()
    assert prices == after
