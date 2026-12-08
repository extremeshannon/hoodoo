"""Product configurator records.

The existing shop configurator is left in place. This module does not invent
GLB files, does not publish products, and does not trust a client-submitted price.
Saving a design does not consume inventory.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.mfg.configurator_models import (
    MfgConfigAsset,
    MfgConfigOption,
    MfgConfigPanel,
    MfgConfigProduct,
    MfgConfigPublication,
    MfgConfigRule,
    MfgMeasurement,
    MfgSavedDesign,
)
from app.mfg.models import MfgFileVersion, MfgProduct
from app.mfg.configurator_materials import panel_material_settings, panels_material_readiness
from app.mfg.sales import create_quote, add_quote_line

CENT = Decimal("0.01")


from app.mfg.configurator_errors import ConfiguratorError


def create_config(db: Session, payload: dict) -> MfgConfigProduct:
    if db.get(MfgProduct, payload.get("product_id")) is None:
        raise ConfiguratorError("Product not found", 404)
    mode = payload.get("mode") or "options"
    if mode not in {"full_3d", "flat_2d", "options", "quote_only"}:
        raise ConfiguratorError("Configurator mode is not configured")
    row = MfgConfigProduct(product_id=payload["product_id"], mode=mode, published=False, base_price=None if payload.get("base_price") in (None, "") else Decimal(str(payload["base_price"])))
    db.add(row)
    db.commit()
    return row


def add_asset(db: Session, config_id, payload: dict) -> MfgConfigAsset:
    if payload.get("kind") not in {"glb", "gltf", "texture", "preview"}:
        raise ConfiguratorError("Asset kind is not configured")
    uri = (payload.get("uri") or "").strip() or None
    row = MfgConfigAsset(config_id=config_id, kind=payload["kind"], uri=uri, status="draft" if uri else "missing")
    db.add(row)
    db.commit()
    return row


LEGACY_FAMILY_ZONES: dict[str, set[str]] = {
    "upc": {"shell", "cuff", "binding"},
    "garment": {"body"},
}


def _touch_draft(db: Session, config: MfgConfigProduct) -> None:
    config.draft_updated_at = datetime.now(UTC)
    db.add(config)


def _validate_zone_mapping(family: str, zones: dict[str, str], required_zones: list[str] | None) -> None:
    if not zones:
        raise ConfiguratorError("At least one zone-to-material mapping is required")
    if len(set(zones.values())) != len(zones):
        raise ConfiguratorError("Each zone must map to a distinct material name")
    if required_zones:
        required = set(required_zones)
    elif family in LEGACY_FAMILY_ZONES:
        required = LEGACY_FAMILY_ZONES[family]
    else:
        required = set(zones.keys())
    if set(zones.keys()) != required:
        missing = sorted(required - set(zones.keys()))
        extra = sorted(set(zones.keys()) - required)
        detail = []
        if missing:
            detail.append("missing " + ", ".join(missing))
        if extra:
            detail.append("unexpected " + ", ".join(extra))
        raise ConfiguratorError("Zone keys must match required zones (" + "; ".join(detail) + ")")


def add_model_revision(
    db: Session,
    config_id,
    file_version_id,
    family: str,
    zones: dict,
    test: bool,
    artwork_regions: dict,
    *,
    required_zones: list[str] | None = None,
):
    config = db.get(MfgConfigProduct, config_id, with_for_update=True, populate_existing=True)
    if config is None:
        raise ConfiguratorError("Configuration not found", 404)
    version = db.get(MfgFileVersion, file_version_id, with_for_update=True)
    if version is None or version.mime_type != "model/gltf-binary" or version.status == "archived":
        raise ConfiguratorError("Choose a stored GLB file revision")
    if not test and version.status != "approved":
        raise ConfiguratorError("Approve the GLB file revision before registering it", 409)
    family = family.strip().lower()
    _validate_zone_mapping(family, zones, required_zones)
    other = db.scalar(select(MfgConfigAsset.id).where(
        MfgConfigAsset.file_version_id == version.id, MfgConfigAsset.config_id != config.id
    ).limit(1))
    if other is not None:
        raise ConfiguratorError("This model revision belongs to another product", 409)
    existing = db.scalars(select(MfgConfigAsset).where(
        MfgConfigAsset.config_id == config.id, MfgConfigAsset.file_version_id.is_not(None)
    )).all()
    if any(asset.model_contract["family"] != family for asset in existing):
        raise ConfiguratorError("A product configuration keeps one model family", 409)
    for name, region in artwork_regions.items():
        if not name.strip() or region["zone"] not in zones or region["left"] + region["width"] > 1 or region["top"] + region["height"] > 1:
            raise ConfiguratorError("Artwork regions must lie within a mapped material's UV space")
    contract = {"family": family, "zones": zones, "test": test}
    if required_zones:
        contract["required_zones"] = list(required_zones)
    if artwork_regions:
        contract["artwork_regions"] = artwork_regions
    for asset in existing:
        if asset.file_version_id == version.id and asset.model_contract == contract:
            return asset
    current = db.scalar(select(func.max(MfgConfigAsset.revision)).where(MfgConfigAsset.config_id == config.id))
    row = MfgConfigAsset(
        config_id=config.id, kind="glb", revision=(current or 0) + 1, status="draft",
        file_version_id=version.id, model_contract=contract,
    )
    db.add(row)
    _touch_draft(db, config)
    db.commit()
    return row


def model_revision_payload(row):
    return {"id": row.id, "revision": row.revision, **row.model_contract}


def add_panel(db: Session, config_id, payload: dict) -> MfgConfigPanel:
    config = db.get(MfgConfigProduct, config_id)
    if config is None:
        raise ConfiguratorError("Configuration not found", 404)
    slot = (payload.get("material_slot") or "").strip() or None
    row = MfgConfigPanel(
        config_id=config_id,
        name=(payload.get("name") or "").strip(),
        material_slot=slot,
        locked=bool(payload.get("locked")),
        zone_code=(payload.get("zone_code") or "").strip() or None,
        customer_label=(payload.get("customer_label") or "").strip() or None,
        mesh_names=list(payload.get("mesh_names") or []),
        settings=dict(payload.get("settings") or {}),
    )
    if not row.name:
        raise ConfiguratorError("A panel needs a name")
    if row.material_slot is None:
        raise ConfiguratorError("A panel needs a material slot before it can claim geometry")
    db.add(row)
    _touch_draft(db, config)
    db.commit()
    return row


def panel_payload(row: MfgConfigPanel) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "material_slot": row.material_slot,
        "locked": row.locked,
        "zone_code": row.zone_code,
        "customer_label": row.customer_label,
        "mesh_names": row.mesh_names or [],
        "settings": row.settings or {},
    }


def list_panels(db: Session, config_id) -> list[dict]:
    rows = db.scalars(select(MfgConfigPanel).where(MfgConfigPanel.config_id == config_id).order_by(MfgConfigPanel.name)).all()
    return [panel_payload(row) for row in rows]


def append_panel_mesh(db: Session, panel_id, mesh_name: str) -> MfgConfigPanel:
    label = (mesh_name or "").strip()
    if not label:
        raise ConfiguratorError("A mesh name is required")
    row = db.get(MfgConfigPanel, panel_id, with_for_update=True)
    if row is None:
        raise ConfiguratorError("Panel not found", 404)
    config = db.get(MfgConfigProduct, row.config_id)
    meshes = list(row.mesh_names or [])
    if label not in meshes:
        meshes.append(label)
    row.mesh_names = meshes
    if not row.material_slot:
        row.material_slot = label
    db.add(row)
    if config:
        _touch_draft(db, config)
    db.commit()
    db.refresh(row)
    return row


def update_panel(db: Session, panel_id, payload: dict) -> MfgConfigPanel:
    row = db.get(MfgConfigPanel, panel_id, with_for_update=True)
    if row is None:
        raise ConfiguratorError("Panel not found", 404)
    config = db.get(MfgConfigProduct, row.config_id)
    if "name" in payload and payload["name"] is not None:
        name = str(payload["name"]).strip()
        if name:
            row.name = name
    if "material_slot" in payload:
        slot = (payload.get("material_slot") or "").strip() or None
        if slot is None:
            raise ConfiguratorError("A panel needs a material slot before it can claim geometry")
        row.material_slot = slot
    if "zone_code" in payload:
        row.zone_code = (payload.get("zone_code") or "").strip() or None
    if "customer_label" in payload:
        row.customer_label = (payload.get("customer_label") or "").strip() or None
    if "mesh_names" in payload and payload["mesh_names"] is not None:
        row.mesh_names = list(payload["mesh_names"])[:64]
    if "locked" in payload:
        row.locked = bool(payload["locked"])
    db.add(row)
    if config:
        _touch_draft(db, config)
    db.commit()
    db.refresh(row)
    return row


def add_option(db: Session, config_id, payload: dict) -> MfgConfigOption:
    row = MfgConfigOption(config_id=config_id, code=(payload.get("code") or "").strip().upper(), name=(payload.get("name") or "").strip(), price_delta=Decimal(str(payload.get("price_delta") or 0)), required=bool(payload.get("required")))
    db.add(row)
    db.commit()
    return row


def add_rule(db: Session, config_id, payload: dict) -> MfgConfigRule:
    row = MfgConfigRule(config_id=config_id, left_option_id=payload["left_option_id"], right_option_id=payload["right_option_id"], relation="incompatible")
    db.add(row)
    db.commit()
    return row


def _selected(db: Session, config_id, option_ids: list) -> list[MfgConfigOption]:
    rows = list(db.scalars(select(MfgConfigOption).where(MfgConfigOption.id.in_(option_ids or []))).all())
    if len(rows) != len(set(option_ids or [])):
        raise ConfiguratorError("An option does not belong to this configuration", 404)
    rules = list(db.scalars(select(MfgConfigRule).where(MfgConfigRule.config_id == config_id)).all())
    chosen = {row.id for row in rows}
    for rule in rules:
        if rule.left_option_id in chosen and rule.right_option_id in chosen:
            raise ConfiguratorError("Those options cannot be combined", 409)
    return rows


def price_configuration(db: Session, config_id, option_ids: list, client_price=None) -> dict:
    config = db.get(MfgConfigProduct, config_id)
    if config is None:
        raise ConfiguratorError("Configuration not found", 404)
    if config.mode == "quote_only" or config.base_price is None:
        return {"price_state": "quote_required", "total": None, "client_price_ignored": client_price is not None}
    options = _selected(db, config.id, option_ids)
    total = Decimal(config.base_price) + sum((Decimal(row.price_delta) for row in options), Decimal("0"))
    return {"price_state": "fixed", "total": str(total.quantize(CENT, rounding=ROUND_HALF_UP)), "client_price_ignored": True}


def save_design(db: Session, payload: dict) -> MfgSavedDesign:
    priced = price_configuration(db, payload["config_id"], payload.get("option_ids") or [], payload.get("client_price"))
    if "<script" in str(payload.get("notes") or "").lower():
        raise ConfiguratorError("That note was rejected")
    prior = None
    if payload.get("prior_design_id"):
        prior = db.get(MfgSavedDesign, payload["prior_design_id"], with_for_update=True)
        if prior is None or prior.config_id != payload["config_id"] or prior.customer_id != payload["customer_id"]:
            raise ConfiguratorError("Previous design revision not found", 404)
        if db.scalar(select(MfgSavedDesign.id).where(MfgSavedDesign.prior_design_id == prior.id)):
            raise ConfiguratorError("This design has a newer revision", 409)
    asset = None
    colors = payload.get("colors") or {}
    placement = payload.get("artwork_placement")
    if payload.get("asset_revision_id"):
        asset = db.get(MfgConfigAsset, payload["asset_revision_id"])
        if asset is None or asset.config_id != payload["config_id"] or not asset.model_contract:
            raise ConfiguratorError("Model revision not found for this product", 404)
        if any(zone not in asset.model_contract["zones"] for zone in colors):
            raise ConfiguratorError("A color targets an unknown model zone")
        if placement and placement["zone"] not in asset.model_contract["zones"]:
            raise ConfiguratorError("Artwork targets an unknown model zone")
    elif colors or placement:
        raise ConfiguratorError("Color and artwork selections require a model revision")
    if placement and placement.get("artwork_version_id"):
        from app.mfg.proofs import ProofError, authorize_association

        region = asset.model_contract.get("artwork_regions", {}).get(placement["region"])
        artwork = db.get(MfgFileVersion, placement["artwork_version_id"])
        if not region or region["zone"] != placement["zone"]:
            raise ConfiguratorError("Select an artwork region from this model revision")
        if artwork is None or artwork.status == "archived" or artwork.mime_type not in {"image/png", "image/jpeg", "image/webp"}:
            raise ConfiguratorError("Select a stored PNG, JPEG or WebP artwork version")
        try:
            authorize_association(db, payload["customer_id"], {artwork.file_id})
        except ProofError as exc:
            raise ConfiguratorError(str(exc), exc.status_code) from exc
        placement = {**placement, "artwork_version_id": str(artwork.id)}
    row = MfgSavedDesign(
        config_id=payload["config_id"],
        customer_id=payload["customer_id"],
        name=(payload.get("name") or "Saved design").strip(),
        asset_revision_id=asset.id if asset else None,
        prior_design_id=prior.id if prior else None,
        revision=prior.revision + 1 if prior else 1,
        selections={
            "option_ids": [str(item) for item in payload.get("option_ids") or []],
            "notes": payload.get("notes"),
            "colors": colors,
            "artwork_placement": placement,
        },
        price_total=None if priced["total"] is None else Decimal(priced["total"]),
        price_state=priced["price_state"],
    )
    db.add(row)
    db.commit()
    return row


def design_for(db: Session, design_id, customer_id) -> MfgSavedDesign:
    row = db.get(MfgSavedDesign, design_id)
    if row is None or str(row.customer_id) != str(customer_id):
        raise ConfiguratorError("Design not found", 404)
    return row


def approve_design(db: Session, design_id) -> MfgSavedDesign:
    row = db.get(MfgSavedDesign, design_id)
    if row is None:
        raise ConfiguratorError("Design not found", 404)
    asset = db.get(MfgConfigAsset, row.asset_revision_id) if row.asset_revision_id else None
    if asset and asset.model_contract and asset.model_contract["test"]:
        raise ConfiguratorError("A TEST model cannot be approved for production", 409)
    row.status = "approved"
    db.commit()
    return row


def update_design(db: Session, design_id, payload: dict) -> MfgSavedDesign:
    row = db.get(MfgSavedDesign, design_id)
    if row is None:
        raise ConfiguratorError("Design not found", 404)
    if row.status == "approved":
        raise ConfiguratorError("An approved design cannot be edited. Save a new revision.", 409)
    if "name" in payload and payload["name"]:
        row.name = payload["name"]
    db.commit()
    return row


def save_measurement(db: Session, payload: dict) -> MfgMeasurement:
    row = MfgMeasurement(customer_id=payload["customer_id"], name=(payload.get("name") or "Measurements").strip(), payload=payload.get("payload") or {})
    db.add(row)
    db.commit()
    return row


def measurement_for(db: Session, measurement_id, customer_id) -> MfgMeasurement:
    row = db.get(MfgMeasurement, measurement_id)
    if row is None or str(row.customer_id) != str(customer_id):
        raise ConfiguratorError("Measurement profile not found", 404)
    return row


def specification(db: Session, design_id) -> dict:
    design = db.get(MfgSavedDesign, design_id)
    if design is None:
        raise ConfiguratorError("Design not found", 404)
    config = db.get(MfgConfigProduct, design.config_id)
    assets = list(db.scalars(select(MfgConfigAsset).where(MfgConfigAsset.config_id == config.id, MfgConfigAsset.status == "approved")).all())
    missing = []
    if config.mode == "full_3d" and not any(asset.kind == "glb" and asset.uri for asset in assets):
        missing.append("approved GLB asset")
    if design.status != "approved":
        missing.append("customer approval")
    return {
        "design_id": design.id,
        "product_id": config.product_id,
        "revision": design.revision,
        "price_state": design.price_state,
        "price_total": None if design.price_total is None else str(design.price_total),
        "selections": design.selections,
        "missing": missing,
        "production_ready": not missing,
        "inventory_consumed": False,
    }


def design_quote(db: Session, design_id) -> dict:
    design = db.get(MfgSavedDesign, design_id)
    spec = specification(db, design_id)
    quote = create_quote(db, {"customer_id": design.customer_id, "notes": f"Configurator design {design.id}. Not sent."})
    result = {"quote_id": quote.id, "number": quote.number, "sent": False, "production_ready": spec["production_ready"], "price_state": design.price_state}
    if design.price_total is None:
        result["priced_line"] = False
        return result
    config = db.get(MfgConfigProduct, design.config_id)
    add_quote_line(db, quote.id, {
        "kind": "custom",
        "product_id": config.product_id,
        "description": design.name,
        "quantity": "1",
        "unit_price": design.price_total,
        "taxable": True,
    })
    result["priced_line"] = True
    return result


def _latest_model_asset(db: Session, config_id) -> MfgConfigAsset | None:
    assets = list(
        db.scalars(
            select(MfgConfigAsset).where(MfgConfigAsset.config_id == config_id, MfgConfigAsset.model_contract.is_not(None))
        ).all()
    )
    return max(assets, key=lambda asset: asset.revision) if assets else None


def build_snapshot(db: Session, config: MfgConfigProduct, model_asset: MfgConfigAsset | None) -> dict:
    options = list(db.scalars(select(MfgConfigOption).where(MfgConfigOption.config_id == config.id)).all())
    rules = list(db.scalars(select(MfgConfigRule).where(MfgConfigRule.config_id == config.id)).all())
    panels = list(db.scalars(select(MfgConfigPanel).where(MfgConfigPanel.config_id == config.id)).all())
    return {
        "schema": "forge.configurator.snapshot.v1",
        "product_id": str(config.product_id),
        "config_id": str(config.id),
        "mode": config.mode,
        "base_price": None if config.base_price is None else str(config.base_price),
        "model_asset_id": None if model_asset is None else str(model_asset.id),
        "model_contract": None if model_asset is None else model_asset.model_contract,
        "options": [
            {"id": str(option.id), "code": option.code, "name": option.name, "price_delta": str(option.price_delta), "required": option.required}
            for option in options
        ],
        "rules": [
            {"left_option_id": str(rule.left_option_id), "right_option_id": str(rule.right_option_id), "relation": rule.relation}
            for rule in rules
        ],
        "panels": [
            {**panel_payload(panel), "materials": panel_material_settings(db, panel)}
            for panel in panels
        ],
    }


def validate_for_publication(db: Session, config: MfgConfigProduct, *, storefront_visible: bool) -> dict:
    errors: list[str] = []
    model_asset = _latest_model_asset(db, config.id)
    if config.mode == "full_3d" and model_asset is None:
        errors.append("A GLB model revision is required for full_3d mode")
    if config.mode == "full_3d" and config.base_price is None:
        errors.append("Base price must be set before publication")
    if model_asset and model_asset.model_contract and model_asset.model_contract.get("test"):
        if storefront_visible:
            errors.append("TEST fixture models cannot be storefront visible")
    panels = list(db.scalars(select(MfgConfigPanel).where(MfgConfigPanel.config_id == config.id)).all())
    if model_asset and not panels:
        errors.append("At least one customizable zone (panel) should be defined")
    ready = readiness(db, config.product_id)
    if storefront_visible and ready.get("readiness_score", 0) < 40:
        errors.append("Readiness score is below the minimum for storefront visibility")
    return {"ok": not errors, "errors": errors, "readiness": ready}


def publish(
    db: Session,
    config_id,
    publisher_id: UUID | None,
    *,
    storefront_visible: bool = False,
) -> MfgConfigPublication:
    config = db.get(MfgConfigProduct, config_id, with_for_update=True)
    if config is None:
        raise ConfiguratorError("Configuration not found", 404)
    validation = validate_for_publication(db, config, storefront_visible=storefront_visible)
    if not validation["ok"]:
        raise ConfiguratorError("; ".join(validation["errors"]), 409)
    model_asset = _latest_model_asset(db, config.id)
    current = db.scalar(select(func.max(MfgConfigPublication.revision)).where(MfgConfigPublication.config_id == config.id))
    snapshot = build_snapshot(db, config, model_asset)
    snapshot["validation"] = validation["readiness"]
    if storefront_visible:
        for prior in db.scalars(
            select(MfgConfigPublication).where(
                MfgConfigPublication.config_id == config.id,
                MfgConfigPublication.status == "published",
                MfgConfigPublication.storefront_visible.is_(True),
            )
        ).all():
            prior.storefront_visible = False
    row = MfgConfigPublication(
        config_id=config.id,
        revision=(current or 0) + 1,
        snapshot=snapshot,
        storefront_visible=storefront_visible,
        status="published",
        published_by_id=publisher_id,
    )
    db.add(row)
    config.published = True
    _touch_draft(db, config)
    db.commit()
    db.refresh(row)
    return row


def list_publications(db: Session, config_id) -> list[dict]:
    rows = db.scalars(
        select(MfgConfigPublication).where(MfgConfigPublication.config_id == config_id).order_by(MfgConfigPublication.revision.desc())
    ).all()
    return [
        {
            "id": row.id,
            "revision": row.revision,
            "storefront_visible": row.storefront_visible,
            "status": row.status,
            "published_at": row.published_at.isoformat(),
        }
        for row in rows
    ]


def archive_publication(db: Session, publication_id) -> MfgConfigPublication:
    row = db.get(MfgConfigPublication, publication_id, with_for_update=True)
    if row is None:
        raise ConfiguratorError("Publication not found", 404)
    row.status = "archived"
    row.storefront_visible = False
    config = db.get(MfgConfigProduct, row.config_id)
    if config:
        still = db.scalar(
            select(MfgConfigPublication.id).where(
                MfgConfigPublication.config_id == config.id,
                MfgConfigPublication.status == "published",
            ).limit(1)
        )
        config.published = still is not None
    db.commit()
    return row


def latest_published_publication_for_product(db: Session, product_id) -> MfgConfigPublication | None:
    config = db.scalar(select(MfgConfigProduct).where(MfgConfigProduct.product_id == product_id))
    if config is None:
        return None
    return db.scalar(
        select(MfgConfigPublication)
        .where(
            MfgConfigPublication.config_id == config.id,
            MfgConfigPublication.status == "published",
        )
        .order_by(MfgConfigPublication.revision.desc())
        .limit(1)
    )


def storefront_publication_for_product(db: Session, product_id) -> MfgConfigPublication | None:
    config = db.scalar(select(MfgConfigProduct).where(MfgConfigProduct.product_id == product_id))
    if config is None:
        return None
    return db.scalar(
        select(MfgConfigPublication)
        .where(
            MfgConfigPublication.config_id == config.id,
            MfgConfigPublication.status == "published",
            MfgConfigPublication.storefront_visible.is_(True),
        )
        .order_by(MfgConfigPublication.revision.desc())
        .limit(1)
    )


def public_snapshot_view(publication: MfgConfigPublication) -> dict:
    snap = dict(publication.snapshot)
    snap.pop("validation", None)
    return {
        "schema": "forge.configurator.public.v1",
        "publication_id": str(publication.id),
        "revision": publication.revision,
        "published_at": publication.published_at.isoformat(),
        "snapshot": snap,
    }


def _admin_section_status(*, present: bool, partial: bool = False) -> str:
    if present and not partial:
        return "ready"
    if present or partial:
        return "partial"
    return "missing"


def readiness(db: Session, product_id) -> dict:
    """Staff dashboard snapshot for the product 3D configurator tab."""
    config = db.scalar(select(MfgConfigProduct).where(MfgConfigProduct.product_id == product_id))
    if config is None:
        return {
            "state": "not_configured",
            "readiness_status": "not_configured",
            "readiness_score": 0,
            "id": None,
            "published": False,
            "assets": 0,
            "options": [],
            "panels": [],
            "rules_count": 0,
            "model_stored": False,
            "sections": _readiness_sections(False, False, False, False, False, False, False),
        }
    assets = list(db.scalars(select(MfgConfigAsset).where(MfgConfigAsset.config_id == config.id)).all())
    options = list(db.scalars(select(MfgConfigOption).where(MfgConfigOption.config_id == config.id).order_by(MfgConfigOption.code)).all())
    panels = list(db.scalars(select(MfgConfigPanel).where(MfgConfigPanel.config_id == config.id).order_by(MfgConfigPanel.name)).all())
    rules_count = db.scalar(select(func.count()).select_from(MfgConfigRule).where(MfgConfigRule.config_id == config.id)) or 0
    model_stored = any(asset.kind in {"glb", "gltf"} and asset.uri and asset.status != "missing" for asset in assets)
    models = sorted((asset for asset in assets if asset.model_contract), key=lambda asset: asset.revision, reverse=True)
    model_payloads = [model_revision_payload(asset) for asset in models]
    has_models = bool(model_payloads) or model_stored
    has_test_only = any(item.get("test") for item in model_payloads) and not any(not item.get("test") for item in model_payloads)
    has_pricing = config.base_price is not None
    material_status = panels_material_readiness(panels)
    sections = _readiness_sections(
        True, has_models, bool(options), bool(panels), rules_count > 0, has_pricing, config.published, material_status
    )
    score = sum(12 for section in sections if section["status"] == "ready") + sum(6 for section in sections if section["status"] == "partial")
    if config.published:
        readiness_status = "published"
    elif has_test_only:
        readiness_status = "testing"
    elif not has_models:
        readiness_status = "missing_assets"
    elif score < 40:
        readiness_status = "development"
    else:
        readiness_status = "ready_for_review"
    return {
        "state": readiness_status,
        "readiness_status": readiness_status,
        "readiness_score": min(score, 100),
        "model_revisions": model_payloads,
        "id": config.id,
        "mode": config.mode,
        "published": config.published,
        "assets": len(assets),
        "missing_assets": sum(1 for asset in assets if asset.status == "missing"),
        "options": [{"id": option.id, "code": option.code, "name": option.name} for option in options],
        "panels": [
            {**panel_payload(panel), "materials": panel_material_settings(db, panel)}
            for panel in panels
        ],
        "rules_count": int(rules_count),
        "model_stored": has_models,
        "sections": sections,
        "publications": list_publications(db, config.id),
        "draft_updated_at": config.draft_updated_at.isoformat() if config.draft_updated_at else None,
        "storefront_visible": db.scalar(
            select(MfgConfigPublication.id).where(
                MfgConfigPublication.config_id == config.id,
                MfgConfigPublication.storefront_visible.is_(True),
                MfgConfigPublication.status == "published",
            ).limit(1)
        )
        is not None,
    }


def _readiness_sections(
    has_config: bool,
    has_models: bool,
    has_options: bool,
    has_panels: bool,
    has_rules: bool,
    has_pricing: bool,
    published: bool,
    material_status: str = "missing",
) -> list[dict]:
    """Maps spec §5 dashboard sections to stored records (not future UI tabs)."""
    return [
        {"id": "overview", "label": "Overview", "status": _admin_section_status(present=has_config)},
        {"id": "models", "label": "3D Models", "status": _admin_section_status(present=has_models)},
        {"id": "zones", "label": "Customizable Zones", "status": _admin_section_status(present=has_panels, partial=has_models and not has_panels)},
        {"id": "materials", "label": "Materials", "status": material_status},
        {
            "id": "colors",
            "label": "Color Library",
            "status": "partial" if material_status == "ready" else "missing",
        },
        {"id": "options", "label": "Product Options", "status": _admin_section_status(present=has_options)},
        {"id": "templates", "label": "Design Templates", "status": "missing"},
        {"id": "artwork", "label": "Artwork Rules", "status": _admin_section_status(present=has_models, partial=has_models)},
        {"id": "sizing", "label": "Sizing", "status": "partial"},
        {"id": "pricing", "label": "Pricing Rules", "status": _admin_section_status(present=has_pricing, partial=has_options and not has_pricing)},
        {"id": "manufacturing", "label": "Manufacturing Mapping", "status": "missing"},
        {"id": "preview", "label": "Customer Preview", "status": _admin_section_status(present=has_models, partial=has_models)},
        {"id": "validation", "label": "Validation", "status": _admin_section_status(present=has_rules, partial=has_options and not has_rules)},
        {"id": "publishing", "label": "Publishing", "status": _admin_section_status(present=published, partial=has_config and not published)},
        {"id": "history", "label": "Revision History", "status": _admin_section_status(present=has_models)},
    ]
