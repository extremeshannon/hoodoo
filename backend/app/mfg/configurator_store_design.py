"""Save designs from published storefront snapshots (not from draft state)."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.mfg.configurator import ConfiguratorError, design_for, save_design
from app.mfg.configurator_models import MfgConfigAsset, MfgConfigPublication, MfgSavedDesign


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


def issue_share_token(db: Session, design_id: UUID, customer_id: UUID, *, days: int = 30) -> dict:
    row = design_for(db, design_id, customer_id)
    selections = dict(row.selections or {})
    token = secrets.token_urlsafe(24)
    selections["share_token"] = token
    selections["share_expires_at"] = (datetime.now(UTC) + timedelta(days=max(1, min(days, 365)))).isoformat()
    row.selections = selections
    db.add(row)
    db.commit()
    return {"token": token, "expires_at": selections["share_expires_at"]}


def revoke_share_token(db: Session, design_id: UUID, customer_id: UUID) -> None:
    row = design_for(db, design_id, customer_id)
    selections = dict(row.selections or {})
    selections.pop("share_token", None)
    selections.pop("share_expires_at", None)
    row.selections = selections
    db.add(row)
    db.commit()


def shared_design_view(db: Session, token: str) -> dict:
    needle = (token or "").strip()
    if len(needle) < 16:
        raise ConfiguratorError("Shared design not found", 404)
    row = db.scalar(select(MfgSavedDesign).where(MfgSavedDesign.selections["share_token"].astext == needle))
    if row is None:
        raise ConfiguratorError("Shared design not found", 404)
    selections = row.selections or {}
    expires = selections.get("share_expires_at")
    if expires:
        try:
            if datetime.fromisoformat(str(expires).replace("Z", "+00:00")) < datetime.now(UTC):
                raise ConfiguratorError("This shared link has expired", 404)
        except ConfiguratorError:
            raise
        except ValueError:
            pass
    publication_id = selections.get("publication_id")
    product_id = None
    if publication_id:
        pub = db.get(MfgConfigPublication, UUID(str(publication_id)))
        if pub and pub.snapshot:
            product_id = pub.snapshot.get("product_id")
    return {
        "schema": "forge.configurator.shared.v1",
        "name": row.name,
        "product_id": product_id,
        "publication_id": publication_id,
        "publication_revision": selections.get("publication_revision"),
        "option_ids": selections.get("option_ids") or [],
        "colors": selections.get("colors") or {},
        "price_state": row.price_state,
        "price_total": None if row.price_total is None else str(row.price_total),
    }


def design_allows_publication_access(db: Session, publication_id: UUID, share_token: str) -> bool:
    needle = (share_token or "").strip()
    if len(needle) < 16:
        return False
    row = db.scalar(
        select(MfgSavedDesign).where(
            MfgSavedDesign.selections["share_token"].astext == needle,
            MfgSavedDesign.selections["publication_id"].astext == str(publication_id),
        )
    )
    if row is None:
        return False
    try:
        shared_design_view(db, needle)
    except ConfiguratorError:
        return False
    return True