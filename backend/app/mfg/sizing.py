"""Section 14 Dropbox-linked sizing (paths + sha256, no file copies)."""

from __future__ import annotations

import hashlib
import json
import mimetypes
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.mfg.connections import client_for
from app.mfg.models import MfgProductSizing, MfgSizingAsset

PRODUCT = (
    "/Hoodoo Forge/Product Masters/APP - Apparel/"
    "HF-APP-TSH-005 - Adult Classic Set-In Short Sleeve Crewneck Tee"
)
MEAS = "/Hoodoo Forge/Documentation/Standards/Measurement Definitions"
STD002 = "/Hoodoo Forge/Documentation/Standards/HF-STD-002"

APPAREL_MEASUREMENT_GUIDE_KEY = "HF-SIZING_GUIDE_APPAREL-MEASUREMENT_CUSTOMER_R001.jpg"
APPAREL_MEASUREMENT_GUIDE_SHA = "2cf7977a213e228a066f22e06d795ecc8643397cfad5e3d1f2a8222c5a8ddf07"
DEFAULT_DIAGRAM_ASSETS: dict[str, str] = {"guide_image": APPAREL_MEASUREMENT_GUIDE_KEY}

TSH005_PRODUCT_ID = UUID("22a5ea71-c74e-4b21-bc7b-677959090387")
HANDOFF_SHA256 = "1f1a86d9a72652a2656a3c77d20023bfa75f51ef79dc10efc53735ebeda3aa7b"

SIZES = ("XS", "S", "M", "L", "XL", "2XL", "3XL", "4XL", "5XL")
DEV_BUILD = "D006"

SIZE_D006_SHA: dict[str, dict[str, str]] = {
    "XS": {
        "pattern": "bb3a2e4b4175cf33ee4af4366ffd44760350d85241d2b877f5500cc238021e0c",
        "cut": "2111f19bf55f818c0050ab7f4f5265533fadd8fd3c1d435fb568bd16e4d085fe",
    },
    "S": {
        "pattern": "f7b3aa3b5369ac252d532d0d4dabb1cc6173055b1af0e1cc592f929cf6df9740",
        "cut": "dd0d762876319c37e78cd670105a8c53d796004844f1e7423f7b2ec65a0434df",
    },
    "M": {
        "pattern": "a04db42f92c2dcc726d760a76e52abc2b4907eea4eac74b1006b14c722661565",
        "cut": "955131be8252dabf26dd9ee1e6888f06ee8eb46ac1ec56e5ffbfd76d5a6ba923",
    },
    "L": {
        "pattern": "eb6e31671ebcdc033de1b10e579193bb6c3f22ac8600e9d17c386f895926fc2d",
        "cut": "073044a48b6ec58abd62d48e8ffcc6ac2ce99bb8d088df351522320ece2abf1d",
    },
    "XL": {
        "pattern": "f0dbce4917ea55bac9343d4c2f39ad98a52a9ea3a1449f92890a98ab83501174",
        "cut": "1929f2b119e46e20a55b5b26405be129c0433da1beb6fce5ae5a90359ac30013",
    },
    "2XL": {
        "pattern": "f152eaa60cdbed474e130cbd4a5d595fa32ca33aeb2a39347f10bddb00943cb1",
        "cut": "af6a3d2811a629aef5aeb8f8e0d9b0e98e54e20b0db0e25d048fcfa360ab2669",
    },
    "3XL": {
        "pattern": "31cb23203fe11e6aa8c17f8ae3cb4137ea6032f133ab4098ce9b6328b042449f",
        "cut": "3eb130e47c2b89c344fcf796f56c72e77a8affd7e0f721b8a62cad16a82add32",
    },
    "4XL": {
        "pattern": "92007dd9b6beacbb5f5689c9e7938aeef50cd468eccc6e2f03abaf3acd955051",
        "cut": "3530432a6213964734265f490e5ffa64e6bb196098b8de66a172bbd061bc5e82",
    },
    "5XL": {
        "pattern": "d82d41a99954d0ac5a84ac0688d9aec028ca39f20fb3afa703ff8162a3231fbd",
        "cut": "79782a9a28bba8ebb4367eb2a2bf6675f70c9bae10cc42d3f10c4f7f7479b52a",
    },
}

PREVIEW_PRODUCT_IMAGES: list[dict[str, str]] = [
    {
        "asset_key": "HF-APP-TSH-005_D006_M_ART-FORGE-GLOW-V1_3D-GHOST-FRONT.png",
        "alt": "Hoodoo Forge Forge Glow tee, front",
        "expected_sha256": "e0d37490479c3ee7b25689f3b8fbbfdfbe1f8348a1ffc0faa99c8cbc97eae4e4",
    },
    {
        "asset_key": "HF-APP-TSH-005_D006_M_ART-FORGE-GLOW-V1_3D-GHOST-BACK.png",
        "alt": "Hoodoo Forge Forge Glow tee, back",
        "expected_sha256": "0a24c573032f0b2ca5c1b885193e6f6997a82b6b2b8d170232774e24837fc188",
    },
    {
        "asset_key": "HF-APP-TSH-005_D006_M_ART-FORGE-GLOW-V1_3D-AVATAR-FRONT.png",
        "alt": "Hoodoo Forge Forge Glow tee, worn, front",
        "expected_sha256": "c0e63bc9331051257f393f2d90df2481d1a0d1c4ea05ef9b62e27d144c20e26c",
    },
    {
        "asset_key": "HF-APP-TSH-005_D006_M_ART-FORGE-GLOW-V1_3D-AVATAR-FRONT-LEFT.png",
        "alt": "Hoodoo Forge Forge Glow tee, worn, front left",
        "expected_sha256": "0a0f9bcd55eb609e36b5c0ae0e70124f1040ef6372fb2756db584a329551f74c",
    },
    {
        "asset_key": "HF-APP-TSH-005_D006_M_ART-FORGE-GLOW-V1_3D-AVATAR-BACK.png",
        "alt": "Hoodoo Forge Forge Glow tee, worn, back",
        "expected_sha256": "bbcfdd4ba806ffe0b3841181ef1c8272cee9e875541231449faf245c9388bd9f",
    },
]

ASSETS: list[dict[str, Any]] = [
    {
        "asset_key": "HF-STD-002_R001.csv",
        "standard_id": "HF-STD-002",
        "dropbox_path": f"{STD002}/HF-STD-002_R001.csv",
        "expected_sha256": "d97b7e32084bb87fdedfc69efd8cdf0aeea819c22ca9200fa270941c9f177b8a",
        "visibility": "internal",
        "mime_hint": "text/csv",
        "title": "Men's Adult Body Measurement Standard R001 (CSV)",
    },
    {
        "asset_key": "HF-STD-002_R001.json",
        "standard_id": "HF-STD-002",
        "dropbox_path": f"{STD002}/HF-STD-002_R001.json",
        "visibility": "internal",
        "mime_hint": "application/json",
        "title": "HF-STD-002 R001 JSON",
    },
    {
        "asset_key": "HF-STD-002_R001.md",
        "standard_id": "HF-STD-002",
        "dropbox_path": f"{STD002}/HF-STD-002_R001.md",
        "visibility": "internal",
        "mime_hint": "text/markdown",
        "title": "HF-STD-002 R001 documentation",
    },
    {
        "asset_key": "HF-SIZING_MEASUREMENT-DEFINITIONS_R001.json",
        "standard_id": "HF-SIZING_MEASUREMENT-DEFINITIONS_R001",
        "dropbox_path": f"{MEAS}/HF-SIZING_MEASUREMENT-DEFINITIONS_R001.json",
        "expected_sha256": "78b01d1f104c3792a33a31d56268edc75c585b7dc01e19f29aac454f3dde2b8c",
        "visibility": "internal",
        "mime_hint": "application/json",
        "title": "Measurement definitions master R001",
    },
    {
        "asset_key": "HF-SIZING_MEASUREMENT-DEFINITIONS_R001.csv",
        "standard_id": "HF-SIZING_MEASUREMENT-DEFINITIONS_R001",
        "dropbox_path": f"{MEAS}/HF-SIZING_MEASUREMENT-DEFINITIONS_R001.csv",
        "visibility": "internal",
        "mime_hint": "text/csv",
    },
    {
        "asset_key": "HF-SIZING_MEASUREMENT-DEFINITIONS_R001.md",
        "standard_id": "HF-SIZING_MEASUREMENT-DEFINITIONS_R001",
        "dropbox_path": f"{MEAS}/HF-SIZING_MEASUREMENT-DEFINITIONS_R001.md",
        "visibility": "internal",
        "mime_hint": "text/markdown",
    },
    {
        "asset_key": APPAREL_MEASUREMENT_GUIDE_KEY,
        "standard_id": "HF-SIZING_GUIDE_APPAREL-MEASUREMENT_CUSTOMER_R001",
        "dropbox_path": f"{MEAS}/{APPAREL_MEASUREMENT_GUIDE_KEY}",
        "expected_sha256": APPAREL_MEASUREMENT_GUIDE_SHA,
        "visibility": "public",
        "mime_hint": "image/jpeg",
        "title": "Apparel measurement guide — garment & body (customer)",
    },
    {
        "asset_key": "HF-SIZING_DIAGRAM_TEE-SET-IN_CUSTOMER_R001.png",
        "standard_id": "HF-SIZING_DIAGRAM_TEE-SET-IN_CUSTOMER_R001",
        "dropbox_path": f"{MEAS}/HF-SIZING_DIAGRAM_TEE-SET-IN_CUSTOMER_R001.png",
        "expected_sha256": "42e983ecc372d87851d5a28cefc66fe6d0b9124c8a5f11b716ace2668adc3f7a",
        "visibility": "public",
        "mime_hint": "image/png",
    },
    {
        "asset_key": "HF-SIZING_DIAGRAM_TEE-SET-IN_CUSTOMER_R001.svg",
        "standard_id": "HF-SIZING_DIAGRAM_TEE-SET-IN_CUSTOMER_R001",
        "dropbox_path": f"{MEAS}/HF-SIZING_DIAGRAM_TEE-SET-IN_CUSTOMER_R001.svg",
        "expected_sha256": "b824cf47affaf9cdddabb25b80ba7bc707bff3fa07e5e11208d566fd69c662d1",
        "visibility": "public",
        "mime_hint": "image/svg+xml",
    },
    {
        "asset_key": "HF-SIZING_DIAGRAM_BODY-CHEST_CUSTOMER_R001.png",
        "standard_id": "HF-SIZING_DIAGRAM_BODY-CHEST_CUSTOMER_R001",
        "dropbox_path": f"{MEAS}/HF-SIZING_DIAGRAM_BODY-CHEST_CUSTOMER_R001.png",
        "expected_sha256": "39e2d02a19a14b8d36fb9592b6860f8e3a33575ff53a1015c56c877f9d0ddb5a",
        "visibility": "public",
        "mime_hint": "image/png",
    },
    {
        "asset_key": "HF-SIZING_DIAGRAM_BODY-CHEST_CUSTOMER_R001.svg",
        "standard_id": "HF-SIZING_DIAGRAM_BODY-CHEST_CUSTOMER_R001",
        "dropbox_path": f"{MEAS}/HF-SIZING_DIAGRAM_BODY-CHEST_CUSTOMER_R001.svg",
        "expected_sha256": "2a1a82d73d86fd99904aa1032ce98b895c027cba792cd73ef9ba2ca2358c7a87",
        "visibility": "public",
        "mime_hint": "image/svg+xml",
    },
    {
        "asset_key": "HF-SIZING_DIAGRAM_TEE-SET-IN_MANUFACTURING_R001.png",
        "standard_id": "HF-SIZING_DIAGRAM_TEE-SET-IN_MANUFACTURING_R001",
        "dropbox_path": f"{MEAS}/HF-SIZING_DIAGRAM_TEE-SET-IN_MANUFACTURING_R001.png",
        "visibility": "internal",
        "mime_hint": "image/png",
    },
    {
        "asset_key": "HF-SIZING_DIAGRAM_TEE-SET-IN_MANUFACTURING_R001.svg",
        "standard_id": "HF-SIZING_DIAGRAM_TEE-SET-IN_MANUFACTURING_R001",
        "dropbox_path": f"{MEAS}/HF-SIZING_DIAGRAM_TEE-SET-IN_MANUFACTURING_R001.svg",
        "visibility": "internal",
        "mime_hint": "image/svg+xml",
    },
    {
        "asset_key": "HF-APP-TSH-005_R002_ALL_SIZE-CHART-CUSTOMER_DRAFT.json",
        "standard_id": "HF-APP-TSH-005",
        "dropbox_path": f"{PRODUCT}/01_Sizing and Grading/HF-APP-TSH-005_R002_ALL_SIZE-CHART-CUSTOMER_DRAFT.json",
        "expected_sha256": "0aeeb6df25c4b96ccae4ee43841417ae66ba492f215f6b9e5cea4bd5650c4135",
        "visibility": "public",
        "mime_hint": "application/json",
    },
    {
        "asset_key": "HF-APP-TSH-005_R002_ALL_GARMENT-MEASUREMENTS.csv",
        "dropbox_path": f"{PRODUCT}/01_Sizing and Grading/HF-APP-TSH-005_R002_ALL_GARMENT-MEASUREMENTS.csv",
        "visibility": "internal",
        "mime_hint": "text/csv",
    },
    {
        "asset_key": "HF-APP-TSH-005_R002_ALL_GRADE-RULES-AS-BUILT_D006.csv",
        "dropbox_path": f"{PRODUCT}/01_Sizing and Grading/HF-APP-TSH-005_R002_ALL_GRADE-RULES-AS-BUILT_D006.csv",
        "visibility": "internal",
        "mime_hint": "text/csv",
    },
    {
        "asset_key": "HF-APP-TSH-005_R002_ALL_SIZE-CHART-CUSTOMER_DRAFT.md",
        "dropbox_path": f"{PRODUCT}/01_Sizing and Grading/HF-APP-TSH-005_R002_ALL_SIZE-CHART-CUSTOMER_DRAFT.md",
        "visibility": "public",
        "mime_hint": "text/markdown",
    },
    {
        "asset_key": "HF-APP-TSH-005_D006_ALL_PATTERN-NET-README.md",
        "dropbox_path": f"{PRODUCT}/02_Patterns/HF-APP-TSH-005_D006_ALL_PATTERN-NET-README.md",
        "visibility": "internal",
        "mime_hint": "text/markdown",
    },
    {
        "asset_key": "HF-APP-TSH-005_D006_ALL_CUT-FILES-README.md",
        "dropbox_path": f"{PRODUCT}/07_Cutting/HF-APP-TSH-005_D006_ALL_CUT-FILES-README.md",
        "visibility": "internal",
        "mime_hint": "text/markdown",
    },
    {
        "asset_key": "HF-APP-TSH-005_R002_ALL_D005-GRADING-VALIDATION_UPDATE-01.md",
        "dropbox_path": f"{PRODUCT}/13_Validation/HF-APP-TSH-005_R002_ALL_D005-GRADING-VALIDATION_UPDATE-01.md",
        "visibility": "internal",
        "mime_hint": "text/markdown",
    },
    {
        "asset_key": "HF-APP-TSH-005_D006_ALL_SEAM-MATCH-EVIDENCE.json",
        "dropbox_path": f"{PRODUCT}/13_Validation/HF-APP-TSH-005_D006_ALL_SEAM-MATCH-EVIDENCE.json",
        "visibility": "internal",
        "mime_hint": "application/json",
    },
    {
        "asset_key": "HF-APP-TSH-005_D005_ALL_AVATAR-CHECK-EVIDENCE.json",
        "dropbox_path": f"{PRODUCT}/13_Validation/HF-APP-TSH-005_D005_ALL_AVATAR-CHECK-EVIDENCE.json",
        "visibility": "internal",
        "mime_hint": "application/json",
    },
    {
        "asset_key": "HF-APP-TSH-005_R002_ALL_TOLERANCES-APPROVED.csv",
        "dropbox_path": f"{PRODUCT}/01_Sizing and Grading/HF-APP-TSH-005_R002_ALL_TOLERANCES-APPROVED.csv",
        "visibility": "internal",
        "mime_hint": "text/csv",
    },
    {
        "asset_key": "HF-APP-TSH-005_R002_ALL_MATERIAL-CONSTRUCTION.md",
        "dropbox_path": f"{PRODUCT}/00_Product Specification/HF-APP-TSH-005_R002_ALL_MATERIAL-CONSTRUCTION.md",
        "visibility": "internal",
        "mime_hint": "text/markdown",
    },
    {
        "asset_key": "HF-APP-TSH-005_R001_ALL_OWNER-DECISIONS.md",
        "dropbox_path": f"{PRODUCT}/00_Product Specification/HF-APP-TSH-005_R001_ALL_OWNER-DECISIONS.md",
        "visibility": "internal",
        "mime_hint": "text/markdown",
    },
    {
        "asset_key": "HF-APP-TSH-005_R002_ALL_ACCEPTANCE-TEST-REGISTER.json",
        "dropbox_path": f"{PRODUCT}/13_Validation/HF-APP-TSH-005_R002_ALL_ACCEPTANCE-TEST-REGISTER.json",
        "visibility": "internal",
        "mime_hint": "application/json",
    },
]

def _d006_asset_keys() -> tuple[dict[str, str], dict[str, str]]:
    net, cut = {}, {}
    for size in SIZES:
        net[size] = f"HF-APP-TSH-005_{DEV_BUILD}_{size}_PATTERN-NET-NO-SA.dxf"
        cut[size] = f"HF-APP-TSH-005_{DEV_BUILD}_{size}_CUT-SA-QUARTER-INCH.dxf"
    return net, cut


def ensure_tsh005_seed(db: Session) -> MfgProductSizing:
    for row in ASSETS:
        existing = db.get(MfgSizingAsset, row["asset_key"])
        if existing is None:
            db.add(MfgSizingAsset(**row))
    net_keys, cut_keys = _d006_asset_keys()
    for size in SIZES:
        key = net_keys[size]
        path = f"{PRODUCT}/02_Patterns/{key}"
        existing = db.get(MfgSizingAsset, key)
        if existing is None:
            db.add(
                MfgSizingAsset(
                    asset_key=key,
                    standard_id="HF-APP-TSH-005",
                    dropbox_path=path,
                    expected_sha256=SIZE_D006_SHA[size]["pattern"],
                    visibility="internal",
                    mime_hint="application/dxf",
                    title=f"Pattern net NO-SA {size} ({DEV_BUILD})",
                )
            )
        else:
            existing.dropbox_path = path
            existing.expected_sha256 = SIZE_D006_SHA[size]["pattern"]
        cut_key = cut_keys[size]
        cut_path = f"{PRODUCT}/07_Cutting/{cut_key}"
        cut_existing = db.get(MfgSizingAsset, cut_key)
        if cut_existing is None:
            db.add(
                MfgSizingAsset(
                    asset_key=cut_key,
                    standard_id="HF-APP-TSH-005",
                    dropbox_path=cut_path,
                    expected_sha256=SIZE_D006_SHA[size]["cut"],
                    visibility="internal",
                    mime_hint="application/dxf",
                    title=f"Cut SA 1/4in first sample {size} ({DEV_BUILD})",
                )
            )
        else:
            cut_existing.dropbox_path = cut_path
            cut_existing.expected_sha256 = SIZE_D006_SHA[size]["cut"]
    for image in PREVIEW_PRODUCT_IMAGES:
        key = image["asset_key"]
        path = f"{PRODUCT}/04_Artwork/{key}"
        row = db.get(MfgSizingAsset, key)
        payload = {
            "asset_key": key,
            "standard_id": "HF-APP-TSH-005",
            "dropbox_path": path,
            "expected_sha256": image.get("expected_sha256"),
            "visibility": "public",
            "mime_hint": "image/png",
            "title": image.get("alt"),
        }
        if row is None:
            db.add(MfgSizingAsset(**payload))
        else:
            for field, value in payload.items():
                if field != "asset_key":
                    setattr(row, field, value)
    sizing = db.get(MfgProductSizing, TSH005_PRODUCT_ID)
    internal_keys = [a["asset_key"] for a in ASSETS if a["visibility"] == "internal"]
    internal_keys.extend(net_keys.values())
    internal_keys.extend(cut_keys.values())
    manufacturing = {
        size: {
            "asset_key": net_keys[size],
            "cut_asset_key": cut_keys[size],
            "cut_ready": "first_sample",
            "dev_build": DEV_BUILD,
        }
        for size in SIZES
    }
    payload = {
        "product_id": TSH005_PRODUCT_ID,
        "permanent_id": "HF-APP-TSH-005",
        "body_standard_id": "HF-STD-002",
        "body_standard_revision": "R001",
        "fit_code": "ML",
        "gender_label": "Unisex adult (men's sizing)",
        "chart_revision": "R002-D005-CC002",
        "chart_asset_key": "HF-APP-TSH-005_R002_ALL_SIZE-CHART-CUSTOMER_DRAFT.json",
        "sizes": list(SIZES),
        "fabric_line": "Polyester jersey knit, dye-sublimation printed",
        "preview_status": "preview",
        "publish_blocked": True,
        "size_manufacturing_assets": manufacturing,
        "internal_asset_keys": sorted(set(internal_keys)),
        "handoff_sha256": HANDOFF_SHA256,
        "preview_images": [{"asset_key": row["asset_key"], "alt": row["alt"]} for row in PREVIEW_PRODUCT_IMAGES],
        "sizing_meta": {"concept_preview": True, "design_theme": "Forge Glow"},
    }
    db.flush()
    if sizing is None:
        sizing = MfgProductSizing(**payload)
        db.add(sizing)
    else:
        for key, value in payload.items():
            if key != "product_id":
                setattr(sizing, key, value)
    db.commit()
    db.refresh(sizing)
    return sizing


class SizingNotFoundError(LookupError):
    pass


def get_sizing(db: Session, permanent_id: str = "HF-APP-TSH-005") -> MfgProductSizing:
    pid = permanent_id.upper()
    row = db.scalar(select(MfgProductSizing).where(MfgProductSizing.permanent_id == pid))
    if row is not None:
        return row
    if pid == "HF-APP-TSH-005":
        return ensure_tsh005_seed(db)
    raise SizingNotFoundError(pid)


def _download(db: Session, asset: MfgSizingAsset) -> bytes:
    client = client_for(db, "manufacturing")
    meta = client.metadata(asset.dropbox_path)
    if meta.get(".tag") != "file":
        raise FileNotFoundError(asset.dropbox_path)
    return b"".join(client.download_id(meta["id"], meta["rev"]))


def fetch_asset(db: Session, asset_key: str, *, verify: bool = True) -> tuple[MfgSizingAsset, bytes]:
    asset = db.get(MfgSizingAsset, asset_key)
    if asset is None:
        raise KeyError(asset_key)
    raw = _download(db, asset)
    digest = hashlib.sha256(raw).hexdigest()
    now = datetime.now(UTC)
    if verify and asset.expected_sha256 and digest != asset.expected_sha256:
        asset.verify_state = "mismatch"
        asset.updated_at = now
        db.commit()
        raise ValueError(f"sha256 mismatch for {asset_key}")
    asset.verified_sha256 = digest
    asset.verified_at = now
    asset.verify_state = "verified" if not asset.expected_sha256 or digest == asset.expected_sha256 else "unverified"
    asset.updated_at = now
    db.commit()
    return asset, raw


def load_chart_json(db: Session, sizing: MfgProductSizing) -> dict[str, Any]:
    asset, raw = fetch_asset(db, sizing.chart_asset_key)
    return json.loads(raw.decode("utf-8"))


def chart_for_render(db: Session, sizing_row: MfgProductSizing) -> dict[str, Any]:
    meta = sizing_row.sizing_meta or {}
    if meta.get("size_chart_hold"):
        return {
            "size_chart_hold": True,
            "size_chart_hold_message": meta.get("size_chart_hold_message") or "Size chart coming soon",
            "product_name": meta.get("product_name") or sizing_row.gender_label,
            "design_theme": meta.get("design_theme"),
            "design_story": meta.get("design_story"),
            "trademark_note": meta.get("trademark_note"),
            "chart_revision_stored": sizing_row.chart_revision,
            "gender_label_display": sizing_row.gender_label,
            "fabric_line": sizing_row.fabric_line,
            "preview_status": sizing_row.preview_status,
            "add_to_cart_enabled": False,
            "production_approved": False,
            "concept_preview": True,
        }
    chart = load_chart_json(db, sizing_row)
    for key in ("status", "measurement_definitions"):
        chart.pop(key, None)
    diagram = chart.get("diagram_assets") or {}
    if not diagram.get("guide_image"):
        diagram = {**DEFAULT_DIAGRAM_ASSETS, **diagram}
        diagram.pop("garment_png", None)
        diagram.pop("body_png", None)
    chart["diagram_assets"] = diagram
    chart["chart_revision_stored"] = sizing_row.chart_revision
    chart["gender_label_display"] = sizing_row.gender_label
    chart["fabric_line"] = sizing_row.fabric_line
    chart["preview_status"] = sizing_row.preview_status
    chart["add_to_cart_enabled"] = False
    chart["production_approved"] = False
    chart["concept_preview"] = bool(meta.get("concept_preview"))
    chart["design_theme"] = meta.get("design_theme")
    chart["trademark_note"] = meta.get("trademark_note")
    return chart


def reconcile_chart(db: Session, sizing: MfgProductSizing) -> dict[str, Any]:
    meta = sizing.sizing_meta or {}
    if meta.get("size_chart_hold"):
        return {
            "ok": True,
            "size_chart_hold": True,
            "stored_revision": sizing.chart_revision,
            "file_revision": None,
            "chart_asset": sizing.chart_asset_key,
        }
    chart = load_chart_json(db, sizing)
    stored = sizing.chart_revision
    file_rev = chart.get("chart_revision")
    rev_ok = stored == file_rev
    sizes_ok = list(chart.get("sizes") or []) == list(sizing.sizes)
    body_in = (chart.get("body") or {}).get("fits_chest_in") or []
    values_ok = sizes_ok and len(body_in) == len(sizing.sizes) and all(isinstance(v, str) for v in body_in)
    return {
        "ok": rev_ok and values_ok,
        "stored_revision": stored,
        "file_revision": file_rev,
        "chart_asset": sizing.chart_asset_key,
        "sizes_match": sizes_ok,
        "body_table_present": values_ok,
    }


def preview_product_images(row: MfgProductSizing | None = None) -> list[dict[str, str]]:
    if row is not None and row.preview_images:
        return [{"asset_key": img["asset_key"], "alt": img.get("alt") or ""} for img in row.preview_images]
    return [{"asset_key": item["asset_key"], "alt": item["alt"]} for item in PREVIEW_PRODUCT_IMAGES]


def validation_summary(db: Session) -> dict[str, Any]:
    try:
        rows = load_validation_register(db)
    except Exception as exc:
        return {"state": "unavailable", "detail": str(exc)[:120]}
    counts: dict[str, int] = {"PASS": 0, "BLOCKED": 0, "NOT TESTED": 0, "FAIL": 0}
    for row in rows:
        status = str(row.get("status") or "NOT TESTED").upper()
        if status not in counts:
            counts[status] = 0
        counts[status] += 1
    return {
        "state": "ok",
        "counts": {"pass": counts.get("PASS", 0), "blocked": counts.get("BLOCKED", 0), "not_tested": counts.get("NOT TESTED", 0), "fail": counts.get("FAIL", 0)},
        "not_production_approved": True,
    }


def size_trace(db: Session, sizing: MfgProductSizing, size: str) -> dict[str, Any] | None:
    size = size.strip().upper()
    if size not in sizing.sizes:
        return None
    ref = sizing.size_manufacturing_assets.get(size)
    if not ref:
        return None
    key = ref["asset_key"]
    asset = db.get(MfgSizingAsset, key)
    cut_key = ref.get("cut_asset_key")
    cut_asset = db.get(MfgSizingAsset, cut_key) if cut_key else None
    return {
        "size": size,
        "asset_key": key,
        "dropbox_path": asset.dropbox_path if asset else None,
        "expected_sha256": asset.expected_sha256 if asset else None,
        "cut_asset_key": cut_key,
        "cut_dropbox_path": cut_asset.dropbox_path if cut_asset else None,
        "cut_expected_sha256": cut_asset.expected_sha256 if cut_asset else None,
        "cut_ready": ref.get("cut_ready", False),
        "dev_build": ref.get("dev_build"),
        "chart_revision": sizing.chart_revision,
    }


def list_registered_standards(db: Session) -> list[dict[str, Any]]:
    rows = db.scalars(select(MfgSizingAsset).order_by(MfgSizingAsset.standard_id, MfgSizingAsset.asset_key)).all()
    by_id: dict[str, list] = {}
    for row in rows:
        sid = row.standard_id or row.asset_key
        by_id.setdefault(sid, []).append(
            {
                "asset_key": row.asset_key,
                "dropbox_path": row.dropbox_path,
                "visibility": row.visibility,
                "expected_sha256": row.expected_sha256,
                "verify_state": row.verify_state,
            }
        )
    return [{"standard_id": sid, "assets": items} for sid, items in sorted(by_id.items())]


def verify_assets(db: Session, asset_keys: list[str] | None = None) -> list[dict[str, Any]]:
    keys = asset_keys or [row.asset_key for row in db.scalars(select(MfgSizingAsset)).all()]
    out = []
    for key in keys:
        asset = db.get(MfgSizingAsset, key)
        if asset is None:
            out.append({"asset_key": key, "state": "missing"})
            continue
        try:
            _, raw = fetch_asset(db, key, verify=bool(asset.expected_sha256))
            out.append({"asset_key": key, "state": asset.verify_state, "bytes": len(raw), "sha256": asset.verified_sha256})
        except ValueError as exc:
            out.append({"asset_key": key, "state": "mismatch", "detail": str(exc)})
        except Exception as exc:
            out.append({"asset_key": key, "state": "error", "detail": str(exc)[:200]})
    return out


def content_type(asset: MfgSizingAsset) -> str:
    if asset.mime_hint:
        return asset.mime_hint
    guessed, _ = mimetypes.guess_type(asset.dropbox_path)
    return guessed or "application/octet-stream"


def load_validation_register(db: Session) -> dict[str, Any]:
    asset, raw = fetch_asset(db, "HF-APP-TSH-005_R002_ALL_ACCEPTANCE-TEST-REGISTER.json", verify=False)
    return json.loads(raw.decode("utf-8"))