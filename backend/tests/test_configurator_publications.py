"""Configurator zone generalization and draft/published revisions."""

from uuid import uuid4

from tests.test_mfg_dropbox import _auth, _grant, _login
from tests.test_mfg_model_revisions import make_test_glb


def test_custom_family_zones_and_publication_gate(client):
    headers = _auth(_login(client, *_grant("staff", "mfg_admin")))
    suffix = uuid4().hex[:8]

    def post(path, body):
        return client.post("/api/mfg/" + path, headers=headers, json=body)

    def created(response):
        assert response.status_code == 201, response.text
        return response.json()["id"]

    cat = client.get("/api/mfg/products/categories", headers=headers).json()[0]["id"]
    product = created(post("products", {
        "category_id": cat, "name": "Bag test " + suffix, "code": "BAG-" + suffix,
        "product_type": "manufactured", "fulfillment_type": "made_to_order",
    }))
    config_id = created(post("configurator", {"product_id": product, "mode": "full_3d", "base_price": "25.00"}))
    glb = make_test_glb(["Front", "Side"], "bag" + suffix)
    file_resp = client.post("/api/mfg/files", headers=headers, data={"category_id": "16"}, files=[
        ("files", (f"BAG-{suffix}.glb", glb, "model/gltf-binary"))
    ])
    version_id = file_resp.json()["items"][0]["latest"]["id"]
    model_body = {
        "file_version_id": version_id,
        "family": "equipment_cover",
        "zones": {"front": "Front", "side": "Side"},
        "required_zones": ["front", "side"],
        "test": True,
    }
    created(post(f"configurator/{config_id}/model-revisions", model_body))
    created(post(f"configurator/{config_id}/panels", {"name": "Front panel", "material_slot": "Front", "zone_code": "front"}))
    blocked = client.post(f"/api/mfg/configurator/{config_id}/publish", headers=headers, json={"storefront_visible": True})
    assert blocked.status_code == 409
    staff_pub = client.post(f"/api/mfg/configurator/{config_id}/publish", headers=headers, json={"storefront_visible": False})
    assert staff_pub.status_code == 201, staff_pub.text
    assert staff_pub.json()["published"] is True
    assert client.get(f"/api/store/configurator/products/{product}").status_code == 404
    pubs = client.get(f"/api/mfg/configurator/{config_id}/publications", headers=headers).json()["publications"]
    assert len(pubs) == 1
    pub_id = pubs[0]["id"]
    archive = client.post(f"/api/mfg/configurator/publications/{pub_id}/archive", headers=headers)
    assert archive.status_code == 200