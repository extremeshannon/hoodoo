"""Versioned manufacturing job payload derived from saved designs (web-side contract)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.mfg.configurator import ConfiguratorError, specification
from app.mfg.configurator_models import MfgConfigProduct, MfgSavedDesign

SCHEMA = "forge.manufacturing.configuration.v1"


def build_manufacturing_configuration(db: Session, design_id) -> dict[str, Any]:
    design = db.get(MfgSavedDesign, design_id)
    if design is None:
        raise ConfiguratorError("Design not found", 404)
    config = db.get(MfgConfigProduct, design.config_id)
    if config is None:
        raise ConfiguratorError("Configuration not found", 404)
    spec = specification(db, design_id)
    selections = design.selections or {}
    return {
        "schema": SCHEMA,
        "design_id": str(design.id),
        "product_id": str(config.product_id),
        "config_id": str(config.id),
        "design_revision": design.revision,
        "asset_revision_id": str(design.asset_revision_id) if design.asset_revision_id else None,
        "option_ids": selections.get("option_ids") or [],
        "colors": selections.get("colors") or {},
        "artwork_placement": selections.get("artwork_placement"),
        "price_state": design.price_state,
        "price_total": None if design.price_total is None else str(design.price_total),
        "production_ready": spec.get("production_ready"),
        "missing": spec.get("missing") or [],
        "clo3d": {"status": "not_submitted", "connector": "hoodoo-clo3d"},
        "illustrator": {"status": "not_submitted", "connector": "hoodoo-illustrator"},
    }