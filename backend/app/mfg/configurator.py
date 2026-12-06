"""Product configurator records.

The existing shop configurator is left in place. This module does not invent
GLB files, does not publish products, and does not trust a client-submitted price.
Saving a design does not consume inventory.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import select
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
from app.mfg.models import MfgProduct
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
    row = MfgSavedDesign(
        config_id=payload["config_id"],
        customer_id=payload["customer_id"],
        name=(payload.get("name") or "Saved design").strip(),
        selections={"option_ids": [str(item) for item in payload.get("option_ids") or []], "notes": payload.get("notes")},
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
    return {
        "state": "value",
        "id": config.id,
        "mode": config.mode,
        "published": config.published,
        "assets": len(assets),
        "missing_assets": sum(1 for asset in assets if asset.status == "missing"),
        "options": [{"id": option.id, "code": option.code, "name": option.name} for option in options],
        "model_stored": model_stored,
    }
