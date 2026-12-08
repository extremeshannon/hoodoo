"""Published configurator snapshots for the HoodooAK storefront (drafts never exposed)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user_optional, session_user
from app.mfg.configurator import (
    ConfiguratorError,
    price_configuration,
    public_snapshot_view,
    storefront_publication_for_product,
)
from app.mfg.configurator_storefront import build_cart_configuration, retail_slug_for_mfg_product
from app.mfg.configurator_models import MfgConfigAsset, MfgConfigPublication, MfgConfigProduct
from app.mfg.models import MfgProduct
from app.routers.mfg import file_version_response

router = APIRouter(prefix="/store/configurator", tags=["store-configurator"])


@router.get("/products/{product_id}")
def get_published_product_configurator(product_id: UUID, db: Session = Depends(get_db)):
    if db.get(MfgProduct, product_id) is None:
        raise HTTPException(status_code=404, detail="Product not found")
    publication = storefront_publication_for_product(db, product_id)
    if publication is None:
        raise HTTPException(status_code=404, detail="No published configurator")
    view = public_snapshot_view(publication)
    snap = view.get("snapshot") or {}
    product_uuid = snap.get("product_id")
    if product_uuid:
        slug = retail_slug_for_mfg_product(db, product_uuid)
        if slug:
            view["retail_product_slug"] = slug
    return view


@router.get("/publications/{publication_id}/model")
def get_published_model(publication_id: UUID, db: Session = Depends(get_db)):
    publication = db.get(MfgConfigPublication, publication_id)
    if publication is None or publication.status != "published" or not publication.storefront_visible:
        raise HTTPException(status_code=404, detail="Model not found")
    asset_id = publication.snapshot.get("model_asset_id")
    if not asset_id:
        raise HTTPException(status_code=404, detail="Model not found")
    row = db.get(MfgConfigAsset, UUID(str(asset_id)))
    if row is None or row.file_version_id is None:
        raise HTTPException(status_code=404, detail="Model not found")
    response = file_version_response(db, row.file_version_id)
    response.headers["Cache-Control"] = "public, max-age=3600"
    return response


@router.post("/publications/{publication_id}/price")
def post_public_price(publication_id: UUID, body: dict, db: Session = Depends(get_db)):
    publication = db.get(MfgConfigPublication, publication_id)
    if publication is None or not publication.storefront_visible or publication.status != "published":
        raise HTTPException(status_code=404, detail="Configurator not found")
    config = db.get(MfgConfigProduct, publication.config_id)
    if config is None:
        raise HTTPException(status_code=404, detail="Configurator not found")
    option_ids = [UUID(str(item)) for item in body.get("option_ids") or []]
    try:
        return price_configuration(db, config.id, option_ids, body.get("client_price"))
    except ConfiguratorError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/publications/{publication_id}/cart-configuration")
def post_cart_configuration(
    publication_id: UUID,
    body: dict,
    db: Session = Depends(get_db),
    user=Depends(get_current_user_optional),
):
    publication = db.get(MfgConfigPublication, publication_id)
    if publication is None or publication.status != "published":
        raise HTTPException(status_code=404, detail="Configurator not found")
    if not publication.storefront_visible and session_user(user) is None:
        raise HTTPException(status_code=404, detail="Configurator not found")
    option_ids = body.get("option_ids") or []
    colors = body.get("colors") or {}
    return build_cart_configuration(publication_id, option_ids, colors)