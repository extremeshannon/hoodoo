"""Section 14 sizing preview and internal manufacturing views."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.mfg import sizing
from app.mfg.deps import require_mfg_any
from app.mfg.models import MfgSizingAsset
from app.models import User

router = APIRouter(prefix="/mfg/sizing", tags=["manufacturing-sizing"])
_registry = Depends(require_mfg_any("mfg.products", "mfg.registry"))


@router.get("/standards")
def standards(db: Session = Depends(get_db), user: User = _registry):
    sizing.ensure_tsh005_seed(db)
    return {"schema": "forge.sizing.standards.v1", "standards": sizing.list_registered_standards(db)}


@router.get("/products/{permanent_id}")
def product_sizing(permanent_id: str, db: Session = Depends(get_db), user: User = _registry):
    try:
        row = sizing.get_sizing(db, permanent_id.upper())
    except sizing.SizingNotFoundError as exc:
        raise HTTPException(404, f"No sizing for {exc}") from exc
    return {
        "schema": "forge.sizing.product.v1",
        "permanent_id": row.permanent_id,
        "product_id": str(row.product_id),
        "body_standard_id": row.body_standard_id,
        "body_standard_revision": row.body_standard_revision,
        "fit_code": row.fit_code,
        "gender_label": row.gender_label,
        "chart_revision": row.chart_revision,
        "sizes": row.sizes,
        "fabric_line": row.fabric_line,
        "preview_status": row.preview_status,
        "publish_blocked": row.publish_blocked,
        "handoff_sha256": row.handoff_sha256,
    }


@router.get("/preview/{permanent_id}")
def preview_bundle(permanent_id: str, db: Session = Depends(get_db), user: User = _registry):
    try:
        row = sizing.get_sizing(db, permanent_id.upper())
    except sizing.SizingNotFoundError as exc:
        raise HTTPException(404, f"No sizing for {exc}") from exc
    try:
        chart = sizing.chart_for_render(db, row)
    except ValueError as exc:
        raise HTTPException(409, f"Chart integrity: {exc}") from exc
    reconcile = sizing.reconcile_chart(db, row)
    return {
        "schema": "forge.sizing.preview.v1",
        "permanent_id": row.permanent_id,
        "preview_url_path": f"/forge/preview/{row.permanent_id}",
        "product_url_path": f"/forge/products/{row.product_id}",
        "add_to_cart_enabled": False,
        "indexed": False,
        "chart": chart,
        "reconcile": reconcile,
        "fit_code": row.fit_code,
        "chart_revision": row.chart_revision,
        "fabric_line": row.fabric_line,
        "product_images": sizing.preview_product_images(row),
    }


@router.get("/preview/{permanent_id}/reconcile")
def preview_reconcile(permanent_id: str, db: Session = Depends(get_db), user: User = _registry):
    try:
        row = sizing.get_sizing(db, permanent_id.upper())
    except sizing.SizingNotFoundError as exc:
        raise HTTPException(404, f"No sizing for {exc}") from exc
    return sizing.reconcile_chart(db, row)


@router.get("/internal/{permanent_id}")
def internal_bundle(permanent_id: str, db: Session = Depends(get_db), user: User = _registry):
    try:
        row = sizing.get_sizing(db, permanent_id.upper())
    except sizing.SizingNotFoundError as exc:
        raise HTTPException(404, f"No sizing for {exc}") from exc
    assets = []
    for key in row.internal_asset_keys:
        asset = db.get(MfgSizingAsset, key)
        if asset:
            assets.append(
                {
                    "asset_key": asset.asset_key,
                    "dropbox_path": asset.dropbox_path,
                    "visibility": asset.visibility,
                    "expected_sha256": asset.expected_sha256,
                    "verify_state": asset.verify_state,
                    "title": asset.title,
                }
            )
    validation_register = []
    try:
        validation_register = sizing.load_validation_register(db)
    except Exception:
        validation_register = []
    return {
        "schema": "forge.sizing.internal.v1",
        "permanent_id": row.permanent_id,
        "dev_build": sizing.DEV_BUILD,
        "not_production_approved": True,
        "pattern_badge": "NOT CUT-READY: no seam allowance",
        "cut_badge": "FIRST SAMPLE ONLY",
        "assets": assets,
        "size_manufacturing_assets": row.size_manufacturing_assets,
        "validation_register": validation_register,
        "validation_summary": sizing.validation_summary(db),
        "handoff_validation_status": {
            "grading_geometry": "VERIFIED (per handoff)",
            "physical_sample": "PHYSICAL VALIDATION REQUIRED",
            "publishable": False,
        },
    }


@router.get("/internal/{permanent_id}/size/{size}")
def internal_size_trace(permanent_id: str, size: str, db: Session = Depends(get_db), user: User = _registry):
    try:
        row = sizing.get_sizing(db, permanent_id.upper())
    except sizing.SizingNotFoundError as exc:
        raise HTTPException(404, f"No sizing for {exc}") from exc
    trace = sizing.size_trace(db, row, size)
    if trace is None:
        raise HTTPException(404, "Unknown size")
    return trace


@router.get("/assets/{asset_key}/content")
def asset_content(asset_key: str, db: Session = Depends(get_db), user: User = _registry):
    asset = db.get(MfgSizingAsset, asset_key)
    if asset is None:
        raise HTTPException(404, "Unknown asset")
    if asset.visibility == "internal" and user.role not in ("staff", "admin"):
        raise HTTPException(404, "Not found")
    try:
        asset, raw = sizing.fetch_asset(db, asset_key, verify=bool(asset.expected_sha256))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=300"}
    if asset.verify_state == "mismatch":
        headers["X-Sizing-Integrity"] = "mismatch"
    return Response(content=raw, media_type=sizing.content_type(asset), headers=headers)


@router.post("/verify")
def verify_all(db: Session = Depends(get_db), user: User = _registry):
    sizing.ensure_tsh005_seed(db)
    return {"results": sizing.verify_assets(db)}