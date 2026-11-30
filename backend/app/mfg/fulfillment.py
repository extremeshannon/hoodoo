"""Shipping and returns. Missing rates stay unconfigured, and labels are not purchased."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.mfg.fulfillment_models import MfgFulfillment, MfgReturn, MfgShipRate, MfgShipment, MfgTrackingEvent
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


def create_fulfillment(db: Session, payload: dict, user_id) -> MfgFulfillment:
    key = (payload.get("idempotency_key") or "").strip()
    existing = db.scalar(select(MfgFulfillment).where(MfgFulfillment.idempotency_key == key))
    if existing is not None:
        return existing
    line = db.get(MfgSalesOrderLine, payload.get("sales_order_line_id"))
    order = db.get(MfgSalesOrder, payload.get("sales_order_id"))
    if line is None or order is None or line.sales_order_id != order.id:
        raise FulfillmentError("Sales order line not found", 404)
    quantity = _qty(payload.get("quantity"))
    if _fulfilled(db, line.id) + quantity > Decimal(line.quantity):
        raise FulfillmentError("Fulfillment quantity exceeds the order", 409)
    method = payload.get("method") or "ship"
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
    if line.inventory_item_id is None:
        row.posted = True
        row.status = "shipped" if row.method != "pickup" else "picked_up"
        db.commit()
        return
    try:
        post_transaction(db, {
            "item_id": line.inventory_item_id,
            "txn_type": "sales_fulfillment",
            "quantity": str(row.quantity),
            "unit": "ea",
            "idempotency_key": f"fulfill:{row.id}",
            "source_type": "fulfillment",
            "source_id": row.id,
            "reason": order.number,
        }, user_id)
    except InventoryError as exc:
        db.rollback()
        raise FulfillmentError(str(exc), exc.status_code) from exc
    row.posted = True
    row.status = "shipped" if row.method != "pickup" else "picked_up"
    db.commit()


def confirm_pickup(db: Session, fulfillment_id, user_id) -> MfgFulfillment:
    row = db.get(MfgFulfillment, fulfillment_id)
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
