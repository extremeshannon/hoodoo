"""Fulfillment limits, manual Alaska rates, and returns."""

from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.models import ProductVariant
from tests.test_mfg_dropbox import _auth, _grant, _login
from tests.test_mfg_products import _customer_token


def test_fulfillment_does_not_invent_alaska_rates(client: TestClient):
    denied = client.get("/api/mfg/fulfillment/rates/alaska", headers=_auth(_customer_token()))
    assert denied.status_code == 404
    email, password = _grant("staff", "mfg_admin")
    headers = _auth(_login(client, email, password))
    suffix = uuid4().hex[:6]
    db = SessionLocal()
    try:
        stock = [(row.id, row.inventory) for row in db.scalars(select(ProductVariant)).all()]
    finally:
        db.close()
    missing = client.get("/api/mfg/fulfillment/rates/alaska", headers=headers).json()
    assert missing["state"] == "not_configured"
    assert missing["uses_lower48_default"] is False
    client.post("/api/mfg/fulfillment/rates", headers=headers, json={"zone": f"ak-{suffix}", "amount": "18.50"})
    rated = client.get(f"/api/mfg/fulfillment/rates/ak-{suffix}", headers=headers).json()
    assert rated["amount"] == "18.50"
    assert rated["source"] == "manual"
    customer = client.post("/api/mfg/inventory/customers", headers=headers, json={"name": f"Ship {suffix}"})
    item = client.post("/api/mfg/inventory/items", headers=headers, json={"code": f"SHP-{suffix}", "name": "Ship item", "item_class": "finished", "stock_unit": "ea"})
    client.post("/api/mfg/inventory/transactions", headers=headers, json={"item_id": item.json()["id"], "txn_type": "opening_balance", "quantity": "5", "unit": "ea", "unit_cost": "3", "idempotency_key": f"ship-{suffix}"})
    quote = client.post("/api/mfg/sales/quotes", headers=headers, json={"customer_id": customer.json()["id"]})
    client.post(f"/api/mfg/sales/quotes/{quote.json()['id']}/lines", headers=headers, json={"kind": "product", "description": "Finished", "quantity": "2", "unit_price": "10", "inventory_item_id": item.json()["id"]})
    client.post(f"/api/mfg/sales/quotes/{quote.json()['id']}/status", headers=headers, json={"status": "accepted"})
    order = client.post(f"/api/mfg/sales/quotes/{quote.json()['id']}/convert", headers=headers)
    assert order.status_code == 201, order.text
    line_id = client.get(f"/api/mfg/sales/orders/{order.json()['id']}", headers=headers).json()["lines"][0]["id"]
    body = {"idempotency_key": f"ful-{suffix}", "sales_order_id": order.json()["id"], "sales_order_line_id": line_id, "quantity": "1", "method": "ship"}
    first = client.post("/api/mfg/fulfillment", headers=headers, json=body)
    assert first.status_code == 201, first.text
    assert first.json()["posted"] is True
    again = client.post("/api/mfg/fulfillment", headers=headers, json=body)
    assert again.json()["id"] == first.json()["id"]
    too_many = client.post("/api/mfg/fulfillment", headers=headers, json={**body, "idempotency_key": f"ful2-{suffix}", "quantity": "2"})
    assert too_many.status_code == 409
    label = client.post(f"/api/mfg/fulfillment/{first.json()['id']}/label", headers=headers)
    assert label.content.startswith(b"%PDF")
    assert label.headers["x-carrier-billed"] == "false"
    pickup = client.post("/api/mfg/fulfillment", headers=headers, json={**body, "idempotency_key": f"pick-{suffix}", "quantity": "1", "method": "pickup"})
    assert pickup.json()["posted"] is False
    held = client.get(f"/api/mfg/inventory/items/{item.json()['id']}", headers=headers).json()
    assert held["on_hand"] == "4.000000"
    confirmed = client.post(f"/api/mfg/fulfillment/{pickup.json()['id']}/pickup", headers=headers)
    assert confirmed.json()["status"] == "picked_up"
    after = client.get(f"/api/mfg/inventory/items/{item.json()['id']}", headers=headers).json()
    assert after["on_hand"] == "3.000000"
    opened = client.post("/api/mfg/fulfillment/returns", headers=headers, json={"sales_order_id": order.json()["id"], "item_id": item.json()["id"], "quantity": "1"})
    early = client.post(f"/api/mfg/fulfillment/returns/{opened.json()['id']}", headers=headers, json={"status": "restocked"})
    assert early.status_code == 409
    for status in ("approved", "received", "inspected", "restocked"):
        step = client.post(f"/api/mfg/fulfillment/returns/{opened.json()['id']}", headers=headers, json={"status": status})
        assert step.status_code == 200, step.text
        assert step.json()["refund_processed"] is False
    restocked = client.get(f"/api/mfg/inventory/items/{item.json()['id']}", headers=headers).json()
    assert restocked["on_hand"] == "4.000000"
    db = SessionLocal()
    try:
        assert [(row.id, row.inventory) for row in db.scalars(select(ProductVariant)).all()] == stock
    finally:
        db.close()
