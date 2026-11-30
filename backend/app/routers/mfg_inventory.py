"""Inventory and purchasing API. Shop quantities are not changed."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.mfg.deps import permission_codes, require_mfg, user_can
from app.mfg.inventory import (
    InventoryError,
    add_conversion,
    add_count_line,
    add_po_line,
    approve_count,
    balances,
    create_count,
    create_customer,
    create_item,
    create_location,
    create_physical,
    create_purchase_order,
    create_receipt,
    dashboard,
    draft_from_recommendations,
    location_contents,
    post_opening_csv,
    post_transaction,
    preview_opening_csv,
    purchase_order_pdf,
    reconciliation,
    reorder_recommendations,
    retail_policy,
    save_reorder_rule,
    search_items,
    set_lot_inspection,
    set_po_status,
    set_retail_policy,
    split_physical,
    transfer,
)
from app.models import User

router = APIRouter(prefix="/mfg/inventory", tags=["manufacturing-inventory"])


class CustomerIn(BaseModel):
    name: str
    kind: str = "business"
    notes: str | None = None


class LocationIn(BaseModel):
    code: str
    name: str
    kind: str = "bin"
    parent_id: UUID | None = None
    barcode: str | None = None
    notes: str | None = None


class ItemIn(BaseModel):
    code: str
    name: str
    item_class: str
    stock_unit: str = "ea"
    stock_policy: str = "stocked"
    tracking: str = "none"
    material_variant_id: UUID | None = None
    thread_variant_id: UUID | None = None
    mfg_variant_id: UUID | None = None
    owner_customer_id: UUID | None = None
    notes: str | None = None


class ConversionIn(BaseModel):
    from_unit: str
    to_unit: str
    factor: str


class PostIn(BaseModel):
    item_id: UUID
    txn_type: str
    quantity: str
    unit: str = "ea"
    unit_cost: str | None = None
    location_id: UUID | None = None
    lot_id: UUID | None = None
    physical_unit_id: UUID | None = None
    for_customer_id: UUID | None = None
    idempotency_key: str
    reason: str | None = None
    notes: str | None = None


class TransferIn(BaseModel):
    item_id: UUID
    quantity: str
    unit: str = "ea"
    from_location_id: UUID
    to_location_id: UUID
    idempotency_key: str
    reason: str | None = None


class PhysicalIn(BaseModel):
    code: str
    quantity: str
    kind: str = "roll"
    location_id: UUID | None = None
    unit_cost: str | None = None


class SplitIn(BaseModel):
    code: str
    quantity: str
    kind: str | None = None
    location_id: UUID | None = None


class CsvIn(BaseModel):
    csv: str
    confirm: bool = False


class OrderIn(BaseModel):
    supplier_id: UUID
    expected_on: str | None = None
    payment_terms: str | None = None
    shipping_method: str | None = None
    tracking: str | None = None
    supplier_reference: str | None = None
    notes: str | None = None


class OrderLineIn(BaseModel):
    item_id: UUID
    quantity: str
    unit: str = "ea"
    unit_price: str | None = None
    description: str | None = None
    discount_amount: str | None = None
    tax_amount: str | None = None


class StatusIn(BaseModel):
    status: str


class ReceiptLineIn(BaseModel):
    purchase_order_line_id: UUID
    location_id: UUID
    accepted_qty: str = "0"
    damaged_qty: str = "0"
    rejected_qty: str = "0"
    unit_cost: str | None = None
    weight: str | None = None
    lot_code: str | None = None
    physical_code: str | None = None
    allow_over: bool = False
    freight_amount: str | None = None


class ReceiptIn(BaseModel):
    lines: list[ReceiptLineIn]
    freight_amount: str | None = None
    freight_method: str | None = None
    packing_slip: str | None = None
    supplier_invoice: str | None = None
    idempotency_key: str | None = None
    notes: str | None = None


class RuleIn(BaseModel):
    minimum_qty: str | None = None
    preferred_qty: str | None = None
    maximum_qty: str | None = None
    reorder_qty: str | None = None
    supplier_minimum: str | None = None
    lead_days: int | None = None
    safety_qty: str | None = None
    preferred_supplier_id: UUID | None = None


class DraftIn(BaseModel):
    item_ids: list[UUID]


class CountIn(BaseModel):
    kind: str
    blind: bool = False
    location_id: UUID | None = None
    item_id: UUID | None = None
    reason: str | None = None


class CountLineIn(BaseModel):
    item_id: UUID
    location_id: UUID
    counted_qty: str


class PolicyIn(BaseModel):
    source: str


class LotIn(BaseModel):
    inspection_status: str


def _http(exc: InventoryError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


def _costs(db: Session, user: User) -> bool:
    return user_can(permission_codes(db, user.id), "mfg.costs")


def _hide(payload: dict, show: bool) -> dict:
    if show:
        return payload
    hidden = dict(payload)
    for key in ("average_unit_cost", "last_purchase_cost", "inventory_value"):
        if key in hidden:
            hidden[key] = {"state": "not_authorized"} if key == "inventory_value" else None
    return hidden


@router.get("/dashboard")
def get_dashboard(db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.inventory"))):
    data = dashboard(db)
    if not _costs(db, user):
        data["inventory_value"] = {"state": "not_authorized"}
    return data


@router.get("/items")
def get_items(q: str = "", db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.inventory"))):
    show = _costs(db, user)
    return {"items": [_hide(row, show) for row in search_items(db, q)]}


@router.post("/customers", status_code=201)
def post_customer(body: CustomerIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.inventory"))):
    try:
        row = create_customer(db, body.model_dump())
    except InventoryError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "name": row.name}


@router.post("/locations", status_code=201)
def post_location(body: LocationIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.inventory"))):
    try:
        row = create_location(db, body.model_dump())
    except InventoryError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "code": row.code, "kind": row.kind}


@router.get("/locations/{location_id}")
def get_location(location_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.inventory"))):
    try:
        return location_contents(db, location_id)
    except InventoryError as exc:
        raise _http(exc) from exc


@router.post("/items", status_code=201)
def post_item(body: ItemIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.inventory"))):
    try:
        row = create_item(db, body.model_dump())
    except InventoryError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "code": row.code}


@router.get("/items/{item_id}")
def get_item(item_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.inventory"))):
    try:
        return _hide({"id": item_id, **balances(db, item_id)}, _costs(db, user))
    except InventoryError as exc:
        raise _http(exc) from exc


@router.post("/items/{item_id}/conversions", status_code=201)
def post_conversion(item_id: UUID, body: ConversionIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.inventory"))):
    try:
        row = add_conversion(db, item_id, body.model_dump())
    except InventoryError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "factor": str(row.factor)}


@router.post("/transactions", status_code=201)
def post_txn(body: PostIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.inventory"))):
    try:
        row = post_transaction(db, body.model_dump(), user.id)
    except InventoryError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "unit_cost": None if row.unit_cost is None or not _costs(db, user) else str(row.unit_cost)}


@router.post("/transfers", status_code=201)
def post_transfer(body: TransferIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.inventory"))):
    try:
        return transfer(db, body.model_dump(), user.id)
    except InventoryError as exc:
        raise _http(exc) from exc


@router.post("/items/{item_id}/physical", status_code=201)
def post_physical(item_id: UUID, body: PhysicalIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.inventory"))):
    try:
        row = create_physical(db, item_id, body.model_dump(), user.id)
    except InventoryError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "remaining_qty": str(row.remaining_qty), "unit_cost": None if row.unit_cost is None else str(row.unit_cost)}


@router.post("/physical/{physical_id}/split", status_code=201)
def post_split(physical_id: UUID, body: SplitIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.inventory"))):
    try:
        row = split_physical(db, physical_id, body.model_dump(), user.id)
    except InventoryError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "remaining_qty": str(row.remaining_qty), "unit_cost": None if row.unit_cost is None else str(row.unit_cost)}


@router.post("/lots/{lot_id}/inspection")
def post_lot(lot_id: UUID, body: LotIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.inventory"))):
    try:
        row = set_lot_inspection(db, lot_id, body.inspection_status)
    except InventoryError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "inspection_status": row.inspection_status}


@router.post("/opening/preview")
def post_preview(body: CsvIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.inventory"))):
    return preview_opening_csv(db, body.csv)


@router.post("/opening")
def post_opening(body: CsvIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.inventory"))):
    try:
        return post_opening_csv(db, body.csv, user.id, confirm=body.confirm)
    except InventoryError as exc:
        raise _http(exc) from exc


@router.post("/purchase-orders", status_code=201)
def post_order(body: OrderIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.purchasing"))):
    try:
        row = create_purchase_order(db, body.model_dump(), user.id)
    except InventoryError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "number": row.number, "status": row.status, "transmitted": False}


@router.post("/purchase-orders/{order_id}/lines", status_code=201)
def post_order_line(order_id: UUID, body: OrderLineIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.purchasing"))):
    try:
        row = add_po_line(db, order_id, body.model_dump())
    except InventoryError as exc:
        raise _http(exc) from exc
    return {"id": row.id}


@router.post("/purchase-orders/{order_id}/status")
def post_order_status(order_id: UUID, body: StatusIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.approve"))):
    try:
        row = set_po_status(db, order_id, body.status, user.id)
    except InventoryError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status, "transmitted": False}


@router.get("/purchase-orders/{order_id}/pdf")
def get_pdf(order_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.purchasing"))):
    try:
        payload = purchase_order_pdf(db, order_id)
    except InventoryError as exc:
        raise _http(exc) from exc
    return Response(content=payload, media_type="application/pdf")


@router.post("/purchase-orders/{order_id}/receipts", status_code=201)
def post_receipt(order_id: UUID, body: ReceiptIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.inventory"))):
    try:
        row = create_receipt(db, order_id, body.model_dump(), user.id)
    except InventoryError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status}


@router.post("/items/{item_id}/reorder")
def post_rule(item_id: UUID, body: RuleIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.purchasing"))):
    try:
        save_reorder_rule(db, item_id, body.model_dump())
    except InventoryError as exc:
        raise _http(exc) from exc
    return {"ok": True}


@router.get("/reorder")
def get_reorder(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.purchasing"))):
    return {"recommendations": reorder_recommendations(db), "automatic_orders": False}


@router.post("/reorder/drafts", status_code=201)
def post_drafts(body: DraftIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.purchasing"))):
    try:
        numbers = draft_from_recommendations(db, body.item_ids, user.id)
    except InventoryError as exc:
        raise _http(exc) from exc
    return {"numbers": numbers, "transmitted": False}


@router.post("/counts", status_code=201)
def post_count(body: CountIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.inventory"))):
    try:
        row = create_count(db, body.model_dump(), user.id)
    except InventoryError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "blind": row.blind}


@router.post("/counts/{count_id}/lines", status_code=201)
def post_count_line(count_id: UUID, body: CountLineIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.inventory"))):
    try:
        row = add_count_line(db, count_id, body.model_dump())
    except InventoryError as exc:
        raise _http(exc) from exc
    from app.mfg.business_models import MfgStockCount

    count = db.get(MfgStockCount, count_id)
    expected = None if count and count.blind else (None if row.expected_qty is None else str(row.expected_qty))
    return {"id": row.id, "expected_qty": expected}


@router.post("/counts/{count_id}/approve")
def post_count_approve(count_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.approve"))):
    try:
        row = approve_count(db, count_id, user.id)
    except InventoryError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status}


@router.get("/retail")
def get_retail(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.inventory"))):
    return {"policies": reconciliation(db)}


@router.get("/retail/{product_id}")
def get_policy(product_id: int, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.inventory"))):
    try:
        row = retail_policy(db, product_id)
    except InventoryError as exc:
        raise _http(exc) from exc
    return {"product_id": row.product_id, "source": row.source}


@router.post("/retail/{product_id}")
def post_policy(product_id: int, body: PolicyIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.inventory"))):
    try:
        row = set_retail_policy(db, product_id, body.source)
    except InventoryError as exc:
        raise _http(exc) from exc
    return {"product_id": row.product_id, "source": row.source}
