"""HF-APP-BATCH-02 apparel web concepts (Dropbox-linked, handoff verified)."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.mfg import registry, sizing
from app.mfg.apparel_product_line import _product_id_from_intake
from app.mfg.batch01 import (
    APPAREL_LEGACY_CATEGORY_ID,
    FIT_CODE,
    _chart_asset_key,
    _preview_images,
    _product_map,
    ensure_standard_assets_only,
    gender_label_for,
    parse_body_standard,
    register_product_files,
    resolve_product_id,
)
from app.mfg.connections import client_for, roots_for
from app.mfg.forge_lifecycle import log_change, normalize_lifecycle
from app.mfg.dropbox_paths import enforce_roots
from app.mfg.folder_apply import create_missing
from app.mfg.folder_catalog import APPAREL_PRODUCT_MASTER
from app.mfg.models import MfgProduct, MfgProductSizing
from app.mfg.products import _audit, _ensure_folder

BATCH02_PRODUCT_KEYS: tuple[str, ...] = (
    "RAG-Y-QRT",
    "RAG-Y-SS",
    "SET-M-QRT",
    "SET-K-SS",
    "SET-K-QRT",
    "SET-K-LS",
    "SET-W-SS",
    "SET-W-QRT",
    "SET-W-LS",
    "RAG-W-QRT-ST",
    "HDY-W",
    "HDY-Y",
)

LINE_INTAKE_BY_KEY: dict[str, str] = {
    "RAG-Y-QRT": "INTAKE-APP-0018",
    "RAG-Y-SS": "INTAKE-APP-0019",
    "SET-M-QRT": "INTAKE-APP-0002",
    "SET-K-SS": "INTAKE-APP-0004",
    "SET-K-QRT": "INTAKE-APP-0005",
    "SET-K-LS": "INTAKE-APP-0006",
    "SET-W-SS": "INTAKE-APP-0007",
    "SET-W-QRT": "INTAKE-APP-0008",
    "SET-W-LS": "INTAKE-APP-0009",
    "RAG-W-QRT-ST": "INTAKE-APP-0012",
    "HDY-W": "INTAKE-APP-0043",
    "HDY-Y": "INTAKE-APP-0044",
}

HANDOFF_SHA256_ALLOWED: frozenset[str] = frozenset(
    {
        "6987f4a12c1d20d2e172069b8e7cc808187939437825345c6e41bc69c5e910e6",
        "df5bae26dda57fce2268b32226c990cda3f3078ce509ef65cf70e55472f944d9",
        "cfb36a1d8133ddcc094a0a3680a7724cba262526b53f32a084f318e9a2c72248",
    }
)


def _handoff_path() -> Path:
    backend_root = Path(__file__).resolve().parents[2]
    data_path = backend_root / "data" / "cursor" / "BATCH-02_HANDOFF.json"
    if data_path.is_file():
        return data_path
    repo_root = backend_root.parent
    docs_path = repo_root / "docs" / "hoodoo-forge" / "cursor" / "BATCH-02_HANDOFF.json"
    if docs_path.is_file():
        return docs_path
    raise FileNotFoundError("BATCH-02_HANDOFF.json not found (data/cursor or docs/hoodoo-forge/cursor)")


def load_handoff(*, verify_digest: bool = True) -> dict[str, Any]:
    path = _handoff_path()
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if verify_digest and HANDOFF_SHA256_ALLOWED and digest not in HANDOFF_SHA256_ALLOWED:
        raise ValueError(f"BATCH-02 handoff sha256 mismatch (got {digest})")
    return json.loads(raw.decode("utf-8"))


def handoff_sha256() -> str:
    return hashlib.sha256(_handoff_path().read_bytes()).hexdigest()


def parse_sizes_field(text: str) -> list[str]:
    text = (text or "").strip()
    if re.fullmatch(r"\d+-\d+", text):
        start, end = (int(text.split("-", 1)[0]), int(text.split("-", 1)[1]))
        return [str(n) for n in range(start, end + 1)]
    from app.mfg.batch01 import parse_sizes_field as base

    return base(text)


def _intake_id(key: str) -> str:
    return f"BATCH02-{key}"


def _product_type(key: str) -> str:
    return "HDY" if key.startswith("HDY") else "TSH"


def _allocation_request(product: dict[str, Any], existing_product_id: str | None) -> dict[str, Any]:
    key = product["key"]
    design = product.get("design") or {}
    story = design.get("story") or ""
    description = f"Web concept preview. {story}".strip()
    req: dict[str, Any] = {
        "contract": "R001",
        "intake_id": _intake_id(key),
        "name": product["product_name"],
        "description": description[:2000] if description else None,
        "classification": {"category": "APP", "product_type": _product_type(key), "fit": "UR"},
        "legacy_category_id": str(APPAREL_LEGACY_CATEGORY_ID),
        "legacy_aliases": [f"BATCH02-{key.replace('-', '_')}"],
        "work_state": "preview",
    }
    if existing_product_id:
        req["existing_product_id"] = existing_product_id
    return req


def resolve_or_allocate(db: Session, product: dict[str, Any], actor_id) -> tuple[str, UUID, str]:
    key = product["key"]
    intake = _intake_id(key)
    if product.get("allocated_id"):
        permanent_id = str(product["allocated_id"]).upper()
        product_id = resolve_product_id(db, permanent_id)
        return permanent_id, product_id, intake

    from sqlalchemy import text

    existing_alloc = db.execute(
        text(
            "SELECT permanent_id, product_id FROM mfg_registry_products "
            "WHERE intake_id=:intake AND retired_at IS NULL"
        ),
        {"intake": intake},
    ).mappings().one_or_none()
    if existing_alloc:
        return str(existing_alloc["permanent_id"]), UUID(str(existing_alloc["product_id"])), intake

    line_intake = LINE_INTAKE_BY_KEY.get(key)
    existing = _product_id_from_intake(db, line_intake) if line_intake else None
    alloc = registry.allocate(
        db,
        _allocation_request(product, str(existing) if existing else None),
        actor_id,
    )
    return alloc["permanent_id"], UUID(str(alloc["product_id"])), intake


BATCH02_WEB_CONCEPT_REASON = "BATCH-02 web concept (owner prompt 2026-12-08)"


def handoff_product_root(product: dict[str, Any]) -> str:
    for file in product.get("files") or []:
        dbx = file.get("dropbox") or ""
        match = re.match(r"(/Hoodoo Forge/Product Masters/APP - Apparel/[^/]+)", dbx)
        if match:
            return match.group(1)
    raise ValueError(f"No Dropbox root in handoff files for {product.get('key')}")


def link_handoff_dropbox(db: Session, product_row: MfgProduct, product: dict[str, Any], actor_id) -> str:
    client = client_for(db, "manufacturing")
    roots = roots_for(db, "manufacturing")
    target = enforce_roots(handoff_product_root(product), roots)
    if product_row.dropbox_path and product_row.dropbox_path.rstrip("/") == target.rstrip("/"):
        return target
    parent = target.rsplit("/", 1)[0]
    enforce_roots(parent, roots)
    _ensure_folder(client, parent)
    remote_id, display = _ensure_folder(client, target)
    product_row.dropbox_id = remote_id
    product_row.dropbox_path = display
    product_row.sync_status = "ready"
    product_row.sync_error = None
    create_missing(client, display, APPAREL_PRODUCT_MASTER, required_only=False)
    _audit(db, product_row.id, actor_id, "folder_linked", {"path": display, "batch": "BATCH-02"})
    db.flush()
    return display


def _collar_meta(key: str) -> dict[str, Any]:
    if key == "RAG-W-QRT-ST":
        return {
            "collar_options": ["Scoop"],
            "default_collar": "Scoop",
            "collar_pattern_note": "Scoop neckline only — Crew/V-neck/Blunt not patterned for this block.",
        }
    return {
        "collar_options": ["Crew", "V-neck", "Blunt"],
        "default_collar": "Crew",
        "collar_pattern_note": "Crew is patterned; V-neck and Blunt are pattern pending.",
    }


def apply_product_attrs(db: Session, product_row: MfgProduct, product: dict[str, Any]) -> None:
    collar = _collar_meta(product["key"])
    product_row.collar_options = collar["collar_options"]
    product_row.default_collar = collar["default_collar"]
    if product.get("product_name") and product_row.name != product["product_name"]:
        product_row.name = product["product_name"]
    db.flush()


def _chart_metadata(db: Session, chart_asset_key: str, fallback_sizes: list[str]) -> tuple[str, list[str]]:
    try:
        chart = json.loads(sizing.fetch_asset(db, chart_asset_key, verify=True)[1].decode("utf-8"))
    except Exception:
        return "R001", fallback_sizes
    rev = str(chart.get("chart_revision") or "R001")
    sizes = list(chart.get("sizes") or fallback_sizes)
    return rev, sizes


def seed_batch02_product(db: Session, product: dict[str, Any], actor_id) -> dict[str, Any]:
    key = product["key"]
    permanent_id, product_id, intake_id = resolve_or_allocate(db, product, actor_id)
    chart_key = _chart_asset_key(product)
    if not chart_key:
        raise ValueError(f"No chart asset for {key}")
    internal_keys, preview_images = register_product_files(db, product, permanent_id)
    product_row = db.get(MfgProduct, product_id)
    if product_row is None:
        raise ValueError(f"Product missing for {permanent_id}")
    apply_product_attrs(db, product_row, product)
    concept = normalize_lifecycle("concept")
    if product_row.lifecycle_stage != concept:
        log_change(
            db,
            product_row.id,
            "lifecycle_stage",
            product_row.lifecycle_stage,
            concept,
            BATCH02_WEB_CONCEPT_REASON,
            actor_id,
        )
        product_row.lifecycle_stage = concept
        product_row.stage_changed_at = datetime.now(UTC)
        product_row.stage_changed_by = actor_id
    link_handoff_dropbox(db, product_row, product, actor_id)
    db.flush()

    body_id, body_rev = parse_body_standard(product.get("body_standard"))
    sizes = parse_sizes_field(product.get("sizes") or "")
    chart_revision, sizes = _chart_metadata(db, chart_key, sizes)
    design = product.get("design") or {}
    collar = _collar_meta(key)
    pocket_note = None
    if key.startswith("HDY"):
        pocket_note = "Kangaroo pocket not in legacy pattern; owner to supply or approve pocket pattern."

    sizing_meta = {
        "batch": "BATCH-02",
        "handoff_key": key,
        "design_theme": design.get("theme"),
        "design_story": design.get("story"),
        "size_chart_hold": False,
        "size_chart_hold_message": None,
        "product_name": product.get("product_name"),
        "concept_preview": True,
        "trademark_note": "Trademark pending — web concept, not for retail.",
        "body_standard_status": "pending owner sign-off" if body_id == "HF-STD-003" else None,
        "pocket_note": pocket_note,
        **collar,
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
        "handoff_sha256": handoff_sha256(),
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
    return {
        "permanent_id": permanent_id,
        "product_id": str(product_id),
        "handoff_key": key,
        "intake_id": intake_id,
        "line_intake": LINE_INTAKE_BY_KEY.get(key),
    }


def seed_batch02_products(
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
    product_keys = keys or BATCH02_PRODUCT_KEYS
    results = []
    for key in product_keys:
        product = product_map[key]
        out = seed_batch02_product(db, product, actor_id)
        results.append(out)
        product["allocated_id"] = out["permanent_id"]
        product["intake_id"] = out["intake_id"]
    if verify_charts:
        for key in product_keys:
            chart_key = _chart_asset_key(product_map[key])
            if chart_key:
                sizing.fetch_asset(db, chart_key, verify=True)
    handoff_path = _handoff_path()
    handoff_path.write_text(json.dumps(handoff, indent=2) + "\n", encoding="utf-8")
    docs_path = Path(__file__).resolve().parents[2].parent / "docs" / "hoodoo-forge" / "cursor" / "BATCH-02_HANDOFF.json"
    if docs_path.parent.is_dir():
        docs_path.write_text(json.dumps(handoff, indent=2) + "\n", encoding="utf-8")
    db.commit()
    return results