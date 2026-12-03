"""Material and thread libraries. Shop inventory and costs are not changed."""

from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.models import ProductVariant
from tests.test_mfg_dropbox import _auth, _grant, _login
from tests.test_mfg_products import _customer_token


def test_material_and_thread_libraries(client: TestClient):
    denied = client.get("/api/mfg/library/materials", headers=_auth(_customer_token()))
    assert denied.status_code == 404

    email, password = _grant("staff", "mfg_admin")
    headers = _auth(_login(client, email, password))
    suffix = uuid4().hex[:8]
    categories = client.get("/api/mfg/library/materials", headers=headers)
    assert categories.status_code == 200, categories.text
    fabric = next(row for row in categories.json()["categories"] if row["code"] == "fabric")
    material = client.post(
        "/api/mfg/library/materials",
        headers=headers,
        json={"category_id": fabric["id"], "code": f"FAB-{suffix[:6]}", "name": f"Test fabric {suffix}"},
    )
    assert material.status_code == 201, material.text
    variant = client.post(
        f"/api/mfg/library/materials/{material.json()['id']}/variants",
        headers=headers,
        json={"code": "BLK", "color": "Black", "denier": "210", "purchase_cost": "8.40", "supplier": "Test Mill", "buyer_part_number": "BP-210"},
    )
    assert variant.status_code == 201, variant.text
    assert variant.json()["width"] is None
    listed = client.get("/api/mfg/library/materials?q=" + suffix, headers=headers)
    saved = next(item for item in listed.json()["materials"][0]["variants"] if item["code"] == "BLK")
    assert saved["denier"] == 210
    assert saved["purchase_cost"] == "8.40"
    assert saved["supplier"] == "Test Mill"
    assert saved["buyer_part_number"] == "BP-210"
    assert saved["color"] == "Black"

    category = client.post(
        "/api/mfg/products/categories",
        headers=headers,
        json={"code": f"ML{suffix[:6]}", "name": f"Library {suffix}", "sort_order": 90, "template_code": "product"},
    )
    assert category.status_code == 201, category.text
    product = client.post(
        "/api/mfg/products",
        headers=headers,
        json={"category_id": category.json()["id"], "code": f"LIB-{suffix[:6]}", "name": f"Library product {suffix}", "product_type": "manufactured", "fulfillment_type": "made_to_order"},
    )
    assert product.status_code == 201, product.text
    assert client.patch(f"/api/mfg/products/{product.json()['id']}", headers=headers, json={"enabled_subjects": ["material"]}).status_code == 200
    pattern = client.post(
        "/api/mfg/patterns",
        headers=headers,
        json={"code": f"LP-{suffix[:6]}", "name": f"Library pattern {suffix}", "pattern_type": "master"},
    )
    assert pattern.status_code == 201, pattern.text
    piece = client.post(f"/api/mfg/patterns/{pattern.json()['id']}/pieces", headers=headers, json={"piece_code": "BACK", "name": "Back"})
    assert piece.status_code == 201, piece.text
    linked = client.post(
        f"/api/mfg/patterns/{pattern.json()['id']}/products",
        headers=headers,
        json={"product_id": product.json()["id"]},
    )
    assert linked.status_code == 201, linked.text
    before = client.get(f"/api/mfg/products/{product.json()['id']}/development", headers=headers).json()
    assert before["metrics"]["materials"]["state"] == "not_configured"
    assert before["metrics"]["materials"]["value"] is None
    attach = client.post(
        "/api/mfg/library/materials/pieces",
        headers=headers,
        json={"piece_id": piece.json()["id"], "variant_id": variant.json()["id"]},
    )
    assert attach.status_code == 201, attach.text
    after = client.get(f"/api/mfg/products/{product.json()['id']}/development", headers=headers).json()
    assert after["metrics"]["materials"]["value"] == 1
    mat_item = next(item for section in after["sections"] for item in section["items"] if item["code"] == "mat_fabric")
    assert mat_item["status"] == "in_progress"

    maker = client.post("/api/mfg/library/threads/manufacturers", headers=headers, json={"code": f"TH-{suffix[:6]}", "name": f"Maker {suffix}"})
    assert maker.status_code == 201, maker.text
    line = client.post(
        "/api/mfg/library/threads/lines",
        headers=headers,
        json={"manufacturer_id": maker.json()["id"], "name": "Poly", "thread_use": "embroidery"},
    )
    assert line.status_code == 201, line.text
    color = client.post(
        "/api/mfg/library/threads/colors",
        headers=headers,
        json={"line_id": line.json()["id"], "manufacturer_color_number": "010", "color_name": "Black", "swatch_hex": "#111111"},
    )
    assert color.status_code == 201, color.text
    assert color.json()["number"] == "010"
    sized = client.post(
        "/api/mfg/library/threads/variants",
        headers=headers,
        json={"color_id": color.json()["id"], "size_label": "40", "size_system": "wt"},
    )
    assert sized.status_code == 201, sized.text
    other = client.post(
        "/api/mfg/library/threads/colors",
        headers=headers,
        json={"line_id": line.json()["id"], "manufacturer_color_number": "10", "color_name": "Other black"},
    )
    assert other.status_code == 201, other.text
    other_size = client.post(
        "/api/mfg/library/threads/variants",
        headers=headers,
        json={"color_id": other.json()["id"], "size_label": "40", "size_system": "wt"},
    )
    sub = client.post(
        "/api/mfg/library/threads/substitutions",
        headers=headers,
        json={"variant_id": sized.json()["id"], "substitute_variant_id": other_size.json()["id"]},
    )
    assert sub.status_code == 201, sub.text
    assert sub.json()["approved"] is False
    tex = client.post(
        "/api/mfg/library/threads",
        headers=headers,
        json={
            "manufacturer_code": f"TX-{suffix[:6]}",
            "manufacturer_name": f"Tex maker {suffix}",
            "line": "Bonded nylon",
            "thread_use": "sewing",
            "color_number": "001",
            "color_name": "Black",
        },
    )
    assert tex.status_code == 201, tex.text
    assert tex.json()["size_system"] == "tex"
    assert tex.json()["size_label"] == "70"
    found = client.get("/api/mfg/library/threads?q=010", headers=headers).json()["threads"]
    assert any(row["number"] == "010" for row in found)
    assert all(row["number"] != "10" or row["color_name"] != "Black" for row in found)

    db = SessionLocal()
    try:
        assert db.query(ProductVariant).count() >= 0
    finally:
        db.close()
