"""Production orders. Material movement goes through the inventory ledger."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.mfg.business_models import MfgInventoryItem, MfgInventoryLedger
from app.mfg.inventory import InventoryError, _d, _pdf, balances, post_transaction
from app.mfg.models import MfgProduct
from app.mfg.work_order_models import (
    MfgInspection,
    MfgLaborEntry,
    MfgNonconformance,
    MfgWorkCenter,
    MfgWorkOperation,
    MfgWorkOrder,
    MfgWorkOrderEvent,
)

CENT = Decimal("0.01")
TRANSITIONS = {
    "draft": {"awaiting_approval", "cancelled"},
    "awaiting_approval": {"awaiting_materials", "ready", "cancelled"},
    "awaiting_materials": {"ready", "cancelled"},
    "ready": {"in_progress", "cancelled"},
    "in_progress": {"awaiting_inspection", "on_hold", "cancelled"},
    "on_hold": {"in_progress", "cancelled"},
    "awaiting_inspection": {"completed", "rework", "cancelled"},
    "rework": {"in_progress", "cancelled"},
    "completed": {"closed"},
    "closed": set(),
    "cancelled": set(),
}


class WorkOrderError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _qty(value) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _number(db: Session) -> str:
    count = int(db.scalar(select(func.count()).select_from(MfgWorkOrder)) or 0)
    return f"WO-{count + 1:06d}"


def create_center(db: Session, payload: dict) -> MfgWorkCenter:
    row = MfgWorkCenter(code=(payload.get("code") or "").strip().upper(), name=(payload.get("name") or "").strip(), category=payload.get("category") or "sewing", status="not_configured")
    if not row.code or not row.name:
        raise WorkOrderError("A work center needs a code and a name")
    db.add(row)
    db.commit()
    return row


def list_centers(db: Session) -> list[MfgWorkCenter]:
    return list(db.scalars(select(MfgWorkCenter).order_by(MfgWorkCenter.code)).all())


def create_order(db: Session, payload: dict) -> MfgWorkOrder:
    if db.get(MfgProduct, payload.get("product_id")) is None:
        raise WorkOrderError("Product not found", 404)
    if payload.get("origin") not in {"sales_order", "replenishment", "prototype", "rework", "sample"}:
        raise WorkOrderError("Production origin is not configured")
    row = MfgWorkOrder(number=_number(db), origin=payload["origin"], product_id=payload["product_id"], sales_order_id=payload.get("sales_order_id"), customer_id=payload.get("customer_id"), quantity=_qty(payload.get("quantity") or 1))
    db.add(row)
    db.commit()
    return row


def set_status(db: Session, order_id, status: str, reason: str | None) -> MfgWorkOrder:
    row = db.get(MfgWorkOrder, order_id, with_for_update=True, populate_existing=True)
    if row is None:
        raise WorkOrderError("Work order not found", 404)
    if status not in TRANSITIONS.get(row.status, set()):
        raise WorkOrderError("That production status change is not allowed", 409)
    if status == "completed":
        latest = db.scalar(select(MfgInspection).where(MfgInspection.work_order_id == row.id).order_by(MfgInspection.seq.desc()))
        if latest is None or latest.result != "pass":
            raise WorkOrderError("Completed output requires a passed inspection", 409)
    db.add(MfgWorkOrderEvent(work_order_id=row.id, from_status=row.status, to_status=status, reason=reason))
    row.status = status
    db.commit()
    return row


def list_operations(db: Session, order_id) -> list[dict]:
    order = db.get(MfgWorkOrder, order_id)
    if order is None:
        raise WorkOrderError("Work order not found", 404)
    rows = list(db.scalars(select(MfgWorkOperation).where(MfgWorkOperation.work_order_id == order.id).order_by(MfgWorkOperation.position)).all())
    return [
        {
            "id": row.id,
            "position": row.position,
            "name": row.name,
            "status": row.status,
            "work_center_id": row.work_center_id,
            "completed_qty": str(row.completed_qty),
            "rejected_qty": str(row.rejected_qty),
        }
        for row in rows
    ]


def add_operation(db: Session, order_id, payload: dict) -> MfgWorkOperation:
    order = db.get(MfgWorkOrder, order_id)
    if order is None:
        raise WorkOrderError("Work order not found", 404)
    position = int(db.scalar(select(func.count()).select_from(MfgWorkOperation).where(MfgWorkOperation.work_order_id == order.id)) or 0) + 1
    row = MfgWorkOperation(work_order_id=order.id, position=position, name=(payload.get("name") or "").strip(), work_center_id=payload.get("work_center_id"))
    if not row.name:
        raise WorkOrderError("An operation needs a name")
    db.add(row)
    db.commit()
    return row


def set_operation(db: Session, operation_id, status: str, completed: str, rejected: str) -> MfgWorkOperation:
    row = db.get(MfgWorkOperation, operation_id)
    if row is None:
        raise WorkOrderError("Operation not found", 404)
    allowed = {"ready": {"in_progress"}, "in_progress": {"paused", "complete"}, "paused": {"in_progress"}}
    if status not in allowed.get(row.status, set()):
        raise WorkOrderError("That operation change is not allowed", 409)
    row.status = status
    row.completed_qty = _qty(completed or 0)
    row.rejected_qty = _qty(rejected or 0)
    db.commit()
    return row


def _move(db: Session, order: MfgWorkOrder, item_id, quantity: str, txn_type: str, key: str, user_id, *, commit: bool = True) -> None:
    item = db.get(MfgInventoryItem, item_id)
    if item is None:
        raise WorkOrderError("Inventory item not found", 404)
    try:
        post_transaction(db, {
            "item_id": item.id,
            "txn_type": txn_type,
            "quantity": quantity,
            "unit": "ea",
            "for_customer_id": order.customer_id or item.owner_customer_id,
            "idempotency_key": key,
            "source_type": "work_order",
            "source_id": order.id,
            "reason": order.number,
        }, user_id, commit=commit)
    except InventoryError as exc:
        db.rollback()
        raise WorkOrderError(str(exc), exc.status_code) from exc


def _recorded_move(db: Session, key: str, order_id, item_id, quantity: Decimal, txn_type: str) -> MfgInventoryLedger | None:
    existing = db.scalar(select(MfgInventoryLedger).where(MfgInventoryLedger.idempotency_key == key))
    if existing is not None and (
        existing.source_type != "work_order" or existing.source_id != str(order_id)
        or existing.txn_type != txn_type or existing.item_id != item_id or existing.input_qty != quantity
    ):
        raise WorkOrderError("This posting already exists with a different item or quantity", 409)
    return existing


def reserve_material(db: Session, order_id, item_id, quantity: str, user_id) -> dict:
    order = db.get(MfgWorkOrder, order_id, with_for_update=True, populate_existing=True)
    if order is None:
        raise WorkOrderError("Work order not found", 404)
    key = f"prod-reserve:{order.id}:{item_id}"
    try:
        requested = _d(quantity)
    except (InventoryError, InvalidOperation) as exc:
        raise WorkOrderError("Enter a valid reservation quantity") from exc
    if not requested.is_finite() or requested <= 0:
        raise WorkOrderError("Reservation quantity must be positive")
    if _recorded_move(db, key, order.id, item_id, requested, "production_reservation") is None:
        _move(db, order, item_id, quantity, "production_reservation", key, user_id)
    return balances(db, item_id)


def issue_material(db: Session, order_id, item_id, quantity: str, user_id) -> dict:
    order = db.get(MfgWorkOrder, order_id)
    if order is None:
        raise WorkOrderError("Work order not found", 404)
    _move(db, order, item_id, quantity, "production_consumption", f"prod-issue:{order.id}:{item_id}:{quantity}", user_id)
    return balances(db, item_id)


def record_labor(db: Session, operation_id, payload: dict) -> MfgLaborEntry:
    operation = db.get(MfgWorkOperation, operation_id)
    if operation is None:
        raise WorkOrderError("Operation not found", 404)
    minutes = _qty(payload.get("minutes") or 0)
    rate = None if payload.get("hourly_rate") in (None, "") else _qty(payload["hourly_rate"])
    if rate is None:
        cost, state = None, "unknown"
    else:
        cost = (rate * minutes / Decimal("60")).quantize(CENT, rounding=ROUND_HALF_UP)
        state = "known"
    row = MfgLaborEntry(operation_id=operation.id, minutes=minutes, kind=payload.get("kind") or "run", hourly_rate=rate, cost=cost, cost_state=state)
    db.add(row)
    db.commit()
    return row


def inspect(db: Session, order_id, payload: dict) -> MfgInspection:
    order = db.get(MfgWorkOrder, order_id, with_for_update=True, populate_existing=True)
    if order is None:
        raise WorkOrderError("Work order not found", 404)
    result = payload.get("result")
    if result not in {"pass", "fail"}:
        raise WorkOrderError("Inspection result is not configured")
    tolerance = payload.get("tolerance") or None
    seq = int(db.scalar(select(func.count()).select_from(MfgInspection).where(MfgInspection.work_order_id == order.id)) or 0) + 1
    row = MfgInspection(work_order_id=order.id, name=(payload.get("name") or "Final").strip(), result=result, tolerance=tolerance, seq=seq)
    db.add(row)
    if result == "fail":
        db.add(MfgNonconformance(work_order_id=order.id, quantity=_qty(payload.get("quantity") or order.quantity), disposition="open"))
        order.rejected_qty = Decimal(order.rejected_qty) + _qty(payload.get("quantity") or 0)
    db.commit()
    return row


def post_output(db: Session, order_id, quantity: str, user_id, item_id) -> dict:
    order = db.get(MfgWorkOrder, order_id, with_for_update=True, populate_existing=True)
    if order is None:
        raise WorkOrderError("Work order not found", 404)
    try:
        accepted = _qty(quantity)
    except InvalidOperation as exc:
        raise WorkOrderError("Enter a valid output quantity") from exc
    if not accepted.is_finite() or accepted <= 0:
        raise WorkOrderError("Accepted output must be positive")
    key = f"prod-output:{order.id}"
    existing = _recorded_move(db, key, order.id, item_id, accepted, "production_output")
    if existing is not None:
        # Reconcile older postings committed before the work-order update.
        if order.accepted_qty != accepted:
            order.accepted_qty = accepted
            db.commit()
        return {"duplicate": True, "accepted_qty": str(accepted), **balances(db, item_id)}
    if order.status != "completed":
        raise WorkOrderError("Only a completed order can post finished goods", 409)
    latest = db.scalar(select(MfgInspection).where(MfgInspection.work_order_id == order.id).order_by(MfgInspection.seq.desc()))
    if latest is None or latest.result != "pass":
        raise WorkOrderError("Failed inspection cannot be posted as accepted goods", 409)
    if accepted > order.quantity:
        raise WorkOrderError("Accepted output must be positive and within the work-order quantity", 409)
    if order.accepted_qty:
        raise WorkOrderError("The recorded output requires inventory reconciliation", 409)
    _move(db, order, item_id, str(accepted), "production_output", key, user_id, commit=False)
    order.accepted_qty = accepted
    db.commit()
    return {"duplicate": False, "accepted_qty": str(accepted), **balances(db, item_id)}


def order_cost(db: Session, order_id) -> dict:
    order = db.get(MfgWorkOrder, order_id)
    entries = list(db.scalars(select(MfgLaborEntry).join(MfgWorkOperation).where(MfgWorkOperation.work_order_id == order.id)).all())
    if any(entry.cost_state != "known" for entry in entries) or not entries:
        return {"labor_state": "unknown" if entries else "not_configured", "labor_cost": None, "material_state": "not_configured"}
    total = sum((Decimal(entry.cost) for entry in entries), Decimal("0"))
    return {"labor_state": "known", "labor_cost": str(total.quantize(CENT)), "material_state": "not_configured"}


def traveler(db: Session, order_id) -> bytes:
    order = db.get(MfgWorkOrder, order_id)
    if order is None:
        raise WorkOrderError("Work order not found", 404)
    lines = [f"Work order {order.number}", f"Status {order.status}", "This sheet does not by itself approve a manufacturing release."]
    return _pdf(lines)
