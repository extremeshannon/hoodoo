"""Product configurator records.

The existing shop configurator is left in place. This module does not invent
GLB files, does not publish products, and does not trust a client-submitted price.
Saving a design does not consume inventory.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.mfg.configurator_models import (
    MfgConfigAsset,
    MfgConfigOption,
    MfgConfigPanel,
    MfgConfigProduct,
    MfgConfigRule,
    MfgMeasurement,
    MfgSavedDesign,
)
from app.mfg.models import MfgFileVersion, MfgProduct
from app.mfg.sales import create_quote, add_quote_line

CENT = Decimal("0.01")


class ConfiguratorError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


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


MODEL_ZONES = {
    "upc": {"shell", "cuff", "binding"},
    "garment": {"body"},
}


def add_model_revision(db: Session, config_id, file_version_id, family: str, zones: dict, test: bool, artwork_regions: dict):
    config = db.get(MfgConfigProduct, config_id, with_for_update=True, populate_existing=True)
    if config is None:
        raise ConfiguratorError("Configuration not found", 404)
    version = db.get(MfgFileVersion, file_version_id, with_for_update=True)
    if version is None or version.mime_type != "model/gltf-binary" or version.status == "archived":
        raise ConfiguratorError("Choose a stored GLB file revision")
    if not test and version.status != "approved":
        raise ConfiguratorError("Approve the GLB file revision before registering it", 409)
    if not MODEL_ZONES[family] <= zones.keys() or len(set(zones.values())) != len(zones):
        raise ConfiguratorError("Map each required zone to its own named material")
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
    db.commit()
    return row


def model_revision_payload(row):
    return {"id": row.id, "revision": row.revision, **row.model_contract}


def add_panel(db: Session, config_id, payload: dict) -> MfgConfigPanel:
    slot = (payload.get("material_slot") or "").strip() or None
    row = MfgConfigPanel(config_id=config_id, name=(payload.get("name") or "").strip(), material_slot=slot, locked=bool(payload.get("locked")))
    if not row.name:
        raise ConfiguratorError("A panel needs a name")
    if row.material_slot is None:
        raise ConfiguratorError("A panel needs a material slot before it can claim geometry")
    db.add(row)
    db.commit()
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


def publish(db: Session, config_id) -> MfgConfigProduct:
    row = db.get(MfgConfigProduct, config_id)
    if row is None:
        raise ConfiguratorError("Configuration not found", 404)
    raise ConfiguratorError("Public configurator publishing is not authorized", 409)


def readiness(db: Session, product_id) -> dict:
    config = db.scalar(select(MfgConfigProduct).where(MfgConfigProduct.product_id == product_id))
    if config is None:
        return {"state": "not_configured", "id": None, "published": False, "assets": 0, "options": [], "model_stored": False}
    assets = list(db.scalars(select(MfgConfigAsset).where(MfgConfigAsset.config_id == config.id)).all())
    options = list(db.scalars(select(MfgConfigOption).where(MfgConfigOption.config_id == config.id).order_by(MfgConfigOption.code)).all())
    model_stored = any(asset.kind in {"glb", "gltf"} and asset.uri and asset.status != "missing" for asset in assets)
    models = sorted((asset for asset in assets if asset.model_contract), key=lambda asset: asset.revision, reverse=True)
    return {
        "state": "value",
        "model_revisions": [model_revision_payload(asset) for asset in models],
        "id": config.id,
        "mode": config.mode,
        "published": config.published,
        "assets": len(assets),
        "missing_assets": sum(1 for asset in assets if asset.status == "missing"),
        "options": [{"id": option.id, "code": option.code, "name": option.name} for option in options],
        "model_stored": bool(models) or model_stored,
    }
