"""Equipment settings, instructions, and travelers."""

from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from tests.test_mfg_dropbox import _auth, _grant, _login
from tests.test_mfg_products import _customer_token


def test_equipment_revisions_and_traveler(client: TestClient):
    denied = client.get("/api/mfg/equipment/" + "00000000-0000-0000-0000-000000000000", headers=_auth(_customer_token()))
    assert denied.status_code == 404
    email, password = _grant("staff", "mfg_admin")
    headers = _auth(_login(client, email, password))
    suffix = uuid4().hex[:6]
    category = client.post("/api/mfg/products/categories", headers=headers, json={"code": f"EQ{suffix}", "name": f"Equip {suffix}", "sort_order": 3, "template_code": "product"})
    product = client.post("/api/mfg/products", headers=headers, json={"category_id": category.json()["id"], "code": f"EQP-{suffix}", "name": "Equip product", "product_type": "manufactured", "fulfillment_type": "made_to_order"})
    machine = client.post("/api/mfg/equipment", headers=headers, json={"code": f"SEW-{suffix}", "name": "Test sewing machine", "category": "sewing"})
    assert machine.status_code == 201, machine.text
    capability = client.post(f"/api/mfg/equipment/{machine.json()['id']}/capabilities", headers=headers, json={"name": "Needle system"})
    assert capability.json()["stated_value"] is None
    detail = client.get(f"/api/mfg/equipment/{machine.json()['id']}", headers=headers).json()
    assert detail["capabilities"][0]["stated_state"] == "not_configured"
    assert detail["safe"] is False
    setting = client.post(f"/api/mfg/equipment/{machine.json()['id']}/settings", headers=headers, json={"name": "Stitch length", "value": "2.5"})
    approved = client.post(f"/api/mfg/equipment/settings/{setting.json()['revision_id']}/approve", headers=headers)
    assert approved.status_code == 200, approved.text
    locked = client.post(f"/api/mfg/equipment/{machine.json()['id']}/settings", headers=headers, json={"name": "Tension"})
    assert locked.status_code == 201
    schedule = client.post(f"/api/mfg/equipment/{machine.json()['id']}/maintenance", headers=headers, json={"name": "Clean", "interval_days": 30})
    assert schedule.json()["safe"] is False
    assert schedule.json()["status"] == "unknown"
    instruction = client.post("/api/mfg/equipment/instructions", headers=headers, json={"code": f"INS-{suffix}", "name": "Sew seam", "kind": "sewing", "product_id": product.json()["id"]})
    first = client.post(f"/api/mfg/equipment/instructions/{instruction.json()['id']}/steps", headers=headers, json={"title": "Pin", "body": "Pin the seam"})
    second = client.post(f"/api/mfg/equipment/instructions/{instruction.json()['id']}/steps", headers=headers, json={"title": "Sew", "body": "Sew the seam", "equipment_id": machine.json()["id"]})
    order = client.post(f"/api/mfg/equipment/instructions/{instruction.json()['id']}/reorder", headers=headers, json={"ids": [second.json()["id"], first.json()["id"]]})
    assert order.json()["positions"][second.json()["id"]] == 1
    client.post(f"/api/mfg/equipment/instructions/{instruction.json()['id']}/approve", headers=headers)
    route = client.post("/api/mfg/equipment/routes", headers=headers, json={"product_id": product.json()["id"], "name": "Test route"})
    client.post(f"/api/mfg/equipment/routes/{route.json()['id']}/operations", headers=headers, json={"name": "Sew", "equipment_id": machine.json()["id"], "setup_minutes": 5, "run_minutes": 10})
    early = client.get(f"/api/mfg/equipment/routes/{route.json()['id']}/traveler", headers=headers)
    assert early.status_code == 409
    client.post(f"/api/mfg/equipment/routes/{route.json()['id']}/approve", headers=headers)
    traveler = client.get(f"/api/mfg/equipment/routes/{route.json()['id']}/traveler", headers=headers)
    assert traveler.content.startswith(b"%PDF")
    assert b"does not create a production order" in traveler.content
