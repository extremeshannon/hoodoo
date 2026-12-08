"""Published configurator snapshots for the HoodooAK storefront (drafts never exposed)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user_optional, require_staff
from app.models import User
from app.mfg.configurator import (
    ConfiguratorError,
    latest_published_publication_for_product,
    price_configuration,
    public_snapshot_view,
    storefront_publication_for_product,
)
from app.mfg.configurator_store_design import (
    design_allows_publication_access,
    issue_share_token,
    revoke_share_token,
    save_published_design,
    shared_design_view,
)
from app.mfg.configurator_storefront import build_cart_configuration, retail_slug_for_mfg_product
from app.mfg.configurator import design_for
from app.mfg.configurator_models import MfgConfigAsset, MfgConfigPublication, MfgConfigProduct
from app.mfg.models import MfgProduct
from app.routers.mfg import file_version_response

router = APIRouter(prefix="/store/configurator", tags=["store-configurator"])


class StoreDesignIn(BaseModel):
    customer_id: UUID
    name: str = Field(min_length=1, max_length=255)
    option_ids: list[UUID] = Field(default_factory=list, max_length=64)
    colors: dict = Field(default_factory=dict)
    prior_design_id: UUID | None = None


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


@router.get("/products/{product_id}/staff-snapshot")
def get_staff_product_snapshot(product_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_staff)):
    if db.get(MfgProduct, product_id) is None:
        raise HTTPException(status_code=404, detail="Product not found")
    publication = latest_published_publication_for_product(db, product_id)
    if publication is None:
        raise HTTPException(status_code=404, detail="No published configurator revision")
    view = public_snapshot_view(publication)
    view["staff_preview"] = True
    snap = view.get("snapshot") or {}
    product_uuid = snap.get("product_id")
    if product_uuid:
        slug = retail_slug_for_mfg_product(db, product_uuid)
        if slug:
            view["retail_product_slug"] = slug
    return view


@router.get("/shared/{token}/configurator")
def get_shared_configurator_bundle(token: str, db: Session = Depends(get_db)):
    try:
        shared = shared_design_view(db, token)
    except ConfiguratorError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    if not shared.get("publication_id"):
        raise HTTPException(status_code=404, detail="Configurator not found")
    publication = db.get(MfgConfigPublication, UUID(str(shared["publication_id"])))
    if publication is None or publication.status != "published":
        raise HTTPException(status_code=404, detail="Configurator not found")
    view = public_snapshot_view(publication)
    view["shared_design"] = shared
    snap = view.get("snapshot") or {}
    product_uuid = snap.get("product_id")
    if product_uuid:
        slug = retail_slug_for_mfg_product(db, product_uuid)
        if slug:
            view["retail_product_slug"] = slug
    return view


@router.get("/publications/{publication_id}/model")
def get_published_model(
    publication_id: UUID,
    db: Session = Depends(get_db),
    user=Depends(get_current_user_optional),
    share: str | None = None,
):
    publication = db.get(MfgConfigPublication, publication_id)
    if publication is None or publication.status != "published":
        raise HTTPException(status_code=404, detail="Model not found")
    if not publication.storefront_visible and user is None:
        if not share or not design_allows_publication_access(db, publication_id, share):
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
def post_public_price(
    publication_id: UUID,
    body: dict,
    db: Session = Depends(get_db),
    user=Depends(get_current_user_optional),
):
    publication = db.get(MfgConfigPublication, publication_id)
    if publication is None or publication.status != "published":
        raise HTTPException(status_code=404, detail="Configurator not found")
    if not publication.storefront_visible and user is None:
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
    if not publication.storefront_visible and user is None:
        raise HTTPException(status_code=404, detail="Configurator not found")
    option_ids = body.get("option_ids") or []
    colors = body.get("colors") or {}
    return build_cart_configuration(publication_id, option_ids, colors)


@router.post("/publications/{publication_id}/designs", status_code=201)
def post_published_design(
    publication_id: UUID,
    body: StoreDesignIn,
    db: Session = Depends(get_db),
    _: User = Depends(require_staff),
):
    try:
        return save_published_design(db, publication_id, body.model_dump())
    except ConfiguratorError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/designs/{design_id}")
def get_published_design(
    design_id: UUID,
    customer_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_staff),
):
    try:
        row = design_for(db, design_id, customer_id)
    except ConfiguratorError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    selections = row.selections or {}
    return {
        "id": row.id,
        "name": row.name,
        "revision": row.revision,
        "selections": {
            "option_ids": selections.get("option_ids") or [],
            "colors": selections.get("colors") or {},
            "publication_id": selections.get("publication_id"),
            "publication_revision": selections.get("publication_revision"),
        },
        "price_state": row.price_state,
        "price_total": None if row.price_total is None else str(row.price_total),
    }


@router.post("/designs/{design_id}/share")
def post_design_share(
    design_id: UUID,
    customer_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_staff),
):
    try:
        return issue_share_token(db, design_id, customer_id)
    except ConfiguratorError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.delete("/designs/{design_id}/share")
def delete_design_share(
    design_id: UUID,
    customer_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_staff),
):
    try:
        revoke_share_token(db, design_id, customer_id)
    except ConfiguratorError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return {"revoked": True}


@router.get("/shared/{token}")
def get_shared_design(token: str, db: Session = Depends(get_db)):
    try:
        return shared_design_view(db, token)
    except ConfiguratorError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc