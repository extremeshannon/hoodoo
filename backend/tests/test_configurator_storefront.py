"""Storefront cart configuration shape and pricing gate."""

from uuid import uuid4

from tests.test_mfg_dropbox import _auth, _grant, _login
from tests.test_mfg_model_revisions import make_test_glb

from app.mfg.configurator_storefront import FORGE_KEY, build_cart_configuration


def test_build_cart_configuration_keys():
    pub = uuid4()
    payload = build_cart_configuration(pub, [uuid4()], {"shell": "#112233"})
    assert FORGE_KEY in payload
    assert payload[FORGE_KEY]["publication_id"] == str(pub)
    assert payload[FORGE_KEY]["colors"]["shell"] == "#112233"


def test_public_cart_configuration_endpoint(client):
    headers = _auth(_login(client, *_grant("staff", "mfg_admin")))
    suffix = uuid4().hex[:8]

    def post(path, body):
        return client.post("/api/mfg/" + path, headers=headers, json=body)

    def created(response):
        assert response.status_code == 201, response.text
        return response.json()["id"]

    cat = client.get("/api/mfg/products/categories", headers=headers).json()[0]["id"]
    product = created(post("products", {
        "category_id": cat, "name": "Cart cfg " + suffix, "code": "CART-" + suffix,
        "product_type": "manufactured", "fulfillment_type": "made_to_order",
    }))
    config_id = created(post("configurator", {"product_id": product, "mode": "full_3d", "base_price": "40.00"}))
    glb = make_test_glb(["Body"], "c" + suffix)
    file_resp = client.post("/api/mfg/files", headers=headers, data={"category_id": "16"}, files=[
        ("files", (f"CART-{suffix}.glb", glb, "model/gltf-binary"))
    ])
    version_id = file_resp.json()["items"][0]["latest"]["id"]
    created(post(f"configurator/{config_id}/model-revisions", {
        "file_version_id": version_id,
        "family": "upc",
        "zones": {"shell": "Body", "cuff": "Body", "binding": "Body"},
        "test": True,
    }))
    created(post(f"configurator/{config_id}/panels", {"name": "Shell", "material_slot": "Body", "zone_code": "shell"}))
    pub = client.post(f"/api/mfg/configurator/{config_id}/publish", headers=headers, json={"storefront_visible": False})
    assert pub.status_code == 201
    pub_id = pub.json()["publication_id"]
    cfg = client.post(f"/api/store/configurator/publications/{pub_id}/cart-configuration", json={"option_ids": [], "colors": {}})
    assert cfg.status_code == 200
    assert "forge_configurator" in cfg.json()
    owner = client.post("/api/mfg/inventory/customers", headers=headers, json={"name": "Store " + suffix})
    design = client.post(
        f"/api/store/configurator/publications/{pub_id}/designs",
        headers=headers,
        json={"customer_id": owner.json()["id"], "name": "From storefront", "option_ids": [], "colors": {"shell": "#aabbcc"}},
    )
    assert design.status_code == 201, design.text
    assert design.json()["price_state"] == "fixed"
    design_id = design.json()["id"]
    customer_id = owner.json()["id"]
    share = client.post(
        f"/api/store/configurator/designs/{design_id}/share",
        headers=headers,
        params={"customer_id": customer_id},
    )
    assert share.status_code == 200, share.text
    token = share.json()["token"]
    shared = client.get(f"/api/store/configurator/shared/{token}")
    assert shared.status_code == 200
    bundle = client.get(f"/api/store/configurator/shared/{token}/configurator")
    assert bundle.status_code == 200
    assert bundle.json()["shared_design"]["colors"]["shell"] == "#aabbcc"