"""BOM costing, circular links, and shop price preservation."""

from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.models import Product
from tests.test_mfg_dropbox import _auth, _grant, _login


def test_bom_cost_and_price_preview(client: TestClient):
    email, password = _grant("staff", "mfg_admin")
    headers = _auth(_login(client, email, password))
    suffix = uuid4().hex[:6]
    db = SessionLocal()
    try:
        prices = [(row.id, row.base_price) for row in db.scalars(select(Product)).all()]
    finally:
        db.close()
    category = client.post("/api/mfg/products/categories", headers=headers, json={"code": f"BM{suffix}", "name": "BOM", "sort_order": 4, "template_code": "product"})
    parent = client.post("/api/mfg/products", headers=headers, json={"category_id": category.json()["id"], "code": f"PAR-{suffix}", "name": "Parent", "product_type": "manufactured", "fulfillment_type": "made_to_order"})
    child = client.post("/api/mfg/products", headers=headers, json={"category_id": category.json()["id"], "code": f"SUB-{suffix}", "name": "Child", "product_type": "manufactured", "fulfillment_type": "made_to_order"})
    item = client.post("/api/mfg/inventory/items", headers=headers, json={"code": f"BOM-{suffix}", "name": "BOM fabric", "item_class": "fabric", "stock_unit": "ea"})
    client.post("/api/mfg/inventory/transactions", headers=headers, json={"item_id": item.json()["id"], "txn_type": "opening_balance", "quantity": "10", "unit": "ea", "unit_cost": "2", "idempotency_key": f"bom-{suffix}"})
    bom = client.post("/api/mfg/costing/boms", headers=headers, json={"product_id": parent.json()["id"], "name": "Parent BOM"})
    assert bom.status_code == 201, bom.text
    line = client.post(f"/api/mfg/costing/boms/{bom.json()['id']}/lines", headers=headers, json={"description": "Fabric", "quantity": "2", "unit": "ea", "waste_rate": "0.10", "inventory_item_id": item.json()["id"]})
    assert line.status_code == 201, line.text
    child_bom = client.post("/api/mfg/costing/boms", headers=headers, json={"product_id": child.json()["id"]})
    client.post(f"/api/mfg/costing/boms/{child_bom.json()['id']}/lines", headers=headers, json={"description": "Parent loop", "quantity": "1", "component_product_id": parent.json()["id"]})
    cycle = client.post(f"/api/mfg/costing/boms/{bom.json()['id']}/lines", headers=headers, json={"description": "Child", "quantity": "1", "component_product_id": child.json()["id"]})
    assert cycle.status_code == 409, cycle.text
    missing = client.post(f"/api/mfg/costing/boms/{bom.json()['id']}/calculate", headers=headers, json={"batch_qty": "5", "labor_minutes": "30", "setup_minutes": "60"})
    assert missing.json()["cost_state"] == "unknown"
    assert missing.json()["unit_cost"] is None
    rate = client.post("/api/mfg/costing/labor-rates", headers=headers, json={"code": f"SEW-{suffix}", "name": "Sewing", "hourly_rate": "30"})
    done = client.post(f"/api/mfg/costing/boms/{bom.json()['id']}/calculate", headers=headers, json={"batch_qty": "5", "labor_rate_id": rate.json()["id"], "labor_minutes": "30", "setup_minutes": "60"})
    assert done.status_code == 201, done.text
    assert done.json()["cost_state"] == "known"
    # 2 * 1.10 * 5 * $2 = 22 material. Labor 15. Setup 30. Total 67. Unit 13.4.
    assert done.json()["material_cost"] == "22.0000"
    assert done.json()["unit_cost"] == "13.4000"
    available = client.get(f"/api/mfg/costing/boms/{bom.json()['id']}/availability", headers=headers, params={"batch_qty": "5"})
    assert available.status_code == 200, available.text
    assert available.json()["lines"][0]["needed"] == "11.000000"
    preview = client.post(f"/api/mfg/costing/products/{parent.json()['id']}/price-preview", headers=headers, json={"unit_cost": "10", "price": "25"})
    assert preview.json()["markup"] == "1.5000"
    assert preview.json()["gross_margin"] == "0.6000"
    assert preview.json()["retail_price_changed"] is False
    db = SessionLocal()
    try:
        after = [(row.id, row.base_price) for row in db.scalars(select(Product)).all()]
    finally:
        db.close()
    assert prices == after
