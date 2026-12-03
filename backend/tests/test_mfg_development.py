"""Product development dashboard. The database is disposable and no shop listing is published."""

from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.models import Category, Product, ProductVariant
from tests.test_mfg_dropbox import PNG, _auth, _grant, _login
from tests.test_mfg_products import _customer_token


def _item(payload, code):
    for section in payload["sections"]:
        for row in section["items"]:
            if row["code"] == code:
                return row
    raise AssertionError(code)


def _set(client, headers, product_id, requirement_id, status, **extra):
    body = {"status": status, **extra}
    response = client.patch(f"/api/mfg/products/{product_id}/requirements/{requirement_id}", headers=headers, json=body)
    assert response.status_code == 200, response.text
    return response


def test_product_development_dashboard(client: TestClient):
    denied = client.get("/api/mfg/products/dashboard", headers=_auth(_customer_token()))
    assert denied.status_code == 404

    email, password = _grant("staff", "mfg_admin")
    headers = _auth(_login(client, email, password))
    me = client.get("/api/mfg/me", headers=headers)
    assert me.status_code == 200, me.text
    user_id = me.json()["id"]

    categories = client.get("/api/mfg/products/categories", headers=headers)
    assert categories.status_code == 200, categories.text
    category_id = categories.json()[0]["id"]
    suffix = uuid4().hex[:8]
    created = client.post(
        "/api/mfg/products",
        headers=headers,
        json={"category_id": category_id, "code": f"BAG-{suffix[:6]}", "name": f"Alpha Gear Bag {suffix}", "product_type": "manufactured", "fulfillment_type": "made_to_order"},
    )
    assert created.status_code == 201, created.text
    product_id = created.json()["id"]
    assert created.json()["published_to_store"] is False

    product_path = f"/api/mfg/products/{product_id}"
    empty = client.get(product_path + "/development", headers=headers).json()
    assert empty["sections"] == []
    enabled = ["specification", "clo3d", "pattern", "lightburn", "material", "artwork", "instruction", "quality", "photograph", "variant", "other"]
    assert client.patch(product_path, headers=headers, json={"enabled_subjects": enabled}).status_code == 200

    dev = client.get(product_path + "/development", headers=headers)
    assert dev.status_code == 200, dev.text
    body = dev.json()
    assert body["progress"] == 0
    assert body["lifecycle_stage"] == "concept"
    assert body["manufacturing_ready"] is False
    assert body["metrics"]["variants"]["value"] == 0
    assert body["metrics"]["linked_files"]["value"] == 0
    assert body["metrics"]["pattern_pieces"]["state"] == "value"
    assert body["metrics"]["pattern_pieces"]["value"] == 0
    assert body["metrics"]["estimated_labor"]["state"] == "not_configured"
    assert body["metrics"]["estimated_labor"]["value"] is None
    assert body["metrics"]["manufacturing_cost"]["state"] == "not_configured"
    assert body["metrics"]["inventory"]["state"] == "not_configured"
    assert body["metrics"]["retail_price"]["state"] == "not_configured"
    assert body["photograph"]["file_id"] is None
    assert "76.50" not in str(body["metrics"])

    optional = _item(body, "store_configurator")
    _set(client, headers, product_id, optional["id"], "complete")
    after_optional = client.get(f"/api/mfg/products/{product_id}/development", headers=headers).json()
    assert after_optional["progress"] == 0
    assert after_optional["optional_progress"] == 100

    before_remaining = after_optional["remaining"]
    section = client.post(f"/api/mfg/products/{product_id}/sections/artwork/not-applicable", headers=headers)
    assert section.status_code == 200, section.text
    after_na = client.get(f"/api/mfg/products/{product_id}/development", headers=headers).json()
    assert after_na["remaining"] < before_remaining
    assert _item(after_na, "art_artwork")["status"] == "not_applicable"
    assert "embroidery" not in {section["code"] for section in after_na["sections"]}
    assert {item["code"] for section in after_na["sections"] if section["code"] == "lightburn" for item in section["items"]} == {"pat_cutting", "pat_test_cut"}
    assert after_na["progress"] != 100

    description = _item(after_na, "spec_description")
    _set(client, headers, product_id, description["id"], "complete")
    moved = client.get(f"/api/mfg/products/{product_id}/development", headers=headers).json()
    assert moved["progress"] > 0
    approval = _item(moved, "clo_approval")
    rejected = client.patch(
        f"/api/mfg/products/{product_id}/requirements/{approval['id']}",
        headers=headers,
        json={"status": "complete"},
    )
    assert rejected.status_code == 409

    dependency_error = client.post(product_path + f"/requirements/{approval['id']}/approve", headers=headers)
    assert dependency_error.status_code == 409
    assert "Master design project" in dependency_error.json()["detail"]

    uploaded = client.post(
        "/api/mfg/files",
        headers=headers,
        data={"category_id": "13", "description": "project", "tags": ""},
        files=[("files", ("project.png", PNG, "image/png"))],
    )
    assert uploaded.status_code == 201, uploaded.text
    file_id = uploaded.json()["items"][0]["id"]
    attached = client.post(f"/api/mfg/products/{product_id}/files/attach", headers=headers, json={"file_id": file_id, "role": "clo3d"})
    assert attached.status_code == 201, attached.text
    linked = client.post(
        f"/api/mfg/products/{product_id}/requirements/{approval['id']}/files",
        headers=headers,
        json={"file_id": file_id},
    )
    assert linked.status_code == 201, linked.text
    evidenced = client.get(f"/api/mfg/products/{product_id}/development", headers=headers).json()
    assert _item(evidenced, "clo_master")["status"] == "complete"
    assert _item(evidenced, "clo_approval")["status"] == "awaiting_review"
    approved = client.post(f"/api/mfg/products/{product_id}/requirements/{approval['id']}/approve", headers=headers)
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"

    again = client.post(f"/api/mfg/products/{product_id}/checklist/apply", headers=headers)
    assert again.status_code == 200, again.text
    preserved = client.get(f"/api/mfg/products/{product_id}/development", headers=headers).json()
    assert _item(preserved, "spec_description")["status"] == "complete"
    assert client.patch(product_path, headers=headers, json={"enabled_subjects": ["lightburn"]}).status_code == 200
    scoped = client.get(product_path + "/development", headers=headers).json()
    assert [section["code"] for section in scoped["sections"]] == ["lightburn"]
    assert client.patch(product_path, headers=headers, json={"enabled_subjects": enabled}).status_code == 200
    again_visible = client.get(product_path + "/development", headers=headers).json()
    assert _item(again_visible, "clo_approval")["status"] == "approved"

    custom = client.post(
        f"/api/mfg/products/{product_id}/requirements",
        headers=headers,
        json={"item_code": "owner_note", "title": "Owner note", "required": True, "milestone": "design"},
    )
    assert custom.status_code == 201, custom.text
    variant = client.post(
        f"/api/mfg/products/{product_id}/variants",
        headers=headers,
        json={"sku": f"BAG-{suffix[:6]}-N", "description": "Navy", "option_value_ids": []},
    )
    assert variant.status_code == 201, variant.text
    variant_id = variant.json()["id"]
    variant_requirement = client.post(
        f"/api/mfg/products/{product_id}/requirements",
        headers=headers,
        json={"item_code": "navy_label", "title": "Navy label", "variant_id": variant_id, "required": True, "milestone": "packaging"},
    )
    assert variant_requirement.status_code == 201, variant_requirement.text
    with_custom = client.get(f"/api/mfg/products/{product_id}/development", headers=headers).json()
    assert _item(with_custom, "owner_note")["status"] == "not_started"
    assert _item(with_custom, "navy_label")["variant_id"] == variant_id

    stage = client.post(f"/api/mfg/products/{product_id}/lifecycle", headers=headers, json={"stage": "design", "notes": "Design started"})
    assert stage.status_code == 200, stage.text
    early = client.post(f"/api/mfg/products/{product_id}/lifecycle", headers=headers, json={"stage": "approved_for_production"})
    assert early.status_code == 409

    current = client.get(f"/api/mfg/products/{product_id}/development", headers=headers).json()
    keep = {"spec_description", "pat_master", "mat_fabric", "pro_manufactured", "ins_cutting"}
    production = {"design", "pattern", "material", "prototype", "manufacturing"}
    for section_row in current["sections"]:
        for item in section_row["items"]:
            if item["code"] in keep:
                if item["status"] != "complete":
                    _set(client, headers, product_id, item["id"], "complete")
            elif item["milestone"] in production and item["required"] and item["status"] != "not_applicable":
                _set(client, headers, product_id, item["id"], "not_applicable")
    blocked = _item(current, "store_shipping")
    _set(client, headers, product_id, blocked["id"], "blocked", blocker="Shipping copy is missing")
    _set(client, headers, product_id, _item(current, "store_photos")["id"], "not_started", responsible_user_id=user_id)

    too_soon = client.post(f"/api/mfg/products/{product_id}/releases/manufacturing", headers=headers, json={"notes": "Too soon"})
    assert too_soon.status_code == 409
    revision_id = created.json()["revisions"][0]["id"]
    version_id = uploaded.json()["items"][0]["latest"]["id"]
    for status in ("in_review", "approved"):
        changed = client.post(f"/api/mfg/file-versions/{version_id}/status", headers=headers, json={"status": status})
        assert changed.status_code == 200, changed.text
    approved_revision = client.post(f"/api/mfg/products/{product_id}/revisions/{revision_id}/approve", headers=headers)
    assert approved_revision.status_code == 200, approved_revision.text
    released = client.post(f"/api/mfg/products/{product_id}/releases/manufacturing", headers=headers, json={"notes": "Released"})
    assert released.status_code == 200, released.text
    ready = client.get(f"/api/mfg/products/{product_id}/development", headers=headers).json()
    assert ready["manufacturing_ready"] is True
    assert ready["store_ready"] is False
    assert ready["progress"] != 100
    pinned = client.get(f"/api/mfg/products/{product_id}/revisions/{revision_id}/requirements", headers=headers)
    assert pinned.status_code == 200, pinned.text
    pinned_cutting = next(row for row in pinned.json() if row["item_code"] == "ins_cutting")
    assert pinned_cutting["status"] == "complete"

    _set(client, headers, product_id, _item(ready, "ins_cutting")["id"], "in_progress")
    working = client.get(f"/api/mfg/products/{product_id}/development", headers=headers).json()
    assert working["working_revision"] == 2
    assert working["approved_revision"] == 1
    assert working["manufacturing_ready"] is True
    assert _item(working, "ins_cutting")["status"] == "in_progress"
    still = client.get(f"/api/mfg/products/{product_id}/revisions/{revision_id}/requirements", headers=headers).json()
    assert next(row for row in still if row["item_code"] == "ins_cutting")["status"] == "complete"
    sale = client.post(f"/api/mfg/products/{product_id}/lifecycle", headers=headers, json={"stage": "ready_for_sale"})
    assert sale.status_code == 409
    production_stage = client.post(
        f"/api/mfg/products/{product_id}/lifecycle",
        headers=headers,
        json={"stage": "approved_for_production", "notes": "Released to the bench"},
    )
    assert production_stage.status_code == 200, production_stage.text

    task = client.post(
        f"/api/mfg/products/{product_id}/tasks",
        headers=headers,
        json={"title": "Confirm binding", "priority": "high", "assigned_user_id": user_id},
    )
    assert task.status_code == 201, task.text
    task_file = client.post(
        f"/api/mfg/products/{product_id}/tasks/{task.json()['id']}/files",
        headers=headers,
        json={"file_id": file_id},
    )
    assert task_file.status_code == 201, task_file.text

    second = client.post(
        "/api/mfg/products",
        headers=headers,
        json={"category_id": category_id, "code": f"ZEB-{suffix[:6]}", "name": f"Zebra Marker {suffix}", "product_type": "prototype", "fulfillment_type": "quote_required"},
    )
    assert second.status_code == 201, second.text
    named = client.get("/api/mfg/products/dashboard?sort=name", headers=headers)
    assert named.status_code == 200, named.text
    names = [row["name"] for row in named.json()["products"]]
    assert names.index(f"Alpha Gear Bag {suffix}") < names.index(f"Zebra Marker {suffix}")
    blocked_list = client.get("/api/mfg/products/dashboard?blocked=true", headers=headers).json()["products"]
    assert any(row["id"] == product_id for row in blocked_list)
    assigned = client.get(f"/api/mfg/products/dashboard?assigned_user_id={user_id}", headers=headers).json()["products"]
    assert any(row["id"] == product_id for row in assigned)
    assert named.json()["counts"]["approved_for_production"] >= 1

    template = client.post(
        "/api/mfg/products/checklist-templates",
        headers=headers,
        json={
            "code": f"bags{suffix[:6]}",
            "name": "Bags only",
            "scope": "category",
            "category_id": category_id,
            "sections": [
                {
                    "code": "specifications",
                    "name": "Product specifications",
                    "milestone": "design",
                    "items": [{"code": "bag_description", "title": "Bag description", "required": True}],
                }
            ],
        },
    )
    assert template.status_code == 201, template.text
    narrow = client.post(
        "/api/mfg/products",
        headers=headers,
        json={"category_id": category_id, "code": f"PCH-{suffix[:6]}", "name": f"Simple Pouch {suffix}", "product_type": "manufactured", "fulfillment_type": "stocked"},
    )
    assert narrow.status_code == 201, narrow.text
    narrow_path = f"/api/mfg/products/{narrow.json()['id']}"
    assert client.patch(narrow_path, headers=headers, json={"enabled_subjects": ["specification"]}).status_code == 200
    narrow_dev = client.get(f"/api/mfg/products/{narrow.json()['id']}/development", headers=headers).json()
    assert [item["code"] for section_row in narrow_dev["sections"] for item in section_row["items"]] == ["bag_description"]
    assert narrow_dev["progress"] == 0
    release_narrow = client.post(f"/api/mfg/products/{narrow.json()['id']}/releases/manufacturing", headers=headers, json={})
    assert release_narrow.status_code == 409
    requirement = _item(narrow_dev, "bag_description")
    _set(client, headers, narrow.json()["id"], requirement["id"], "complete")
    narrow_revision = narrow.json()["revisions"][0]["id"]
    approved_narrow = client.post(narrow_path + f"/revisions/{narrow_revision}/approve", headers=headers)
    assert approved_narrow.status_code == 200, approved_narrow.text
    released_narrow = client.post(narrow_path + "/releases/manufacturing", headers=headers, json={})
    assert released_narrow.status_code == 200, released_narrow.text

    db = SessionLocal()
    try:
        shop_category = Category(slug=f"dev-{uuid4().hex[:8]}", name="Development shop")
        db.add(shop_category)
        db.flush()
        shop = Product(
            slug=f"bag-{uuid4().hex[:8]}",
            category_id=shop_category.id,
            sku="SHOP-BAG",
            name="Shop bag",
            pricing_model="variants",
            base_price=Decimal("24.50"),
        )
        db.add(shop)
        db.flush()
        db.add(ProductVariant(product_id=shop.id, variant_slug="navy", label="Navy", price=Decimal("24.50"), inventory=7))
        db.commit()
        shop_id = shop.id
        inventory = 7
    finally:
        db.close()
    link = client.post(f"/api/mfg/products/{product_id}/retail", headers=headers, json={"retail_product_id": shop_id})
    assert link.status_code == 201, link.text
    priced = client.get(f"/api/mfg/products/{product_id}/development", headers=headers).json()
    assert priced["metrics"]["retail_price"]["value"][0]["base_price"] == "24.50"
    assert priced["metrics"]["inventory"]["state"] == "not_configured"
    plan = client.get("/api/mfg/products/folders/plan", headers=headers)
    assert plan.status_code == 200, plan.text
    planned = [row for row in plan.json()["folders"] if row["id"] == product_id][0]
    assert planned["proposed_path"].startswith("/Apps/Hoodoo/02 - Products/")
    assert planned["linked"] is False
    preview = client.get("/api/mfg/products/checklist-assignments", headers=headers)
    assert preview.status_code == 200, preview.text
    assignment = [row for row in preview.json()["assignments"] if row["id"] == product_id][0]
    assert assignment["processes"] == ["general"]
    applied = client.post("/api/mfg/products/checklist-assignments", headers=headers, json={"product_ids": [product_id]})
    assert applied.status_code == 200, applied.text
    waived = client.get(f"/api/mfg/products/{product_id}/development", headers=headers).json()
    assert _item(waived, "clo_materials")["status"] == "not_applicable"
    assert _item(waived, "spec_technical")["status"] != "complete"
    board = client.get("/api/mfg/products/dashboard", headers=headers)
    assert board.status_code == 200
    assert "missing_dropbox" in board.json()["counts"]
    assert board.json()["counts"]["total"] >= 1
    db = SessionLocal()
    try:
        assert db.get(ProductVariant, db.query(ProductVariant).filter_by(product_id=shop_id).one().id).inventory == inventory
        assert db.get(Product, shop_id).base_price == Decimal("24.50")
    finally:
        db.close()
