"""Staff product and production actions stay on the existing services."""

from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from tests.test_mfg_dropbox import _auth, _grant, _login


def test_recorded_actions_use_existing_services(client: TestClient):
    email, password = _grant("staff", "mfg_admin")
    headers = _auth(_login(client, email, password))
    suffix = uuid4().hex[:8]
    category = client.post("/api/mfg/products/categories", headers=headers, json={"code": f"FN{suffix}", "name": "Function", "sort_order": 3, "template_code": "product"})
    assert category.status_code == 201, category.text
    product = client.post(
        "/api/mfg/products",
        headers=headers,
        json={"category_id": category.json()["id"], "code": f"TEST-{suffix}", "name": "TEST function product", "product_type": "manufactured", "fulfillment_type": "made_to_order"},
    )
    assert product.status_code == 201, product.text
    product_id = product.json()["id"]
    edited = client.patch(f"/api/mfg/products/{product_id}", headers=headers, json={"description": "TEST description"})
    assert edited.status_code == 200, edited.text
    assert edited.json()["description"] == "TEST description"
    variant = client.post(f"/api/mfg/products/{product_id}/variants", headers=headers, json={"sku": f"TEST-V-{suffix}", "description": "TEST variant"})
    assert variant.status_code == 201, variant.text
    revision = client.post(f"/api/mfg/products/{product_id}/revisions", headers=headers, json={"change_notes": "TEST revision"})
    assert revision.status_code == 201, revision.text
    assert revision.json()["status"] == "draft"
    option = client.post(f"/api/mfg/products/{product_id}/options", headers=headers, json={"code": f"OPT{suffix}", "name": "TEST option"})
    assert option.status_code == 201, option.text
    bom = client.post("/api/mfg/costing/boms", headers=headers, json={"product_id": product_id, "name": "TEST bill"})
    assert bom.status_code == 201, bom.text
    blocked = client.post(f"/api/mfg/products/{product_id}/releases/manufacturing", headers=headers, json={})
    assert blocked.status_code == 409
    order = client.post("/api/mfg/production/orders", headers=headers, json={"product_id": product_id, "origin": "prototype", "quantity": "1"})
    assert order.status_code == 201, order.text
    flow = client.get("/api/v1/forge/flow", headers=headers).json()
    match = [row for row in flow["records"]["work_orders"] if row["number"] == order.json()["number"]]
    assert match and match[0]["status"] == "draft"
    assert match[0]["product_code"] == f"TEST-{suffix}".upper()
    refused = client.post(f"/api/mfg/production/orders/{order.json()['id']}/status", headers=headers, json={"status": "completed"})
    assert refused.status_code == 409
    route = client.post("/api/mfg/equipment/routes", headers=headers, json={"product_id": product_id, "name": "TEST route"})
    assert route.status_code == 201, route.text
    step = client.post(f"/api/mfg/equipment/routes/{route.json()['id']}/operations", headers=headers, json={"name": "TEST sew"})
    assert step.status_code == 201, step.text
    assert step.json()["position"] == 1
    customer = client.post("/api/mfg/inventory/customers", headers=headers, json={"name": f"TEST buyer {suffix}", "kind": "retail"})
    listed = client.get("/api/mfg/sales/customers", headers=headers)
    assert listed.status_code == 200, listed.text
    assert any(row["id"] == customer.json()["id"] and row["name"].startswith("TEST buyer") for row in listed.json()["customers"])
    quote = client.post("/api/mfg/sales/quotes", headers=headers, json={"customer_id": customer.json()["id"], "notes": "TEST staff order"})
    assert quote.status_code == 201, quote.text
    line = client.post(
        f"/api/mfg/sales/quotes/{quote.json()['id']}/lines",
        headers=headers,
        json={"kind": "custom", "description": "TEST line", "quantity": "1", "unit_price": "5.00"},
    )
    assert line.status_code == 201, line.text
    accepted = client.post(f"/api/mfg/sales/quotes/{quote.json()['id']}/status", headers=headers, json={"status": "accepted"})
    assert accepted.status_code == 200, accepted.text
    converted = client.post(f"/api/mfg/sales/quotes/{quote.json()['id']}/convert", headers=headers)
    assert converted.status_code == 201, converted.text
    assert converted.json()["number"].startswith("SO")
