"""North write flows, end to end, as a signed-in browser would use them.

Each form posts to /forge/actions/*, which calls the same service as the /api/mfg route. The test walks
a whole job: customer -> quote -> order -> invoice -> payment, a product, a work order through
inspection and defect disposition, maintenance, and a saved sales report. It also checks that a
read-only user and a cross-site post are refused.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from tests.test_forge_north_live import _FORGE_HOST, _sign_in, _staff_user

H = {**_FORGE_HOST, "origin": "https://forge.hoodooak.com"}


def _post(client: TestClient, path: str, data: dict, expect: str | None = None):
    resp = client.post(path, data=data, headers=H, follow_redirects=False)
    assert resp.status_code == 303, f"{path}: {resp.status_code} {resp.text[:300]}"
    page = client.get(resp.headers["location"], headers=_FORGE_HOST, follow_redirects=False)
    assert page.status_code == 200, f"{resp.headers['location']}: {page.status_code}"
    if expect is not None:
        assert expect in page.text, f"{path}: expected {expect!r} on {resp.headers['location']}"
    assert "nflash-err" not in page.text or (expect and "nflash-err" in expect), _flash(page.text)
    return resp.headers["location"], page.text


def _flash(html: str) -> str:
    import re

    m = re.search(r'class="nflash[^"]*"[^>]*>.*?<span>(.*?)</span>', html, re.S)
    return m.group(1) if m else "(no message)"


@pytest.fixture
def admin(client: TestClient) -> TestClient:
    _sign_in(client, _staff_user("mfg_admin"))
    return client


@pytest.fixture
def world():
    from app.mfg.equipment_models import MfgEquipment
    from app.mfg.models import MfgProduct, MfgProductCategory
    from app.mfg.sales import add_tax_rule

    sfx = uuid4().hex[:6].upper()
    db = SessionLocal()
    try:
        cat = MfgProductCategory(code=f"act-{sfx.lower()}", name=f"Action test {sfx}")
        db.add(cat)
        db.flush()
        prod = MfgProduct(category_id=cat.id, code=f"ACT-{sfx}", name="Action test tee", product_type="manufactured", fulfillment_type="made_to_order")
        db.add(prod)
        db.add(MfgEquipment(code=f"AEQ-{sfx}", name="Action test press", category="press", status="in_service"))
        db.commit()
        add_tax_rule(db, {"jurisdiction": f"AKT-{sfx}", "rate": "0.05"})
        return {"sfx": sfx, "category_id": str(cat.id), "product_id": str(prod.id), "product_code": prod.code, "equipment": f"AEQ-{sfx}"}
    finally:
        db.close()


def test_sales_flow_customer_to_payment(admin: TestClient, world):
    from app.mfg.business_models import MfgCustomer
    from app.mfg.sales_models import MfgInvoice, MfgPayment, MfgQuote, MfgSalesOrder

    sfx = world["sfx"]
    name = f"Action Customer {sfx}"
    url, html = _post(admin, "/forge/actions/customers", {"name": name, "kind": "business"}, f"Customer {name} added")
    assert url.startswith("/forge/customers/")
    db = SessionLocal()
    cust = db.scalar(select(MfgCustomer).where(MfgCustomer.name == name))
    assert cust is not None
    db.close()

    url, html = _post(
        admin, "/forge/actions/quotes",
        {"customer_id": str(cust.id), "jurisdiction": f"AKT-{sfx}", "expires_on": date.today().isoformat(), "notes": "test"},
        "created",
    )
    qno = url.rsplit("/", 1)[-1]
    assert "Add Line" in html
    _post(admin, f"/forge/actions/quotes/{qno}/lines", {"description": "Custom jersey", "kind": "custom", "quantity": "4", "unit_price": "25.00", "taxable": "1"}, "Line added")
    _post(admin, f"/forge/actions/quotes/{qno}/status", {"status": "sent"}, "Quote marked sent")
    _, html = _post(admin, f"/forge/actions/quotes/{qno}/status", {"status": "accepted"}, "Quote marked accepted")
    assert "Convert to Sales Order" in html
    url, html = _post(admin, f"/forge/actions/quotes/{qno}/convert", {}, "Sales order")
    sono = url.rsplit("/", 1)[-1]
    assert url.startswith("/forge/orders/") and "Invoice Remaining Items" in html

    url, html = _post(admin, "/forge/actions/invoices", {"sales_order": sono, "kind": "standard", "back": f"/forge/orders/{sono}"}, "Draft invoice")
    ino = url.rsplit("/", 1)[-1]
    assert "Issue Invoice" in html
    _, html = _post(admin, f"/forge/actions/invoices/{ino}/issue", {}, f"Invoice {ino} issued")
    assert "Record a Payment" in html

    # Issuing twice is refused by the service and shown as an error, not a crash.
    _, html = _post(admin, f"/forge/actions/invoices/{ino}/issue", {}, "nflash-err")
    assert "Only a draft invoice can be issued" in html

    db = SessionLocal()
    inv = db.scalar(select(MfgInvoice).where(MfgInvoice.number == ino))
    assert inv.status == "issued" and inv.total == Decimal("105.00")  # 4 x 25 + 5% tax
    db.close()

    _post(
        admin, "/forge/actions/payments",
        {"invoice": ino, "customer_id": str(cust.id), "method": "check", "amount": "105.00", "reference": "1001", "back": f"/forge/financials/invoices/{ino}"},
        f"applied to {ino}",
    )
    db = SessionLocal()
    assert db.scalar(select(MfgPayment).where(MfgPayment.external_reference == "1001", MfgPayment.customer_id == cust.id)) is not None
    assert db.scalar(select(MfgSalesOrder).where(MfgSalesOrder.number == sono)) is not None
    assert db.scalar(select(MfgQuote).where(MfgQuote.number == qno)).status == "converted"
    db.close()
    page = admin.get(f"/forge/financials/invoices/{ino}", headers=_FORGE_HOST)
    assert "$0.00" in page.text and "Record a Payment" not in page.text
    assert admin.get(f"/forge/actions/invoices/{ino}/pdf", headers=_FORGE_HOST).headers["content-type"] == "application/pdf"

    # The list pages show the records just made (they once rendered empty because of a key clash).
    assert qno in admin.get("/forge/financials/quotes", headers=_FORGE_HOST).text
    assert ino in admin.get("/forge/financials/invoices", headers=_FORGE_HOST).text
    assert "$105.00" in admin.get("/forge/financials/payments", headers=_FORGE_HOST).text
    assert sono in admin.get("/forge/orders", headers=_FORGE_HOST).text
    assert name in admin.get("/forge/customers", headers=_FORGE_HOST).text

    # Sales report and saved report. Report days are Alaska days; the server clock may be UTC.
    from datetime import datetime
    from zoneinfo import ZoneInfo

    today = datetime.now(ZoneInfo("America/Anchorage")).date().isoformat()
    page = admin.get(f"/forge/reports/builder?start={today}&end={today}&customer_id={cust.id}", headers=_FORGE_HOST)
    assert page.status_code == 200 and ino in page.text and "$105.00" in page.text
    _post(admin, "/forge/actions/reports/saved", {"name": f"Report {sfx}", "start": today, "end": today, "customer_id": str(cust.id)}, f"Report {sfx}")


def test_product_and_production_flow(admin: TestClient, world):
    from app.mfg.work_order_models import MfgNonconformance, MfgWorkOrder

    sfx = world["sfx"]
    code = f"ACTNEW-{sfx}"
    _post(
        admin, "/forge/actions/products",
        {"code": code, "name": "New action product", "category_id": world["category_id"], "product_type": "manufactured", "fulfillment_type": "made_to_order"},
        f"Product {code} created",
    )

    url, html = _post(admin, "/forge/actions/work-orders", {"product_id": world["product_id"], "quantity": "6", "origin": "sample"}, "created as draft")
    wo = url.rsplit("/", 1)[-1]
    assert wo in admin.get("/forge/production", headers=_FORGE_HOST).text
    assert code in admin.get("/forge/products", headers=_FORGE_HOST).text
    for status in ("awaiting_approval", "ready", "in_progress", "awaiting_inspection"):
        _, html = _post(admin, f"/forge/actions/work-orders/{wo}/status", {"status": status}, f"{wo} is now {status.replace('_', ' ')}")
    # A move the service does not allow is shown as an error.
    _, html = _post(admin, f"/forge/actions/work-orders/{wo}/status", {"status": "draft"}, "nflash-err")

    _post(admin, f"/forge/actions/work-orders/{wo}/inspect", {"result": "fail", "quantity": "2", "name": "Final"}, "logged as a defect")
    db = SessionLocal()
    order = db.scalar(select(MfgWorkOrder).where(MfgWorkOrder.number == wo))
    nc = db.scalar(select(MfgNonconformance).where(MfgNonconformance.work_order_id == order.id))
    assert order.rejected_qty == Decimal("2") and nc is not None and nc.disposition == "open"
    db.close()
    page = admin.get("/forge/quality/defects", headers=_FORGE_HOST)
    assert wo in page.text
    _post(admin, f"/forge/actions/nonconformances/{nc.id}", {"disposition": "rework"}, "Defect marked rework")


def test_maintenance_flow(admin: TestClient, world):
    eq = world["equipment"]
    _, html = _post(admin, "/forge/actions/maintenance-schedules", {"equipment": eq, "name": "Clean platens", "interval_days": "30"}, "Maintenance schedule added")
    assert "Clean platens" in html and "Never logged" in html
    _post(admin, f"/forge/actions/equipment/{eq}/maintenance", {"provider": "Shop", "notes": "Cleaned platens"}, "Cleaned platens")
    page = admin.get("/forge/equipment/maintenance", headers=_FORGE_HOST)
    assert "Scheduled" in page.text


def test_reader_cannot_write(client: TestClient, world):
    _sign_in(client, _staff_user("mfg_reader"))
    resp = client.post("/forge/actions/customers", data={"name": "Nope"}, headers=H, follow_redirects=False)
    assert resp.status_code == 404


def test_cross_site_post_refused(admin: TestClient, world):
    resp = admin.post(
        "/forge/actions/customers", data={"name": "Evil"},
        headers={**_FORGE_HOST, "origin": "https://evil.example.com"}, follow_redirects=False,
    )
    assert resp.status_code == 403


def test_signed_out_cannot_write(client: TestClient):
    from app.mfg.business_models import MfgCustomer

    name = f"Signed out {uuid4().hex[:6]}"
    resp = client.post("/forge/actions/customers", data={"name": name}, headers=H, follow_redirects=False)
    assert resp.status_code in (302, 401)
    if resp.status_code == 302:
        assert "/login" in resp.headers["location"]
    db = SessionLocal()
    assert db.scalar(select(MfgCustomer).where(MfgCustomer.name == name)) is None
    db.close()


def test_agent_and_job_pages_show_records(admin: TestClient):
    import hashlib
    from datetime import UTC, datetime

    from app.forge.models import ForgeAgent, ForgeCommandAssignment

    sfx = uuid4().hex[:6]
    db = SessionLocal()
    try:
        db.add(ForgeAgent(agent_id=f"ws-{sfx}", name=f"Shop PC {sfx}", token_hash=hashlib.sha256(sfx.encode()).hexdigest(), token_prefix="hfm_x", last_seen_at=datetime.now(UTC)))
        text = f"Build the thing {sfx}"
        db.add(ForgeCommandAssignment(key=f"job-{sfx}", assignment=text, assignment_sha256=hashlib.sha256(text.encode()).hexdigest()))
        db.commit()
    finally:
        db.close()
    page = admin.get("/forge/monitor/agents", headers=_FORGE_HOST).text
    assert f"Shop PC {sfx}" in page and "Online" in page
    page = admin.get("/forge/monitor/jobs", headers=_FORGE_HOST).text
    assert f"job-{sfx}" in page and f"Build the thing {sfx}" in page


def test_retired_inventory_items_leave_the_lists(admin: TestClient):
    from app.mfg.business_models import MfgInventoryItem

    db = SessionLocal()
    try:
        unit_id = db.scalar(select(MfgInventoryItem.stock_unit_id).limit(1)) or 1
        code = f"RET-{uuid4().hex[:6].upper()}"
        db.add(MfgInventoryItem(code=code, name="Retired thing", item_class="material", stock_unit_id=unit_id, active=False))
        db.commit()
    finally:
        db.close()
    assert code not in admin.get("/forge/inventory", headers=_FORGE_HOST).text  # list and sidebar link
    assert admin.get(f"/forge/inventory/items/{code}", headers=_FORGE_HOST).status_code == 200


def test_customer_details_sign_in_and_active(admin: TestClient):
    from app.mfg.business_models import MfgCustomer
    from app.mfg.sales_models import MfgCustomerAddress, MfgCustomerContact
    from app.models import PasswordResetToken, User

    sfx = uuid4().hex[:6]
    name = f"Action Customer {sfx.upper()}"
    email = f"buyer-{sfx}@example.com"
    url, html = _post(
        admin, "/forge/actions/customers",
        {"name": name, "kind": "business", "contact_name": "Pat Buyer", "email": email, "phone": "907-555-0100",
         "address": "123 Main St", "city": "Palmer", "region": "AK", "postal_code": "99645", "country": "USA",
         "active": "1", "sign_in": "1"},
        "set-password link",
    )
    assert "Copy link" in html and "https://hoodooak.com/reset-password?token=" in html  # no SMTP in tests: link shown once
    db = SessionLocal()
    cust = db.scalar(select(MfgCustomer).where(MfgCustomer.name == name))
    contact = db.scalar(select(MfgCustomerContact).where(MfgCustomerContact.customer_id == cust.id))
    addr = db.scalar(select(MfgCustomerAddress).where(MfgCustomerAddress.customer_id == cust.id))
    user = db.scalar(select(User).where(User.email == email))
    assert cust.active and contact.name == "Pat Buyer" and contact.phone == "907-555-0100"
    assert addr.lines == "123 Main St\nPalmer" and addr.region == "AK" and addr.postal_code == "99645"
    assert user.role == "customer" and contact.user_id == user.id and contact.can_access_portal
    assert db.scalar(select(PasswordResetToken).where(PasswordResetToken.user_id == user.id)) is not None
    db.close()

    # The page shows the details and sign-in state; the directory shows the contact.
    page = admin.get(url, headers=_FORGE_HOST).text
    assert "907-555-0100" in page and "can sign in at hoodooak.com" in page
    assert email in admin.get("/forge/customers", headers=_FORGE_HOST).text

    # Changing the email of a contact who can sign in is refused until sign-in is off.
    _, html = _post(admin, url.replace("/forge/customers/", "/forge/actions/customers/"),
                    {"name": name, "kind": "business", "contact_name": "Pat Buyer", "email": f"x{email}", "active": "1"}, "nflash-err")
    assert "Turn off sign-in" in html

    # Inactive: drops out of the quote picker and loses sign-in.
    _post(admin, url.replace("/forge/customers/", "/forge/actions/customers/"),
          {"name": name, "kind": "business", "contact_name": "Pat Buyer", "email": email, "phone": "907-555-0100"}, "(inactive)")
    db = SessionLocal()
    assert db.scalar(select(MfgCustomer).where(MfgCustomer.name == name)).active is False
    assert db.scalar(select(MfgCustomerContact).where(MfgCustomerContact.customer_id == cust.id)).can_access_portal is False
    db.close()
    assert str(cust.id) not in admin.get("/forge/financials/quotes", headers=_FORGE_HOST).text.split("New Quote")[1].split("</form>")[0]
    assert "Inactive" in admin.get("/forge/customers", headers=_FORGE_HOST).text


def test_sign_in_refuses_staff_email_and_toggles_off(admin: TestClient):
    from app.mfg.sales_models import MfgCustomerContact
    from app.models import User

    db = SessionLocal()
    staff_email = db.scalar(select(User.email).where(User.role.in_(("staff", "admin"))).limit(1))
    db.close()
    sfx = uuid4().hex[:6].upper()
    url, _ = _post(admin, "/forge/actions/customers", {"name": f"Action Customer {sfx}", "kind": "business", "email": staff_email, "active": "1"}, "added")
    cid = url.rsplit("/", 1)[-1]
    _, html = _post(admin, f"/forge/actions/customers/{cid}/sign-in", {"enabled": "1"}, "nflash-err")
    assert "staff account" in html
    # A customer email works; turning it off removes portal access.
    _post(admin, f"/forge/actions/customers/{cid}", {"name": f"Action Customer {sfx}", "kind": "business", "email": f"c-{sfx.lower()}@example.com", "active": "1"}, "Saved")
    _post(admin, f"/forge/actions/customers/{cid}/sign-in", {"enabled": "1"}, "Account created")
    _post(admin, f"/forge/actions/customers/{cid}/sign-in", {}, "can no longer see")
    db = SessionLocal()
    assert db.scalar(select(MfgCustomerContact).where(MfgCustomerContact.customer_id == cid)).can_access_portal is False
    db.close()


def test_legacy_pages_load_their_scripts_once(admin: TestClient):
    html = admin.get("/forge/vault", headers=_FORGE_HOST).text
    assert html.count('src="/forge/shell.js"') == 1 and html.count('src="/forge/library.js"') == 1
    design = admin.get("/forge/documents/design-library", headers=_FORGE_HOST).text
    assert 'href="/forge/documents/design-library"' in design


def test_equipment_specs_photos_and_manuals(admin: TestClient):
    import io

    from PIL import Image

    code = f"AEQ-{uuid4().hex[:6].upper()}"
    _post(admin, "/forge/actions/equipment",
          {"code": code, "name": "Action test walking foot", "category": "sewing", "status": "in_service",
           "manufacturer": "Consew", "model": "255RB", "machine_type": "Walking Foot", "needles": "1", "thread_size": "Tex 70"},
          f"{code} Action test walking foot added")
    _, html = _post(admin, f"/forge/actions/equipment/{code}/details",
                    {"name": "Action test walking foot", "category": "sewing", "status": "out_of_service", "gauge": "1/4", "needles": "2"},
                    "Saved")
    assert "1/4" in html and "Out Of Service" in html
    buf = io.BytesIO()
    Image.new("RGB", (3000, 2000), "orange").save(buf, "JPEG")
    files = [("files", ("front view.jpg", buf.getvalue(), "image/jpeg")), ("files", ("manual.pdf", b"%PDF-1.4 test", "application/pdf"))]
    resp = admin.post(f"/forge/actions/equipment/{code}/media", files=files, headers=H, follow_redirects=False)
    assert resp.status_code == 303
    page = admin.get(f"/forge/equipment/{code}", headers=_FORGE_HOST).text
    assert "Added 2 file(s)" in page and "front view.jpg" in page and "manual.pdf" in page
    img = admin.get(f"/forge/equipment/{code}/media/front view.jpg", headers=_FORGE_HOST)
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"
    assert max(Image.open(io.BytesIO(img.content)).size) == 2000  # phone photos are scaled down
    thumb = admin.get(f"/forge/equipment/{code}/media/front view.jpg?thumb=1", headers=_FORGE_HOST)
    assert max(Image.open(io.BytesIO(thumb.content)).size) == 480
    assert "media/front view.jpg?thumb=1" in admin.get("/forge/equipment", headers=_FORGE_HOST).text
    # Not a PDF -> refused; path tricks -> 404
    bad = admin.post(f"/forge/actions/equipment/{code}/media", files=[("files", ("evil.pdf", b"MZ...", "application/pdf"))], headers=H, follow_redirects=False)
    assert "not a PDF" in admin.get(bad.headers["location"], headers=_FORGE_HOST).text
    assert admin.get(f"/forge/equipment/{code}/media/..%2F..%2Fetc%2Fpasswd", headers=_FORGE_HOST).status_code == 404
    _post(admin, f"/forge/actions/equipment/{code}/media/delete", {"name": "manual.pdf"}, "Removed manual.pdf")
