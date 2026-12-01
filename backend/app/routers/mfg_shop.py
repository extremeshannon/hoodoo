"""Shop organization API. Creating records requires an explicit confirm flag."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.mfg.deps import require_mfg
from app.mfg.inventory import InventoryError
from app.mfg.shop import (
    ShopError,
    create_locations,
    import_thread,
    intake,
    label_batch,
    location_tree,
    mark_inventoried,
    move_location,
    preview_locations,
    preview_thread,
    register_equipment,
    register_material,
    register_roll,
    shop_summary,
    template_csv,
)
from app.models import User

router = APIRouter(prefix="/mfg/shop", tags=["manufacturing-shop"])


class PlanIn(BaseModel):
    prefix: str
    name: str | None = None
    kind: str = "rack"
    parent_code: str | None = None
    shelves: int = 0
    bins_per_shelf: int = 0
    drawers: int = 0
    confirm: bool = False


class IntakeIn(BaseModel):
    item_code: str
    name: str | None = None
    item_class: str | None = None
    location_code: str | None = None
    quantity: str | None = None
    unit: str | None = None
    unit_cost: str | None = None
    idempotency_key: str | None = None
    confirm: bool = False


class RollIn(BaseModel):
    item_code: str
    code: str
    quantity: str
    quantity_state: str = "measured"
    location_id: UUID | None = None
    kind: str = "roll"
    confirm: bool = False


class ThreadIn(BaseModel):
    csv: str
    confirm: bool = False


class LabelIn(BaseModel):
    code: str
    symbology: str = "qr"
    record_type: str
    record_id: str
    label: str


class LabelsIn(BaseModel):
    labels: list[LabelIn]


class EquipmentIn(BaseModel):
    code: str
    name: str
    category: str
    manufacturer: str | None = None
    model: str | None = None
    serial_number: str | None = None
    notes: str | None = None


class MaterialIn(BaseModel):
    code: str
    name: str
    category_code: str
    category_name: str | None = None
    status: str = "draft"


def _http(exc: Exception):
    from fastapi import HTTPException

    return HTTPException(status_code=getattr(exc, "status_code", 400), detail=str(exc))


@router.get("/summary")
def get_summary(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.view"))):
    return shop_summary(db)


@router.get("/locations")
def get_locations(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.view"))):
    return location_tree(db)


@router.post("/locations/preview")
def post_preview(body: PlanIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.inventory"))):
    try:
        return preview_locations(db, body.model_dump())
    except ShopError as exc:
        raise _http(exc) from exc


@router.post("/locations")
def post_locations(body: PlanIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.inventory"))):
    try:
        return create_locations(db, body.model_dump())
    except (ShopError, InventoryError) as exc:
        raise _http(exc) from exc


@router.post("/locations/{location_id}/parent")
def post_parent(location_id: UUID, parent_id: UUID | None = None, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.inventory"))):
    try:
        row = move_location(db, location_id, parent_id)
    except (ShopError, InventoryError) as exc:
        raise _http(exc) from exc
    return {"id": row.id, "parent_id": row.parent_id}


@router.post("/locations/{location_id}/inventoried")
def post_inventoried(location_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.inventory"))):
    try:
        return mark_inventoried(db, location_id, user.id)
    except ShopError as exc:
        raise _http(exc) from exc


@router.post("/equipment", status_code=201)
def post_equipment(body: EquipmentIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.equipment"))):
    try:
        return register_equipment(db, body.model_dump())
    except Exception as exc:
        if hasattr(exc, "status_code"):
            raise _http(exc) from exc
        raise


@router.post("/materials", status_code=201)
def post_material(body: MaterialIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.inventory"))):
    try:
        row = register_material(db, body.model_dump())
    except ShopError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "code": row.code, "status": row.status}


@router.post("/thread/preview")
def post_thread_preview(body: ThreadIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.inventory"))):
    try:
        return preview_thread(db, body.csv)
    except ShopError as exc:
        raise _http(exc) from exc


@router.post("/thread/import")
def post_thread_import(body: ThreadIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.inventory"))):
    try:
        return import_thread(db, body.csv, body.confirm)
    except ShopError as exc:
        raise _http(exc) from exc


@router.post("/rolls")
def post_roll(body: RollIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.inventory"))):
    try:
        return register_roll(db, body.model_dump(), user.id)
    except (ShopError, InventoryError) as exc:
        raise _http(exc) from exc


@router.post("/intake")
def post_intake(body: IntakeIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.inventory"))):
    try:
        return intake(db, body.model_dump(), user.id)
    except (ShopError, InventoryError) as exc:
        raise _http(exc) from exc


@router.post("/labels")
def post_labels(body: LabelsIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.inventory"))):
    try:
        return label_batch(db, [row.model_dump() for row in body.labels])
    except ShopError as exc:
        raise _http(exc) from exc


@router.get("/templates/{name}", response_class=PlainTextResponse)
def get_template(name: str, _: User = Depends(require_mfg("mfg.view"))):
    try:
        return template_csv(name)
    except ShopError as exc:
        raise _http(exc) from exc
