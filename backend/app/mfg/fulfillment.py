"""Shipping and returns. Missing rates stay unconfigured, and labels are not purchased."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import String, func, select
from sqlalchemy.orm import Session

from app.mfg.fulfillment_models import MfgFulfillment, MfgReturn, MfgShipRate, MfgShipment, MfgTrackingEvent
from app.mfg.business_models import MfgInventoryLedger
from app.mfg.work_order_models import MfgWorkOrder
from app.mfg.inventory import InventoryError, _pdf, balances, post_transaction
from app.mfg.sales_models import MfgSalesOrder, MfgSalesOrderLine

QTY = Decimal("0.01")


class FulfillmentError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _qty(value) -> Decimal:
    return Decimal(str(value)).quantize(QTY)


def set_rate(db: Session, zone: str, amount: str | None) -> MfgShipRate:
    row = db.scalar(select(MfgShipRate).where(MfgShipRate.zone == zone))
    if row is None:
        row = MfgShipRate(zone=zone, source="manual")
        db.add(row)
    row.amount = None if amount in (None, "") else Decimal(str(amount)).quantize(Decimal("0.01"))
    db.commit()
    return row


def quote_rate(db: Session, zone: str) -> dict:
    row = db.scalar(select(MfgShipRate).where(MfgShipRate.zone == zone))
    if row is None or row.amount is None:
        return {"state": "not_configured", "amount": None, "uses_lower48_default": False}
    return {"state": "configured", "amount": str(row.amount), "source": "manual", "uses_lower48_default": False}


def _fulfilled(db: Session, line_id) -> Decimal:
    total = db.scalar(select(func.coalesce(func.sum(MfgFulfillment.quantity), 0)).where(MfgFulfillment.sales_order_line_id == line_id, MfgFulfillment.status != "cancelled"))
    return Decimal(total)


def _finished_output(db: Session, line):
    if line.proof_revision_id is None:
        return None
    entry = db.scalar(
        select(MfgInventoryLedger)
        .join(MfgWorkOrder, MfgInventoryLedger.idempotency_key == "prod-output:" + MfgWorkOrder.id.cast(String))
        .where(MfgWorkOrder.sales_order_line_id == line.id, MfgInventoryLedger.txn_type == "production_output")
    )
    if entry is None:
        raise FulfillmentError("Post the accepted finished goods before fulfillment", 409)
    return entry


def create_fulfillment(db: Session, payload: dict, user_id) -> MfgFulfillment:
    key = (payload.get("idempotency_key") or "").strip()
    if not key:
        raise FulfillmentError("Fulfillment needs an idempotency key")
    line = db.get(MfgSalesOrderLine, payload.get("sales_order_line_id"), with_for_update=True, populate_existing=True)
    order = db.get(MfgSalesOrder, payload.get("sales_order_id"))
    if line is None or order is None or line.sales_order_id != order.id:
        raise FulfillmentError("Sales order line not found", 404)
    quantity = _qty(payload.get("quantity"))
    method = payload.get("method") or "ship"
    existing = db.scalar(select(MfgFulfillment).where(MfgFulfillment.idempotency_key == key))
    if existing is not None:
        if existing.sales_order_line_id != line.id or existing.quantity != quantity or existing.method != method:
            raise FulfillmentError("That fulfillment key is already in use", 409)
        return existing
    if quantity <= 0 or method not in {"ship", "pickup"}:
        raise FulfillmentError("Enter a positive quantity and a supported fulfillment method")
    planned = _fulfilled(db, line.id) + quantity
    output = _finished_output(db, line)
    if planned > line.quantity or (output is not None and planned > output.input_qty):
        raise FulfillmentError("Fulfillment quantity exceeds the order or accepted output", 409)
    status = "pickup_ready" if method == "pickup" else "shipped"
    row = MfgFulfillment(idempotency_key=key, sales_order_id=order.id, sales_order_line_id=line.id, quantity=quantity, method=method, status=status, posted=False)
    db.add(row)
    db.flush()
    if method != "pickup":
        _post_sale(db, order, line, row, user_id)
    else:
        db.commit()
    return row


def _post_sale(db: Session, order, line, row: MfgFulfillment, user_id) -> None:
    if row.posted:
        return
    output = _finished_output(db, line)
    item_id = line.inventory_item_id if output is None else output.item_id
    if item_id is None:
        row.posted = True
        row.status = "shipped" if row.method != "pickup" else "picked_up"
        db.commit()
        return
    try:
        post_transaction(db, {
            "item_id": item_id,
            "txn_type": "sales_fulfillment",
            "quantity": str(row.quantity),
            "unit": "ea",
            "idempotency_key": f"fulfill:{row.id}",
            "source_type": "fulfillment",
            "source_id": row.id,
            "reason": order.number,
            "release_reservation": output is None,
        }, user_id, commit=False)
    except InventoryError as exc:
        db.rollback()
        raise FulfillmentError(str(exc), exc.status_code) from exc
    row.posted = True
    row.status = "shipped" if row.method != "pickup" else "picked_up"
    db.commit()


def confirm_pickup(db: Session, fulfillment_id, user_id) -> MfgFulfillment:
    row = db.get(MfgFulfillment, fulfillment_id, with_for_update=True, populate_existing=True)
    if row is None:
        raise FulfillmentError("Fulfillment not found", 404)
    if row.method != "pickup":
        raise FulfillmentError("This fulfillment is not a pickup", 409)
    if row.status == "picked_up":
        return row
    order = db.get(MfgSalesOrder, row.sales_order_id)
    line = db.get(MfgSalesOrderLine, row.sales_order_line_id)
    _post_sale(db, order, line, row, user_id)
    return row


def mock_label(db: Session, fulfillment_id, tracking: str | None) -> tuple[MfgShipment, bytes]:
    row = db.get(MfgFulfillment, fulfillment_id)
    if row is None:
        raise FulfillmentError("Fulfillment not found", 404)
    shipment = MfgShipment(fulfillment_id=row.id, provider="mock", tracking_number=tracking, carrier_billed=False)
    db.add(shipment)
    db.commit()
    return shipment, _pdf([f"Mock label {shipment.id}", "No carrier was billed."])


def add_tracking(db: Session, shipment_id, status: str, event_key: str) -> MfgTrackingEvent:
    existing = db.scalar(select(MfgTrackingEvent).where(MfgTrackingEvent.event_key == event_key))
    if existing is not None:
        return existing
    if db.get(MfgShipment, shipment_id) is None:
        raise FulfillmentError("Shipment not found", 404)
    row = MfgTrackingEvent(shipment_id=shipment_id, status=status, source="manual", event_key=event_key)
    db.add(row)
    db.commit()
    return row


def open_return(db: Session, payload: dict) -> MfgReturn:
    row = MfgReturn(sales_order_id=payload["sales_order_id"], item_id=payload["item_id"], quantity=_qty(payload.get("quantity")), status="requested", refund_processed=False)
    db.add(row)
    db.commit()
    return row


def progress_return(db: Session, return_id, status: str, user_id) -> MfgReturn:
    row = db.get(MfgReturn, return_id)
    if row is None:
        raise FulfillmentError("Return not found", 404)
    allowed = {"requested": {"approved"}, "approved": {"received"}, "received": {"inspected"}, "inspected": {"restocked", "scrapped"}}
    if status not in allowed.get(row.status, set()):
        raise FulfillmentError("That return status change is not allowed", 409)
    if status == "restocked":
        try:
            post_transaction(db, {
                "item_id": row.item_id,
                "txn_type": "customer_return",
                "quantity": str(row.quantity),
                "unit": "ea",
                "idempotency_key": f"return:{row.id}",
                "source_type": "return",
                "source_id": row.id,
                "reason": "inspected return",
            }, user_id)
        except InventoryError as exc:
            db.rollback()
            raise FulfillmentError(str(exc), exc.status_code) from exc
    row.status = status
    row.refund_processed = False
    db.commit()
    return row


def item_balances(db: Session, item_id) -> dict:
    return balances(db, item_id)
