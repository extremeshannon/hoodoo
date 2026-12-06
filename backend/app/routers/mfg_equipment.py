"""Equipment and instruction API."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.mfg.deps import require_mfg
from app.mfg.equipment_models import MfgInstruction
from app.mfg.equipment import (
    EquipmentError,
    add_capability,
    add_operation,
    add_schedule,
    add_setting_value,
    add_step,
    approve_instruction,
    approve_route,
    approve_setting,
    create_equipment,
    create_instruction,
    create_route,
    equipment_detail,
    record_maintenance,
    reorder_steps,
    traveler_pdf,
)
from app.models import User

router = APIRouter(prefix="/mfg/equipment", tags=["manufacturing-equipment"])


class EquipmentIn(BaseModel):
    code: str
    name: str
    category: str
    manufacturer: str | None = None
    model: str | None = None
    serial_number: str | None = None
    notes: str | None = None


class CapabilityIn(BaseModel):
    name: str
    stated_value: str | None = None
    verified_value: str | None = None


class SettingIn(BaseModel):
    name: str
    value: str | None = None


class ScheduleIn(BaseModel):
    name: str
    interval_days: int | None = None


class InstructionIn(BaseModel):
    code: str
    name: str
    kind: str
    product_id: UUID | None = None


class StepIn(BaseModel):
    title: str
    body: str
    equipment_id: UUID | None = None
    setup_minutes: int | None = None
    run_minutes: int | None = None


class ReorderIn(BaseModel):
    ids: list[UUID]


class RouteIn(BaseModel):
    product_id: UUID
    name: str


class OperationIn(BaseModel):
    name: str
    equipment_id: UUID | None = None
    instruction_revision_id: UUID | None = None
    setup_minutes: int | None = None
    run_minutes: int | None = None
    parallel_group: str | None = None


class MaintenanceIn(BaseModel):
    notes: str | None = None
    provider: str | None = None


def _http(exc: EquipmentError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@router.post("", status_code=201)
def post_equipment(body: EquipmentIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.equipment"))):
    try:
        row = create_equipment(db, body.model_dump())
    except EquipmentError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status}


@router.get("/instructions")
def get_instructions(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.view"))):
    rows = db.scalars(select(MfgInstruction).order_by(MfgInstruction.code)).all()
    return [{"id": row.id, "code": row.code, "name": row.name, "kind": row.kind, "product_id": row.product_id} for row in rows]


@router.get("/{equipment_id}")
def get_equipment(equipment_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.equipment"))):
    try:
        return equipment_detail(db, equipment_id)
    except EquipmentError as exc:
        raise _http(exc) from exc


@router.post("/{equipment_id}/capabilities", status_code=201)
def post_capability(equipment_id: UUID, body: CapabilityIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.equipment"))):
    try:
        row = add_capability(db, equipment_id, body.model_dump())
    except EquipmentError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "stated_value": row.stated_value, "verified_value": row.verified_value}


@router.post("/{equipment_id}/settings", status_code=201)
def post_setting(equipment_id: UUID, body: SettingIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.equipment"))):
    try:
        row = add_setting_value(db, equipment_id, body.model_dump())
    except EquipmentError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "revision_id": row.revision_id}


@router.post("/settings/{revision_id}/approve")
def post_approve_setting(revision_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.approve"))):
    try:
        row = approve_setting(db, revision_id)
    except EquipmentError as exc:
        raise _http(exc) from exc
    return {"status": row.status}


@router.post("/{equipment_id}/maintenance", status_code=201)
def post_schedule(equipment_id: UUID, body: ScheduleIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.equipment"))):
    try:
        row = add_schedule(db, equipment_id, body.model_dump())
    except EquipmentError as exc:
        raise _http(exc) from exc
    detail = equipment_detail(db, equipment_id)
    return {"id": row.id, "status": detail["status"], "safe": detail["safe"]}


@router.post("/{equipment_id}/maintenance-events", status_code=201)
def post_event(equipment_id: UUID, body: MaintenanceIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.equipment"))):
    try:
        row = record_maintenance(db, equipment_id, body.model_dump())
    except EquipmentError as exc:
        raise _http(exc) from exc
    return {"id": row.id}


@router.post("/instructions", status_code=201)
def post_instruction(body: InstructionIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.equipment"))):
    try:
        row = create_instruction(db, body.model_dump())
    except EquipmentError as exc:
        raise _http(exc) from exc
    return {"id": row.id}


@router.post("/instructions/{instruction_id}/steps", status_code=201)
def post_step(instruction_id: UUID, body: StepIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.equipment"))):
    try:
        row = add_step(db, instruction_id, body.model_dump())
    except EquipmentError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "position": row.position}


@router.post("/instructions/{instruction_id}/reorder")
def post_reorder(instruction_id: UUID, body: ReorderIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.equipment"))):
    try:
        rows = reorder_steps(db, instruction_id, body.ids)
    except EquipmentError as exc:
        raise _http(exc) from exc
    return {"positions": {str(row.id): row.position for row in rows}}


@router.post("/instructions/{instruction_id}/approve")
def post_approve_instruction(instruction_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.approve"))):
    try:
        row = approve_instruction(db, instruction_id)
    except EquipmentError as exc:
        raise _http(exc) from exc
    return {"status": row.status}


@router.post("/routes", status_code=201)
def post_route(body: RouteIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.equipment"))):
    try:
        row = create_route(db, body.model_dump())
    except EquipmentError as exc:
        raise _http(exc) from exc
    return {"id": row.id}


@router.post("/routes/{route_id}/operations", status_code=201)
def post_operation(route_id: UUID, body: OperationIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.equipment"))):
    try:
        row = add_operation(db, route_id, body.model_dump())
    except EquipmentError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "position": row.position}


@router.post("/routes/{route_id}/approve")
def post_approve_route(route_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.approve"))):
    try:
        row = approve_route(db, route_id)
    except EquipmentError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status}


@router.get("/routes/{route_id}/traveler")
def get_traveler(route_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.equipment"))):
    try:
        payload = traveler_pdf(db, route_id)
    except EquipmentError as exc:
        raise _http(exc) from exc
    return Response(content=payload, media_type="application/pdf")
