"""BOM and costing API. Shop prices are not changed."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.mfg.costing import CostingError, add_line, availability, calculate, create_bom, create_labor_rate, list_boms, price_preview
from app.mfg.deps import require_mfg
from app.models import User

router = APIRouter(prefix="/mfg/costing", tags=["manufacturing-costing"])


class BomIn(BaseModel):
    product_id: UUID
    name: str = "Bill of materials"


class LineIn(BaseModel):
    description: str
    quantity: str
    unit: str = "ea"
    waste_rate: str = "0"
    optional: bool = False
    role: str = "material"
    inventory_item_id: UUID | None = None
    component_product_id: UUID | None = None


class RateIn(BaseModel):
    code: str
    name: str
    hourly_rate: str | None = None


class CalcIn(BaseModel):
    batch_qty: str
    labor_rate_id: UUID | None = None
    labor_minutes: str = "0"
    setup_minutes: str = "0"


class PriceIn(BaseModel):
    unit_cost: str | None = None
    price: str | None = None
    markup: str | None = None


def _http(exc: CostingError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@router.post("/boms", status_code=201)
def post_bom(body: BomIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.costs"))):
    try:
        row = create_bom(db, body.model_dump())
    except CostingError as exc:
        raise _http(exc) from exc
    return {"id": row.id}


@router.post("/boms/{bom_id}/lines", status_code=201)
def post_line(bom_id: UUID, body: LineIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.costs"))):
    try:
        row = add_line(db, bom_id, body.model_dump())
    except CostingError as exc:
        raise _http(exc) from exc
    return {"id": row.id}


@router.post("/labor-rates", status_code=201)
def post_rate(body: RateIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.costs"))):
    try:
        row = create_labor_rate(db, body.model_dump())
    except CostingError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "hourly_rate": None if row.hourly_rate is None else str(row.hourly_rate)}


@router.post("/boms/{bom_id}/calculate", status_code=201)
def post_calculate(bom_id: UUID, body: CalcIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.costs"))):
    try:
        row = calculate(db, bom_id, body.batch_qty, body.labor_rate_id, body.labor_minutes, body.setup_minutes)
    except CostingError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "cost_state": row.cost_state, "unit_cost": None if row.unit_cost is None else str(row.unit_cost), "material_cost": None if row.material_cost is None else str(row.material_cost), "setup_cost": None if row.setup_cost is None else str(row.setup_cost), "missing": row.missing}


@router.get("/boms/{bom_id}/availability")
def get_availability(bom_id: UUID, batch_qty: str = "1", db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.costs"))):
    try:
        return availability(db, bom_id, batch_qty)
    except CostingError as exc:
        raise _http(exc) from exc


@router.get("/products/{product_id}/boms")
def get_boms(product_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.costs"))):
    try:
        return {"boms": list_boms(db, product_id)}
    except CostingError as exc:
        raise _http(exc) from exc


@router.post("/products/{product_id}/price-preview")
def post_price(product_id: UUID, body: PriceIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.costs"))):
    try:
        return price_preview(db, product_id, body.unit_cost, body.price, body.markup)
    except CostingError as exc:
        raise _http(exc) from exc
