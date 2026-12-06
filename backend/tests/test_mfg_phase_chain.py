"""Disposable chain across inventory, manufacturing, costing, and sales."""

from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.models import Product, ProductVariant


def _staff(client):
    from tests.test_mfg_dropbox import _auth, _grant, _login

    email, password = _grant("staff", "mfg_admin")
    return _auth(_login(client, email, password))


def test_disposable_manufacturing_chain(client: TestClient):
    headers = _staff(client)
    suffix = uuid4().hex[:6]
    db = SessionLocal()
    try:
        prices = [(row.id, row.base_price) for row in db.scalars(select(Product)).all()]
        stock = [(row.id, row.inventory) for row in db.scalars(select(ProductVariant)).all()]
    finally:
        db.close()
    customer = client.post("/api/mfg/inventory/customers", headers=headers, json={"name": f"Chain {suffix}", "kind": "business"})
    assert customer.status_code == 201, customer.text
    categories = client.get("/api/mfg/library/materials", headers=headers).json()["categories"]
    fabric = next(row for row in categories if row["code"] == "fabric")
    material = client.post("/api/mfg/library/materials", headers=headers, json={"category_id": fabric["id"], "code": f"CH-{suffix}", "name": f"Chain fabric {suffix}"})
    variant = client.post(f"/api/mfg/library/materials/{material.json()['id']}/variants", headers=headers, json={"code": "BLK", "color": "Black"})
    supplier = client.post("/api/mfg/suppliers", headers=headers, json={"name": f"Chain supplier {suffix}", "code": f"CHS-{suffix}"})
    location = client.post("/api/mfg/inventory/locations", headers=headers, json={"code": f"CH-{suffix}", "name": "Chain bin", "kind": "bin"})
    item = client.post("/api/mfg/inventory/items", headers=headers, json={"code": f"CHI-{suffix}", "name": "Chain fabric", "item_class": "fabric", "stock_unit": "ea", "material_variant_id": variant.json()["id"]})
    order = client.post("/api/mfg/inventory/purchase-orders", headers=headers, json={"supplier_id": supplier.json()["id"]})
    line = client.post(f"/api/mfg/inventory/purchase-orders/{order.json()['id']}/lines", headers=headers, json={"item_id": item.json()["id"], "quantity": "4", "unit": "ea", "unit_price": "3"})
    for status in ("awaiting_approval", "approved", "ordered"):
        assert client.post(f"/api/mfg/inventory/purchase-orders/{order.json()['id']}/status", headers=headers, json={"status": status}).status_code == 200
    receipt = client.post(f"/api/mfg/inventory/purchase-orders/{order.json()['id']}/receipts", headers=headers, json={"lines": [{"purchase_order_line_id": line.json()["id"], "location_id": location.json()["id"], "accepted_qty": "4"}]})
    assert receipt.status_code == 201, receipt.text
    category = client.post("/api/mfg/products/categories", headers=headers, json={"code": f"CH{suffix}", "name": "Chain", "sort_order": 8, "template_code": "product"})
    product = client.post("/api/mfg/products", headers=headers, json={"category_id": category.json()["id"], "code": f"CHP-{suffix}", "name": "Chain product", "product_type": "manufactured", "fulfillment_type": "made_to_order"})
    pattern = client.post("/api/mfg/patterns", headers=headers, json={"code": f"CHN-{suffix}", "name": "Chain pattern", "pattern_type": "master"})
    piece = client.post(f"/api/mfg/patterns/{pattern.json()['id']}/pieces", headers=headers, json={"piece_code": "FRONT", "name": "Front"})
    client.post(f"/api/mfg/patterns/{pattern.json()['id']}/products", headers=headers, json={"product_id": product.json()["id"]})
    linked = client.post("/api/mfg/library/materials/pieces", headers=headers, json={"piece_id": piece.json()["id"], "variant_id": variant.json()["id"]})
    assert linked.status_code == 201, linked.text
    machine = client.post("/api/mfg/equipment", headers=headers, json={"code": f"CHM-{suffix}", "name": "Chain machine", "category": "sewing"})
    instruction = client.post("/api/mfg/equipment/instructions", headers=headers, json={"code": f"CHI-{suffix}", "name": "Chain sew", "kind": "sewing", "product_id": product.json()["id"]})
    client.post(f"/api/mfg/equipment/instructions/{instruction.json()['id']}/steps", headers=headers, json={"title": "Sew", "body": "Sew the front", "equipment_id": machine.json()["id"]})
    client.post(f"/api/mfg/equipment/instructions/{instruction.json()['id']}/approve", headers=headers)
    route = client.post("/api/mfg/equipment/routes", headers=headers, json={"product_id": product.json()["id"], "name": "Chain route"})
    client.post(f"/api/mfg/equipment/routes/{route.json()['id']}/operations", headers=headers, json={"name": "Sew", "equipment_id": machine.json()["id"]})
    client.post(f"/api/mfg/equipment/routes/{route.json()['id']}/approve", headers=headers)
    bom = client.post("/api/mfg/costing/boms", headers=headers, json={"product_id": product.json()["id"], "name": "Chain BOM"})
    client.post(f"/api/mfg/costing/boms/{bom.json()['id']}/lines", headers=headers, json={"description": "Fabric", "quantity": "1", "inventory_item_id": item.json()["id"]})
    rate = client.post("/api/mfg/costing/labor-rates", headers=headers, json={"code": f"CHL-{suffix}", "name": "Chain labor", "hourly_rate": "20"})
    cost = client.post(f"/api/mfg/costing/boms/{bom.json()['id']}/calculate", headers=headers, json={"batch_qty": "1", "labor_rate_id": rate.json()["id"], "labor_minutes": "30", "setup_minutes": "0"})
    assert cost.json()["cost_state"] == "known", cost.text
    available = client.get(f"/api/mfg/costing/boms/{bom.json()['id']}/availability", headers=headers, params={"batch_qty": "1"}).json()
    assert available["lines"][0]["available"] == "4.000000"
    config = client.post("/api/mfg/configurator", headers=headers, json={"product_id": product.json()["id"], "mode": "options", "base_price": "40"})
    option = client.post(f"/api/mfg/configurator/{config.json()['id']}/options", headers=headers, json={"code": "OPT", "name": "Option", "price_delta": "5"})
    design = client.post("/api/mfg/configurator/designs", headers=headers, json={"config_id": config.json()["id"], "customer_id": customer.json()["id"], "name": "Chain design", "option_ids": [option.json()["id"]]})
    quote = client.post(f"/api/mfg/configurator/designs/{design.json()['id']}/quote", headers=headers)
    assert quote.json()["sent"] is False
    client.post("/api/mfg/sales/tax-rules", headers=headers, json={"jurisdiction": f"CHAIN-{suffix}", "rate": "0"})
    client.post(f"/api/mfg/sales/quotes/{quote.json()['quote_id']}/status", headers=headers, json={"status": "accepted"})
    sales_order = client.post(f"/api/mfg/sales/quotes/{quote.json()['quote_id']}/convert", headers=headers)
    assert sales_order.status_code == 201, sales_order.text
    order_body = client.get(f"/api/mfg/sales/orders/{sales_order.json()['id']}", headers=headers).json()
    assert order_body["lines"][0]["product_id"] == product.json()["id"]
    invoice = client.post("/api/mfg/sales/invoices", headers=headers, json={"sales_order_id": sales_order.json()["id"], "kind": "standard", "jurisdiction": f"CHAIN-{suffix}", "lines": [{"sales_order_line_id": order_body["lines"][0]["id"], "quantity": "1"}]})
    assert invoice.status_code == 201, invoice.text
    assert client.post(f"/api/mfg/sales/invoices/{invoice.json()['id']}/issue", headers=headers).status_code == 200
    payment = client.post("/api/mfg/sales/payments", headers=headers, json={"customer_id": customer.json()["id"], "method": "cash", "amount": invoice.json()["total"], "invoice_id": invoice.json()["id"]})
    assert payment.status_code == 201, payment.text
    summary = client.get(f"/api/mfg/sales/customers/{customer.json()['id']}", headers=headers).json()
    assert summary["outstanding"] == "0.00"
    held = client.get(f"/api/mfg/inventory/items/{item.json()['id']}", headers=headers).json()
    assert held["on_hand"] == "4.000000"
    db = SessionLocal()
    try:
        assert [(row.id, row.base_price) for row in db.scalars(select(Product)).all()] == prices
        assert [(row.id, row.inventory) for row in db.scalars(select(ProductVariant)).all()] == stock
    finally:
        db.close()
