"""Production orders. No shop work centers are created automatically."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.mfg.deps import permission_codes, require_mfg, user_can
from app.mfg.work_orders import (
    WorkOrderError,
    add_operation,
    create_center,
    create_order,
    inspect,
    issue_material,
    list_centers,
    list_operations,
    order_cost,
    post_output,
    record_labor,
    reserve_material,
    schedule_operation,
    set_operation,
    set_status,
    traveler,
)
from app.models import User

router = APIRouter(prefix="/mfg/production", tags=["manufacturing-production"])


class CenterIn(BaseModel):
    code: str
    name: str
    category: str = "sewing"


class OrderIn(BaseModel):
    product_id: UUID
    origin: str
    quantity: str = "1"
    sales_order_id: UUID | None = None
    sales_order_line_id: UUID | None = None
    route_revision_id: UUID | None = None
    customer_id: UUID | None = None


class StatusIn(BaseModel):
    status: str
    reason: str | None = None


class OperationIn(BaseModel):
    name: str
    work_center_id: UUID | None = None


class OperationStatusIn(BaseModel):
    status: str
    completed_qty: str = "0"
    rejected_qty: str = "0"


class MaterialIn(BaseModel):
    item_id: UUID
    quantity: str


class LaborIn(BaseModel):
    minutes: str
    hourly_rate: str | None = None
    kind: str = "run"


class InspectIn(BaseModel):
    name: str = "Final"
    result: str
    quantity: str = "0"
    tolerance: str | None = None


class OutputIn(BaseModel):
    item_id: UUID
    quantity: str


def _http(exc: WorkOrderError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@router.get("/centers")
def get_centers(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.production"))):
    return {"centers": [{"id": row.id, "code": row.code, "status": row.status} for row in list_centers(db)], "seeded": False}


@router.post("/centers", status_code=201)
def post_center(body: CenterIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.production"))):
    try:
        row = create_center(db, body.model_dump())
    except WorkOrderError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status}


@router.post("/orders", status_code=201)
def post_order(body: OrderIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.production"))):
    try:
        row = create_order(db, body.model_dump())
    except WorkOrderError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "number": row.number, "status": row.status}


@router.post("/orders/{order_id}/status")
def post_status(order_id: UUID, body: StatusIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.production"))):
    try:
        row = set_status(db, order_id, body.status, body.reason)
    except WorkOrderError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status}


@router.get("/orders/{order_id}/operations")
def get_operations(order_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.production"))):
    try:
        return {"operations": list_operations(db, order_id)}
    except WorkOrderError as exc:
        raise _http(exc) from exc


@router.post("/orders/{order_id}/operations", status_code=201)
def post_operation(order_id: UUID, body: OperationIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.production"))):
    try:
        row = add_operation(db, order_id, body.model_dump())
    except WorkOrderError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "position": row.position}


@router.post("/operations/{operation_id}")
def post_operation_status(operation_id: UUID, body: OperationStatusIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.production"))):
    try:
        row = set_operation(db, operation_id, body.status, body.completed_qty, body.rejected_qty, user.id)
    except WorkOrderError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status}


@router.post("/orders/{order_id}/reserve")
def post_reserve(order_id: UUID, body: MaterialIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.production"))):
    try:
        return reserve_material(db, order_id, body.item_id, body.quantity, user.id)
    except WorkOrderError as exc:
        raise _http(exc) from exc


@router.post("/orders/{order_id}/issue")
def post_issue(order_id: UUID, body: MaterialIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.production"))):
    try:
        return issue_material(db, order_id, body.item_id, body.quantity, user.id)
    except WorkOrderError as exc:
        raise _http(exc) from exc


@router.post("/operations/{operation_id}/labor", status_code=201)
def post_labor(operation_id: UUID, body: LaborIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.production"))):
    try:
        row = record_labor(db, operation_id, body.model_dump())
    except WorkOrderError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "cost_state": row.cost_state, "cost": None if row.cost is None else str(row.cost)}


@router.post("/orders/{order_id}/inspect", status_code=201)
def post_inspect(order_id: UUID, body: InspectIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.production"))):
    try:
        row = inspect(db, order_id, body.model_dump())
    except WorkOrderError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "result": row.result, "tolerance": row.tolerance}


@router.post("/orders/{order_id}/output")
def post_finished(order_id: UUID, body: OutputIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.production"))):
    try:
        return post_output(db, order_id, body.quantity, user.id, body.item_id)
    except WorkOrderError as exc:
        raise _http(exc) from exc


@router.get("/orders/{order_id}/cost")
def get_cost(order_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.costs"))):
    return order_cost(db, order_id)


@router.get("/orders/{order_id}/traveler")
def get_traveler(order_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.production"))):
    try:
        payload = traveler(db, order_id)
    except WorkOrderError as exc:
        raise _http(exc) from exc
    return Response(content=payload, media_type="application/pdf")

class OperationScheduleIn(BaseModel):
    work_center_id: UUID
    employee_id: UUID
    start: datetime
    end: datetime


@router.put("/operations/{operation_id}/schedule")
def put_operation_schedule(
    operation_id: UUID, body: OperationScheduleIn, db: Session = Depends(get_db),
    _: User = Depends(require_mfg("mfg.approve")),
):
    try:
        row = schedule_operation(db, operation_id, body.work_center_id, body.employee_id, body.start, body.end)
        return {"id": row.id, "assigned_user_id": row.assigned_user_id, "start": row.scheduled_start, "end": row.scheduled_end}
    except WorkOrderError as exc:
        raise _http(exc) from exc

@router.get("/employees")
def get_production_employees(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.approve"))):
    rows = db.scalars(select(User).where(User.role.in_(("staff", "admin")), User.is_active.is_(True)).order_by(User.full_name))
    return {"employees": [
        {"id": row.id, "name": row.full_name or row.username}
        for row in rows if user_can(permission_codes(db, row.id), "mfg.production")
    ]}
