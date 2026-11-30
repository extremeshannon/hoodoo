"""Fulfillment. Shipping labels are mock documents and are not purchased."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.mfg.deps import require_mfg
from app.mfg.fulfillment import (
    FulfillmentError,
    add_tracking,
    confirm_pickup,
    create_fulfillment,
    mock_label,
    open_return,
    progress_return,
    quote_rate,
    set_rate,
)
from app.models import User

router = APIRouter(prefix="/mfg/fulfillment", tags=["manufacturing-fulfillment"])


class RateIn(BaseModel):
    zone: str
    amount: str | None = None


class FulfillIn(BaseModel):
    idempotency_key: str
    sales_order_id: UUID
    sales_order_line_id: UUID
    quantity: str
    method: str = "ship"


class TrackIn(BaseModel):
    status: str
    event_key: str


class ReturnIn(BaseModel):
    sales_order_id: UUID
    item_id: UUID
    quantity: str


class ReturnStatusIn(BaseModel):
    status: str


def _http(exc: FulfillmentError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@router.get("/rates/{zone}")
def get_rate(zone: str, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    return quote_rate(db, zone)


@router.post("/rates")
def post_rate(body: RateIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    row = set_rate(db, body.zone, body.amount)
    return {"id": row.id, "amount": None if row.amount is None else str(row.amount)}


@router.post("", status_code=201)
def post_fulfillment(body: FulfillIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.sales"))):
    try:
        row = create_fulfillment(db, body.model_dump(), user.id)
    except FulfillmentError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status, "posted": row.posted}


@router.post("/{fulfillment_id}/pickup")
def post_pickup(fulfillment_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.sales"))):
    try:
        row = confirm_pickup(db, fulfillment_id, user.id)
    except FulfillmentError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status, "posted": row.posted}


@router.post("/{fulfillment_id}/label")
def post_label(fulfillment_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    try:
        shipment, payload = mock_label(db, fulfillment_id, None)
    except FulfillmentError as exc:
        raise _http(exc) from exc
    return Response(content=payload, media_type="application/pdf", headers={"X-Carrier-Billed": "false", "X-Shipment-Id": str(shipment.id)})


@router.post("/shipments/{shipment_id}/events", status_code=201)
def post_event(shipment_id: UUID, body: TrackIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    try:
        row = add_tracking(db, shipment_id, body.status, body.event_key)
    except FulfillmentError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status}


@router.post("/returns", status_code=201)
def post_return(body: ReturnIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    row = open_return(db, body.model_dump())
    return {"id": row.id, "status": row.status, "refund_processed": row.refund_processed}


@router.post("/returns/{return_id}")
def post_return_status(return_id: UUID, body: ReturnStatusIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.sales"))):
    try:
        row = progress_return(db, return_id, body.status, user.id)
    except FulfillmentError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status, "refund_processed": row.refund_processed}
