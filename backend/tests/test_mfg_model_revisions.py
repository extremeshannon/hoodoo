"""Synthetic, clearly marked geometry for product-specific model revision contracts."""

import io
import json
import struct
from uuid import uuid4

from PIL import Image, ImageDraw
from sqlalchemy import select

from app.config import get_settings
from app.database import SessionLocal
from app.mfg.sales_models import MfgSalesSettings
from app.models import User
from tests.test_mfg_dropbox import _auth, _grant, _login


def make_test_glb(zones, marker):
    positions = struct.pack("<9f", -1, 0, 0, 1, 0, 0, 0, 1, 0)
    vertices = positions + struct.pack("<6f", 0, 1, 1, 1, 0.5, 0)
    source = {
        "asset": {"version": "2.0", "generator": "Hoodoo TEST fixture " + marker},
        "scene": 0,
        "scenes": [{"nodes": list(range(len(zones)))}],
        "nodes": [{"mesh": i, "translation": [i * 2.2, 0, 0]} for i in range(len(zones))],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "material": i}]} for i in range(len(zones))],
        "materials": [{"name": zone} for zone in zones],
        "buffers": [{"byteLength": len(vertices)}],
        "bufferViews": [
            {"buffer": 0, "byteLength": len(positions)},
            {"buffer": 0, "byteOffset": len(positions), "byteLength": len(vertices) - len(positions)},
        ],
        "accessors": [{
            "bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3",
            "min": [-1, 0, 0], "max": [1, 1, 0],
        }, {"bufferView": 1, "componentType": 5126, "count": 3, "type": "VEC2"}],
    }
    body = json.dumps(source).encode()
    body += b" " * (-len(body) % 4)
    chunks = struct.pack("<I4s", len(body), b"JSON") + body + struct.pack("<I4s", len(vertices), b"BIN\0") + vertices
    return struct.pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks


def test_product_specific_model_and_design_revisions(client, monkeypatch):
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
    regions = {"Outer shell": {"zone": "shell", "left": 0.1, "top": 0.1, "width": 0.8, "height": 0.8}}
    model = {"file_version_id": source, "family": "upc", "zones": mapping, "artwork_regions": regions, "test": True}
    path = f"configurator/{upc_config}/model-revisions"
    assert post(path, {**model, "zones": {"shell": "Shell"}}).status_code == 400
    assert post(path, {**model, "artwork_regions": {"Invalid": {**regions["Outer shell"], "left": 0.5}}}).status_code == 400
    asset = created(post(path, model))
    assert created(post(path, model)) == asset
    assert post(f"configurator/{garment_config}/model-revisions", {
        **model, "family": "garment", "zones": {"body": "Shell"},
    }).status_code == 409
    garment_source, _content = upload(["Body"], "garment")
    created(post(f"configurator/{garment_config}/model-revisions", {
        "file_version_id": garment_source, "family": "garment", "zones": {"body": "Body"}, "test": True,
        "artwork_regions": {"Chest": {"zone": "body", "left": 0.2, "top": 0.2, "width": 0.6, "height": 0.6}},
    }))
    results = client.get(f"/api/mfg/configurator/products/{upc}", headers=headers).json()
    assert results["model_revisions"] == [{"id": asset, "revision": 1, "family": "upc", "zones": mapping, "artwork_regions": regions, "test": True}]
    protected = f"/api/mfg/configurator/model-revisions/{asset}/content"
    assert client.get(protected, headers=headers).content == content
    assert client.get(protected, headers=_auth(_login(client, *_grant("customer", None)))).status_code == 404

    customer = created(post("inventory/customers", {"name": "Model test " + suffix}))
    def image(label):
        image = Image.new("RGBA", (128, 72), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        draw.polygon([(10, 62), (37, 8), (71, 51), (96, 22), (117, 62)], fill="#f58220")
        draw.text((44, 52), "TEST", fill="#1c2230")
        draw.text((5, 1), suffix + label[:1], fill="#ffffff")
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        content = buffer.getvalue()
        uploaded = client.post("/api/mfg/files", headers=headers, data={"category_id": "13"}, files=[
            ("files", ("TEST-" + label + "-" + suffix + ".png", content, "image/png"))
        ])
        assert uploaded.status_code == 201, uploaded.text
        return uploaded.json()["items"][0]["latest"]["id"], content

    artwork, artwork_bytes = image("artwork")
    preview, _ = image("preview")
    body = {
        "config_id": upc_config, "customer_id": customer, "name": "TEST preview", "asset_revision_id": asset,
        "colors": {"shell": "#112233", "cuff": "#223344", "binding": "#334455"},
        "artwork_placement": {
            "artwork_version_id": artwork, "region": "Outer shell", "zone": "shell",
            "x": 0.45, "y": 0.55, "scale": 0.25, "rotation": 36,
        },
    }
    first = created(post("configurator/designs", body))
    assert post(f"configurator/designs/{first}/approve", {}).status_code == 409
    next_revision = post("configurator/designs", {**body, "prior_design_id": first, "colors": {"shell": "#445566"}})
    assert next_revision.status_code == 201 and next_revision.json()["revision"] == 2
    assert post("configurator/designs", {**body, "prior_design_id": first}).status_code == 409
    original = client.get(f"/api/mfg/configurator/designs/{first}", headers=headers, params={"customer_id": customer}).json()
    assert original["selections"]["colors"] == body["colors"]
    assert original["selections"]["artwork_placement"] == body["artwork_placement"]

    owner_account = _grant("customer", None)
    owner = _auth(_login(client, *owner_account))
    outsider = _auth(_login(client, *_grant("customer", None)))
    with SessionLocal() as db:
        settings = db.get(MfgSalesSettings, 1)
        if settings is None:
            settings = MfgSalesSettings(id=1, portal_enabled=False)
            db.add(settings)
        enabled = settings.portal_enabled
        settings.portal_enabled = True
        user_id = db.scalar(select(User.id).where(User.email == owner_account[0]))
        db.commit()
    try:
        created(post(f"sales/customers/{customer}/contacts", {
            "name": "Reviewer", "user_id": str(user_id), "can_access_portal": True,
        }))
        quote = created(post("sales/quotes", {"customer_id": customer}))
        line = created(post(f"sales/quotes/{quote}/lines", {
            "product_id": upc, "description": "TEST design", "quantity": "1", "unit_price": "10",
        }))
        proof = {"design_id": next_revision.json()["id"], "artwork_version_id": preview, "preview_version_id": preview}
        proof_path = f"sales/quote-lines/{line}/proofs"
        assert post(proof_path, proof).status_code == 409
        proof_id = created(post(proof_path, {**proof, "artwork_version_id": artwork}))
        root = f"/api/mfg/sales/portal/proofs/{proof_id}"
        assert client.get(root + "/model/glb", headers=owner).status_code == 404
        monkeypatch.setattr(get_settings(), "mfg_allow_test_proof_models", True)
        assert client.get(root + "/model/glb", headers=owner).content == content
        assert client.get(root + "/model/artwork", headers=owner).content == artwork_bytes
        assert client.get(root + "/model/glb", headers=outsider).status_code == 404
        assert client.get(root + "/model/artwork", headers=outsider).status_code == 404
        listed = client.get("/api/mfg/sales/portal/proofs", headers=owner).json()["proofs"][0]
        assert listed["model"]["test"] is True and listed["model"]["placement"] == body["artwork_placement"]
        assert client.post(root + "/decision", headers=owner, json={"decision": "approved"}).status_code == 200
    finally:
        with SessionLocal() as db:
            db.get(MfgSalesSettings, 1).portal_enabled = bool(enabled)
            db.commit()
