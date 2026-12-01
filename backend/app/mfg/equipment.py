"""Equipment, revision-controlled settings, instructions, and routes.

Approving a revision does not create a production order.
Missing specifications stay unset. A maintenance interval does not mark a machine safe.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.mfg.equipment_models import (
    MfgEquipment,
    MfgEquipmentCapability,
    MfgInstruction,
    MfgInstructionRevision,
    MfgInstructionStep,
    MfgMaintenanceEvent,
    MfgMaintenanceSchedule,
    MfgRoute,
    MfgRouteOperation,
    MfgRouteRevision,
    MfgSettingRevision,
    MfgSettingValue,
)

CATEGORIES = {
    "sewing", "serger", "coverstitch", "embroidery", "laser", "screen_press", "exposure",
    "dryer", "sublimation_printer", "heat_press", "cutter", "printer_3d", "embosser", "tool", "fixture", "jig",
}
INSTRUCTION_KINDS = {
    "sop", "product", "variant", "cutting", "sewing", "embroidery", "screen_print", "sublimation",
    "engraving", "embossing", "assembly", "finishing", "inspection", "packaging",
}


class EquipmentError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def create_equipment(db: Session, payload: dict) -> MfgEquipment:
    category = payload.get("category")
    if category not in CATEGORIES:
        raise EquipmentError("Equipment category is not configured")
    row = MfgEquipment(code=(payload.get("code") or "").strip().upper(), name=(payload.get("name") or "").strip(), category=category, manufacturer=payload.get("manufacturer"), model=payload.get("model"), serial_number=payload.get("serial_number"), department=payload.get("department"), location_id=payload.get("location_id"), notes=payload.get("notes"), purchase_date=payload.get("purchase_date") or None, purchase_cost=payload.get("purchase_cost") or None)
    if len(row.code) < 2 or not row.name:
        raise EquipmentError("Equipment needs a code and a name")
    db.add(row)
    db.commit()
    return row


def add_capability(db: Session, equipment_id, payload: dict) -> MfgEquipmentCapability:
    if db.get(MfgEquipment, equipment_id) is None:
        raise EquipmentError("Equipment not found", 404)
    stated = payload.get("stated_value")
    verified = payload.get("verified_value")
    row = MfgEquipmentCapability(equipment_id=equipment_id, name=(payload.get("name") or "").strip(), stated_value=None if stated in (None, "") else stated, verified_value=None if verified in (None, "") else verified)
    if not row.name:
        raise EquipmentError("A capability needs a name")
    db.add(row)
    db.commit()
    return row


def _draft_setting(db: Session, equipment_id) -> MfgSettingRevision:
    current = db.scalar(select(MfgSettingRevision).where(MfgSettingRevision.equipment_id == equipment_id, MfgSettingRevision.status == "draft"))
    if current is not None:
        return current
    last = db.scalar(select(MfgSettingRevision.revision).where(MfgSettingRevision.equipment_id == equipment_id).order_by(MfgSettingRevision.revision.desc()))
    row = MfgSettingRevision(equipment_id=equipment_id, revision=(last or 0) + 1, status="draft")
    db.add(row)
    db.flush()
    return row


def add_setting_value(db: Session, equipment_id, payload: dict) -> MfgSettingValue:
    if db.get(MfgEquipment, equipment_id) is None:
        raise EquipmentError("Equipment not found", 404)
    revision = _draft_setting(db, equipment_id)
    row = MfgSettingValue(revision_id=revision.id, name=(payload.get("name") or "").strip(), value=None if payload.get("value") in (None, "") else payload.get("value"))
    if not row.name:
        raise EquipmentError("A setting needs a name")
    db.add(row)
    db.commit()
    return row


def approve_setting(db: Session, revision_id) -> MfgSettingRevision:
    revision = db.get(MfgSettingRevision, revision_id)
    if revision is None:
        raise EquipmentError("Setting revision not found", 404)
    if revision.status != "draft":
        raise EquipmentError("Only a draft setting revision can be approved")
    previous = list(db.scalars(select(MfgSettingRevision).where(MfgSettingRevision.equipment_id == revision.equipment_id, MfgSettingRevision.status == "approved")).all())
    for row in previous:
        row.status = "superseded"
    revision.status = "approved"
    db.commit()
    return revision


def add_schedule(db: Session, equipment_id, payload: dict) -> MfgMaintenanceSchedule:
    equipment = db.get(MfgEquipment, equipment_id)
    if equipment is None:
        raise EquipmentError("Equipment not found", 404)
    row = MfgMaintenanceSchedule(equipment_id=equipment.id, name=(payload.get("name") or "").strip(), interval_days=payload.get("interval_days"), notes=payload.get("notes"))
    db.add(row)
    db.commit()
    db.refresh(equipment)
    return row


def equipment_detail(db: Session, equipment_id) -> dict:
    row = db.get(MfgEquipment, equipment_id)
    if row is None:
        raise EquipmentError("Equipment not found", 404)
    capabilities = list(db.scalars(select(MfgEquipmentCapability).where(MfgEquipmentCapability.equipment_id == row.id)).all())
    return {
        "id": row.id,
        "code": row.code,
        "name": row.name,
        "category": row.category,
        "status": row.status,
        "safe": False,
        "purchase_cost": None if row.purchase_cost is None else str(row.purchase_cost),
        "capabilities": [{"name": item.name, "stated_value": item.stated_value, "verified_value": item.verified_value, "stated_state": "value" if item.stated_value else "not_configured", "verified_state": "value" if item.verified_value else "not_configured"} for item in capabilities],
    }


def create_instruction(db: Session, payload: dict) -> MfgInstruction:
    kind = payload.get("kind")
    if kind not in INSTRUCTION_KINDS:
        raise EquipmentError("Instruction kind is not configured")
    row = MfgInstruction(code=(payload.get("code") or "").strip().upper(), name=(payload.get("name") or "").strip(), kind=kind, product_id=payload.get("product_id"))
    db.add(row)
    db.flush()
    db.add(MfgInstructionRevision(instruction_id=row.id, revision=1, status="draft"))
    db.commit()
    return row


def _draft_instruction(db: Session, instruction_id) -> MfgInstructionRevision:
    row = db.scalar(select(MfgInstructionRevision).where(MfgInstructionRevision.instruction_id == instruction_id, MfgInstructionRevision.status == "draft"))
    if row is None:
        raise EquipmentError("No draft instruction revision", 409)
    return row


def add_step(db: Session, instruction_id, payload: dict) -> MfgInstructionStep:
    revision = _draft_instruction(db, instruction_id)
    count = len(list(db.scalars(select(MfgInstructionStep).where(MfgInstructionStep.revision_id == revision.id)).all()))
    row = MfgInstructionStep(revision_id=revision.id, position=count + 1, title=(payload.get("title") or "").strip(), body=(payload.get("body") or "").strip(), equipment_id=payload.get("equipment_id"), setup_minutes=payload.get("setup_minutes"), run_minutes=payload.get("run_minutes"))
    if not row.title or not row.body:
        raise EquipmentError("A step needs a title and instructions")
    db.add(row)
    db.commit()
    return row


def reorder_steps(db: Session, instruction_id, ids: list) -> list[MfgInstructionStep]:
    revision = _draft_instruction(db, instruction_id)
    rows = list(db.scalars(select(MfgInstructionStep).where(MfgInstructionStep.revision_id == revision.id)).all())
    by_id = {str(row.id): row for row in rows}
    if [str(item) for item in ids] != list(by_id) and set(str(item) for item in ids) != set(by_id):
        raise EquipmentError("Reorder must include every step once")
    for row in rows:
        row.position = 1000 + row.position
    db.flush()
    for index, item in enumerate(ids, start=1):
        by_id[str(item)].position = index
    db.commit()
    return rows


def approve_instruction(db: Session, instruction_id) -> MfgInstructionRevision:
    revision = _draft_instruction(db, instruction_id)
    previous = list(db.scalars(select(MfgInstructionRevision).where(MfgInstructionRevision.instruction_id == instruction_id, MfgInstructionRevision.status == "approved")).all())
    for row in previous:
        row.status = "superseded"
    revision.status = "approved"
    db.commit()
    return revision


def create_route(db: Session, payload: dict) -> MfgRoute:
    row = MfgRoute(product_id=payload["product_id"], name=(payload.get("name") or "Manufacturing route").strip())
    db.add(row)
    db.flush()
    db.add(MfgRouteRevision(route_id=row.id, revision=1, status="draft"))
    db.commit()
    return row


def add_operation(db: Session, route_id, payload: dict) -> MfgRouteOperation:
    revision = db.scalar(select(MfgRouteRevision).where(MfgRouteRevision.route_id == route_id, MfgRouteRevision.status == "draft"))
    if revision is None:
        raise EquipmentError("No draft route revision", 409)
    count = len(list(db.scalars(select(MfgRouteOperation).where(MfgRouteOperation.revision_id == revision.id)).all()))
    row = MfgRouteOperation(revision_id=revision.id, position=count + 1, name=(payload.get("name") or "").strip(), instruction_revision_id=payload.get("instruction_revision_id"), equipment_id=payload.get("equipment_id"), setup_minutes=payload.get("setup_minutes"), run_minutes=payload.get("run_minutes"), parallel_group=payload.get("parallel_group"))
    db.add(row)
    db.commit()
    return row


def approve_route(db: Session, route_id) -> MfgRouteRevision:
    revision = db.scalar(select(MfgRouteRevision).where(MfgRouteRevision.route_id == route_id, MfgRouteRevision.status == "draft"))
    if revision is None:
        raise EquipmentError("No draft route revision", 409)
    for row in db.scalars(select(MfgRouteRevision).where(MfgRouteRevision.route_id == route_id, MfgRouteRevision.status == "approved")).all():
        row.status = "superseded"
    revision.status = "approved"
    db.commit()
    return revision


def traveler_pdf(db: Session, route_id) -> bytes:
    route = db.get(MfgRoute, route_id)
    if route is None:
        raise EquipmentError("Route not found", 404)
    revision = db.scalar(select(MfgRouteRevision).where(MfgRouteRevision.route_id == route.id, MfgRouteRevision.status == "approved").order_by(MfgRouteRevision.revision.desc()))
    if revision is None:
        raise EquipmentError("An approved route is required before a traveler can be printed", 409)
    operations = list(db.scalars(select(MfgRouteOperation).where(MfgRouteOperation.revision_id == revision.id).order_by(MfgRouteOperation.position)).all())
    from app.mfg.inventory import _pdf

    lines = ["Hoodoo manufacturing traveler", route.name, f"Approved route revision {revision.revision}", "Printing this sheet does not create a production order."]
    for operation in operations:
        lines.append(f"{operation.position}. {operation.name}")
    return _pdf(lines)


def record_maintenance(db: Session, equipment_id, payload: dict) -> MfgMaintenanceEvent:
    equipment = db.get(MfgEquipment, equipment_id)
    if equipment is None:
        raise EquipmentError("Equipment not found", 404)
    row = MfgMaintenanceEvent(equipment_id=equipment.id, schedule_id=payload.get("schedule_id"), performed_on=payload.get("performed_on") or date.today(), notes=payload.get("notes"), cost=payload.get("cost"), downtime_hours=payload.get("downtime_hours"), provider=payload.get("provider"))
    db.add(row)
    db.commit()
    return row


def product_instruction_summary(db: Session, product_id) -> dict:
    instructions = list(db.scalars(select(MfgInstruction).where(MfgInstruction.product_id == product_id)).all())
    approved = 0
    for instruction in instructions:
        if db.scalar(select(MfgInstructionRevision).where(MfgInstructionRevision.instruction_id == instruction.id, MfgInstructionRevision.status == "approved")):
            approved += 1
    routes = list(db.scalars(select(MfgRoute).where(MfgRoute.product_id == product_id)).all())
    operations = 0
    for route in routes:
        revision = db.scalar(select(MfgRouteRevision).where(MfgRouteRevision.route_id == route.id).order_by(MfgRouteRevision.revision.desc()))
        if revision is not None:
            operations += len(list(db.scalars(select(MfgRouteOperation).where(MfgRouteOperation.revision_id == revision.id)).all()))
    return {
        "instructions": {"label": "Manufacturing instructions", "state": "value", "value": len(instructions)},
        "approved_instructions": {"label": "Approved instructions", "state": "value", "value": approved},
        "operations": {"label": "Manufacturing operations", "state": "value", "value": operations},
    }
