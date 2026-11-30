"""Report totals, empty ranges, and customer-owned stock."""

from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from tests.test_mfg_dropbox import _auth, _grant, _login
from tests.test_mfg_products import _customer_token


def test_reports_do_not_treat_unknown_cost_as_zero(client: TestClient):
    denied = client.get("/api/mfg/reports/inventory", headers=_auth(_customer_token()))
    assert denied.status_code == 404
    email, password = _grant("staff", "mfg_admin")
    headers = _auth(_login(client, email, password))
    suffix = uuid4().hex[:6]
    before = client.get("/api/mfg/reports/inventory", headers=headers).json()
    customer = client.post("/api/mfg/inventory/customers", headers=headers, json={"name": f"Report {suffix}"})
    owned = client.post("/api/mfg/inventory/items", headers=headers, json={"code": f"OWN-{suffix}", "name": "Owned", "item_class": "fabric", "stock_unit": "ea", "owner_customer_id": customer.json()["id"]})
    client.post("/api/mfg/inventory/transactions", headers=headers, json={"item_id": owned.json()["id"], "txn_type": "opening_balance", "quantity": "3", "unit": "ea", "unit_cost": "5", "idempotency_key": f"own-{suffix}"})
    unknown = client.post("/api/mfg/inventory/items", headers=headers, json={"code": f"UNK-{suffix}", "name": "Unknown cost", "item_class": "fabric", "stock_unit": "ea"})
    client.post("/api/mfg/inventory/transactions", headers=headers, json={"item_id": unknown.json()["id"], "txn_type": "opening_balance", "quantity": "2", "unit": "ea", "idempotency_key": f"unk-{suffix}"})
    after = client.get("/api/mfg/reports/inventory", headers=headers).json()
    assert after["customer_owned_included"] is False
    assert after["customer_owned_items"] == before["customer_owned_items"] + 1
    assert after["unknown_items"] == before["unknown_items"] + 1
    assert after["known_value"] == before["known_value"]
    empty = client.post("/api/mfg/reports/sales", headers=headers, json={"start": "1990-01-01", "end": "1990-01-02", "customer_id": customer.json()["id"]}).json()
    assert empty["invoice_count"] == 0
    assert empty["invoiced"] == "0.00"
    assert empty["accounting_system"] is False
    client.post("/api/mfg/sales/tax-rules", headers=headers, json={"jurisdiction": f"RPT-{suffix}", "rate": "0"})
    quote = client.post("/api/mfg/sales/quotes", headers=headers, json={"customer_id": customer.json()["id"]})
    client.post(f"/api/mfg/sales/quotes/{quote.json()['id']}/lines", headers=headers, json={"kind": "product", "description": "Report", "quantity": "1", "unit_price": "9.00"})
    client.post(f"/api/mfg/sales/quotes/{quote.json()['id']}/status", headers=headers, json={"status": "accepted"})
    order = client.post(f"/api/mfg/sales/quotes/{quote.json()['id']}/convert", headers=headers)
    line_id = client.get(f"/api/mfg/sales/orders/{order.json()['id']}", headers=headers).json()["lines"][0]["id"]
    invoice = client.post("/api/mfg/sales/invoices", headers=headers, json={"sales_order_id": order.json()["id"], "kind": "standard", "jurisdiction": f"RPT-{suffix}", "lines": [{"sales_order_line_id": line_id, "quantity": "1"}]})
    assert client.post(f"/api/mfg/sales/invoices/{invoice.json()['id']}/issue", headers=headers).status_code == 200
    current = client.post("/api/mfg/reports/sales", headers=headers, json={"start": "2026-01-01", "end": "2026-12-31", "customer_id": customer.json()["id"], "timezone": "America/Anchorage"}).json()
    assert current["invoiced"] == "9.00"
    exported = client.post("/api/mfg/reports/sales.csv", headers=headers, json={"start": "2026-01-01", "end": "2026-12-31", "customer_id": customer.json()["id"]})
    assert "9.00" in exported.text
    blocked = client.post("/api/mfg/reports/jobs", headers=headers, json={"name": f"Daily {suffix}", "delivery": "email"})
    assert blocked.status_code == 409
    job = client.post("/api/mfg/reports/jobs", headers=headers, json={"name": f"Daily {suffix}"})
    ran = client.post(f"/api/mfg/reports/jobs/{job.json()['id']}/run", headers=headers).json()
    assert ran["ran"] is False
    assert ran["delivered"] is False
