"""Store administration. The public storefront and live cards stay off."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.mfg.commerce import (
    CommerceError,
    activate_storefront,
    apply_wholesale,
    approve_wholesale,
    cart_hold,
    checkout,
    create_listing,
    create_promotion,
    public_catalog,
    publish_listing,
    quote_price,
)
from app.mfg.deps import require_mfg
from app.models import User

router = APIRouter(prefix="/mfg/commerce", tags=["manufacturing-commerce"])


class ListingIn(BaseModel):
    product_id: UUID
    retail_price: str | None = None
    wholesale_price: str | None = None


class PublishIn(BaseModel):
    approved: bool = False
    checklist: dict = {}


class PromotionIn(BaseModel):
    code: str
    kind: str
    amount: str = "0"
    ends_on: str | None = None
    min_order: str | None = None
    usage_limit: int | None = None
    stacks: bool = False


class PriceIn(BaseModel):
    listing_id: UUID
    customer_id: UUID
    quantity: str = "1"
    channel: str = "retail"
    promotion_codes: list[str] = []
    client_price: str | None = None


class HoldIn(BaseModel):
    customer_id: UUID
    listing_id: UUID
    quantity: str = "1"


class CheckoutIn(PriceIn):
    idempotency_key: str
    inventory_item_id: UUID | None = None
    method: str | None = None
    email: str | None = None
    fulfillment: str = "pickup"
    description: str | None = None


def _http(exc: CommerceError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@router.get("/catalog")
def get_catalog(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.view"))):
    return public_catalog(db)


@router.post("/activate")
def post_activate(_: User = Depends(require_mfg("mfg.approve"))):
    try:
        activate_storefront(None)
    except CommerceError as exc:
        raise _http(exc) from exc


@router.post("/listings", status_code=201)
def post_listing(body: ListingIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = create_listing(db, body.model_dump())
    except CommerceError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status}


@router.post("/listings/{listing_id}/publish")
def post_publish(listing_id: UUID, body: PublishIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.approve"))):
    try:
        row = publish_listing(db, listing_id, body.checklist, body.approved)
    except CommerceError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status, "storefront": "not_activated"}


@router.post("/promotions", status_code=201)
def post_promotion(body: PromotionIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    try:
        row = create_promotion(db, body.model_dump())
    except CommerceError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "code": row.code}


@router.post("/price")
def post_price(body: PriceIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    try:
        return quote_price(db, body.model_dump())
    except CommerceError as exc:
        raise _http(exc) from exc


@router.post("/holds", status_code=201)
def post_hold(body: HoldIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    try:
        row = cart_hold(db, body.model_dump())
    except CommerceError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "reserved": row.reserved}


@router.post("/checkout", status_code=201)
def post_checkout(body: CheckoutIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.sales"))):
    try:
        row = checkout(db, body.model_dump(), user.id)
    except CommerceError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "sales_order_id": row.sales_order_id, "total": None if row.total is None else str(row.total), "client_price_ignored": row.client_price_ignored, "external_sent": row.external_sent}


@router.post("/wholesale/{customer_id}", status_code=201)
def post_wholesale(customer_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    try:
        row = apply_wholesale(db, customer_id)
    except CommerceError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status}


@router.post("/wholesale/{application_id}/approve")
def post_wholesale_approve(application_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.approve"))):
    try:
        row = approve_wholesale(db, application_id)
    except CommerceError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status}
