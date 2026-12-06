"""Synthetic, clearly marked geometry for product-specific model revision contracts."""

import json
import struct
from uuid import uuid4

from tests.test_mfg_dropbox import _auth, _grant, _login


def make_test_glb(zones, marker):
    vertices = struct.pack("<9f", -1, 0, 0, 1, 0, 0, 0, 1, 0)
    source = {
        "asset": {"version": "2.0", "generator": "Hoodoo TEST fixture " + marker},
        "scene": 0,
        "scenes": [{"nodes": list(range(len(zones)))}],
        "nodes": [{"mesh": i, "translation": [i * 2.2, 0, 0]} for i in range(len(zones))],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "material": i}]} for i in range(len(zones))],
        "materials": [{"name": zone} for zone in zones],
        "buffers": [{"byteLength": len(vertices)}],
        "bufferViews": [{"buffer": 0, "byteLength": len(vertices)}],
        "accessors": [{
            "bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3",
            "min": [-1, 0, 0], "max": [1, 1, 0],
        }],
    }
    body = json.dumps(source).encode()
    body += b" " * (-len(body) % 4)
    chunks = struct.pack("<I4s", len(body), b"JSON") + body + struct.pack("<I4s", len(vertices), b"BIN\0") + vertices
    return struct.pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks


def test_product_specific_model_and_design_revisions(client):
    headers = _auth(_login(client, *_grant("staff", "mfg_admin")))
    suffix = uuid4().hex[:8]

    def post(path, body):
        return client.post("/api/mfg/" + path, headers=headers, json=body)

    def created(response):
        assert response.status_code == 201, response.text
        return response.json()["id"]

    def upload(zones, marker):
        content = make_test_glb(zones, marker + suffix)
        response = client.post("/api/mfg/files", headers=headers, data={"category_id": "16"}, files=[
            ("files", (f"TEST-{marker}-{suffix}.glb", content, "model/gltf-binary"))
        ])
        assert response.status_code == 201, response.text
        return response.json()["items"][0]["latest"]["id"], content

    cat = client.get("/api/mfg/products/categories", headers=headers).json()[0]["id"]
    configs = {}
    for family in ("upc", "garment"):
        product = created(post("products", {
            "category_id": cat, "name": "TEST " + family, "code": family + "-" + suffix,
            "product_type": "manufactured", "fulfillment_type": "made_to_order",
        }))
        configs[family] = (product, created(post("configurator", {"product_id": product, "mode": "full_3d"})))

    upc, upc_config = configs["upc"]
    garment, garment_config = configs["garment"]
    mapping = {"shell": "Shell", "cuff": "Cuff", "binding": "Binding"}
    source, content = upload(mapping.values(), "upc")
    model = {"file_version_id": source, "family": "upc", "zones": mapping, "test": True}
    path = f"configurator/{upc_config}/model-revisions"
    assert post(path, {**model, "zones": {"shell": "Shell"}}).status_code == 400
    asset = created(post(path, model))
    assert created(post(path, model)) == asset
    assert post(f"configurator/{garment_config}/model-revisions", {
        **model, "family": "garment", "zones": {"body": "Shell"},
    }).status_code == 409
    garment_source, _content = upload(["Body"], "garment")
    created(post(f"configurator/{garment_config}/model-revisions", {
        "file_version_id": garment_source, "family": "garment", "zones": {"body": "Body"}, "test": True,
    }))
    results = client.get(f"/api/mfg/configurator/products/{upc}", headers=headers).json()
    assert results["model_revisions"] == [{"id": asset, "revision": 1, "family": "upc", "zones": mapping, "test": True}]
    protected = f"/api/mfg/configurator/model-revisions/{asset}/content"
    assert client.get(protected, headers=headers).content == content
    assert client.get(protected, headers=_auth(_login(client, *_grant("customer", None)))).status_code == 404

    customer = created(post("inventory/customers", {"name": "Model test " + suffix}))
    body = {
        "config_id": upc_config, "customer_id": customer, "name": "TEST preview", "asset_revision_id": asset,
        "colors": {"shell": "#112233", "cuff": "#223344", "binding": "#334455"},
        "artwork_placement": {"zone": "shell", "x": 0.5, "y": 0.5, "scale": 0.25},
    }
    first = created(post("configurator/designs", body))
    assert post(f"configurator/designs/{first}/approve", {}).status_code == 409
    next_revision = post("configurator/designs", {**body, "prior_design_id": first, "colors": {"shell": "#445566"}})
    assert next_revision.status_code == 201 and next_revision.json()["revision"] == 2
    assert post("configurator/designs", {**body, "prior_design_id": first}).status_code == 409
    original = client.get(f"/api/mfg/configurator/designs/{first}", headers=headers, params={"customer_id": customer}).json()
    assert original["selections"]["colors"] == body["colors"]
