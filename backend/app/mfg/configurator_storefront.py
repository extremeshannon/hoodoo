"""Storefront cart pricing for published configurator snapshots."""

from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.mfg.configurator import ConfiguratorError, price_configuration
from app.mfg.configurator_models import MfgConfigPublication
from app.mfg.models import MfgProductRetailLink
from app.models import Product
from app.pricing import PricingError

FORGE_KEY = "forge_configurator"


def retail_slug_for_mfg_product(db: Session, mfg_product_id) -> str | None:
    link = db.scalar(select(MfgProductRetailLink).where(MfgProductRetailLink.product_id == mfg_product_id))
    if link is None:
        return None
    product = db.get(Product, link.retail_product_id)
    return None if product is None else product.slug


def _load_publication(db: Session, publication_id: UUID) -> MfgConfigPublication:
    row = db.get(MfgConfigPublication, publication_id)
    if row is None or row.status != "published":
        raise PricingError("Published configurator not found")
    return row


def price_forge_cart_line(db: Session, retail_product: Product, forge: dict) -> tuple[Decimal, str, int | None]:
    publication_id = forge.get("publication_id")
    if not publication_id:
        raise PricingError("publication_id is required")
    publication = _load_publication(db, UUID(str(publication_id)))
    snap = publication.snapshot or {}
    mfg_product_id = snap.get("product_id")
    link = db.scalar(select(MfgProductRetailLink).where(MfgProductRetailLink.retail_product_id == retail_product.id))
    if link is None or str(link.product_id) != str(mfg_product_id):
        raise PricingError("Product does not match this configuration")
    option_ids = [UUID(str(item)) for item in forge.get("option_ids") or []]
    priced = price_configuration(db, publication.config_id, option_ids, forge.get("client_price"))
    if priced.get("price_state") != "fixed" or priced.get("total") is None:
        raise PricingError("This configuration requires a quote")
    unit = Decimal(str(priced["total"]))
    parts = [retail_product.name, f"config r{publication.revision}"]
    options = {str(o["id"]): o for o in snap.get("options") or []}
    for oid in option_ids:
        opt = options.get(str(oid))
        if opt:
            parts.append(opt.get("name") or opt.get("code"))
    colors = forge.get("colors") or {}
    if isinstance(colors, dict) and colors:
        parts.append("colors: " + ", ".join(sorted(colors.keys())))
    label = " · ".join(parts)
    return unit, label, None


def build_cart_configuration(publication_id: UUID, option_ids: list, colors: dict | None) -> dict:
    return {
        FORGE_KEY: {
            "publication_id": str(publication_id),
            "option_ids": [str(item) for item in option_ids],
            "colors": colors or {},
        }
    }


def freeze_forge_configuration(db: Session, configuration: dict) -> dict:
    """Immutable order snapshot fields for forge_configurator cart lines."""
    if not isinstance(configuration, dict):
        return configuration
    forge = configuration.get(FORGE_KEY)
    if not isinstance(forge, dict) or not forge.get("publication_id"):
        return configuration
    publication = _load_publication(db, UUID(str(forge["publication_id"])))
    snap = publication.snapshot or {}
    option_ids = [str(item) for item in forge.get("option_ids") or []]
    priced = price_configuration(
        db,
        publication.config_id,
        [UUID(item) for item in option_ids],
        None,
    )
    frozen = {
        **forge,
        "publication_revision": publication.revision,
        "published_at": publication.published_at.isoformat(),
        "product_id": snap.get("product_id"),
        "config_id": snap.get("config_id"),
        "option_ids": option_ids,
        "colors": dict(forge.get("colors") or {}),
        "price_state": priced.get("price_state"),
        "price_total": priced.get("total"),
    }
    return {**configuration, FORGE_KEY: frozen}