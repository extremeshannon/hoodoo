"""Inventory ledger, receiving, and shop-stock preservation."""

from __future__ import annotations

from threading import Barrier, Thread
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.database import SessionLocal
from app.mfg.business_models import MfgInventoryLot
from app.models import ProductVariant
from tests.test_mfg_dropbox import _auth, _grant, _login
from tests.test_mfg_products import _customer_token


def _staff(client):
    email, password = _grant("staff", "mfg_admin")
    return _auth(_login(client, email, password))


def test_customer_cannot_read_inventory(client: TestClient):
    denied = client.get("/api/mfg/inventory/items", headers=_auth(_customer_token()))
    assert denied.status_code == 404


def test_ledger_receiving_and_shop_stock(client: TestClient):
    headers = _staff(client)
    suffix = uuid4().hex[:8]
    db = SessionLocal()
    try:
        before = [row.inventory for row in db.scalars(select(ProductVariant)).all()]
    finally:
        db.close()

    location = client.post("/api/mfg/inventory/locations", headers=headers, json={"code": f"BIN-{suffix}", "name": "Test bin", "kind": "bin", "barcode": f"BC{suffix}"})
    assert location.status_code == 201, location.text
    other = client.post("/api/mfg/inventory/locations", headers=headers, json={"code": f"BIN2-{suffix}", "name": "Other bin", "kind": "shelf"})
    assert other.status_code == 201, other.text
    item = client.post("/api/mfg/inventory/items", headers=headers, json={"code": f"FAB-{suffix}", "name": "Test fabric", "item_class": "fabric", "stock_unit": "yd"})
    assert item.status_code == 201, item.text
    item_id = item.json()["id"]
    missing = client.post("/api/mfg/inventory/transactions", headers=headers, json={"item_id": item_id, "txn_type": "opening_balance", "quantity": "1", "unit": "roll", "location_id": location.json()["id"], "idempotency_key": f"bad-{suffix}"})
    assert missing.status_code == 400
    conversion = client.post(f"/api/mfg/inventory/items/{item_id}/conversions", headers=headers, json={"from_unit": "roll", "to_unit": "yd", "factor": "50"})
    assert conversion.status_code == 201, conversion.text
    opened = client.post("/api/mfg/inventory/transactions", headers=headers, json={"item_id": item_id, "txn_type": "opening_balance", "quantity": "1", "unit": "roll", "unit_cost": "100", "location_id": location.json()["id"], "idempotency_key": f"open-{suffix}"})
    assert opened.status_code == 201, opened.text
    again = client.post("/api/mfg/inventory/transactions", headers=headers, json={"item_id": item_id, "txn_type": "opening_balance", "quantity": "1", "unit": "roll", "unit_cost": "100", "location_id": location.json()["id"], "idempotency_key": f"open-{suffix}"})
    assert again.status_code == 201
    assert again.json()["id"] == opened.json()["id"]
    detail = client.get(f"/api/mfg/inventory/items/{item_id}", headers=headers)
    assert detail.json()["on_hand"] == "50.000000"
    assert detail.json()["average_cost_state"] == "known"

    unknown = client.post("/api/mfg/inventory/items", headers=headers, json={"code": f"UNK-{suffix}", "name": "Unknown cost", "item_class": "hardware", "stock_unit": "ea"})
    posted = client.post("/api/mfg/inventory/transactions", headers=headers, json={"item_id": unknown.json()["id"], "txn_type": "opening_balance", "quantity": "3", "unit": "ea", "location_id": location.json()["id"], "idempotency_key": f"unk-{suffix}"})
    assert posted.status_code == 201, posted.text
    unknown_detail = client.get(f"/api/mfg/inventory/items/{unknown.json()['id']}", headers=headers).json()
    assert unknown_detail["inventory_value"]["state"] == "unknown"
    assert unknown_detail["inventory_value"]["value"] is None

    moved = client.post("/api/mfg/inventory/transfers", headers=headers, json={"item_id": item_id, "quantity": "10", "unit": "yd", "from_location_id": location.json()["id"], "to_location_id": other.json()["id"], "idempotency_key": f"move-{suffix}"})
    assert moved.status_code == 201, moved.text
    held = client.get(f"/api/mfg/inventory/items/{item_id}", headers=headers).json()
    assert held["on_hand"] == "50.000000"

    reserve = client.post("/api/mfg/inventory/transactions", headers=headers, json={"item_id": item_id, "txn_type": "sales_reservation", "quantity": "60", "unit": "yd", "idempotency_key": f"too-much-{suffix}"})
    assert reserve.status_code == 409

    owner = client.post("/api/mfg/inventory/customers", headers=headers, json={"name": f"Owner {suffix}", "kind": "business"})
    owned = client.post("/api/mfg/inventory/items", headers=headers, json={"code": f"OWN-{suffix}", "name": "Customer fabric", "item_class": "customer_owned", "stock_unit": "ea", "owner_customer_id": owner.json()["id"]})
    client.post("/api/mfg/inventory/transactions", headers=headers, json={"item_id": owned.json()["id"], "txn_type": "opening_balance", "quantity": "4", "unit": "ea", "unit_cost": "9", "location_id": location.json()["id"], "idempotency_key": f"own-{suffix}"})
    owned_detail = client.get(f"/api/mfg/inventory/items/{owned.json()['id']}", headers=headers).json()
    assert owned_detail["inventory_value"]["state"] == "excluded"
    other_customer = client.post("/api/mfg/inventory/customers", headers=headers, json={"name": f"Other {suffix}"})
    blocked = client.post("/api/mfg/inventory/transactions", headers=headers, json={"item_id": owned.json()["id"], "txn_type": "sales_reservation", "quantity": "1", "unit": "ea", "for_customer_id": other_customer.json()["id"], "idempotency_key": f"own-block-{suffix}"})
    assert blocked.status_code == 409
    allowed = client.post("/api/mfg/inventory/transactions", headers=headers, json={"item_id": owned.json()["id"], "txn_type": "sales_reservation", "quantity": "1", "unit": "ea", "for_customer_id": owner.json()["id"], "idempotency_key": f"own-ok-{suffix}"})
    assert allowed.status_code == 201, allowed.text

    supplier = client.post("/api/mfg/suppliers", headers=headers, json={"name": f"Supplier {suffix}", "code": f"SUP-{suffix}"})
    assert supplier.status_code == 201, supplier.text
    stock = client.post("/api/mfg/inventory/items", headers=headers, json={"code": f"HW-{suffix}", "name": "Hardware", "item_class": "hardware", "stock_unit": "ea"})
    order = client.post("/api/mfg/inventory/purchase-orders", headers=headers, json={"supplier_id": supplier.json()["id"], "notes": "not transmitted"})
    assert order.status_code == 201, order.text
    line = client.post(f"/api/mfg/inventory/purchase-orders/{order.json()['id']}/lines", headers=headers, json={"item_id": stock.json()["id"], "quantity": "10", "unit": "ea", "unit_price": "2"})
    assert line.status_code == 201, line.text
    for status in ("awaiting_approval", "approved", "ordered"):
        changed = client.post(f"/api/mfg/inventory/purchase-orders/{order.json()['id']}/status", headers=headers, json={"status": status})
        assert changed.status_code == 200, changed.text
    ordered = client.get(f"/api/mfg/inventory/items/{stock.json()['id']}", headers=headers).json()
    assert ordered["incoming"] == "10.000000"
    assert ordered["available"] == "0.000000"
    receipt = client.post(f"/api/mfg/inventory/purchase-orders/{order.json()['id']}/receipts", headers=headers, json={"idempotency_key": f"rec-{suffix}", "freight_amount": "4", "freight_method": "quantity", "lines": [{"purchase_order_line_id": line.json()["id"], "location_id": location.json()["id"], "accepted_qty": "4", "lot_code": f"LOT{suffix}"}]})
    assert receipt.status_code == 201, receipt.text
    duplicate = client.post(f"/api/mfg/inventory/purchase-orders/{order.json()['id']}/receipts", headers=headers, json={"idempotency_key": f"rec-{suffix}", "lines": [{"purchase_order_line_id": line.json()["id"], "location_id": location.json()["id"], "accepted_qty": "4"}]})
    assert duplicate.status_code == 201
    assert duplicate.json()["id"] == receipt.json()["id"]
    partial = client.get(f"/api/mfg/inventory/items/{stock.json()['id']}", headers=headers).json()
    assert partial["on_hand"] == "4.000000"
    assert partial["incoming"] == "6.000000"
    assert partial["average_unit_cost"] != "0.000000"
    too_much = client.post(f"/api/mfg/inventory/purchase-orders/{order.json()['id']}/receipts", headers=headers, json={"lines": [{"purchase_order_line_id": line.json()["id"], "location_id": location.json()["id"], "accepted_qty": "20"}]})
    assert too_much.status_code == 409
    pdf = client.get(f"/api/mfg/inventory/purchase-orders/{order.json()['id']}/pdf", headers=headers)
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF")
    assert b"transmitted" in pdf.content.lower() or b"not transmitted" in pdf.content

    db = SessionLocal()
    try:
        lot = db.scalar(select(MfgInventoryLot).where(MfgInventoryLot.lot_number == f"LOT{suffix}"))
        lot_id = lot.id
    finally:
        db.close()
    quarantined = client.post(f"/api/mfg/inventory/lots/{lot_id}/inspection", headers=headers, json={"inspection_status": "quarantine"})
    assert quarantined.status_code == 200, quarantined.text
    blocked_lot = client.post("/api/mfg/inventory/transactions", headers=headers, json={"item_id": stock.json()["id"], "txn_type": "sales_reservation", "quantity": "1", "unit": "ea", "lot_id": str(lot_id), "idempotency_key": f"lot-{suffix}"})
    assert blocked_lot.status_code == 409

    roll = client.post(f"/api/mfg/inventory/items/{item_id}/physical", headers=headers, json={"code": f"ROLL-{suffix}", "quantity": "10", "kind": "roll", "location_id": location.json()["id"], "unit_cost": "3"})
    assert roll.status_code == 201, roll.text
    piece = client.post(f"/api/mfg/inventory/physical/{roll.json()['id']}/split", headers=headers, json={"code": f"CUT-{suffix}", "quantity": "4", "kind": "remnant"})
    assert piece.status_code == 201, piece.text
    assert piece.json()["remaining_qty"] == "4.000000"
    assert piece.json()["unit_cost"] == roll.json()["unit_cost"]

    counted = client.post("/api/mfg/inventory/counts", headers=headers, json={"kind": "item", "blind": True, "item_id": unknown.json()["id"], "reason": "cycle"})
    count_line = client.post(f"/api/mfg/inventory/counts/{counted.json()['id']}/lines", headers=headers, json={"item_id": unknown.json()["id"], "location_id": location.json()["id"], "counted_qty": "1"})
    assert count_line.json()["expected_qty"] is None
    approved = client.post(f"/api/mfg/inventory/counts/{counted.json()['id']}/approve", headers=headers)
    assert approved.status_code == 200, approved.text
    after_count = client.get(f"/api/mfg/inventory/items/{unknown.json()['id']}", headers=headers).json()
    assert after_count["on_hand"] == "1.000000"

    rule = client.post(f"/api/mfg/inventory/items/{unknown.json()['id']}/reorder", headers=headers, json={"minimum_qty": "5", "reorder_qty": "5", "preferred_supplier_id": supplier.json()["id"]})
    assert rule.status_code == 200, rule.text
    drafts = client.post("/api/mfg/inventory/reorder/drafts", headers=headers, json={"item_ids": [unknown.json()["id"]]})
    assert drafts.status_code == 201, drafts.text
    assert drafts.json()["transmitted"] is False

    shop = client.get("/api/mfg/inventory/retail", headers=headers)
    assert shop.status_code == 200, shop.text
    assert shop.json()["policies"]
    product_id = shop.json()["policies"][0]["product_id"]
    policy = client.post(f"/api/mfg/inventory/retail/{product_id}", headers=headers, json={"source": "made_to_order"})
    assert policy.status_code == 200, policy.text
    db = SessionLocal()
    try:
        after = [row.inventory for row in db.scalars(select(ProductVariant)).all()]
        db.execute(text("UPDATE mfg_inventory_ledger SET reason = 'changed' WHERE false"))
        try:
            db.execute(text("UPDATE mfg_inventory_ledger SET reason = 'changed'"))
            db.commit()
            raise AssertionError("ledger update was accepted")
        except Exception:
            db.rollback()
    finally:
        db.close()
    assert before == after

    limited_email, limited_password = _grant("staff", "mfg_inventory")
    limited = _auth(_login(client, limited_email, limited_password))
    hidden = client.get(f"/api/mfg/inventory/items/{item_id}", headers=limited).json()
    assert hidden["average_unit_cost"] is None
    assert hidden["inventory_value"]["state"] == "not_authorized"


def test_concurrent_reservations(client: TestClient):
    headers = _staff(client)
    suffix = uuid4().hex[:6]
    item = client.post("/api/mfg/inventory/items", headers=headers, json={"code": f"CON-{suffix}", "name": "Concurrent", "item_class": "consumable", "stock_unit": "ea"})
    assert item.status_code == 201, item.text
    opened = client.post("/api/mfg/inventory/transactions", headers=headers, json={"item_id": item.json()["id"], "txn_type": "opening_balance", "quantity": "10", "unit": "ea", "idempotency_key": f"con-open-{suffix}"})
    assert opened.status_code == 201, opened.text
    barrier = Barrier(2)
    results = []

    def reserve(key):
        barrier.wait()
        response = client.post("/api/mfg/inventory/transactions", headers=headers, json={"item_id": item.json()["id"], "txn_type": "sales_reservation", "quantity": "6", "unit": "ea", "idempotency_key": key})
        results.append(response.status_code)

    first = Thread(target=reserve, args=(f"con-a-{suffix}",))
    second = Thread(target=reserve, args=(f"con-b-{suffix}",))
    first.start()
    second.start()
    first.join()
    second.join()
    assert sorted(results) == [201, 409]
