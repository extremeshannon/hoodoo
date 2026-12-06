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
    value = client.post(
        f"/api/mfg/products/{product_id}/options/{option.json()['id']}/values",
        headers=headers,
        json={"code": "A", "label": "TEST value"},
    )
    assert value.status_code == 201, value.text
    linked = client.post(
        f"/api/mfg/products/{product_id}/variants",
        headers=headers,
        json={"sku": f"TEST-O-{suffix}", "description": "TEST linked variant", "option_value_ids": [value.json()["id"]]},
    )
    assert linked.status_code == 201, linked.text
    detail = client.get(f"/api/mfg/products/{product_id}", headers=headers)
    linked_row = [item for item in detail.json()["variants"] if item["sku"] == f"TEST-O-{suffix}".upper()][0]
    assert linked_row["options"][0]["value"] == "TEST value"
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
    inspected = client.post(
        f"/api/mfg/production/orders/{order.json()['id']}/inspect",
        headers=headers,
        json={"result": "pass", "name": "TEST inspection"},
    )
    assert inspected.status_code == 201, inspected.text
    qc = client.get("/api/v1/forge/qc", headers=headers)
    assert qc.status_code == 200, qc.text
    assert any(row["name"] == "TEST inspection" and row["result"] == "pass" and row["tolerance"] is None for row in qc.json()["records"]["inspections"])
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
    listed_products = client.get("/api/mfg/products", headers=headers)
    assert listed_products.status_code == 200, listed_products.text
    listed_row = [row for row in listed_products.json() if row["id"] == product_id][0]
    assert listed_row["variant_count"] >= 1
    ready = client.get(f"/api/mfg/configurator/products/{product_id}", headers=headers)
    assert ready.status_code == 200, ready.text
    assert ready.json()["state"] == "not_configured"
    assert ready.json()["model_stored"] is False
    config = client.post("/api/mfg/configurator", headers=headers, json={"product_id": product_id, "mode": "options"})
    assert config.status_code == 201, config.text
    option = client.post(f"/api/mfg/configurator/{config.json()['id']}/options", headers=headers, json={"code": f"CFG{suffix[:4]}", "name": "TEST config option", "price_delta": "0"})
    assert option.status_code == 201, option.text
    ready = client.get(f"/api/mfg/configurator/products/{product_id}", headers=headers)
    assert ready.json()["id"] == config.json()["id"]
    assert ready.json()["options"][0]["name"] == "TEST config option"
    assert "uri" not in ready.text
    operation = client.post(f"/api/mfg/production/orders/{order.json()['id']}/operations", headers=headers, json={"name": "TEST cut"})
    assert operation.status_code == 201, operation.text
    operations = client.get(f"/api/mfg/production/orders/{order.json()['id']}/operations", headers=headers)
    assert operations.status_code == 200, operations.text
    assert operations.json()["operations"][0]["position"] == 1
    assert operations.json()["operations"][0]["status"] == "ready"
    started = client.post(f"/api/mfg/production/operations/{operation.json()['id']}", headers=headers, json={"status": "in_progress"})
    assert started.status_code == 200, started.text
    artwork = client.post("/api/mfg/sales/quotes", headers=headers, json={"customer_id": customer.json()["id"], "notes": "TEST artwork draft"})
    artwork_line = client.post(
        f"/api/mfg/sales/quotes/{artwork.json()['id']}/lines",
        headers=headers,
        json={"kind": "artwork", "description": "TEST artwork line", "quantity": "1", "unit_price": "5.00"},
    )
    assert artwork_line.status_code == 201, artwork_line.text
    draft = client.get(f"/api/mfg/sales/quotes/{artwork.json()['id']}", headers=headers)
    assert draft.json()["status"] == "draft"
    assert draft.json()["lines"][0]["description"] == "TEST artwork line"
    stored = client.get(f"/api/mfg/sales/orders/{converted.json()['id']}", headers=headers)
    assert stored.status_code == 200, stored.text
    assert stored.json()["lines"][0]["description"] == "TEST line"
    bills = client.get(f"/api/mfg/costing/products/{product_id}/boms", headers=headers)
    assert bills.status_code == 200, bills.text
    assert bills.json()["boms"][0]["name"] == "TEST bill"
    assert bills.json()["boms"][0]["lines"] == []
    circular = client.post(
        f"/api/mfg/costing/boms/{bom.json()['id']}/lines",
        headers=headers,
        json={"description": "TEST self", "quantity": "1", "component_product_id": product_id},
    )
    assert circular.status_code == 409
    orders_page = client.get("/forge/orders.js", headers=headers)
    assert "Create draft quote" in orders_page.text
    assert "Create proof revision" in orders_page.text
    assert "variant_id: variantSelect.value" in orders_page.text
    assert "workspace-order" in orders_page.text
    assert "Create accepted quote order" not in orders_page.text
    products_page = client.get("/forge/products.js", headers=headers)
    assert "Create options configuration" in products_page.text
    assert "No 3D model is stored" in products_page.text
    assert "Add option value" in products_page.text
    assert "registered products" in products_page.text
    assert 'input.value = "In development"' not in products_page.text
    assert "matchesDevelopmentQuery" in products_page.text
    assert "onDevelopment" in products_page.text
    assert "row.permanent_id !== row.code" in products_page.text
    assert "Permanent identifier" in products_page.text
    style = client.get("/forge/shell.css", headers=headers)
    assert "text-overflow: ellipsis" in style.text
    assert "/boms" in products_page.text
    production_page = client.get("/forge/production.js", headers=headers)
    assert "/operations" in production_page.text
    assert "Save schedule" in production_page.text
