"""Scan lookup, duplicate codes, and labels without prices."""

from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from tests.test_mfg_dropbox import _auth, _grant, _login
from tests.test_mfg_products import _customer_token


def test_scan_does_not_change_stock_or_print_a_price(client: TestClient):
    denied = client.get("/api/mfg/scan", headers=_auth(_customer_token()), params={"code": "NOPE"})
    assert denied.status_code == 404
    email, password = _grant("staff", "mfg_admin")
    headers = _auth(_login(client, email, password))
    suffix = uuid4().hex[:6]
    item = client.post("/api/mfg/inventory/items", headers=headers, json={"code": f"SCN-{suffix}", "name": "Scan fabric", "item_class": "fabric", "stock_unit": "ea"})
    client.post("/api/mfg/inventory/transactions", headers=headers, json={"item_id": item.json()["id"], "txn_type": "opening_balance", "quantity": "4", "unit": "ea", "unit_cost": "2", "idempotency_key": f"scan-{suffix}"})
    coded = client.post("/api/mfg/scan/codes", headers=headers, json={"code": f"ROLL{suffix}", "symbology": "qr", "record_type": "item", "record_id": item.json()["id"], "label": "Black fabric"})
    assert coded.status_code == 201, coded.text
    duplicate = client.post("/api/mfg/scan/codes", headers=headers, json={"code": f"ROLL{suffix}", "symbology": "qr", "record_type": "item", "record_id": item.json()["id"], "label": "Black fabric"})
    assert duplicate.status_code == 409
    secret = client.post("/api/mfg/scan/codes", headers=headers, json={"code": f"BAD{suffix}", "symbology": "qr", "record_type": "item", "record_id": item.json()["id"], "label": "cost 12"})
    assert secret.status_code == 409
    missing = client.get("/api/mfg/scan", headers=headers, params={"code": "MISSING"})
    assert missing.status_code == 404
    found = client.get("/api/mfg/scan", headers=headers, params={"code": f"roll{suffix}"}).json()
    assert found["label"] == "Black fabric"
    assert "cost" not in found
    body = {"code": f"ROLL{suffix}", "action": "open", "idempotency_key": f"evt-{suffix}"}
    first = client.post("/api/mfg/scan/events", headers=headers, json=body)
    second = client.post("/api/mfg/scan/events", headers=headers, json=body)
    assert second.json()["id"] == first.json()["id"]
    held = client.get(f"/api/mfg/inventory/items/{item.json()['id']}", headers=headers).json()
    assert held["on_hand"] == "4.000000"
    pdf = client.get(f"/api/mfg/scan/labels/ROLL{suffix}.pdf", headers=headers)
    assert pdf.content.startswith(b"%PDF")
    zpl = client.get(f"/api/mfg/scan/labels/ROLL{suffix}.zpl", headers=headers)
    assert f"ROLL{suffix}".upper() in zpl.text
    assert "^XA" in zpl.text
    assert "12" not in zpl.text
    found_search = client.get("/api/mfg/scan/search", headers=headers, params={"q": f"ROLL{suffix}"}).json()
    assert any(row["code"] == f"ROLL{suffix}".upper() for row in found_search["results"])
