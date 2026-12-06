"""Quotes, invoices, tax, and payments. No live charges."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.mfg.sales_models import MfgSalesSettings
from app.models import ProductVariant, User
from app.security import create_access_token, hash_password
from tests.test_mfg_dropbox import _auth, _grant, _login
from tests.test_mfg_products import _customer_token


def _staff(client):
    email, password = _grant("staff", "mfg_admin")
    return _auth(_login(client, email, password))


def test_sales_documents_and_isolation(client: TestClient):
    denied = client.get("/api/mfg/sales/dashboard", headers=_auth(_customer_token()))
    assert denied.status_code == 404
    portal = client.get("/api/mfg/sales/portal/quotes", headers=_auth(_customer_token()))
    assert portal.status_code == 403

    headers = _staff(client)
    suffix = uuid4().hex[:8]
    db = SessionLocal()
    try:
        before = [row.inventory for row in db.scalars(select(ProductVariant)).all()]
        user = db.scalar(select(User).where(User.role == "customer"))
        user_id = None if user is None else user.id
    finally:
        db.close()

    owner = client.post("/api/mfg/inventory/customers", headers=headers, json={"name": f"Buyer {suffix}", "kind": "retail"})
    assert owner.status_code == 201, owner.text
    other = client.post("/api/mfg/inventory/customers", headers=headers, json={"name": f"Other buyer {suffix}"})
    if user_id:
        client.post(f"/api/mfg/sales/customers/{owner.json()['id']}/contacts", headers=headers, json={"name": "Buyer", "user_id": str(user_id), "can_access_portal": True})
    client.post(f"/api/mfg/sales/customers/{owner.json()['id']}/addresses", headers=headers, json={"kind": "billing", "lines": "1 Test Road", "region": "AK"})
    rule = client.post("/api/mfg/sales/tax-rules", headers=headers, json={"jurisdiction": f"TEST-{suffix}", "rate": "0.10"})
    assert rule.status_code == 201, rule.text

    item = client.post("/api/mfg/inventory/items", headers=headers, json={"code": f"SALE-{suffix}", "name": "Sale item", "item_class": "finished", "stock_unit": "ea"})
    client.post("/api/mfg/inventory/transactions", headers=headers, json={"item_id": item.json()["id"], "txn_type": "opening_balance", "quantity": "5", "unit": "ea", "idempotency_key": f"sale-open-{suffix}"})
    quote = client.post("/api/mfg/sales/quotes", headers=headers, json={"customer_id": owner.json()["id"], "jurisdiction": f"TEST-{suffix}"})
    assert quote.status_code == 201, quote.text
    assert quote.json()["sent"] is False
    line = client.post(f"/api/mfg/sales/quotes/{quote.json()['id']}/lines", headers=headers, json={"kind": "product", "description": "Finished item", "quantity": "2", "unit_price": "10.00", "inventory_item_id": item.json()["id"], "price_break_qty": "10", "price_break_price": "8.00"})
    assert line.json()["unit_price"] == "10.00"
    revised = client.post(f"/api/mfg/sales/quotes/{quote.json()['id']}/revise", headers=headers)
    assert revised.json()["revision"] == 2
    detail = client.get(f"/api/mfg/sales/quotes/{quote.json()['id']}", headers=headers).json()
    current = next(row for row in detail["lines"] if row["revision"] == 2)
    changed = client.patch(f"/api/mfg/sales/quote-lines/{current['id']}", headers=headers, json={"unit_price": "12.00"})
    assert changed.status_code == 200, changed.text
    detail = client.get(f"/api/mfg/sales/quotes/{quote.json()['id']}", headers=headers).json()
    old = next(row for row in detail["lines"] if row["revision"] == 1)
    assert old["unit_price"] == "10.00"
    assert next(row for row in detail["lines"] if row["revision"] == 2)["unit_price"] == "12.00"

    client.post(f"/api/mfg/sales/quotes/{quote.json()['id']}/status", headers=headers, json={"status": "accepted"})
    order = client.post(f"/api/mfg/sales/quotes/{quote.json()['id']}/convert", headers=headers)
    assert order.status_code == 201, order.text
    again = client.post(f"/api/mfg/sales/quotes/{quote.json()['id']}/convert", headers=headers)
    assert again.status_code == 409
    stock = client.get(f"/api/mfg/inventory/items/{item.json()['id']}", headers=headers).json()
    assert stock["on_hand"] == "5.000000"
    assert stock["reserved"] == "2.000000"
    order_body = client.get(f"/api/mfg/sales/orders/{order.json()['id']}", headers=headers).json()
    invoice = client.post("/api/mfg/sales/invoices", headers=headers, json={"sales_order_id": order.json()["id"], "kind": "partial", "lines": [{"sales_order_line_id": order_body["lines"][0]["id"], "quantity": "1"}]})
    assert invoice.status_code == 201, invoice.text
    assert invoice.json()["tax_state"] == "configured"
    assert invoice.json()["tax_amount"] == "1.20"
    assert invoice.json()["total"] == "13.20"
    issued = client.post(f"/api/mfg/sales/invoices/{invoice.json()['id']}/issue", headers=headers)
    assert issued.status_code == 200, issued.text
    duplicate = client.post("/api/mfg/sales/invoices", headers=headers, json={"sales_order_id": order.json()["id"], "kind": "partial", "lines": [{"sales_order_line_id": order_body["lines"][0]["id"], "quantity": "2"}]})
    assert duplicate.status_code == 409
    payment = client.post("/api/mfg/sales/payments", headers=headers, json={"customer_id": owner.json()["id"], "method": "cash", "amount": "13.20", "invoice_id": invoice.json()["id"]})
    assert payment.status_code == 201, payment.text
    card = client.post("/api/mfg/sales/payments", headers=headers, json={"customer_id": owner.json()["id"], "method": "card", "amount": "1.00", "card_number": "4242424242424242"})
    assert card.status_code == 400
    summary = client.get(f"/api/mfg/sales/customers/{owner.json()['id']}", headers=headers).json()
    assert summary["collected"] == "13.20"
    assert summary["outstanding"] == "0.00"
    pdf = client.get(f"/api/mfg/sales/invoices/{invoice.json()['id']}/pdf", headers=headers)
    assert pdf.content.startswith(b"%PDF")
    exported = client.get("/api/mfg/sales/export/invoices", headers=headers)
    assert invoice.json()["number"] in exported.text

    other_quote = client.post("/api/mfg/sales/quotes", headers=headers, json={"customer_id": other.json()["id"], "jurisdiction": f"TEST-{suffix}"})
    assert other_quote.status_code == 201
    os.environ["HOODOO_PAYMENT_WEBHOOK_SECRET"] = "test-webhook-secret"
    body = json.dumps({"customer_id": owner.json()["id"], "method": "external", "amount": "1.00", "event_id": f"evt-{suffix}"}).encode()
    signature = hmac.new(b"test-webhook-secret", body, hashlib.sha256).hexdigest()
    bad = client.post("/api/mfg/sales/payments/webhook", content=body, headers={"x-hoodoo-signature": "nope", "content-type": "application/json"})
    assert bad.status_code == 400
    good = client.post("/api/mfg/sales/payments/webhook", content=body, headers={"x-hoodoo-signature": signature, "content-type": "application/json"})
    assert good.status_code == 200, good.text
    repeat = client.post("/api/mfg/sales/payments/webhook", content=body, headers={"x-hoodoo-signature": signature, "content-type": "application/json"})
    assert repeat.json()["id"] == good.json()["id"]

    db = SessionLocal()
    try:
        settings = db.get(MfgSalesSettings, 1)
        settings.portal_enabled = True
        email = f"portal-{suffix}@example.com"
        portal_user = User(email=email, username=email.split("@")[0][:32], hashed_password=hash_password("test-pass-123"), role="customer", full_name="Portal")
        db.add(portal_user)
        db.commit()
        db.refresh(portal_user)
        portal_token = create_access_token(portal_user.id, {"role": portal_user.role})
        after = [row.inventory for row in db.scalars(select(ProductVariant)).all()]
    finally:
        db.close()
    client.post(f"/api/mfg/sales/customers/{other.json()['id']}/contacts", headers=headers, json={"name": "Other contact", "user_id": str(portal_user.id), "can_access_portal": True})
    visible = client.get("/api/mfg/sales/portal/quotes", headers=_auth(portal_token)).json()["quotes"]
    numbers = {row["number"] for row in visible}
    assert other_quote.json()["number"] in numbers
    assert quote.json()["number"] not in numbers
    assert before == after


def test_picker_permission_and_concurrent_draft_accept(client: TestClient):
    from concurrent.futures import ThreadPoolExecutor

    from app.mfg.sales_models import MfgSalesOrder

    headers = _staff(client)
    email, password = _grant("staff", "mfg_viewer")
    restricted = _auth(_login(client, email, password))
    assert client.get("/api/mfg/sales/customers", headers=restricted).status_code == 404
    assert client.get("/api/mfg/me", headers=restricted).json()["sections"]["purchasing"] is False
    assert client.get("/api/mfg/inventory/reorder", headers=restricted).status_code == 404
    assert client.get("/api/mfg/me", headers=headers).json()["sections"]["purchasing"] is True

    name = "Draft buyer " + uuid4().hex[:8]
    customer = client.post("/api/mfg/inventory/customers", headers=headers, json={"name": name})
    assert customer.status_code == 201, customer.text
    listing = client.get("/api/mfg/sales/customers", headers=headers)
    assert listing.status_code == 200
    assert any(row["name"] == name and row["id"] == customer.json()["id"] for row in listing.json()["customers"])

    quote = client.post("/api/mfg/sales/quotes", headers=headers, json={"customer_id": customer.json()["id"]})
    assert quote.status_code == 201, quote.text
    route = "/api/mfg/sales/quotes/" + quote.json()["id"]
    assert client.post(route + "/accept", headers=headers).status_code == 400
    line = client.post(route + "/lines", headers=headers, json={"description": "Fixture line", "quantity": "1", "unit_price": "2"})
    assert line.status_code == 201, line.text
    assert client.post(route + "/accept", headers=restricted).status_code == 404

    def accept():
        return client.post(route + "/accept", headers=headers)

    with ThreadPoolExecutor(max_workers=2) as pool:
        calls = [pool.submit(accept) for _ in range(2)]
        first, second = [call.result() for call in calls]
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json() == accept().json()
    with SessionLocal() as db:
        assert len(db.scalars(select(MfgSalesOrder).where(MfgSalesOrder.quote_id == quote.json()["id"])).all()) == 1
    order = client.get("/api/mfg/sales/orders/" + first.json()["id"], headers=headers)
    assert order.json()["lines"][0]["description"] == "Fixture line"


def test_configured_quote_line_keeps_catalog_identity_and_snapshot(client: TestClient):
    headers = _staff(client)
    suffix = uuid4().hex[:8]
    categories = client.get("/api/mfg/products/categories", headers=headers).json()
    body = {
        "category_id": categories[0]["id"],
        "product_type": "manufactured",
        "fulfillment_type": "made_to_order",
    }
    product = client.post("/api/mfg/products", headers=headers, json={**body, "code": "TEST-" + suffix, "name": "Original product"})
    other = client.post("/api/mfg/products", headers=headers, json={**body, "code": "ALT-" + suffix, "name": "Other product"})
    assert product.status_code == other.status_code == 201
    product_id = product.json()["id"]
    variant = client.post(f"/api/mfg/products/{product_id}/variants", headers=headers, json={"sku": "SKU-" + suffix, "option_value_ids": []})
    assert variant.status_code == 201, variant.text
    variant_id = variant.json()["id"]

    customer = client.post("/api/mfg/inventory/customers", headers=headers, json={"name": "Configured buyer " + suffix})
    assert customer.status_code == 201
    quote = client.post("/api/mfg/sales/quotes", headers=headers, json={"customer_id": customer.json()["id"]})
    assert quote.status_code == 201
    route = "/api/mfg/sales/quotes/" + quote.json()["id"]
    selection = {"kind": "product", "variant_id": variant_id, "description": "Saved description", "quantity": "1", "unit_price": "12.50"}

    for wrong_product in (None, other.json()["id"]):
        rejected = client.post(route + "/lines", headers=headers, json={**selection, "product_id": wrong_product})
        assert rejected.status_code == 400
    line = client.post(route + "/lines", headers=headers, json={**selection, "product_id": product_id})
    assert line.status_code == 201, line.text
    assert client.post(route + "/revise", headers=headers).status_code == 200
    assert client.patch(f"/api/mfg/products/{product_id}", headers=headers, json={"name": "Renamed product"}).status_code == 200

    revisions = client.get(route, headers=headers).json()["lines"]
    assert [row["revision"] for row in revisions] == [1, 2]
    order = client.post(route + "/accept", headers=headers)
    assert order.status_code == 200, order.text
    converted = client.get("/api/mfg/sales/orders/" + order.json()["id"], headers=headers).json()["lines"]
    for row in revisions + converted:
        assert row["product_id"] == product_id
        assert row["variant_id"] == variant_id
        assert row["description"] == "Saved description"
        assert row["unit_price"] == "12.50"
