"""Bind configurator zones to the Material Library (no duplicate material database)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.mfg.configurator_errors import ConfiguratorError
from app.mfg.configurator_models import MfgConfigPanel
from app.mfg.models import MfgMaterial, MfgMaterialVariant

SETTINGS_MATERIAL_VARIANT = "material_variant_id"
SETTINGS_ALLOWED_VARIANTS = "allowed_material_variant_ids"
SETTINGS_UPGRADE_PRICE = "material_upgrade_price"


def _variant(db: Session, variant_id: UUID) -> MfgMaterialVariant:
    row = db.get(MfgMaterialVariant, variant_id)
    if row is None or not row.active:
        raise ConfiguratorError("Material variant not found", 404)
    return row


def public_variant_view(db: Session, variant_id: UUID) -> dict:
    variant = _variant(db, variant_id)
    material = db.get(MfgMaterial, variant.material_id)
    if material is None or material.status != "active":
        raise ConfiguratorError("Material is not approved for storefront use", 404)
    return {
        "material_variant_id": str(variant.id),
        "material_id": str(material.id),
        "material_code": material.code,
        "material_name": material.name,
        "variant_code": variant.code,
        "color_name": variant.color,
        "width": None if variant.width is None else str(variant.width),
        "width_unit": variant.width_unit,
    }


def panel_material_settings(db: Session, panel: MfgConfigPanel) -> dict:
    settings = dict(panel.settings or {})
    out: dict = {}
    default_id = settings.get(SETTINGS_MATERIAL_VARIANT)
    if default_id:
        try:
            out["default"] = public_variant_view(db, UUID(str(default_id)))
        except ConfiguratorError:
            out["default"] = {"error": "invalid_material_variant"}
    allowed = settings.get(SETTINGS_ALLOWED_VARIANTS) or []
    choices: list[dict] = []
    for item in allowed:
        try:
            choices.append(public_variant_view(db, UUID(str(item))))
        except ConfiguratorError:
            continue
    if choices:
        out["choices"] = choices
    upgrade = settings.get(SETTINGS_UPGRADE_PRICE)
    if upgrade not in (None, ""):
        out["upgrade_price"] = str(upgrade)
    return out


def assign_panel_material(
    db: Session,
    panel_id,
    *,
    material_variant_id: UUID | None,
    allowed_material_variant_ids: list[UUID] | None = None,
    material_upgrade_price: str | None = None,
) -> MfgConfigPanel:
    panel = db.get(MfgConfigPanel, panel_id, with_for_update=True)
    if panel is None:
        raise ConfiguratorError("Panel not found", 404)
    settings = dict(panel.settings or {})
    if material_variant_id is not None:
        _variant(db, material_variant_id)
        settings[SETTINGS_MATERIAL_VARIANT] = str(material_variant_id)
    if allowed_material_variant_ids is not None:
        for vid in allowed_material_variant_ids:
            _variant(db, vid)
        settings[SETTINGS_ALLOWED_VARIANTS] = [str(v) for v in allowed_material_variant_ids]
    if material_upgrade_price is not None:
        settings[SETTINGS_UPGRADE_PRICE] = material_upgrade_price
    panel.settings = settings
    db.add(panel)
    db.commit()
    db.refresh(panel)
    return panel


def panels_material_readiness(panels: list[MfgConfigPanel]) -> str:
    if not panels:
        return "missing"
    assigned = sum(1 for p in panels if (p.settings or {}).get(SETTINGS_MATERIAL_VARIANT))
    if assigned == 0:
        return "missing"
    if assigned < len(panels):
        return "partial"
    return "ready"