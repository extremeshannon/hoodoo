"""Append-only inventory ledger, purchasing, and receiving.

Unknown cost stays unknown. It is never stored or reported as zero.
Incoming purchase orders are not available stock.
Shop inventory quantities are not written by this module.
"""

from __future__ import annotations

import csv
import io
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.mfg.business_models import (
    MfgCustomer,
    MfgInventoryItem,
    MfgInventoryLedger,
    MfgInventoryLot,
    MfgItemConversion,
    MfgPhysicalUnit,
    MfgPurchaseOrder,
    MfgPurchaseOrderLine,
    MfgReceipt,
    MfgReceiptLine,
    MfgReorderRule,
    MfgRetailStockPolicy,
    MfgStockCount,
    MfgStockCountLine,
)
from app.mfg.models import MfgStorageLocation, MfgSupplier, MfgUnit
from app.models import Product, ProductVariant

MONEY = Decimal("0.000001")
QTY = Decimal("0.000001")
ITEM_CLASSES = {
    "fabric", "sewing_thread", "embroidery_thread", "bobbin_thread", "webbing", "binding",
    "zipper", "hardware", "foam", "leather", "blank_apparel", "screen_print", "sublimation",
    "embroidery_supply", "packaging", "consumable", "work_in_progress", "finished",
    "purchased", "customer_owned",
}
LOCATION_KINDS = {
    "facility", "building", "room", "department", "production_area", "rack", "shelf",
    "cabinet", "drawer", "bin", "workstation", "equipment_storage",
}
TXN_TYPES = {
    "opening_balance", "purchase_receipt", "purchase_return", "inventory_transfer",
    "production_reservation", "reservation_release", "production_consumption", "production_output",
    "sales_reservation", "sales_fulfillment", "customer_return", "inventory_adjustment",
    "damage", "scrap", "waste", "cycle_count_correction", "incoming",
}


class InventoryError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _d(value, name="quantity") -> Decimal:
    if value is None or value == "":
        raise InventoryError(f"{name} is required")
    try:
        number = Decimal(str(value))
    except Exception as exc:
        raise InventoryError(f"{name} is not a number") from exc
    return number.quantize(QTY, rounding=ROUND_HALF_UP)


def _money(value) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value)).quantize(MONEY, rounding=ROUND_HALF_UP)
    except Exception as exc:
        raise InventoryError("Cost is not a number") from exc


def _unit(db: Session, code: str) -> MfgUnit:
    row = db.scalar(select(MfgUnit).where(MfgUnit.code == (code or "").strip().lower()))
    if row is None:
        raise InventoryError("That unit is not configured", 404)
    return row


def _item(db: Session, item_id, *, lock: bool = False) -> MfgInventoryItem:
    row = db.get(MfgInventoryItem, item_id, with_for_update=lock)
    if row is None:
        raise InventoryError("Inventory item not found", 404)
    return row


def create_customer(db: Session, payload: dict) -> MfgCustomer:
    kind = (payload.get("kind") or "business").strip()
    if kind not in {"individual", "business", "wholesale", "retail"}:
        raise InventoryError("Customer kind is not configured")
    name = (payload.get("name") or "").strip()
    if not name:
        raise InventoryError("A customer needs a name")
    row = MfgCustomer(kind=kind, name=name, branding_customer_id=payload.get("branding_customer_id"), user_id=payload.get("user_id"), notes=payload.get("notes"))
    db.add(row)
    from app.shared_customers import SharedCustomerError, push_to_loft

    try:
        push_to_loft(db, row)
        db.commit()
    except SharedCustomerError as exc:
        db.rollback()
        raise InventoryError(str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        raise InventoryError("That customer is already linked", 409) from exc
    return row


def _location_parent(db: Session, parent_id, location_id) -> None:
    current = parent_id
    seen = set()
    while current is not None:
        if location_id is not None and current == location_id:
            raise InventoryError("A location cannot contain itself", 409)
        if current in seen:
            raise InventoryError("Location parents cannot form a loop", 409)
        seen.add(current)
        parent = db.get(MfgStorageLocation, current)
        if parent is None:
            raise InventoryError("Parent location not found", 404)
        current = parent.parent_id


def create_location(db: Session, payload: dict) -> MfgStorageLocation:
    kind = (payload.get("kind") or "bin").strip()
    if kind not in LOCATION_KINDS:
        raise InventoryError("Location kind is not configured")
    code = (payload.get("code") or "").strip().upper()
    name = (payload.get("name") or "").strip()
    if not code or not name:
        raise InventoryError("A location needs a code and a name")
    if payload.get("parent_id"):
        _location_parent(db, payload["parent_id"], None)
    row = MfgStorageLocation(code=code, name=name, kind=kind, parent_id=payload.get("parent_id"), barcode=(payload.get("barcode") or None), notes=payload.get("notes"))
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise InventoryError("That location code or barcode is already in use", 409) from exc
    return row


def location_contents(db: Session, location_id) -> dict:
    location = db.get(MfgStorageLocation, location_id)
    if location is None:
        raise InventoryError("Location not found", 404)
    rows = []
    items = list(db.scalars(select(MfgInventoryItem).where(MfgInventoryItem.active.is_(True))).all())
    for item in items:
        balance = balances(db, item.id, location_id=location.id)
        if balance["on_hand"] or balance["reserved"] or balance["incoming"]:
            rows.append({"item_id": item.id, "code": item.code, "name": item.name, **balance})
    children = list(db.scalars(select(MfgStorageLocation).where(MfgStorageLocation.parent_id == location.id)).all())
    return {
        "id": location.id,
        "code": location.code,
        "name": location.name,
        "kind": location.kind,
        "barcode": location.barcode,
        "items": rows,
        "children": [{"id": child.id, "code": child.code, "name": child.name, "kind": child.kind} for child in children],
    }


def create_item(db: Session, payload: dict) -> MfgInventoryItem:
    item_class = (payload.get("item_class") or "").strip()
    if item_class not in ITEM_CLASSES:
        raise InventoryError("Item class is not configured")
    policy = payload.get("stock_policy") or "stocked"
    if policy not in {"stocked", "non_stocked", "made_to_order", "quote_required"}:
        raise InventoryError("Stock policy is not configured")
    tracking = payload.get("tracking") or "none"
    if tracking not in {"none", "lot", "physical"}:
        raise InventoryError("Tracking mode is not configured")
    unit = _unit(db, payload.get("stock_unit") or "ea")
    code = (payload.get("code") or "").strip().upper()
    name = (payload.get("name") or "").strip()
    if len(code) < 2 or not name:
        raise InventoryError("An item needs a code and a name")
    if payload.get("owner_customer_id") and db.get(MfgCustomer, payload["owner_customer_id"]) is None:
        raise InventoryError("Owning customer not found", 404)
    row = MfgInventoryItem(
        code=code,
        name=name,
        item_class=item_class,
        stock_policy=policy,
        tracking=tracking,
        material_variant_id=payload.get("material_variant_id"),
        thread_variant_id=payload.get("thread_variant_id"),
        mfg_variant_id=payload.get("mfg_variant_id"),
        stock_unit_id=unit.id,
        owner_customer_id=payload.get("owner_customer_id"),
        notes=payload.get("notes"),
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise InventoryError("That item code is already in use", 409) from exc
    return row


def add_conversion(db: Session, item_id, payload: dict) -> MfgItemConversion:
    item = _item(db, item_id)
    source = _unit(db, payload.get("from_unit") or "")
    target = _unit(db, payload.get("to_unit") or "")
    if target.id != item.stock_unit_id:
        raise InventoryError("Conversions are stored into the item stock unit")
    factor = _d(payload.get("factor"), "factor")
    if factor <= 0:
        raise InventoryError("A conversion factor must be greater than zero")
    row = MfgItemConversion(item_id=item.id, from_unit_id=source.id, to_unit_id=target.id, factor=factor, notes=payload.get("notes"))
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise InventoryError("That conversion already exists", 409) from exc
    return row


def convert(db: Session, item: MfgInventoryItem, qty: Decimal, unit_code: str) -> tuple[Decimal, Decimal]:
    unit = _unit(db, unit_code)
    if unit.id == item.stock_unit_id:
        return qty, Decimal("1")
    configured = db.scalar(
        select(MfgItemConversion).where(
            MfgItemConversion.item_id == item.id,
            MfgItemConversion.from_unit_id == unit.id,
            MfgItemConversion.to_unit_id == item.stock_unit_id,
        )
    )
    stock = db.get(MfgUnit, item.stock_unit_id)
    if configured is not None:
        factor = Decimal(configured.factor)
    elif stock and stock.dimension == unit.dimension and Decimal(unit.to_base_factor) > 0:
        factor = (Decimal(unit.to_base_factor) / Decimal(stock.to_base_factor)).quantize(Decimal("0.00000001"))
    else:
        raise InventoryError("No unit conversion is configured for this item")
    return (qty * factor).quantize(QTY, rounding=ROUND_HALF_UP), factor


def _sum(db: Session, item_id, *, location_id=None, lot_id=None, physical_id=None) -> dict:
    query = select(
        func.coalesce(func.sum(MfgInventoryLedger.on_hand_delta), 0),
        func.coalesce(func.sum(MfgInventoryLedger.reserved_delta), 0),
        func.coalesce(func.sum(MfgInventoryLedger.incoming_delta), 0),
        func.coalesce(func.sum(MfgInventoryLedger.damaged_delta), 0),
        func.coalesce(func.sum(MfgInventoryLedger.quarantine_delta), 0),
    ).where(MfgInventoryLedger.item_id == item_id)
    if location_id is not None:
        query = query.where(MfgInventoryLedger.location_id == location_id)
    if lot_id is not None:
        query = query.where(MfgInventoryLedger.lot_id == lot_id)
    if physical_id is not None:
        query = query.where(MfgInventoryLedger.physical_unit_id == physical_id)
    on_hand, reserved, incoming, damaged, quarantine = db.execute(query).one()
    on_hand, reserved = Decimal(on_hand), Decimal(reserved)
    available = on_hand - reserved
    return {
        "on_hand": on_hand,
        "reserved": reserved,
        "available": available,
        "incoming": Decimal(incoming),
        "backordered": Decimal("0"),
        "damaged": Decimal(damaged),
        "quarantined": Decimal(quarantine),
    }


def balances(db: Session, item_id, *, location_id=None) -> dict:
    item = _item(db, item_id)
    totals = _sum(db, item.id, location_id=location_id)
    rule = db.get(MfgReorderRule, item.id)
    if item.owner_customer_id:
        value = {"state": "excluded", "value": None, "reason": "customer-owned inventory is excluded from Hoodoo valuation"}
    elif not item.avg_cost_known or item.avg_unit_cost is None:
        value = {"state": "unknown", "value": None}
    else:
        value = {"state": "value", "value": str((totals["on_hand"] * Decimal(item.avg_unit_cost)).quantize(MONEY))}
    totals.update({
        "inventory_value": value,
        "average_unit_cost": None if not item.avg_cost_known else str(item.avg_unit_cost),
        "average_cost_state": "known" if item.avg_cost_known else "unknown",
        "last_purchase_cost": None if item.last_purchase_cost is None else str(item.last_purchase_cost),
        "reorder_level": None if rule is None or rule.minimum_qty is None else str(rule.minimum_qty),
        "preferred_stock_level": None if rule is None or rule.preferred_qty is None else str(rule.preferred_qty),
    })
    return {key: (str(val) if isinstance(val, Decimal) else val) for key, val in totals.items()}


def _blocked(db: Session, payload) -> None:
    lot_id = payload.get("lot_id")
    if lot_id:
        lot = db.get(MfgInventoryLot, lot_id)
        if lot is None:
            raise InventoryError("Lot not found", 404)
        if lot.inspection_status in {"rejected", "quarantine"} or (lot.expires_on and lot.expires_on < date.today()):
            raise InventoryError("Rejected, expired, or quarantined stock cannot be allocated", 409)
    physical_id = payload.get("physical_unit_id")
    if physical_id:
        unit = db.get(MfgPhysicalUnit, physical_id)
        if unit is None:
            raise InventoryError("Physical stock unit not found", 404)
        if unit.condition in {"rejected", "quarantine", "expired", "damaged"} or unit.inspection_status in {"rejected", "quarantine"}:
            raise InventoryError("That physical stock unit cannot be allocated", 409)
        if unit.expires_on and unit.expires_on < date.today():
            raise InventoryError("Expired stock cannot be allocated", 409)


def _effects(txn_type: str, stock_qty: Decimal) -> dict:
    zero = Decimal("0")
    effects = {"on_hand": zero, "reserved": zero, "incoming": zero, "damaged": zero, "quarantine": zero}
    if txn_type in {"opening_balance", "purchase_receipt", "production_output", "customer_return"}:
        effects["on_hand"] = stock_qty
    elif txn_type in {"purchase_return", "scrap", "waste"}:
        effects["on_hand"] = -stock_qty
    elif txn_type in {"production_reservation", "sales_reservation"}:
        effects["reserved"] = stock_qty
    elif txn_type == "reservation_release":
        effects["reserved"] = -stock_qty
    elif txn_type in {"production_consumption", "sales_fulfillment"}:
        effects["on_hand"] = -stock_qty
        effects["reserved"] = -stock_qty
    elif txn_type == "damage":
        effects["on_hand"] = -stock_qty
        effects["damaged"] = stock_qty
    elif txn_type == "incoming":
        effects["incoming"] = stock_qty
    elif txn_type in {"inventory_adjustment", "cycle_count_correction"}:
        effects["on_hand"] = stock_qty
    else:
        raise InventoryError("Transaction type is not configured")
    return effects


def _apply_average(item: MfgInventoryItem, before: Decimal, delta: Decimal, stock_cost: Decimal | None) -> None:
    if delta <= 0:
        return
    if stock_cost is None:
        item.avg_cost_known = False
        item.avg_unit_cost = None
        return
    if not item.avg_cost_known and item.avg_unit_cost is not None:
        item.avg_cost_known = False
        item.avg_unit_cost = None
        return
    total_qty = before + delta
    if not item.avg_cost_known or item.avg_unit_cost is None or before <= 0:
        item.avg_unit_cost = stock_cost
    else:
        item.avg_unit_cost = ((before * Decimal(item.avg_unit_cost)) + (delta * stock_cost)) / total_qty
    item.avg_cost_known = True
    item.last_purchase_cost = stock_cost


def _insert(db: Session, item: MfgInventoryItem, payload: dict, effects: dict, factor: Decimal, user_id, key: str) -> MfgInventoryLedger:
    current = _sum(db, item.id, location_id=payload.get("location_id"), lot_id=payload.get("lot_id"), physical_id=payload.get("physical_unit_id"))
    projected = {
        "on_hand": Decimal(current["on_hand"]) + effects["on_hand"],
        "reserved": Decimal(current["reserved"]) + effects["reserved"],
        "damaged": Decimal(current["damaged"]) + effects["damaged"],
        "quarantine": Decimal(current["quarantined"]) + effects["quarantine"],
    }
    if projected["on_hand"] < 0 or projected["reserved"] < 0 or projected["reserved"] > projected["on_hand"] + Decimal("0.000001"):
        raise InventoryError("That posting would make inventory negative", 409)
    incoming_base = Decimal(_sum(db, item.id)["incoming"]) if effects["incoming"] < 0 else Decimal(current["incoming"])
    if incoming_base + effects["incoming"] < 0:
        effects["incoming"] = -incoming_base
    allocating = payload.get("txn_type") in {"production_reservation", "sales_reservation", "production_consumption", "sales_fulfillment"}
    if allocating:
        _blocked(db, payload)
        if item.owner_customer_id and str(payload.get("for_customer_id") or "") != str(item.owner_customer_id):
            raise InventoryError("Another customer's materials cannot be consumed", 409)
    stock_cost = _money(payload.get("stock_unit_cost"))
    if payload.get("txn_type") in {"opening_balance", "purchase_receipt", "production_output", "customer_return"}:
        _apply_average(item, Decimal(current["on_hand"]), effects["on_hand"], stock_cost)
    row = MfgInventoryLedger(
        item_id=item.id,
        txn_type=payload["txn_type"],
        on_hand_delta=effects["on_hand"],
        reserved_delta=effects["reserved"],
        incoming_delta=effects["incoming"],
        damaged_delta=effects["damaged"],
        quarantine_delta=effects["quarantine"],
        unit_id=payload["unit_id"],
        input_qty=payload["input_qty"],
        conversion_factor=factor,
        location_id=payload.get("location_id"),
        lot_id=payload.get("lot_id"),
        physical_unit_id=payload.get("physical_unit_id"),
        unit_cost=stock_cost,
        source_type=payload.get("source_type"),
        source_id=None if payload.get("source_id") is None else str(payload.get("source_id")),
        reason=payload.get("reason"),
        notes=payload.get("notes"),
        idempotency_key=key,
        reverses_id=payload.get("reverses_id"),
        group_id=payload.get("group_id"),
        posted_by=user_id,
    )
    db.add(row)
    db.flush()
    return row


def post_transaction(db: Session, payload: dict, user_id, *, commit: bool = True) -> MfgInventoryLedger:
    key = (payload.get("idempotency_key") or "").strip()
    if not key:
        raise InventoryError("A posting needs an idempotency key")
    existing = db.scalar(select(MfgInventoryLedger).where(MfgInventoryLedger.idempotency_key == key))
    if existing is not None:
        return existing
    txn_type = payload.get("txn_type")
    if txn_type not in TXN_TYPES or txn_type == "inventory_transfer":
        raise InventoryError("Use the transfer posting for inventory transfers")
    item = _item(db, payload.get("item_id"), lock=True)
    if item.stock_policy != "stocked" and txn_type in {"sales_reservation", "production_reservation", "sales_fulfillment", "production_consumption"}:
        raise InventoryError("This item is not stocked, so it is not reserved")
    qty = _d(payload.get("quantity"))
    if txn_type not in {"inventory_adjustment", "cycle_count_correction"} and qty <= 0:
        raise InventoryError("Quantity must be greater than zero")
    stock_qty, factor = convert(db, item, qty if qty >= 0 else -qty, payload.get("unit") or "ea")
    if qty < 0:
        stock_qty = -stock_qty
    unit = _unit(db, payload.get("unit") or "ea")
    body = dict(payload)
    body["txn_type"] = txn_type
    body["unit_id"] = unit.id
    body["input_qty"] = qty
    purchase_cost = _money(payload.get("unit_cost"))
    body["stock_unit_cost"] = None if purchase_cost is None else (purchase_cost / factor if factor else purchase_cost)
    effects = _effects(txn_type, stock_qty)
    if txn_type in {"production_consumption", "sales_fulfillment"} and not payload.get("release_reservation", True):
        effects["reserved"] = Decimal("0")
    if not commit:
        return _insert(db, item, body, effects, factor, user_id, key)
    try:
        row = _insert(db, item, body, effects, factor, user_id, key)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        again = db.scalar(select(MfgInventoryLedger).where(MfgInventoryLedger.idempotency_key == key))
        if again is not None:
            return again
        raise InventoryError("That posting could not be saved", 409) from exc
    return row


def transfer(db: Session, payload: dict, user_id) -> dict:
    key = (payload.get("idempotency_key") or "").strip()
    if not key:
        raise InventoryError("A transfer needs an idempotency key")
    existing = db.scalar(select(MfgInventoryLedger).where(MfgInventoryLedger.idempotency_key == key + ":out"))
    if existing is not None:
        inbound = db.scalar(select(MfgInventoryLedger).where(MfgInventoryLedger.idempotency_key == key + ":in"))
        return {"out": existing.id, "in": None if inbound is None else inbound.id}
    item = _item(db, payload.get("item_id"), lock=True)
    qty = _d(payload.get("quantity"))
    if qty <= 0:
        raise InventoryError("Quantity must be greater than zero")
    stock_qty, factor = convert(db, item, qty, payload.get("unit") or "ea")
    unit = _unit(db, payload.get("unit") or "ea")
    group = uuid.uuid4()
    common = {
        "txn_type": "inventory_transfer",
        "item_id": item.id,
        "unit_id": unit.id,
        "input_qty": qty,
        "location_id": payload.get("from_location_id"),
        "lot_id": payload.get("lot_id"),
        "physical_unit_id": payload.get("physical_unit_id"),
        "reason": payload.get("reason"),
        "group_id": group,
        "source_type": "transfer",
    }
    out_effects = {"on_hand": -stock_qty, "reserved": Decimal("0"), "incoming": Decimal("0"), "damaged": Decimal("0"), "quarantine": Decimal("0")}
    in_effects = {"on_hand": stock_qty, "reserved": Decimal("0"), "incoming": Decimal("0"), "damaged": Decimal("0"), "quarantine": Decimal("0")}
    outbound = _insert(db, item, common, out_effects, factor, user_id, key + ":out")
    inbound_body = dict(common)
    inbound_body["location_id"] = payload.get("to_location_id")
    inbound = _insert(db, item, inbound_body, in_effects, factor, user_id, key + ":in")
    db.commit()
    return {"out": outbound.id, "in": inbound.id}


def create_physical(db: Session, item_id, payload: dict, user_id) -> MfgPhysicalUnit:
    item = _item(db, item_id)
    qty = _d(payload.get("quantity"))
    row = MfgPhysicalUnit(
        item_id=item.id,
        code=(payload.get("code") or "").strip().upper(),
        kind=payload.get("kind") or "roll",
        location_id=payload.get("location_id"),
        original_qty=qty,
        remaining_qty=qty,
        unit_cost=_money(payload.get("unit_cost")),
        condition=payload.get("condition") or "available",
        quantity_state=payload.get("quantity_state") or "measured",
    )
    if row.quantity_state not in {"measured", "estimated"}:
        raise InventoryError("Quantity must be measured or estimated")
    if not row.code:
        raise InventoryError("A physical stock unit needs a code")
    if row.kind not in {"roll", "partial_roll", "remnant", "cone", "spool", "webbing_roll", "serialized", "container", "other"}:
        raise InventoryError("Physical stock kind is not configured")
    db.add(row)
    db.flush()
    post_transaction(db, {
        "item_id": item.id,
        "txn_type": "opening_balance",
        "quantity": str(qty),
        "unit": db.get(MfgUnit, item.stock_unit_id).code,
        "unit_cost": None if row.unit_cost is None else str(row.unit_cost),
        "location_id": row.location_id,
        "physical_unit_id": row.id,
        "idempotency_key": f"physical-open:{row.id}",
        "reason": "physical stock unit",
    }, user_id)
    return row


def split_physical(db: Session, physical_id, payload: dict, user_id) -> MfgPhysicalUnit:
    parent = db.get(MfgPhysicalUnit, physical_id, with_for_update=True)
    if parent is None:
        raise InventoryError("Physical stock unit not found", 404)
    qty = _d(payload.get("quantity"))
    if qty <= 0 or qty >= Decimal(parent.remaining_qty):
        raise InventoryError("Split quantity must be less than the remaining quantity")
    child = MfgPhysicalUnit(
        item_id=parent.item_id,
        parent_id=parent.id,
        lot_id=parent.lot_id,
        code=(payload.get("code") or "").strip().upper(),
        kind=payload.get("kind") or parent.kind,
        location_id=payload.get("location_id") or parent.location_id,
        original_qty=qty,
        remaining_qty=qty,
        unit_cost=parent.unit_cost,
        condition=parent.condition,
        inspection_status=parent.inspection_status,
        expires_on=parent.expires_on,
    )
    if not child.code:
        raise InventoryError("A split needs a code")
    parent.remaining_qty = Decimal(parent.remaining_qty) - qty
    db.add(child)
    db.flush()
    item = _item(db, parent.item_id, lock=True)
    group = uuid.uuid4()
    factor = Decimal("1")
    unit_id = item.stock_unit_id
    base = {"txn_type": "inventory_transfer", "unit_id": unit_id, "input_qty": qty, "lot_id": parent.lot_id, "group_id": group, "source_type": "split", "reason": "physical split"}
    out_body = dict(base, location_id=parent.location_id, physical_unit_id=parent.id)
    in_body = dict(base, location_id=child.location_id, physical_unit_id=child.id)
    zero = Decimal("0")
    _insert(db, item, out_body, {"on_hand": -qty, "reserved": zero, "incoming": zero, "damaged": zero, "quarantine": zero}, factor, user_id, f"split:{parent.id}:{child.code}:out")
    _insert(db, item, in_body, {"on_hand": qty, "reserved": zero, "incoming": zero, "damaged": zero, "quarantine": zero}, factor, user_id, f"split:{parent.id}:{child.code}:in")
    db.commit()
    return child


def preview_opening_csv(db: Session, text: str) -> dict:
    reader = csv.DictReader(io.StringIO(text or ""))
    rows = []
    seen = set()
    errors = []
    for index, raw in enumerate(reader, start=2):
        code = (raw.get("item_code") or "").strip().upper()
        key = (code, (raw.get("location_code") or "").strip().upper(), (raw.get("lot") or "").strip())
        problems = []
        if key in seen:
            problems.append("duplicate row")
        seen.add(key)
        item = db.scalar(select(MfgInventoryItem).where(MfgInventoryItem.code == code))
        location = db.scalar(select(MfgStorageLocation).where(MfgStorageLocation.code == key[1]))
        if item is None:
            problems.append("unknown item")
        if location is None:
            problems.append("unknown location")
        try:
            quantity = _d(raw.get("quantity"))
            if quantity < 0:
                problems.append("negative quantity")
        except InventoryError:
            problems.append("quantity is not a number")
            quantity = None
        cost = raw.get("unit_cost")
        cost_state = "unknown" if cost is None or str(cost).strip() == "" else "known"
        if cost_state == "known":
            try:
                _money(cost)
            except InventoryError:
                problems.append("cost is not a number")
        if problems:
            errors.append({"line": index, "problems": problems})
        rows.append({"line": index, "item_code": code, "quantity": None if quantity is None else str(quantity), "unit_cost_state": cost_state, "problems": problems})
    return {"rows": rows, "errors": errors, "ready": not errors and bool(rows)}


def post_opening_csv(db: Session, text: str, user_id, *, confirm: bool) -> dict:
    preview = preview_opening_csv(db, text)
    if not confirm:
        raise InventoryError("Opening inventory requires explicit confirmation")
    if not preview["ready"]:
        raise InventoryError("Fix the import errors before posting")
    posted = []
    for raw in csv.DictReader(io.StringIO(text)):
        item = db.scalar(select(MfgInventoryItem).where(MfgInventoryItem.code == (raw.get("item_code") or "").strip().upper()))
        location = db.scalar(select(MfgStorageLocation).where(MfgStorageLocation.code == (raw.get("location_code") or "").strip().upper()))
        row = post_transaction(db, {
            "item_id": item.id,
            "txn_type": "opening_balance",
            "quantity": raw.get("quantity"),
            "unit": raw.get("unit") or "ea",
            "unit_cost": raw.get("unit_cost") or None,
            "location_id": location.id,
            "idempotency_key": f"opening:{item.id}:{location.id}:{(raw.get('lot') or '').strip()}:{raw.get('quantity')}",
            "reason": "opening balance",
        }, user_id)
        posted.append(str(row.id))
    return {"posted": posted}


def _next_po_number(db: Session) -> str:
    from app.mfg.numbering import next_number

    return next_number(db, MfgPurchaseOrder.number, "PO")


def create_purchase_order(db: Session, payload: dict, user_id) -> MfgPurchaseOrder:
    if db.get(MfgSupplier, payload.get("supplier_id")) is None:
        raise InventoryError("Supplier not found", 404)
    row = MfgPurchaseOrder(
        number=_next_po_number(db),
        supplier_id=payload["supplier_id"],
        status="draft",
        order_date=payload.get("order_date"),
        expected_on=payload.get("expected_on"),
        payment_terms=payload.get("payment_terms"),
        shipping_method=payload.get("shipping_method"),
        tracking=payload.get("tracking"),
        supplier_reference=payload.get("supplier_reference"),
        currency=(payload.get("currency") or "USD")[:3],
        notes=payload.get("notes"),
        created_by=user_id,
    )
    db.add(row)
    db.commit()
    return row


def add_po_line(db: Session, purchase_order_id, payload: dict) -> MfgPurchaseOrderLine:
    order = db.get(MfgPurchaseOrder, purchase_order_id)
    if order is None:
        raise InventoryError("Purchase order not found", 404)
    if order.status != "draft":
        raise InventoryError("Only a draft purchase order can be edited")
    item = _item(db, payload.get("item_id"))
    unit = _unit(db, payload.get("unit") or "ea")
    convert(db, item, _d(payload.get("quantity")), unit.code)
    row = MfgPurchaseOrderLine(
        purchase_order_id=order.id,
        item_id=item.id,
        description=(payload.get("description") or item.name).strip(),
        quantity=_d(payload.get("quantity")),
        unit_id=unit.id,
        unit_price=_money(payload.get("unit_price")),
        discount_amount=_money(payload.get("discount_amount")) or Decimal("0"),
        tax_amount=_money(payload.get("tax_amount")) or Decimal("0"),
        notes=payload.get("notes"),
    )
    db.add(row)
    db.commit()
    return row


def set_po_status(db: Session, purchase_order_id, status: str, user_id) -> MfgPurchaseOrder:
    order = db.get(MfgPurchaseOrder, purchase_order_id, with_for_update=True)
    if order is None:
        raise InventoryError("Purchase order not found", 404)
    allowed = {
        "draft": {"awaiting_approval", "cancelled"},
        "awaiting_approval": {"approved", "draft", "cancelled"},
        "approved": {"ordered", "cancelled"},
        "ordered": {"cancelled"},
        "partially_received": {"closed"},
        "received": {"closed"},
        "closed": set(),
        "cancelled": set(),
    }
    if status not in allowed.get(order.status, set()):
        raise InventoryError("That purchase order status change is not allowed")
    was = order.status
    order.status = status
    stock_lines = select(MfgPurchaseOrderLine).where(MfgPurchaseOrderLine.purchase_order_id == order.id, MfgPurchaseOrderLine.item_id.is_not(None))
    if status in {"cancelled", "closed"} and was in {"ordered", "partially_received"}:
        # What never arrived is no longer on its way.
        for line in db.scalars(stock_lines).all():
            left = Decimal(line.quantity) - Decimal(line.qty_received)
            if left <= 0:
                continue
            item = _item(db, line.item_id, lock=True)
            unit = db.get(MfgUnit, line.unit_id)
            stock_qty, factor = convert(db, item, left, unit.code)
            _insert(
                db,
                item,
                {"txn_type": "incoming", "unit_id": unit.id, "input_qty": left, "source_type": "purchase_order", "source_id": line.id, "reason": f"{order.number} {status}"},
                {"on_hand": Decimal("0"), "reserved": Decimal("0"), "incoming": -stock_qty, "damaged": Decimal("0"), "quarantine": Decimal("0")},
                factor,
                user_id,
                f"po-not-coming:{line.id}",
            )
    if status == "ordered":
        for line in db.scalars(stock_lines).all():
            item = _item(db, line.item_id, lock=True)
            unit = db.get(MfgUnit, line.unit_id)
            stock_qty, factor = convert(db, item, Decimal(line.quantity), unit.code)
            _insert(
                db,
                item,
                {"txn_type": "incoming", "unit_id": unit.id, "input_qty": Decimal(line.quantity), "source_type": "purchase_order", "source_id": line.id, "reason": order.number},
                {"on_hand": Decimal("0"), "reserved": Decimal("0"), "incoming": stock_qty, "damaged": Decimal("0"), "quarantine": Decimal("0")},
                factor,
                user_id,
                f"po-incoming:{line.id}",
            )
    db.commit()
    return order


def _allocate_freight(lines: list[MfgReceiptLine], po_lines: dict, amount: Decimal | None, method: str | None) -> None:
    if amount is None:
        for line in lines:
            line.freight_amount = None
            line.landed_unit_cost = line.unit_cost
        return
    if not method:
        raise InventoryError("Freight allocation needs a method")
    if method == "manual":
        manual = sum(Decimal(line.freight_amount or 0) for line in lines)
        if manual != amount:
            raise InventoryError("Manual freight allocations must equal the freight amount")
    else:
        weights = []
        for line in lines:
            po_line = po_lines[line.purchase_order_line_id]
            qty = Decimal(line.accepted_qty) + Decimal(line.damaged_qty)
            if method == "quantity":
                weights.append(qty)
            elif method == "value":
                if line.unit_cost is None:
                    raise InventoryError("Value allocation needs a known unit cost")
                weights.append(qty * Decimal(line.unit_cost))
            elif method == "weight":
                if line.weight is None:
                    raise InventoryError("Weight allocation needs a configured line weight")
                weights.append(Decimal(line.weight))
            else:
                raise InventoryError("Freight method is not configured")
        total = sum(weights, Decimal("0"))
        if total <= 0:
            raise InventoryError("Freight cannot be allocated across zero quantities")
        running = Decimal("0")
        for index, line in enumerate(lines):
            share = amount if index == len(lines) - 1 else (amount * weights[index] / total).quantize(MONEY)
            if index < len(lines) - 1:
                running += share
            else:
                share = amount - running
            line.freight_amount = share
    for line in lines:
        qty = Decimal(line.accepted_qty) + Decimal(line.damaged_qty)
        if line.unit_cost is None or qty <= 0:
            line.landed_unit_cost = None
        else:
            line.landed_unit_cost = ((qty * Decimal(line.unit_cost)) + Decimal(line.freight_amount or 0)) / qty


def create_receipt(db: Session, purchase_order_id, payload: dict, user_id) -> MfgReceipt:
    order = db.get(MfgPurchaseOrder, purchase_order_id, with_for_update=True)
    if order is None:
        raise InventoryError("Purchase order not found", 404)
    if order.status not in {"ordered", "partially_received"}:
        raise InventoryError("Only an ordered purchase order can be received")
    marker = (payload.get("idempotency_key") or "").strip()
    if marker:
        existing = db.scalar(select(MfgReceipt).where(MfgReceipt.purchase_order_id == order.id, MfgReceipt.notes == f"idempotency:{marker}"))
        if existing is not None:
            return existing
    receipt = MfgReceipt(
        purchase_order_id=order.id,
        received_on=payload.get("received_on") or date.today(),
        packing_slip=payload.get("packing_slip"),
        supplier_invoice=payload.get("supplier_invoice"),
        freight_amount=_money(payload.get("freight_amount")),
        freight_method=payload.get("freight_method"),
        notes=f"idempotency:{marker}" if marker else payload.get("notes"),
    )
    db.add(receipt)
    db.flush()
    made = []
    po_lines = {}
    for raw in payload.get("lines") or []:
        po_line = db.get(MfgPurchaseOrderLine, raw.get("purchase_order_line_id"), with_for_update=True)
        if po_line is None or po_line.purchase_order_id != order.id:
            raise InventoryError("Purchase order line not found", 404)
        accepted, damaged, rejected = _d(raw.get("accepted_qty") or 0), _d(raw.get("damaged_qty") or 0), _d(raw.get("rejected_qty") or 0)
        incoming_total = accepted + damaged + rejected
        if incoming_total <= 0:
            raise InventoryError("A receipt line needs a quantity")
        remaining = Decimal(po_line.quantity) - Decimal(po_line.qty_received)
        if incoming_total > remaining and not raw.get("allow_over"):
            raise InventoryError("Over-receipt requires approval", 409)
        if db.get(MfgStorageLocation, raw.get("location_id")) is None:
            raise InventoryError("Storage location not found", 404)
        line = MfgReceiptLine(
            receipt_id=receipt.id,
            purchase_order_line_id=po_line.id,
            location_id=raw["location_id"],
            accepted_qty=accepted,
            damaged_qty=damaged,
            rejected_qty=rejected,
            unit_cost=_money(po_line.unit_price if raw.get("unit_cost") in (None, "") else raw.get("unit_cost")),
            weight=_money(raw.get("weight")),
            lot_code=raw.get("lot_code"),
            physical_code=raw.get("physical_code"),
            allow_over=bool(raw.get("allow_over")),
            freight_amount=_money(raw.get("freight_amount")),
        )
        db.add(line)
        made.append(line)
        po_lines[po_line.id] = po_line
    _allocate_freight(made, po_lines, receipt.freight_amount, receipt.freight_method)
    db.flush()
    for line in made:
        po_line = po_lines[line.purchase_order_line_id]
        item = _item(db, po_line.item_id, lock=True)
        unit = db.get(MfgUnit, po_line.unit_id)
        lot_id = None
        if line.lot_code:
            lot = MfgInventoryLot(item_id=item.id, lot_number=line.lot_code, supplier_id=order.supplier_id, receipt_id=receipt.id, location_id=line.location_id, original_qty=line.accepted_qty, inspection_status="accepted")
            db.add(lot)
            db.flush()
            lot_id = lot.id
        physical_id = None
        if line.physical_code:
            physical = MfgPhysicalUnit(
                item_id=item.id,
                lot_id=lot_id,
                code=line.physical_code,
                kind="roll",
                location_id=line.location_id,
                original_qty=line.accepted_qty,
                remaining_qty=line.accepted_qty,
                unit_cost=line.landed_unit_cost,
                condition="available",
            )
            db.add(physical)
            db.flush()
            physical_id = physical.id
        factor_qty, factor = convert(db, item, Decimal("1"), unit.code)
        landed = None if line.landed_unit_cost is None else Decimal(line.landed_unit_cost) / factor
        if Decimal(line.accepted_qty) > 0:
            stock_qty, factor = convert(db, item, Decimal(line.accepted_qty), unit.code)
            _insert(db, item, {
                "txn_type": "purchase_receipt",
                "unit_id": unit.id,
                "input_qty": Decimal(line.accepted_qty),
                "location_id": line.location_id,
                "lot_id": lot_id,
                "physical_unit_id": physical_id,
                "stock_unit_cost": landed,
                "source_type": "receipt",
                "source_id": line.id,
                "reason": order.number,
            }, {"on_hand": stock_qty, "reserved": Decimal("0"), "incoming": -stock_qty, "damaged": Decimal("0"), "quarantine": Decimal("0")}, factor, user_id, f"receipt:{line.id}:accepted")
        if Decimal(line.damaged_qty) > 0:
            stock_qty, factor = convert(db, item, Decimal(line.damaged_qty), unit.code)
            _insert(db, item, {
                "txn_type": "damage",
                "unit_id": unit.id,
                "input_qty": Decimal(line.damaged_qty),
                "location_id": line.location_id,
                "lot_id": lot_id,
                "source_type": "receipt",
                "source_id": line.id,
                "reason": "damaged on receipt",
            }, {"on_hand": Decimal("0"), "reserved": Decimal("0"), "incoming": -stock_qty, "damaged": stock_qty, "quarantine": Decimal("0")}, factor, user_id, f"receipt:{line.id}:damaged")
        if Decimal(line.rejected_qty) > 0:
            stock_qty, factor = convert(db, item, Decimal(line.rejected_qty), unit.code)
            _insert(db, item, {
                "txn_type": "incoming",
                "unit_id": unit.id,
                "input_qty": Decimal(line.rejected_qty),
                "location_id": line.location_id,
                "source_type": "receipt",
                "source_id": line.id,
                "reason": "rejected on receipt",
            }, {"on_hand": Decimal("0"), "reserved": Decimal("0"), "incoming": -stock_qty, "damaged": Decimal("0"), "quarantine": Decimal("0")}, factor, user_id, f"receipt:{line.id}:rejected")
        po_line.qty_received = Decimal(po_line.qty_received) + Decimal(line.accepted_qty) + Decimal(line.damaged_qty) + Decimal(line.rejected_qty)
    lines = list(db.scalars(select(MfgPurchaseOrderLine).where(MfgPurchaseOrderLine.purchase_order_id == order.id)).all())
    if all(Decimal(line.qty_received) >= Decimal(line.quantity) for line in lines):
        order.status = "received"
    else:
        order.status = "partially_received"
    receipt.status = "posted"
    receipt.posted_at = datetime.now(timezone.utc)
    receipt.posted_by = user_id
    db.commit()
    return receipt


def purchase_order_pdf(db: Session, purchase_order_id) -> bytes:
    order = db.get(MfgPurchaseOrder, purchase_order_id)
    if order is None:
        raise InventoryError("Purchase order not found", 404)
    supplier = db.get(MfgSupplier, order.supplier_id)
    lines = list(db.scalars(select(MfgPurchaseOrderLine).where(MfgPurchaseOrderLine.purchase_order_id == order.id)).all())
    text_lines = [
        "Hoodoo purchase order",
        order.number,
        f"Supplier: {supplier.name if supplier else ''}",
        f"Status: {order.status}",
        "This document was not transmitted.",
    ]
    for line in lines:
        price = "cost not entered" if line.unit_price is None else str(line.unit_price)
        text_lines.append(f"{line.description}  qty {line.quantity}  price {price}")
    return _pdf(text_lines)


def _pdf(lines: list[str]) -> bytes:
    commands = ["BT", "/F1 11 Tf", "50 780 Td"]
    for index, line in enumerate(lines[:40]):
        safe = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        if index:
            commands.append("0 -16 Td")
        commands.append(f"({safe}) Tj")
    commands.append("ET")
    stream = "\n".join(commands).encode()
    objects = []
    objects.append(b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n")
    objects.append(b"2 0 obj << /Type /Pages /Count 1 /Kids [3 0 R] >> endobj\n")
    objects.append(b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n")
    objects.append(f"4 0 obj << /Length {len(stream)} >> stream\n".encode() + stream + b"\nendstream endobj\n")
    objects.append(b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n")
    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(output))
        output.extend(obj)
    xref = len(output)
    output.extend(f"xref\n0 {len(offsets)}\n".encode())
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode())
    output.extend(f"trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode())
    return bytes(output)


def save_reorder_rule(db: Session, item_id, payload: dict) -> MfgReorderRule:
    _item(db, item_id)
    row = db.get(MfgReorderRule, item_id) or MfgReorderRule(item_id=item_id)
    for field in ("minimum_qty", "preferred_qty", "maximum_qty", "reorder_qty", "supplier_minimum", "safety_qty"):
        if field in payload:
            setattr(row, field, None if payload[field] in (None, "") else _d(payload[field], field))
    if "lead_days" in payload:
        row.lead_days = payload["lead_days"]
    if "preferred_supplier_id" in payload:
        row.preferred_supplier_id = payload["preferred_supplier_id"]
    db.add(row)
    db.commit()
    return row


def reorder_recommendations(db: Session) -> list[dict]:
    rules = list(db.scalars(select(MfgReorderRule)).all())
    found = []
    for rule in rules:
        item = db.get(MfgInventoryItem, rule.item_id)
        if item is None or rule.minimum_qty is None:
            continue
        total = _sum(db, item.id)
        covered = Decimal(total["available"]) + Decimal(total["incoming"])
        if covered < Decimal(rule.minimum_qty):
            qty = Decimal(rule.reorder_qty or rule.preferred_qty or rule.minimum_qty)
            if rule.supplier_minimum and qty < Decimal(rule.supplier_minimum):
                qty = Decimal(rule.supplier_minimum)
            found.append({
                "item_id": item.id,
                "code": item.code,
                "available": str(total["available"]),
                "incoming": str(total["incoming"]),
                "minimum_qty": str(rule.minimum_qty),
                "suggested_qty": str(qty),
                "supplier_id": rule.preferred_supplier_id,
                "lead_days": rule.lead_days,
            })
    return found


def draft_from_recommendations(db: Session, item_ids: list, user_id) -> list[str]:
    grouped: dict = {}
    for suggestion in reorder_recommendations(db):
        if item_ids and suggestion["item_id"] not in item_ids and str(suggestion["item_id"]) not in {str(item) for item in item_ids}:
            continue
        if suggestion["supplier_id"] is None:
            raise InventoryError("A recommendation needs a preferred supplier before a draft can be created")
        grouped.setdefault(suggestion["supplier_id"], []).append(suggestion)
    numbers = []
    for supplier_id, suggestions in grouped.items():
        order = create_purchase_order(db, {"supplier_id": supplier_id, "notes": "Draft from reorder recommendations. Not transmitted."}, user_id)
        for suggestion in suggestions:
            add_po_line(db, order.id, {"item_id": suggestion["item_id"], "quantity": suggestion["suggested_qty"], "unit": "ea"})
        numbers.append(order.number)
    return numbers


def create_count(db: Session, payload: dict, user_id) -> MfgStockCount:
    kind = payload.get("kind")
    if kind not in {"full", "cycle", "location", "item"}:
        raise InventoryError("Count kind is not configured")
    row = MfgStockCount(kind=kind, blind=bool(payload.get("blind")), location_id=payload.get("location_id"), item_id=payload.get("item_id"), reason=payload.get("reason"), created_by=user_id)
    db.add(row)
    db.commit()
    return row


def add_count_line(db: Session, count_id, payload: dict) -> MfgStockCountLine:
    count = db.get(MfgStockCount, count_id)
    if count is None:
        raise InventoryError("Count not found", 404)
    if count.status == "approved":
        raise InventoryError("An approved count cannot be edited")
    item = _item(db, payload.get("item_id"))
    if db.get(MfgStorageLocation, payload.get("location_id")) is None:
        raise InventoryError("Location not found", 404)
    expected = Decimal(_sum(db, item.id, location_id=payload["location_id"])["on_hand"])
    row = MfgStockCountLine(count_id=count.id, item_id=item.id, location_id=payload["location_id"], expected_qty=expected, counted_qty=_d(payload.get("counted_qty")))
    db.add(row)
    db.commit()
    return row


def approve_count(db: Session, count_id, user_id) -> MfgStockCount:
    count = db.get(MfgStockCount, count_id, with_for_update=True)
    if count is None:
        raise InventoryError("Count not found", 404)
    if count.status == "approved":
        return count
    lines = list(db.scalars(select(MfgStockCountLine).where(MfgStockCountLine.count_id == count.id)).all())
    for line in lines:
        expected = Decimal(_sum(db, line.item_id, location_id=line.location_id)["on_hand"])
        variance = Decimal(line.counted_qty) - expected
        line.expected_qty = expected
        line.variance_qty = variance
        if variance != 0:
            item = _item(db, line.item_id, lock=True)
            post_transaction(db, {
                "item_id": item.id,
                "txn_type": "cycle_count_correction",
                "quantity": str(variance),
                "unit": db.get(MfgUnit, item.stock_unit_id).code,
                "location_id": line.location_id,
                "idempotency_key": f"count:{line.id}",
                "reason": count.reason or "cycle count",
                "source_type": "stock_count",
                "source_id": count.id,
            }, user_id)
    count.status = "approved"
    count.approved_by = user_id
    count.approved_at = datetime.now(timezone.utc)
    db.commit()
    return count


def retail_policy(db: Session, product_id: int) -> MfgRetailStockPolicy:
    row = db.get(MfgRetailStockPolicy, product_id)
    if row is None:
        if db.get(Product, product_id) is None:
            raise InventoryError("Shop product not found", 404)
        row = MfgRetailStockPolicy(product_id=product_id, source="retail")
        db.add(row)
        db.commit()
    return row


def set_retail_policy(db: Session, product_id: int, source: str) -> MfgRetailStockPolicy:
    if source not in {"retail", "manufacturing", "made_to_order", "non_stocked", "quote_required"}:
        raise InventoryError("Inventory source is not configured")
    row = retail_policy(db, product_id)
    before = list(db.scalars(select(ProductVariant.inventory).where(ProductVariant.product_id == product_id)).all())
    row.source = source
    db.commit()
    after = list(db.scalars(select(ProductVariant.inventory).where(ProductVariant.product_id == product_id)).all())
    if before != after:
        raise InventoryError("Shop inventory changed during a policy update", 500)
    return row


def reconciliation(db: Session) -> list[dict]:
    products = list(db.scalars(select(Product).order_by(Product.id)).all())
    rows = []
    for product in products:
        policy = db.get(MfgRetailStockPolicy, product.id)
        shop_qty = int(db.scalar(select(func.coalesce(func.sum(ProductVariant.inventory), 0)).where(ProductVariant.product_id == product.id)) or 0)
        rows.append({
            "product_id": product.id,
            "name": product.name,
            "source": policy.source if policy else "retail",
            "shop_inventory": shop_qty,
            "manufacturing_on_hand": _linked_manufacturing_stock(db, product.id),
            "note": "Shop stock and manufacturing stock are separate. This preview does not move either quantity.",
        })
    return rows


def dashboard(db: Session) -> dict:
    items = list(db.scalars(select(MfgInventoryItem)).all())
    known = Decimal("0")
    unknown = 0
    excluded = 0
    low = []
    out = []
    for item in items:
        total = _sum(db, item.id)
        if item.owner_customer_id:
            excluded += 1
        elif item.avg_cost_known and item.avg_unit_cost is not None:
            known += Decimal(total["on_hand"]) * Decimal(item.avg_unit_cost)
        elif Decimal(total["on_hand"]) != 0:
            unknown += 1
        rule = db.get(MfgReorderRule, item.id)
        if Decimal(total["available"]) <= 0 and item.stock_policy == "stocked":
            out.append(item.id)
        elif rule and rule.minimum_qty is not None and Decimal(total["available"]) < Decimal(rule.minimum_qty):
            low.append(item.id)
    open_orders = int(db.scalar(select(func.count()).select_from(MfgPurchaseOrder).where(MfgPurchaseOrder.status.in_(["approved", "ordered", "partially_received"]))) or 0)
    overdue = int(db.scalar(select(func.count()).select_from(MfgPurchaseOrder).where(MfgPurchaseOrder.status.in_(["ordered", "partially_received"]), MfgPurchaseOrder.expected_on.is_not(None), MfgPurchaseOrder.expected_on < date.today())) or 0)
    if not items:
        value_state = "not_configured"
        known_value = None
    elif unknown and known == 0:
        value_state = "unknown"
        known_value = None
    elif unknown:
        value_state = "partial"
        known_value = str(known.quantize(MONEY))
    else:
        value_state = "value"
        known_value = str(known.quantize(MONEY))
    return {
        "inventory_value": {"state": value_state, "known_value": known_value, "unknown_items": unknown, "customer_owned_items": excluded},
        "low_stock": low,
        "out_of_stock": out,
        "open_purchase_orders": open_orders,
        "overdue_deliveries": overdue,
        "items": len(items),
        "transactions": int(db.scalar(select(func.count()).select_from(MfgInventoryLedger)) or 0),
        "lots": int(db.scalar(select(func.count()).select_from(MfgInventoryLot)) or 0),
        "physical_units": int(db.scalar(select(func.count()).select_from(MfgPhysicalUnit)) or 0),
        "counts": int(db.scalar(select(func.count()).select_from(MfgStockCount)) or 0),
    }


def set_lot_inspection(db: Session, lot_id, status: str) -> MfgInventoryLot:
    if status not in {"pending", "accepted", "rejected", "quarantine"}:
        raise InventoryError("Inspection status is not configured")
    lot = db.get(MfgInventoryLot, lot_id)
    if lot is None:
        raise InventoryError("Lot not found", 404)
    lot.inspection_status = status
    db.commit()
    return lot


def _linked_manufacturing_stock(db: Session, retail_product_id: int) -> dict:
    from app.mfg.models import MfgProductRetailLink, MfgProductVariant

    link = db.scalar(select(MfgProductRetailLink).where(MfgProductRetailLink.retail_product_id == retail_product_id))
    if link is None:
        return {"state": "not_configured", "value": None}
    variants = list(db.scalars(select(MfgProductVariant.id).where(MfgProductVariant.product_id == link.product_id)).all())
    items = list(db.scalars(select(MfgInventoryItem).where(MfgInventoryItem.mfg_variant_id.in_(variants))).all()) if variants else []
    if not items:
        return {"state": "not_configured", "value": None}
    total = sum((Decimal(_sum(db, item.id)["on_hand"]) for item in items), Decimal("0"))
    return {"state": "value", "value": str(total)}


def product_stock(db: Session, product_id) -> dict:
    from app.mfg.models import MfgProductVariant

    variants = list(db.scalars(select(MfgProductVariant.id).where(MfgProductVariant.product_id == product_id)).all())
    items = list(db.scalars(select(MfgInventoryItem).where(MfgInventoryItem.mfg_variant_id.in_(variants))).all()) if variants else []
    if not items:
        return {"label": "Manufacturing inventory", "state": "not_configured", "value": None, "source": "manufacturing ledger"}
    total = sum((Decimal(_sum(db, item.id)["on_hand"]) for item in items), Decimal("0"))
    return {"label": "Manufacturing inventory", "state": "value", "value": str(total), "source": "manufacturing ledger"}


def search_items(db: Session, q: str = "") -> list[dict]:
    query = select(MfgInventoryItem).order_by(MfgInventoryItem.code)
    if q:
        like = f"%{q.strip()}%"
        query = query.where(MfgInventoryItem.code.ilike(like) | MfgInventoryItem.name.ilike(like))
    rows = []
    for item in db.scalars(query.limit(100)).all():
        total = balances(db, item.id)
        rows.append({"id": item.id, "code": item.code, "name": item.name, "item_class": item.item_class, "stock_policy": item.stock_policy, "owner_customer_id": item.owner_customer_id, **total})
    return rows
