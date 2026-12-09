"""HF-APP-BATCH-01 apparel preview sizing seed (Dropbox-linked, handoff verified)."""

from __future__ import annotations

import hashlib
import json
import mimetypes
import re
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.mfg import registry, sizing
from app.mfg.models import MfgProduct, MfgProductSizing, MfgSizingAsset

HANDOFF_SHA256_ALLOWED = frozenset(
    {
        "5d2686b7067d7af66e660f10b39847682193597a4ee5c395c753f523b06474ac",
        "b1a1342dc7d19d8de4af8137e15c4b5b7a74e0b45dfeb937f9cf2b309420aba0",
        "375d438753c63a0525694013d4f8c0c979c67d3d72f80d9a53a6618b0517c765",
        "a95de5ad08c4150482a4b4809553d99d7964c7de857bddeca4ca1ce5fea9c8e1",
        "85f49f9401c115b2b9981d485886beb88b2f35ca6be86f13cb7ddefe2ce8f1f9",
    }
)
APPAREL_LEGACY_CATEGORY_ID = UUID("e82eafdc-9c45-482a-9f93-c067f5486895")
FIT_CODE = "AS-DESIGN"
PERMANENT_ID_RE = re.compile(r"(HF-APP-[A-Z]+-\d+)")

PENDING_RAGLAN_KEYS: tuple[str, ...] = (
    "RAG-M-LS",
    "RAG-M-QRT",
    "RAG-M-SS",
    "RAG-W-LS",
    "RAG-W-QRT",
    "RAG-W-SS",
    "RAG-Y-LS",
)

EXISTING_BATCH01_KEYS: tuple[str, ...] = (
    "JSY-001",
    "POL-001",
    "POL-003",
    "POL-002",
    "SWT-001",
    "SWT-002",
    "SWT-003",
    "HDY-001",
    "PNT-001",
    "BRA-001",
)

BATCH01_PRODUCT_KEYS: tuple[str, ...] = PENDING_RAGLAN_KEYS + EXISTING_BATCH01_KEYS

STD003 = "/Hoodoo Forge/Documentation/Standards/HF-STD-003"
STD004 = "/Hoodoo Forge/Documentation/Standards/HF-STD-004"

STANDARD_ASSETS: list[dict[str, Any]] = [
    {
        "asset_key": "HF-STD-003_R001.csv",
        "standard_id": "HF-STD-003",
        "dropbox_path": f"{STD003}/HF-STD-003_R001.csv",
        "expected_sha256": "645bbd06cd55ab188ae3aa94542d3436bcaea6a7ffdadfa116d5011a73329be0",
        "visibility": "internal",
        "mime_hint": "text/csv",
        "title": "Women's body measurement standard R001 (CSV, pending owner sign-off)",
    },
    {
        "asset_key": "HF-STD-003_R001.json",
        "standard_id": "HF-STD-003",
        "dropbox_path": f"{STD003}/HF-STD-003_R001.json",
        "expected_sha256": "6264c1532ceaa4ce9027cb98ce14852bce992004522393f9ef358907c356871f",
        "visibility": "internal",
        "mime_hint": "application/json",
        "title": "HF-STD-003 R001 JSON (pending owner sign-off)",
    },
    {
        "asset_key": "HF-STD-003_R001.md",
        "standard_id": "HF-STD-003",
        "dropbox_path": f"{STD003}/HF-STD-003_R001.md",
        "expected_sha256": "c4e2ab0a0c9976e92927ac54d7ddf20097d5d14c8f2a712944d8bb055f81cde5",
        "visibility": "internal",
        "mime_hint": "text/markdown",
        "title": "HF-STD-003 R001 documentation (pending owner sign-off)",
    },
    {
        "asset_key": "HF-STD-004_R001.csv",
        "standard_id": "HF-STD-004",
        "dropbox_path": f"{STD004}/HF-STD-004_R001.csv",
        "expected_sha256": "2f3016a9953e2fa844d4837982211369de8d0d8af1293fa258a9996560c10134",
        "visibility": "internal",
        "mime_hint": "text/csv",
        "title": "Youth body measurement standard R001 Boy R (CSV)",
    },
    {
        "asset_key": "HF-STD-004_R001.json",
        "standard_id": "HF-STD-004",
        "dropbox_path": f"{STD004}/HF-STD-004_R001.json",
        "expected_sha256": "0c4c342de45a7bb6958769342104a5d8e078070edc840b7f24f91ec4123d2eff",
        "visibility": "internal",
        "mime_hint": "application/json",
        "title": "HF-STD-004 R001 JSON",
    },
    {
        "asset_key": "HF-STD-004_R001.md",
        "standard_id": "HF-STD-004",
        "dropbox_path": f"{STD004}/HF-STD-004_R001.md",
        "expected_sha256": "c793395b783ac6337e6591bb8b10c95bb4f1d7b145cd1ce24cb31aea0319fd1b",
        "visibility": "internal",
        "mime_hint": "text/markdown",
        "title": "HF-STD-004 R001 documentation",
    },
]


def _handoff_path() -> Path:
    backend_root = Path(__file__).resolve().parents[2]
    data_path = backend_root / "data" / "cursor" / "BATCH-01_HANDOFF.json"
    if data_path.is_file():
        return data_path
    repo_root = backend_root.parent
    docs_path = repo_root / "docs" / "hoodoo-forge" / "cursor" / "BATCH-01_HANDOFF.json"
    if docs_path.is_file():
        return docs_path
    raise FileNotFoundError("BATCH-01_HANDOFF.json not found (data/cursor or docs/hoodoo-forge/cursor)")


def load_handoff(*, verify_digest: bool = True) -> dict[str, Any]:
    path = _handoff_path()
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if verify_digest and digest not in HANDOFF_SHA256_ALLOWED:
        raise ValueError(f"BATCH-01 handoff sha256 mismatch (got {digest})")
    return json.loads(raw.decode("utf-8"))


def handoff_sha256() -> str:
    return hashlib.sha256(_handoff_path().read_bytes()).hexdigest()


def _product_map(handoff: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {row["key"]: row for row in handoff["products"]}


def parse_sizes_field(text: str) -> list[str]:
    text = (text or "").strip()
    upper = text.upper()
    if "BASE ONLY" in upper:
        return ["BASE"]
    if "M ONLY" in upper or upper == "M":
        return ["M"]
    if upper.startswith("YXS"):
        return ["YXS", "YS", "YM", "YL", "YXL"]
    if upper == "XS-5XL":
        return list(sizing.SIZES)
    if upper == "XS-3XL":
        return ["XS", "S", "M", "L", "XL", "2XL", "3XL"]
    if "-" in upper:
        start, end = upper.split("-", 1)
        order = list(sizing.SIZES)
        if start in order and end in order:
            return order[order.index(start) : order.index(end) + 1]
    return []


def parse_body_standard(text: str | None) -> tuple[str, str]:
    raw = text or ""
    if "HF-STD-004" in raw:
        return "HF-STD-004", "R001"
    if "HF-STD-003" in raw:
        return "HF-STD-003", "R001"
    if "none" in raw.lower():
        return "HF-NONE", "R001"
    return "HF-STD-002", "R001"


def gender_label_for(product: dict[str, Any], body_id: str) -> str:
    name = (product.get("product_name") or "").lower()
    if body_id == "HF-NONE":
        return "Ungraded base size (size chart on hold)"
    if body_id == "HF-STD-004":
        return "Youth Boy R sizing (legacy relabelled YXS–YXL)"
    if body_id == "HF-STD-003":
        return "Women's sizing (HF-STD-003 R001, pending sign-off)"
    if "women" in name:
        return "Women's sizing on HF-STD-003 R001"
    if "youth" in name or "kids" in name:
        return "Youth sizing on HF-STD-004 R001"
    return "Men's / unisex adult sizing on HF-STD-002 R001"


def permanent_id_for(product: dict[str, Any]) -> str | None:
    if product.get("allocated_id"):
        return str(product["allocated_id"]).upper()
    match = PERMANENT_ID_RE.search(product.get("id") or "")
    return match.group(1).upper() if match else None


def product_type_code(permanent_id: str) -> str:
    parts = permanent_id.split("-")
    return parts[2] if len(parts) >= 4 else "TSH"


def size_chart_on_hold(product: dict[str, Any]) -> bool:
    for file in product.get("files") or []:
        name = file.get("name") or ""
        if "SIZE-CHART" in name and name.endswith(".json"):
            return file.get("visibility") != "public"
    return True


def _chart_asset_key(product: dict[str, Any]) -> str | None:
    for file in product.get("files") or []:
        name = file.get("name") or ""
        if "SIZE-CHART" in name and name.endswith(".json"):
            return name
    return None


def _public_chart_key(product: dict[str, Any]) -> str | None:
    for file in product.get("files") or []:
        name = file.get("name") or ""
        if file.get("visibility") == "public" and "SIZE-CHART" in name and name.endswith(".json"):
            return name
    return None


def _mime_for_name(name: str) -> str | None:
    guessed, _ = mimetypes.guess_type(name)
    return guessed


def upsert_asset(
    db: Session,
    *,
    asset_key: str,
    dropbox_path: str,
    visibility: str,
    expected_sha256: str | None,
    standard_id: str | None = None,
    title: str | None = None,
    mime_hint: str | None = None,
) -> None:
    row = db.get(MfgSizingAsset, asset_key)
    payload = {
        "asset_key": asset_key,
        "standard_id": standard_id,
        "dropbox_path": dropbox_path,
        "expected_sha256": expected_sha256,
        "visibility": visibility,
        "mime_hint": mime_hint or _mime_for_name(asset_key),
        "title": title,
    }
    if row is None:
        db.add(MfgSizingAsset(**payload))
    else:
        for field, value in payload.items():
            if field != "asset_key":
                setattr(row, field, value)


def ensure_standard_assets_only(db: Session) -> None:
    for row in STANDARD_ASSETS:
        existing = db.get(MfgSizingAsset, row["asset_key"])
        if existing is None:
            db.add(MfgSizingAsset(**row))
        else:
            for field, value in row.items():
                if field != "asset_key":
                    setattr(existing, field, value)
    db.flush()


def _intake_id(key: str) -> str:
    return f"BATCH01-{key}"


def _allocation_request(product: dict[str, Any]) -> dict[str, Any]:
    key = product["key"]
    ptype = "TSH"
    design = product.get("design") or {}
    story = design.get("story") or ""
    description = f"Web concept preview. {story}".strip()
    return {
        "contract": "R001",
        "intake_id": _intake_id(key),
        "name": product["product_name"],
        "description": description[:2000] if description else None,
        "classification": {"category": "APP", "product_type": ptype, "fit": "UR"},
        "legacy_category_id": str(APPAREL_LEGACY_CATEGORY_ID),
        "legacy_aliases": [f"BATCH01-{key.replace('-', '_')}"],
        "work_state": "preview",
    }


def resolve_product_id(db: Session, permanent_id: str) -> UUID:
    row = db.execute(
        text(
            "SELECT product_id FROM mfg_registry_products "
            "WHERE permanent_id=:id AND retired_at IS NULL"
        ),
        {"id": permanent_id},
    ).scalar_one_or_none()
    if row is None:
        raise ValueError(f"No registry product for {permanent_id}")
    return UUID(str(row))


def resolve_or_allocate(db: Session, product: dict[str, Any], actor_id) -> tuple[str, UUID, str | None]:
    key = product["key"]
    if key in PENDING_RAGLAN_KEYS:
        intake = _intake_id(key)
        if product.get("allocated_id"):
            permanent_id = str(product["allocated_id"]).upper()
            product_id = resolve_product_id(db, permanent_id)
            return permanent_id, product_id, intake
        existing = db.execute(
            text(
                "SELECT permanent_id, product_id FROM mfg_registry_products "
                "WHERE intake_id=:intake AND retired_at IS NULL"
            ),
            {"intake": intake},
        ).mappings().one_or_none()
        if existing:
            return str(existing["permanent_id"]), UUID(str(existing["product_id"])), intake
        alloc = registry.allocate(db, _allocation_request(product), actor_id)
        return alloc["permanent_id"], UUID(str(alloc["product_id"])), intake
    permanent_id = permanent_id_for(product)
    if not permanent_id:
        raise ValueError(f"Missing permanent id for {key}")
    product_id = resolve_product_id(db, permanent_id)
    return permanent_id, product_id, None


def _preview_images(product: dict[str, Any]) -> list[dict[str, str]]:
    images = []
    for file in product.get("files") or []:
        if file.get("visibility") != "public":
            continue
        if not (file.get("name") or "").lower().endswith(".png"):
            continue
        alt = product.get("product_name", "")
        upper = file["name"].upper()
        if "FRONT" in upper:
            alt += ", front"
        elif "BACK" in upper:
            alt += ", back"
        images.append({"asset_key": file["name"], "alt": alt, "expected_sha256": file.get("sha256")})
    return images


def register_product_files(db: Session, product: dict[str, Any], permanent_id: str) -> tuple[list[str], list[dict[str, str]]]:
    internal_keys: list[str] = []
    for file in product.get("files") or []:
        name = file["name"]
        visibility = file.get("visibility") or "internal"
        upsert_asset(
            db,
            asset_key=name,
            dropbox_path=file["dropbox"],
            visibility=visibility,
            expected_sha256=file.get("sha256"),
            standard_id=permanent_id,
            title=name,
        )
        if visibility == "internal":
            internal_keys.append(name)
    return internal_keys, _preview_images(product)


def _chart_metadata(db: Session, chart_asset_key: str, fallback_sizes: list[str]) -> tuple[str, list[str]]:
    try:
        chart = json.loads(sizing.fetch_asset(db, chart_asset_key, verify=True)[1].decode("utf-8"))
    except Exception:
        return "R001", fallback_sizes
    rev = str(chart.get("chart_revision") or "R001")
    sizes = list(chart.get("sizes") or fallback_sizes)
    return rev, sizes


def seed_batch01_product(db: Session, product: dict[str, Any], actor_id) -> dict[str, Any]:
    from app.mfg.batch02 import link_handoff_dropbox

    key = product["key"]
    permanent_id, product_id, intake_id = resolve_or_allocate(db, product, actor_id)
    hold = size_chart_on_hold(product)
    chart_key = _chart_asset_key(product)
    if not chart_key:
        raise ValueError(f"No chart asset for {key}")
    internal_keys, preview_images = register_product_files(db, product, permanent_id)
    product_row = db.get(MfgProduct, product_id)
    if product_row is not None:
        link_handoff_dropbox(db, product_row, product, actor_id)
    db.flush()
    body_id, body_rev = parse_body_standard(product.get("body_standard"))
    sizes = parse_sizes_field(product.get("sizes") or "")
    if hold:
        chart_revision = "ON-HOLD"
    else:
        chart_revision, sizes = _chart_metadata(db, chart_key, sizes)
    design = product.get("design") or {}
    digest = handoff_sha256()
    sizing_meta = {
        "batch": "BATCH-01",
        "handoff_key": key,
        "design_theme": design.get("theme"),
        "design_story": design.get("story"),
        "size_chart_hold": hold,
        "size_chart_hold_message": "Size chart coming soon" if hold else None,
        "product_name": product.get("product_name"),
        "concept_preview": True,
        "trademark_note": "Trademark pending — web concept, not for retail.",
        "body_standard_status": "pending owner sign-off" if body_id == "HF-STD-003" else None,
        "render_note": "3D render pending; flat artwork preview" if key == "BRA-001" else None,
    }
    row = db.get(MfgProductSizing, product_id)
    payload = {
        "product_id": product_id,
        "permanent_id": permanent_id,
        "body_standard_id": body_id,
        "body_standard_revision": body_rev,
        "fit_code": FIT_CODE,
        "gender_label": gender_label_for(product, body_id),
        "chart_revision": chart_revision,
        "chart_asset_key": chart_key,
        "sizes": sizes,
        "fabric_line": product.get("fabric") or "",
        "preview_status": "preview",
        "publish_blocked": True,
        "size_manufacturing_assets": {},
        "internal_asset_keys": sorted(set(internal_keys)),
        "handoff_sha256": digest,
        "preview_images": preview_images,
        "sizing_meta": sizing_meta,
    }
    if row is None:
        db.add(MfgProductSizing(**payload))
    else:
        for field, value in payload.items():
            if field != "product_id":
                setattr(row, field, value)
    db.flush()
    out = {"permanent_id": permanent_id, "product_id": str(product_id), "handoff_key": key}
    if intake_id:
        out["intake_id"] = intake_id
    return out


def seed_batch01_raglans(db: Session, actor_id, *, verify_charts: bool = True) -> list[dict[str, Any]]:
    return seed_batch01_products(db, actor_id, keys=PENDING_RAGLAN_KEYS, verify_charts=verify_charts)


def seed_batch01_products(
    db: Session,
    actor_id,
    *,
    keys: tuple[str, ...] | None = None,
    verify_charts: bool = True,
) -> list[dict[str, Any]]:
    handoff = load_handoff()
    sizing.ensure_tsh005_seed(db)
    ensure_standard_assets_only(db)
    product_map = _product_map(handoff)
    product_keys = keys or BATCH01_PRODUCT_KEYS
    results = []
    for key in product_keys:
        product = product_map[key]
        out = seed_batch01_product(db, product, actor_id)
        results.append(out)
        if key in PENDING_RAGLAN_KEYS:
            product["allocated_id"] = out["permanent_id"]
            product["intake_id"] = out.get("intake_id")
    if verify_charts:
        for key in product_keys:
            product = product_map[key]
            if size_chart_on_hold(product):
                continue
            chart_key = _public_chart_key(product)
            if chart_key:
                sizing.fetch_asset(db, chart_key, verify=True)
    handoff_path = _handoff_path()
    handoff_path.write_text(json.dumps(handoff, indent=2) + "\n", encoding="utf-8")
    docs_path = Path(__file__).resolve().parents[2].parent / "docs" / "hoodoo-forge" / "cursor" / "BATCH-01_HANDOFF.json"
    if docs_path.parent.is_dir():
        docs_path.write_text(json.dumps(handoff, indent=2) + "\n", encoding="utf-8")
    db.commit()
    return results


# Backwards compatibility
RAGLAN_KEYS = PENDING_RAGLAN_KEYS
SIZE_CHART_HOLD_KEYS = frozenset(k for k in BATCH01_PRODUCT_KEYS)  # unused; hold derived from handoff


def write_handoff_allocated_ids(handoff: dict[str, Any]) -> None:
    path = _handoff_path()
    path.write_text(json.dumps(handoff, indent=2) + "\n", encoding="utf-8")


def reconcile_dropbox_hashes(
    db: Session,
    keys: tuple[str, ...] | None = None,
    *,
    public_only: bool = False,
) -> list[dict[str, str]]:
    """Refresh expected_sha256 from Dropbox (authoritative) when handoff hashes are stale."""
    handoff = load_handoff(verify_digest=False)
    product_map = _product_map(handoff)
    product_keys = keys or BATCH01_PRODUCT_KEYS
    changes: list[dict[str, str]] = []
    for key in product_keys:
        product = product_map[key]
        for file in product.get("files") or []:
            if public_only and file.get("visibility") != "public":
                continue
            name = file["name"]
            asset = db.get(MfgSizingAsset, name)
            if asset is None:
                continue
            try:
                _, raw = sizing.fetch_asset(db, name, verify=False)
            except Exception as exc:
                changes.append({"asset_key": name, "state": "error", "detail": str(exc)[:120]})
                continue
            digest = hashlib.sha256(raw).hexdigest()
            if file.get("sha256") != digest:
                file["sha256"] = digest
            if asset.expected_sha256 != digest:
                changes.append({"asset_key": name, "state": "updated", "sha256": digest})
                asset.expected_sha256 = digest
                asset.verified_sha256 = digest
                asset.verify_state = "verified"
            else:
                changes.append({"asset_key": name, "state": "ok"})
    handoff_path = _handoff_path()
    handoff_path.write_text(json.dumps(handoff, indent=2) + "\n", encoding="utf-8")
    docs_path = Path(__file__).resolve().parents[2].parent / "docs" / "hoodoo-forge" / "cursor" / "BATCH-01_HANDOFF.json"
    if docs_path.parent.is_dir():
        docs_path.write_text(json.dumps(handoff, indent=2) + "\n", encoding="utf-8")
    db.commit()
    return changes