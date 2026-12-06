"""Actor, revision and conversion checks for the authenticated proof workflow."""

from uuid import UUID, uuid4

from app.database import SessionLocal
from app.mfg.development import PRODUCTION_MILESTONES
from app.mfg.models import MfgProductRevision, MfgRevisionRequirement
from app.mfg.sales_models import MfgSalesSettings
from tests.test_mfg_dropbox import PNG, _auth, _grant, _login


def test_customer_proof_revision_gate_and_isolation(client):
    admin = _auth(_login(client, *_grant("staff", "mfg_admin")))
    customer_account = _grant("customer", None)
    other_account = _grant("customer", None)
    customer = _auth(_login(client, *customer_account))
    other = _auth(_login(client, *other_account))
    restricted = _auth(_login(client, *_grant("staff", "mfg_viewer")))

    def post(path, data, headers=admin):
        return client.post("/api/mfg/" + path, headers=headers, json=data)

    def get(path, headers=admin):
        return client.get("/api/mfg/" + path, headers=headers)

    def created(response):
        assert response.status_code == 201, response.text
        return response.json()["id"]

    suffix = uuid4().hex[:8]
    buyer = created(post("inventory/customers", {"name": "Proof buyer " + suffix}))
    other_buyer = created(post("inventory/customers", {"name": "Other buyer " + suffix}))
    from sqlalchemy import select
    from app.models import User

    with SessionLocal() as db:
        settings = db.get(MfgSalesSettings, 1)
        if settings is None:
            settings = MfgSalesSettings(id=1)
            db.add(settings)
        enabled = settings.portal_enabled
        settings.portal_enabled = True
        users = [
            db.scalar(select(User.id).where(User.email == account[0]))
            for account in (customer_account, other_account)
        ]
        db.commit()
    try:
        for customer_id, user_id in zip((buyer, other_buyer), users):
            created(post(f"sales/customers/{customer_id}/contacts", {
                "name": "Reviewer", "user_id": str(user_id), "can_access_portal": True,
            }))
        category = get("products/categories").json()[0]["id"]
        product = created(post("products", {
            "code": "PROOF-" + suffix, "name": "Proof product", "category_id": category,
            "product_type": "manufactured", "fulfillment_type": "made_to_order",
        }))
        config = created(post("configurator", {"product_id": product, "mode": "options", "base_price": "10"}))
        design = created(post("configurator/designs", {"config_id": config, "customer_id": buyer, "name": "Selected design"}))
        quote = created(post("sales/quotes", {"customer_id": buyer}))
        line = created(post(f"sales/quotes/{quote}/lines", {
            "product_id": product, "description": "Proofed line", "quantity": "1", "unit_price": "10",
        }))
        upload = client.post("/api/mfg/files", headers=admin, data={"category_id": "13"}, files=[
            ("files", ("proof-" + suffix + ".png", PNG + suffix.encode(), "image/png")),
        ])
        assert upload.status_code == 201, upload.text
        version = upload.json()["items"][0]["latest"]["id"]
        body = {"artwork_version_id": version, "preview_version_id": version, "design_id": design}
        assert post(f"sales/quote-lines/{line}/proofs", body, restricted).status_code == 404
        first = created(post(f"sales/quote-lines/{line}/proofs", body))
        decision = {"decision": "approved"}
        first_route = f"sales/portal/proofs/{first}"
        assert get(first_route + "/preview", other).status_code == 404
        assert get(first_route + "/preview", restricted).status_code == 403
        assert get("sales/portal/proofs", other).json() == {"proofs": []}
        assert post(first_route + "/decision", decision, other).status_code == 404
        allowed = get(first_route + "/preview", customer)
        assert allowed.status_code == 200 and allowed.content == PNG + suffix.encode()
        assert allowed.headers["cache-control"] == "private, no-store"

        assert post(first_route + "/decision", decision, customer).status_code == 200
        next_design = created(post("configurator/designs", {
            "config_id": config, "customer_id": buyer, "name": "Selected design revision two", "prior_design_id": design,
        }))
        assert post(f"sales/quotes/{quote}/accept", {}).status_code == 409
        assert post(first_route + "/decision", decision, customer).status_code == 409
        assert post(f"sales/quote-lines/{line}/proofs", body).status_code == 409
        second = created(post(f"sales/quote-lines/{line}/proofs", {**body, "design_id": next_design}))
        assert post(first_route + "/decision", decision, customer).status_code == 409
        assert post(f"sales/quotes/{quote}/accept", {}).status_code == 409
        second_route = f"sales/portal/proofs/{second}/decision"
        assert post(second_route, decision, customer).status_code == 200
        assert post(second_route, decision, customer).status_code == 200
        result = post(f"sales/quotes/{quote}/accept", {})
        assert result.status_code == 200, result.text
        assert post(f"sales/quotes/{quote}/accept", {}).json() == result.json()
        order = result.json()["id"]
        assert get(f"sales/portal/orders/{order}", other).status_code == 404
        assert get(f"sales/portal/orders/{order}", customer).json()["lines"][0]["proof_revision_id"] == second
        assert get("sales/portal/orders", other).json() == {"orders": []}
        other_design = created(post("configurator/designs", {
            "config_id": config, "customer_id": other_buyer, "name": "Other buyer design",
        }))
        other_quote = created(post("sales/quotes", {"customer_id": other_buyer}))
        other_line = created(post(f"sales/quotes/{other_quote}/lines", {
            "product_id": product, "description": "Other proof line", "quantity": "1", "unit_price": "10",
        }))
        assert post(f"sales/quote-lines/{other_line}/proofs", {**body, "design_id": other_design}).status_code == 409
        order_line = get(f"sales/orders/{order}").json()["lines"][0]
        work = {"origin": "sales_order", "product_id": product, "sales_order_line_id": order_line["id"], "quantity": "1"}
        assert post("production/orders", work).status_code == 409
        assert post(f"products/{product}/releases/manufacturing", {}).status_code == 409

        # Supply a ready product revision fixture, then use the normal guarded staff release.
        revision_id = get(f"products/{product}").json()["revisions"][0]["id"]
        with SessionLocal() as db:
            revision = db.get(MfgProductRevision, UUID(revision_id))
            revision.status = "approved"
            for milestone in PRODUCTION_MILESTONES:
                db.add(MfgRevisionRequirement(
                    revision_id=revision.id, scope_key="product", section_code=milestone,
                    item_code=milestone, title=milestone, milestone=milestone,
                    required=True, needs_approval=False, status="complete",
                ))
            db.commit()
        release = post(f"products/{product}/releases/manufacturing", {})
        assert release.status_code == 200, release.text
        bind = f"sales/order-lines/{order_line['id']}/manufacturing-release"
        payload = {"product_release_id": release.json()["id"]}
        assert post(bind, payload, restricted).status_code == 404
        assert post(bind, payload).status_code == 200

        route = created(post("equipment/routes", {"product_id": product, "name": "Proof route"}))
        created(post(f"equipment/routes/{route}/operations", {"name": "Fixture operation"}))
        created(post(f"equipment/routes/{route}/operations", {"name": "Second fixture operation"}))
        approved_route = post(f"equipment/routes/{route}/approve", {})
        assert approved_route.status_code == 200, approved_route.text
        work["route_revision_id"] = approved_route.json()["id"]
        work_id = created(post("production/orders", work))
        assert created(post("production/orders", work)) == work_id
        work_path = f"production/orders/{work_id}"
        for state in ("awaiting_approval", "ready", "in_progress"):
            response = post(work_path + "/status", {"status": state})
            assert response.status_code == 200, response.text
        assert post(work_path + "/status", {"status": "awaiting_inspection"}).status_code == 409
        operations = get(work_path + "/operations").json()["operations"]
        assert post(f"production/operations/{operations[0]['id']}", {"status": "in_progress"}).status_code == 409
        center = created(post("production/centers", {"code": "CELL-" + suffix, "name": "Disposable work center"}))
        employee = _auth(_login(client, *_grant("staff", "mfg_production")))
        employee_id = client.get("/api/auth/me", headers=employee).json()["id"]
        window = {
            "work_center_id": center, "employee_id": employee_id,
            "start": "2030-01-02T09:00:00Z", "end": "2030-01-02T10:00:00Z",
        }
        first_slot = f"/api/mfg/production/operations/{operations[0]['id']}/schedule"
        second_slot = f"/api/mfg/production/operations/{operations[1]['id']}/schedule"
        assert client.put(first_slot, headers=employee, json=window).status_code == 404
        assert client.put(first_slot, headers=admin, json=window).status_code == 200
        assert client.put(second_slot, headers=admin, json=window).status_code == 409
        later = {**window, "start": "2030-01-02T10:00:00Z", "end": "2030-01-02T11:00:00Z"}
        assert client.put(second_slot, headers=admin, json=later).status_code == 200
        assert post(f"production/operations/{operations[1]['id']}", {"status": "in_progress"}, employee).status_code == 409

        fabric = created(post("inventory/items", {"code": "FAB-" + suffix, "name": "Fabric", "item_class": "fabric", "stock_unit": "ea"}))
        reserve = {"item_id": fabric, "quantity": "1"}
        assert post(work_path + "/reserve", reserve).status_code == 409
        created(post("inventory/transactions", {
            **reserve, "txn_type": "opening_balance", "unit": "ea", "idempotency_key": "proof-fabric-" + suffix,
        }))
        for _ in range(2):
            held = post(work_path + "/reserve", reserve)
            assert held.status_code == 200 and held.json()["reserved"] == "1.000000"
        issued = post(work_path + "/issue", reserve)
        assert issued.status_code == 200 and issued.json()["on_hand"] == "0.000000"
        for operation in operations:
            for state in ("in_progress", "complete"):
                response = post(
                    f"production/operations/{operation['id']}", {"status": state, "completed_qty": "1"}, employee
                )
                assert response.status_code == 200, response.text
        assert post(work_path + "/status", {"status": "awaiting_inspection"}).status_code == 200
        created(post(work_path + "/inspect", {"result": "fail", "quantity": "1"}))
        assert post(work_path + "/status", {"status": "completed"}).status_code == 409
        created(post(work_path + "/inspect", {"result": "pass"}))
        assert post(work_path + "/status", {"status": "completed"}).status_code == 200

        fulfillment = {
            "sales_order_id": order, "sales_order_line_id": order_line["id"], "quantity": "1",
            "method": "pickup", "idempotency_key": "proof-pickup-" + suffix,
        }
        assert post("fulfillment", fulfillment).status_code == 409
        finished = created(post("inventory/items", {
            "code": "GOODS-" + suffix, "name": "Finished proof product", "item_class": "finished", "stock_unit": "ea",
        }))
        output = {"item_id": finished, "quantity": "1"}
        first_output = post(work_path + "/output", output)
        assert first_output.status_code == 200 and first_output.json()["on_hand"] == "1.000000"
        assert post(work_path + "/output", output).json()["duplicate"] is True
        fulfillment_id = created(post("fulfillment", fulfillment))
        assert created(post("fulfillment", fulfillment)) == fulfillment_id
        for _ in range(2):
            assert post(f"fulfillment/{fulfillment_id}/pickup", {}).status_code == 200
        assert get(f"inventory/items/{finished}").json()["on_hand"] == "0.000000"
    finally:
        with SessionLocal() as db:
            db.get(MfgSalesSettings, 1).portal_enabled = bool(enabled)
            db.commit()
