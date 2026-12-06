"""Production transitions, inspection, and finished-goods posting."""

from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.models import ProductVariant
from tests.test_mfg_dropbox import _auth, _grant, _login
from tests.test_mfg_products import _customer_token


def test_work_order_posts_output_once(client: TestClient):
    denied = client.get("/api/mfg/production/centers", headers=_auth(_customer_token()))
    assert denied.status_code == 404
    email, password = _grant("staff", "mfg_admin")
    headers = _auth(_login(client, email, password))
    suffix = uuid4().hex[:6]
    db = SessionLocal()
    try:
        stock = [(row.id, row.inventory) for row in db.scalars(select(ProductVariant)).all()]
    finally:
        db.close()
    empty = client.get("/api/mfg/production/centers", headers=headers).json()
    assert empty["seeded"] is False
    center = client.post("/api/mfg/production/centers", headers=headers, json={"code": f"SEW-{suffix}", "name": "Sewing", "category": "sewing"})
    assert center.json()["status"] == "not_configured"
    category = client.post("/api/mfg/products/categories", headers=headers, json={"code": f"WO{suffix}", "name": "Work", "sort_order": 11, "template_code": "product"})
    product = client.post("/api/mfg/products", headers=headers, json={"category_id": category.json()["id"], "code": f"WOR-{suffix}", "name": "Work product", "product_type": "manufactured", "fulfillment_type": "made_to_order"})
    order = client.post("/api/mfg/production/orders", headers=headers, json={"product_id": product.json()["id"], "origin": "replenishment", "quantity": "1"})
    assert order.status_code == 201, order.text
    blocked = client.post(f"/api/mfg/production/orders/{order.json()['id']}/status", headers=headers, json={"status": "completed"})
    assert blocked.status_code == 409
    for status in ("awaiting_approval", "ready", "in_progress", "awaiting_inspection"):
        assert client.post(f"/api/mfg/production/orders/{order.json()['id']}/status", headers=headers, json={"status": status}).status_code == 200
    item = client.post("/api/mfg/inventory/items", headers=headers, json={"code": f"WOI-{suffix}", "name": "Work fabric", "item_class": "fabric", "stock_unit": "ea"})
    client.post("/api/mfg/inventory/transactions", headers=headers, json={"item_id": item.json()["id"], "txn_type": "opening_balance", "quantity": "5", "unit": "ea", "unit_cost": "2", "idempotency_key": f"wo-{suffix}"})
    reserve = f"/api/mfg/production/orders/{order.json()['id']}/reserve"
    reserved = client.post(reserve, headers=headers, json={"item_id": item.json()["id"], "quantity": "2"})
    retry = client.post(reserve, headers=headers, json={"item_id": item.json()["id"], "quantity": "2.0"})
    conflict = client.post(reserve, headers=headers, json={"item_id": item.json()["id"], "quantity": "3"})
    assert reserved.status_code == retry.status_code == 200
    assert reserved.json()["reserved"] == retry.json()["reserved"] == "2.000000"
    assert conflict.status_code == 409
    issued = client.post(f"/api/mfg/production/orders/{order.json()['id']}/issue", headers=headers, json={"item_id": item.json()["id"], "quantity": "2"})
    assert issued.json()["on_hand"] == "3.000000"
    operation = client.post(f"/api/mfg/production/orders/{order.json()['id']}/operations", headers=headers, json={"name": "Sew", "work_center_id": center.json()["id"]})
    client.post(f"/api/mfg/production/operations/{operation.json()['id']}", headers=headers, json={"status": "in_progress", "completed_qty": "0"})
    unknown = client.post(f"/api/mfg/production/operations/{operation.json()['id']}/labor", headers=headers, json={"minutes": "30"})
    assert unknown.json()["cost_state"] == "unknown"
    assert unknown.json()["cost"] is None
    known = client.post(f"/api/mfg/production/operations/{operation.json()['id']}/labor", headers=headers, json={"minutes": "60", "hourly_rate": "30"})
    assert known.json()["cost"] == "30.00"
    failed = client.post(f"/api/mfg/production/orders/{order.json()['id']}/inspect", headers=headers, json={"result": "fail", "quantity": "1", "tolerance": None})
    assert failed.json()["tolerance"] is None
    early = client.post(f"/api/mfg/production/orders/{order.json()['id']}/output", headers=headers, json={"item_id": item.json()["id"], "quantity": "1"})
    assert early.status_code == 409
    client.post(f"/api/mfg/production/orders/{order.json()['id']}/inspect", headers=headers, json={"result": "pass"})
    assert client.post(f"/api/mfg/production/orders/{order.json()['id']}/status", headers=headers, json={"status": "completed"}).status_code == 200
    output = f"/api/mfg/production/orders/{order.json()['id']}/output"
    assert client.post(output, headers=headers, json={"item_id": item.json()["id"], "quantity": "2"}).status_code == 409
    posted = client.post(output, headers=headers, json={"item_id": item.json()["id"], "quantity": "1"})
    assert posted.json()["on_hand"] == "4.000000"
    again = client.post(f"/api/mfg/production/orders/{order.json()['id']}/output", headers=headers, json={"item_id": item.json()["id"], "quantity": "1"})
    assert again.json()["duplicate"] is True
    assert again.json()["on_hand"] == "4.000000"
    assert client.post(output, headers=headers, json={"item_id": item.json()["id"], "quantity": "0.5"}).status_code == 409
    cost = client.get(f"/api/mfg/production/orders/{order.json()['id']}/cost", headers=headers).json()
    assert cost["labor_state"] == "unknown"
    sheet = client.get(f"/api/mfg/production/orders/{order.json()['id']}/traveler", headers=headers)
    assert sheet.content.startswith(b"%PDF")
    db = SessionLocal()
    try:
        assert [(row.id, row.inventory) for row in db.scalars(select(ProductVariant)).all()] == stock
    finally:
        db.close()
