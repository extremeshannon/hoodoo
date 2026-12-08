"""Save designs from published storefront snapshots (not from draft state)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.mfg.configurator import ConfiguratorError, save_design
from app.mfg.configurator_models import MfgConfigAsset, MfgConfigPublication


def save_published_design(db: Session, publication_id: UUID, payload: dict) -> dict:
    publication = db.get(MfgConfigPublication, publication_id)
    if publication is None or publication.status != "published":
        raise ConfiguratorError("Published configurator not found", 404)
    snap = publication.snapshot or {}
    asset_id = snap.get("model_asset_id")
    asset_revision_id = None
    if asset_id:
        asset = db.get(MfgConfigAsset, UUID(str(asset_id)))
        if asset is None or asset.config_id != publication.config_id:
            raise ConfiguratorError("Model revision not found for this publication", 404)
        asset_revision_id = asset.id
    body = {
        "config_id": publication.config_id,
        "customer_id": payload["customer_id"],
        "name": payload.get("name") or "Storefront design",
        "option_ids": payload.get("option_ids") or [],
        "colors": payload.get("colors") or {},
        "asset_revision_id": asset_revision_id,
        "prior_design_id": payload.get("prior_design_id"),
    }
    row = save_design(db, body)
    selections = dict(row.selections or {})
    selections["publication_id"] = str(publication_id)
    selections["publication_revision"] = publication.revision
    row.selections = selections
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "revision": row.revision,
        "price_state": row.price_state,
        "price_total": None if row.price_total is None else str(row.price_total),
    }