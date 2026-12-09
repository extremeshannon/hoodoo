"""Production orders. Material movement goes through the inventory ledger."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.mfg.deps import permission_codes, user_can
from app.models import User
from app.mfg.business_models import MfgInventoryItem, MfgInventoryLedger
from app.mfg.inventory import InventoryError, _d, _pdf, balances, post_transaction
from app.mfg.models import MfgProduct
from app.mfg.equipment_models import MfgRoute, MfgRouteOperation, MfgRouteRevision
from app.mfg.sales_models import MfgSalesOrder, MfgSalesOrderLine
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
    if payload["origin"] == "sales_order":
        return _create_sales_work_order(db, payload)
    if any(payload.get(key) for key in ("sales_order_id", "sales_order_line_id", "route_revision_id")):
        raise WorkOrderError("Sales and routing references require a sales work order")
    row = MfgWorkOrder(
        number=_number(db), origin=payload["origin"], product_id=payload["product_id"],
        customer_id=payload.get("customer_id"), quantity=_qty(payload.get("quantity") or 1),
    )
    db.add(row)
    db.commit()
    return row


def _create_sales_work_order(db: Session, payload: dict) -> MfgWorkOrder:
    line_id = payload.get("sales_order_line_id")
    if line_id is None:
        raise WorkOrderError("Select a released sales order line", 409)
    line = db.get(MfgSalesOrderLine, line_id, with_for_update=True, populate_existing=True)
    if line is None:
        raise WorkOrderError("Sales order line not found", 404)
    sales = db.get(MfgSalesOrder, line.sales_order_id)
    if payload["product_id"] != line.product_id or payload.get("sales_order_id") not in (None, sales.id):
        raise WorkOrderError("The product and order must match the sales line", 409)
    if payload.get("customer_id") not in (None, sales.customer_id):
        raise WorkOrderError("The customer must match the sales order", 409)
    quantity = _qty(payload.get("quantity") or 1)
    if quantity != line.quantity or quantity <= 0:
        raise WorkOrderError("The work quantity must match the sales line quantity", 409)
    if line.product_release_id is None:
        raise WorkOrderError("Staff manufacturing release is required", 409)
    route_id = payload.get("route_revision_id")
    existing = db.scalar(select(MfgWorkOrder).where(MfgWorkOrder.sales_order_line_id == line.id))
    if existing is not None:
        if route_id == existing.route_revision_id:
            return existing
        raise WorkOrderError("This line already has a work order for another route", 409)

    route = db.execute(
        select(MfgRouteRevision, MfgRoute)
        .join(MfgRoute, MfgRoute.id == MfgRouteRevision.route_id)
        .where(MfgRouteRevision.id == route_id, MfgRoute.product_id == line.product_id, MfgRouteRevision.status == "approved")
    ).one_or_none()
    if route is None:
        raise WorkOrderError("An approved routing revision for the selected product is required", 409)
    steps = db.scalars(select(MfgRouteOperation).where(
        MfgRouteOperation.revision_id == route_id
    ).order_by(MfgRouteOperation.position)).all()
    if not steps:
        raise WorkOrderError("The approved route needs at least one operation", 409)

    order = MfgWorkOrder(
        number=_number(db), origin="sales_order", product_id=line.product_id, quantity=quantity,
        sales_order_id=sales.id, sales_order_line_id=line.id, customer_id=sales.customer_id,
        route_revision_id=route_id,
    )
    db.add(order)
    db.flush()
    db.add_all([
        MfgWorkOperation(work_order_id=order.id, name=step.name, position=step.position)
        for step in steps
    ])
    db.commit()
    return order


def set_status(db: Session, order_id, status: str, reason: str | None) -> MfgWorkOrder:
    row = db.get(MfgWorkOrder, order_id, with_for_update=True, populate_existing=True)
    if row is None:
        raise WorkOrderError("Work order not found", 404)
    if status not in TRANSITIONS.get(row.status, set()):
        raise WorkOrderError("That production status change is not allowed", 409)
    if row.sales_order_line_id and status in {"awaiting_inspection", "completed"}:
        unfinished = db.scalar(select(MfgWorkOperation.id).where(
            MfgWorkOperation.work_order_id == row.id, MfgWorkOperation.status != "complete"
        ).limit(1))
        if unfinished is not None:
            raise WorkOrderError("Complete the routed operations before inspection", 409)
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
            "assigned_user_id": row.assigned_user_id,
            "scheduled_start": row.scheduled_start,
            "scheduled_end": row.scheduled_end,
            "completed_qty": str(row.completed_qty),
            "rejected_qty": str(row.rejected_qty),
        }
        for row in rows
    ]


def add_operation(db: Session, order_id, payload: dict) -> MfgWorkOperation:
    order = db.get(MfgWorkOrder, order_id)
    if order is None:
        raise WorkOrderError("Work order not found", 404)
    if order.route_revision_id is not None:
        raise WorkOrderError("Operations are pinned to the approved route", 409)
    position = int(db.scalar(select(func.count()).select_from(MfgWorkOperation).where(MfgWorkOperation.work_order_id == order.id)) or 0) + 1
    row = MfgWorkOperation(work_order_id=order.id, position=position, name=(payload.get("name") or "").strip(), work_center_id=payload.get("work_center_id"))
    if not row.name:
        raise WorkOrderError("An operation needs a name")
    db.add(row)
    db.commit()
    return row


def _lock_operation_order(db: Session, operation_id):
    row = db.get(MfgWorkOperation, operation_id)
    if row is None:
        raise WorkOrderError("Operation not found", 404)
    order = db.get(MfgWorkOrder, row.work_order_id, with_for_update=True, populate_existing=True)
    db.refresh(row)
    return row, order


def schedule_operation(db: Session, operation_id, center_id, employee_id, start, end) -> MfgWorkOperation:
    row, order = _lock_operation_order(db, operation_id)
    if row.status != "ready" or order.status in {"cancelled", "completed", "closed"}:
        raise WorkOrderError("Only pending operations can be scheduled", 409)
    if start.utcoffset() is None or end.utcoffset() is None or start >= end:
        raise WorkOrderError("Enter an increasing schedule window with time zones")
    if db.get(MfgWorkCenter, center_id, with_for_update=True) is None:
        raise WorkOrderError("Work center not found", 404)
    employee = db.get(User, employee_id, with_for_update=True, populate_existing=True)
    if employee is None or not employee.is_active or employee.role not in {"staff", "admin"} or not user_can(
        permission_codes(db, employee.id), "mfg.production"
    ):
        raise WorkOrderError("Select an active employee with production access", 409)
    overlap = db.scalar(
        select(MfgWorkOperation.id)
        .join(MfgWorkOrder)
        .where(
            MfgWorkOperation.id != row.id,
            MfgWorkOrder.status.notin_(("cancelled", "completed", "closed")),
            MfgWorkOperation.scheduled_start < end,
            MfgWorkOperation.scheduled_end > start,
            or_(MfgWorkOperation.work_center_id == center_id, MfgWorkOperation.assigned_user_id == employee_id),
        ).limit(1)
    )
    if overlap is not None:
        raise WorkOrderError("The employee or work center has an overlapping operation", 409)
    if order.route_revision_id:
        dependency_conflict = db.scalar(select(MfgWorkOperation.id).where(
            MfgWorkOperation.work_order_id == order.id,
            or_(
                (MfgWorkOperation.position < row.position) & (MfgWorkOperation.scheduled_end > start),
                (MfgWorkOperation.position > row.position) & (MfgWorkOperation.scheduled_start < end),
            ),
        ).limit(1))
        if dependency_conflict is not None:
            raise WorkOrderError("Schedule operations in approved route order", 409)
    row.work_center_id = center_id
    row.assigned_user_id = employee_id
    row.scheduled_start = start
    row.scheduled_end = end
    db.commit()
    return row


def set_operation(db: Session, operation_id, status: str, completed: str, rejected: str, actor_id=None) -> MfgWorkOperation:
    row, order = _lock_operation_order(db, operation_id)
    if order.route_revision_id:
        if order.status != "in_progress" or row.assigned_user_id is None or row.scheduled_start is None:
            raise WorkOrderError("Start the work order and assign this operation first", 409)
        if actor_id != row.assigned_user_id and not user_can(permission_codes(db, actor_id), "mfg.approve"):
            raise WorkOrderError("Operation not found", 404)
        pending = db.scalar(select(MfgWorkOperation.id).where(
            MfgWorkOperation.work_order_id == order.id, MfgWorkOperation.position < row.position,
            MfgWorkOperation.status != "complete",
        ).limit(1))
        if pending is not None:
            raise WorkOrderError("Complete preceding route operations first", 409)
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
    if order.route_revision_id and order.status != "awaiting_inspection":
        raise WorkOrderError("Routed work must reach inspection before recording a result", 409)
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
    if order.sales_order_line_id:
        line = db.get(MfgSalesOrderLine, order.sales_order_line_id)
        item = db.get(MfgInventoryItem, item_id)
        if item is None or item.item_class != "finished" or (
            line.inventory_item_id is not None and line.inventory_item_id != item_id
        ):
            raise WorkOrderError("Select the finished inventory item for this sales line", 409)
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


NC_DISPOSITIONS = {"open", "rework", "scrap", "use_as_is", "return_to_supplier", "closed"}


def set_nonconformance_disposition(db: Session, nc_id, disposition: str) -> MfgNonconformance:
    """Record what was decided about a nonconforming quantity. The quantity itself is not changed."""
    if disposition not in NC_DISPOSITIONS:
        raise WorkOrderError("Disposition is not configured")
    row = db.get(MfgNonconformance, nc_id, with_for_update=True)
    if row is None:
        raise WorkOrderError("Defect record not found", 404)
    row.disposition = disposition
    db.commit()
    return row
