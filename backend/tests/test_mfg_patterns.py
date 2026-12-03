"""Pattern library. No shop listing is published and no measurement is invented."""

from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from tests.test_mfg_dropbox import _auth, _grant, _login
from tests.test_mfg_products import _customer_token


def _item(payload, code):
    for section in payload["sections"]:
        for row in section["items"]:
            if row["code"] == code:
                return row
    raise AssertionError(code)


def test_pattern_library_revisions_and_checklist(client: TestClient):
    denied = client.get("/api/mfg/patterns", headers=_auth(_customer_token()))
    assert denied.status_code == 404

    email, password = _grant("staff", "mfg_admin")
    headers = _auth(_login(client, email, password))
    suffix = uuid4().hex[:8]
    category = client.post(
        "/api/mfg/products/categories",
        headers=headers,
        json={"code": f"PC{suffix[:6]}", "name": f"Pattern category {suffix}", "sort_order": 80, "template_code": "product"},
    )
    assert category.status_code == 201, category.text
    category_id = category.json()["id"]
    first = client.post(
        "/api/mfg/products",
        headers=headers,
        json={"category_id": category_id, "code": f"PAT-{suffix[:6]}", "name": f"Pattern product {suffix}", "product_type": "manufactured", "fulfillment_type": "made_to_order"},
    )
    assert first.status_code == 201, first.text
    second = client.post(
        "/api/mfg/products",
        headers=headers,
        json={"category_id": category_id, "code": f"PATB-{suffix[:5]}", "name": f"Second product {suffix}", "product_type": "manufactured", "fulfillment_type": "made_to_order"},
    )
    assert second.status_code == 201, second.text
    product_id = first.json()["id"]
    assert client.patch(f"/api/mfg/products/{product_id}", headers=headers, json={"enabled_subjects": ["pattern"]}).status_code == 200
    before = client.get(f"/api/mfg/products/{product_id}/development", headers=headers).json()
    assert _item(before, "pat_master")["status"] == "not_started"
    assert before["pattern_summary"]["pattern_pieces"]["value"] == 0

    created = client.post(
        "/api/mfg/patterns",
        headers=headers,
        json={"code": f"PTRN-{suffix[:6]}", "name": f"Shared pattern {suffix}", "pattern_type": "reusable"},
    )
    assert created.status_code == 201, created.text
    pattern_id = created.json()["id"]
    piece = client.post(
        f"/api/mfg/patterns/{pattern_id}/pieces",
        headers=headers,
        json={"piece_code": "FRONT", "name": "Front"},
    )
    assert piece.status_code == 201, piece.text
    assert piece.json()["seam_allowance"] is None
    detail = client.get(f"/api/mfg/patterns/{pattern_id}", headers=headers).json()
    stored = detail["pieces"][0]
    assert stored["seam_allowance"]["state"] == "not_configured"
    assert stored["cut_quantity"]["state"] == "not_configured"
    assert stored["material_ref"]["state"] == "not_configured"

    for target in (product_id, second.json()["id"]):
        linked = client.post(f"/api/mfg/patterns/{pattern_id}/products", headers=headers, json={"product_id": target})
        assert linked.status_code == 201, linked.text
    listed = client.get(f"/api/mfg/patterns?product_id={product_id}", headers=headers).json()["patterns"]
    assert [row["id"] for row in listed] == [pattern_id]
    other = client.get(f"/api/mfg/patterns?product_id={second.json()['id']}", headers=headers).json()["patterns"]
    assert other[0]["id"] == pattern_id

    progressed = client.get(f"/api/mfg/products/{product_id}/development", headers=headers).json()
    assert _item(progressed, "pat_master")["status"] == "in_progress"

    svg = b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script><text>cut</text></svg>"
    stored_file = client.post(
        "/api/mfg/files",
        headers=headers,
        data={"category_id": "3", "description": "pattern", "tags": ""},
        files=[("files", (f"piece-{suffix}.svg", svg, "image/svg+xml"))],
    )
    assert stored_file.status_code == 201, stored_file.text
    version_id = stored_file.json()["items"][0]["latest"]["id"]
    file_id = stored_file.json()["items"][0]["id"]
    attached = client.post(
        f"/api/mfg/patterns/{pattern_id}/files",
        headers=headers,
        json={"file_version_id": version_id, "role": "svg"},
    )
    assert attached.status_code == 201, attached.text
    assert attached.json()["approved"] is False
    assert attached.json()["suggested_folder"] == "04 - Patterns/Master Patterns"
    still_draft = client.get(f"/api/mfg/patterns/{pattern_id}", headers=headers).json()
    assert still_draft["status"] == "draft"
    preview = client.get(f"/api/mfg/patterns/files/{version_id}/preview", headers=headers)
    assert preview.status_code == 200
    assert b"<script" not in preview.content.lower()
    assert b"<svg" in preview.content.lower()

    other_file = client.post(
        "/api/mfg/files",
        headers=headers,
        data={"category_id": "3", "description": "export", "tags": ""},
        files=[("files", (f"export-{suffix}.svg", b"<svg xmlns='http://www.w3.org/2000/svg'></svg>", "image/svg+xml"))],
    )
    derived_id = other_file.json()["items"][0]["latest"]["id"]
    relation = client.post(
        "/api/mfg/patterns/relations",
        headers=headers,
        json={"source_version_id": version_id, "derived_version_id": derived_id, "kind": "exported_from"},
    )
    assert relation.status_code == 201, relation.text
    assert relation.json()["needs_review"] is False
    revised = client.post(
        f"/api/mfg/files/{file_id}/versions",
        headers=headers,
        files=[("file", (f"piece-{suffix}.svg", b"<svg xmlns='http://www.w3.org/2000/svg'><text>v2</text></svg>", "image/svg+xml"))],
    )
    assert revised.status_code == 201, revised.text
    used = client.get(f"/api/mfg/patterns/files/{version_id}/where-used", headers=headers).json()
    assert used["relations"][0]["needs_review"] is True
    assert used["patterns"][0]["code"].startswith("PTRN-")

    revision_id = still_draft["revisions"][0]["id"]
    approved = client.post(
        f"/api/mfg/patterns/{pattern_id}/revisions/{revision_id}",
        headers=headers,
        json={"status": "approved"},
    )
    assert approved.status_code == 200, approved.text
    changed = client.patch(
        f"/api/mfg/patterns/{pattern_id}/pieces/{piece.json()['id']}",
        headers=headers,
        json={"name": "Changed front"},
    )
    assert changed.status_code == 409
    draft = client.post(f"/api/mfg/patterns/{pattern_id}/drafts", headers=headers)
    assert draft.status_code == 201, draft.text
    copied = client.get(f"/api/mfg/patterns/{pattern_id}", headers=headers).json()
    original = next(item for item in copied["pieces"] if item["revision_id"] == revision_id)
    assert original["name"] == "Front"
    assert original["approval_status"] == "approved"
    working = next(item for item in copied["pieces"] if item["revision_id"] != revision_id)
    renamed = client.patch(
        f"/api/mfg/patterns/{pattern_id}/pieces/{working['id']}",
        headers=headers,
        json={"name": "Front draft"},
    )
    assert renamed.status_code == 200, renamed.text
    again = client.get(f"/api/mfg/patterns/{pattern_id}", headers=headers).json()
    assert next(item for item in again["pieces"] if item["revision_id"] == revision_id)["name"] == "Front"

    ready = client.get(f"/api/mfg/products/{product_id}/development", headers=headers).json()
    assert _item(ready, "pat_master")["status"] == "complete"
    assert _item(ready, "pat_approval")["status"] == "awaiting_review"
    assert ready["pattern_summary"]["pattern_pieces"]["value"] == 2
    assert ready["metrics"]["pattern_pieces"]["state"] == "value"

    dxf = b"0\nSECTION\n2\nENTITIES\n0\nLINE\n10\n0\n20\n0\n11\n10\n21\n5\n0\nENDSEC\n0\nEOF\n"
    dxf_file = client.post(
        "/api/mfg/files",
        headers=headers,
        data={"category_id": "2", "description": "dxf", "tags": ""},
        files=[("files", (f"piece-{suffix}.dxf", dxf, "application/dxf"))],
    )
    assert dxf_file.status_code == 201, dxf_file.text
    geometry = client.get(f"/api/mfg/patterns/files/{dxf_file.json()['items'][0]['latest']['id']}/preview", headers=headers)
    assert geometry.status_code == 200, geometry.text
    assert geometry.json()["supported"] is True
    assert geometry.json()["entities"] >= 1
