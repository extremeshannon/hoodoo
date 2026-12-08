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

TSH005_PRODUCT_ID = UUID("22a5ea71-c74e-4b21-bc7b-677959090387")
HANDOFF_SHA256 = "07dd554789cbd241d0dc386457898d9d6b4672c556d13b3b7aa1bd97e582c0a4"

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
        "asset_key": "HF-APP-TSH-005_R002_ALL_GRADE-RULES-AS-BUILT_D005-06.csv",
        "dropbox_path": f"{PRODUCT}/01_Sizing and Grading/HF-APP-TSH-005_R002_ALL_GRADE-RULES-AS-BUILT_D005-06.csv",
        "visibility": "internal",
        "mime_hint": "text/csv",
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

SIZE_PATTERN_KEYS = {
    size: f"HF-APP-TSH-005_D005_{size}_PATTERN-NET-NO-SA.dxf"
    for size in ("XS", "S", "M", "L", "XL", "2XL", "3XL", "4XL", "5XL")
}

SIZE_PATTERN_SHA = {
    "XS": "80a78be762fde30c3b0ccb714c9e07453d0f04a308fa3aae881d53e79f4d5c16",
    "S": "6d900480fc25f60373eac8619bc1360adfa8ce9f2135c5c02e4cc14f1b4c4d0f",
    "M": "70f573447e669cc6386220245f1af8ed906e35f60a51ad05cca053c4ac3d99b8",
    "L": "f794fc3244e8384afd6aa48a8f144ed96f7fb01f39df5e4e0d0557c18d911bc2",
    "XL": "8f615fcd5c26feb94e1c0fa4a7d12836d6486653acc2f6a1641a56ebc7362bfc",
    "2XL": "e15744bc6a4061f0150e5d45c4662e61adce497982640ea6978a45b3b207a3ce",
    "3XL": "9506459e20d1179b7ef575003ef5979dab06617d8b73d01cb2ac401ac13c8492",
    "4XL": "f9d8590d721dc83d0800f721fc461fc11bf8aeee4de389f3fa241988eb2c5196",
    "5XL": "5f5b5f9581666a4df10b10258fad967652d634b6e3221b4dd5bfb79f6652814c",
}


def ensure_tsh005_seed(db: Session) -> MfgProductSizing:
    for row in ASSETS:
        existing = db.get(MfgSizingAsset, row["asset_key"])
        if existing is None:
            db.add(MfgSizingAsset(**row))
    for size, key in SIZE_PATTERN_KEYS.items():
        path = f"{PRODUCT}/02_Patterns/{key}"
        if db.get(MfgSizingAsset, key) is None:
            db.add(
                MfgSizingAsset(
                    asset_key=key,
                    standard_id="HF-APP-TSH-005",
                    dropbox_path=path,
                    expected_sha256=SIZE_PATTERN_SHA[size],
                    visibility="internal",
                    mime_hint="application/dxf",
                    title=f"Pattern net NO-SA {size}",
                )
            )
    sizing = db.get(MfgProductSizing, TSH005_PRODUCT_ID)
    internal_keys = [a["asset_key"] for a in ASSETS if a["visibility"] == "internal"]
    internal_keys.extend(SIZE_PATTERN_KEYS.values())
    manufacturing = {
        size: {"asset_key": SIZE_PATTERN_KEYS[size], "cut_ready": False}
        for size in SIZE_PATTERN_KEYS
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
        "sizes": ["XS", "S", "M", "L", "XL", "2XL", "3XL", "4XL", "5XL"],
        "fabric_line": "Polyester jersey knit, dye-sublimation printed",
        "preview_status": "preview",
        "publish_blocked": True,
        "size_manufacturing_assets": manufacturing,
        "internal_asset_keys": sorted(set(internal_keys)),
        "handoff_sha256": HANDOFF_SHA256,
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


def get_sizing(db: Session, permanent_id: str = "HF-APP-TSH-005") -> MfgProductSizing:
    row = db.scalar(select(MfgProductSizing).where(MfgProductSizing.permanent_id == permanent_id))
    if row is None:
        return ensure_tsh005_seed(db)
    return row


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


def chart_for_render(db: Session, sizing: MfgProductSizing) -> dict[str, Any]:
    chart = load_chart_json(db, sizing)
    for key in ("status", "measurement_definitions"):
        chart.pop(key, None)
    chart["diagram_assets"] = {
        "garment_png": "HF-SIZING_DIAGRAM_TEE-SET-IN_CUSTOMER_R001.png",
        "body_png": "HF-SIZING_DIAGRAM_BODY-CHEST_CUSTOMER_R001.png",
    }
    chart["chart_revision_stored"] = sizing.chart_revision
    chart["gender_label_display"] = sizing.gender_label
    chart["fabric_line"] = sizing.fabric_line
    chart["preview_status"] = sizing.preview_status
    chart["add_to_cart_enabled"] = False
    chart["production_approved"] = False
    return chart


def reconcile_chart(db: Session, sizing: MfgProductSizing) -> dict[str, Any]:
    chart = load_chart_json(db, sizing)
    stored = sizing.chart_revision
    file_rev = chart.get("chart_revision")
    ok = stored == file_rev
    return {"ok": ok, "stored_revision": stored, "file_revision": file_rev, "chart_asset": sizing.chart_asset_key}


def size_trace(db: Session, sizing: MfgProductSizing, size: str) -> dict[str, Any] | None:
    size = size.strip().upper()
    if size not in sizing.sizes:
        return None
    ref = sizing.size_manufacturing_assets.get(size)
    if not ref:
        return None
    key = ref["asset_key"]
    asset = db.get(MfgSizingAsset, key)
    return {
        "size": size,
        "asset_key": key,
        "dropbox_path": asset.dropbox_path if asset else None,
        "expected_sha256": asset.expected_sha256 if asset else None,
        "cut_ready": ref.get("cut_ready", False),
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