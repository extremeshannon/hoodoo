"""Publishing, server prices, reservations, and the closed public storefront."""

from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.models import Product, ProductVariant
from tests.test_mfg_dropbox import _auth, _grant, _login
from tests.test_mfg_products import _customer_token

CHECKLIST = {key: True for key in ("name", "description", "photograph", "specifications", "pricing", "inventory_policy", "shipping", "terms")}


def test_store_checkout_does_not_publish_or_touch_shop_stock(client: TestClient):
    denied = client.get("/api/mfg/commerce/catalog", headers=_auth(_customer_token()))
    assert denied.status_code == 404
    email, password = _grant("staff", "mfg_admin")
    headers = _auth(_login(client, email, password))
    suffix = uuid4().hex[:6]
    db = SessionLocal()
    try:
        prices = [(row.id, row.base_price) for row in db.scalars(select(Product)).all()]
        stock = [(row.id, row.inventory) for row in db.scalars(select(ProductVariant)).all()]
    finally:
        db.close()
    catalog = client.get("/api/mfg/commerce/catalog", headers=headers).json()
    assert catalog["state"] == "not_activated"
    assert catalog["products"] == []
    assert client.post("/api/mfg/commerce/activate", headers=headers).status_code == 409
    category = client.post("/api/mfg/products/categories", headers=headers, json={"code": f"ST{suffix}", "name": "Store", "sort_order": 9, "template_code": "product"})
    product = client.post("/api/mfg/products", headers=headers, json={"category_id": category.json()["id"], "code": f"STO-{suffix}", "name": "Store product", "product_type": "manufactured", "fulfillment_type": "stocked"})
    listing = client.post("/api/mfg/commerce/listings", headers=headers, json={"product_id": product.json()["id"], "retail_price": "20.00", "wholesale_price": "15.00"})
    assert listing.status_code == 201, listing.text
    incomplete = client.post(f"/api/mfg/commerce/listings/{listing.json()['id']}/publish", headers=headers, json={"approved": True, "checklist": {"name": True}})
    assert incomplete.status_code == 409
    published = client.post(f"/api/mfg/commerce/listings/{listing.json()['id']}/publish", headers=headers, json={"approved": True, "checklist": CHECKLIST})
    assert published.json()["status"] == "published"
    assert published.json()["storefront"] == "not_activated"
    customer = client.post("/api/mfg/inventory/customers", headers=headers, json={"name": f"Store {suffix}", "kind": "retail"})
    hidden = client.post("/api/mfg/commerce/price", headers=headers, json={"listing_id": listing.json()["id"], "customer_id": customer.json()["id"], "channel": "wholesale"})
    assert hidden.status_code == 404
    application = client.post(f"/api/mfg/commerce/wholesale/{customer.json()['id']}", headers=headers)
    approved = client.post(f"/api/mfg/commerce/wholesale/{application.json()['id']}/approve", headers=headers)
    assert approved.json()["status"] == "approved"
    wholesale = client.post("/api/mfg/commerce/price", headers=headers, json={"listing_id": listing.json()["id"], "customer_id": customer.json()["id"], "channel": "wholesale", "client_price": "1"})
    assert wholesale.json()["total"] == "15.00"
    assert wholesale.json()["client_price_ignored"] is True
    client.post("/api/mfg/commerce/promotions", headers=headers, json={"code": f"TEN{suffix}", "kind": "percent", "amount": "10"})
    client.post("/api/mfg/commerce/promotions", headers=headers, json={"code": f"FIVE{suffix}", "kind": "fixed", "amount": "5"})
    stacked = client.post("/api/mfg/commerce/price", headers=headers, json={"listing_id": listing.json()["id"], "customer_id": customer.json()["id"], "promotion_codes": [f"TEN{suffix}", f"FIVE{suffix}"]})
    assert stacked.status_code == 409
    priced = client.post("/api/mfg/commerce/price", headers=headers, json={"listing_id": listing.json()["id"], "customer_id": customer.json()["id"], "channel": "retail", "promotion_codes": [f"TEN{suffix}"], "client_price": "1"})
    assert priced.json()["total"] == "18.00"
    item = client.post("/api/mfg/inventory/items", headers=headers, json={"code": f"STI-{suffix}", "name": "Store item", "item_class": "finished", "stock_unit": "ea"})
    client.post("/api/mfg/inventory/transactions", headers=headers, json={"item_id": item.json()["id"], "txn_type": "opening_balance", "quantity": "1", "unit": "ea", "unit_cost": "4", "idempotency_key": f"store-{suffix}"})
    hold = client.post("/api/mfg/commerce/holds", headers=headers, json={"customer_id": customer.json()["id"], "listing_id": listing.json()["id"], "quantity": "1"})
    assert hold.json()["reserved"] is False
    held = client.get(f"/api/mfg/inventory/items/{item.json()['id']}", headers=headers).json()
    assert held["on_hand"] == "1.000000"
    card = client.post("/api/mfg/commerce/checkout", headers=headers, json={"listing_id": listing.json()["id"], "customer_id": customer.json()["id"], "idempotency_key": f"card-{suffix}", "inventory_item_id": item.json()["id"], "method": "card", "promotion_codes": [f"TEN{suffix}"]})
    assert card.status_code == 409
    body = {"listing_id": listing.json()["id"], "customer_id": customer.json()["id"], "idempotency_key": f"pay-{suffix}", "inventory_item_id": item.json()["id"], "method": "cash", "promotion_codes": [f"TEN{suffix}"], "client_price": "1", "channel": "retail"}
    first = client.post("/api/mfg/commerce/checkout", headers=headers, json=body)
    assert first.status_code == 201, first.text
    assert first.json()["total"] == "18.00"
    assert first.json()["external_sent"] is False
    again = client.post("/api/mfg/commerce/checkout", headers=headers, json=body)
    assert again.json()["id"] == first.json()["id"]
    reserved = client.get(f"/api/mfg/inventory/items/{item.json()['id']}", headers=headers).json()
    assert reserved["available"] == "0.000000"
    second = client.post("/api/mfg/commerce/checkout", headers=headers, json={**body, "idempotency_key": f"pay2-{suffix}"})
    assert second.status_code == 409
    db = SessionLocal()
    try:
        assert [(row.id, row.base_price) for row in db.scalars(select(Product)).all()] == prices
        assert [(row.id, row.inventory) for row in db.scalars(select(ProductVariant)).all()] == stock
    finally:
        db.close()
