"""Shop organization workflows. Nothing here inserts owner locations or stock by itself."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.mfg.business_models import MfgInventoryItem, MfgPhysicalUnit
from app.mfg.equipment import create_equipment
from app.mfg.inventory import (
    LOCATION_KINDS,
    InventoryError,
    _location_parent,
    balances,
    create_item,
    create_location,
    create_physical,
    post_transaction,
)
from app.mfg.library import LibraryError, create_material
from app.mfg.models import (
    MfgMaterial,
    MfgMaterialCategory,
    MfgStorageLocation,
    MfgThreadColor,
    MfgThreadLine,
    MfgThreadManufacturer,
)
from app.mfg.scan import ScanError, assign_code, label_zpl

TEMPLATES = {
    "locations": "code,name,kind,parent_code\n",
    "equipment": "code,name,category,manufacturer,model,serial_number\n",
    "suppliers": "code,name\n",
    "materials": "code,name,category_code\n",
    "material_variants": "material_code,code,color\n",
    "thread": "manufacturer,line,color_number,color_name,thread_use\n",
    "opening": "item_code,location_code,quantity,unit,unit_cost,lot\n",
    "rolls": "item_code,code,quantity,quantity_state,location_code\n",
    "cones": "item_code,code,quantity,quantity_state,location_code\n",
}


class ShopError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def location_tree(db: Session) -> list[dict]:
    rows = list(db.scalars(select(MfgStorageLocation).order_by(MfgStorageLocation.code)).all())
    nodes = {
        row.id: {
            "id": str(row.id),
            "code": row.code,
            "name": row.name,
            "kind": row.kind,
            "active": row.active,
            "inventoried": row.inventoried_at is not None,
            "children": [],
        }
        for row in rows
    }
    roots = []
    for row in rows:
        node = nodes[row.id]
        if row.parent_id and row.parent_id in nodes:
            nodes[row.parent_id]["children"].append(node)
        else:
            roots.append(node)
    return roots


def _planned_rows(spec: dict) -> list[dict]:
    prefix = (spec.get("prefix") or "").strip().upper()
    kind = (spec.get("kind") or "rack").strip()
    if not prefix or kind not in LOCATION_KINDS:
        raise ShopError("A location plan needs a prefix and a known kind")
    shelves = int(spec.get("shelves") or 0)
    bins = int(spec.get("bins_per_shelf") or 0)
    drawers = int(spec.get("drawers") or 0)
    if shelves < 0 or bins < 0 or drawers < 0 or shelves + bins + drawers == 0:
        raise ShopError("Say how many shelves, bins, or drawers to preview")
    parent = (spec.get("parent_code") or "").strip().upper() or None
    rows = [{"code": prefix, "name": spec.get("name") or prefix, "kind": kind, "parent_code": parent}]
    for shelf in range(1, shelves + 1):
        shelf_code = f"{prefix}-S{shelf:02d}"
        rows.append({"code": shelf_code, "name": f"{prefix} shelf {shelf}", "kind": "shelf", "parent_code": prefix})
        for bin_no in range(1, bins + 1):
            rows.append({"code": f"{shelf_code}-B{bin_no:02d}", "name": f"{shelf_code} bin {bin_no}", "kind": "bin", "parent_code": shelf_code})
    for drawer in range(1, drawers + 1):
        rows.append({"code": f"{prefix}-D{drawer:02d}", "name": f"{prefix} drawer {drawer}", "kind": "drawer", "parent_code": prefix})
    return rows


def preview_locations(db: Session, spec: dict) -> dict:
    rows = _planned_rows(spec)
    existing = {code for code in db.scalars(select(MfgStorageLocation.code)).all()}
    for row in rows:
        row["duplicate"] = row["code"] in existing
    return {"saved": False, "locations": rows}


def create_locations(db: Session, spec: dict) -> dict:
    if not spec.get("confirm"):
        raise ShopError("Confirm the preview before creating locations", 409)
    preview = preview_locations(db, spec)
    if any(row["duplicate"] for row in preview["locations"]):
        raise ShopError("One of those location codes already exists", 409)
    created = []
    by_code = {}
    for row in preview["locations"]:
        parent_id = by_code.get(row["parent_code"])
        if row["parent_code"] and parent_id is None:
            parent = db.scalar(select(MfgStorageLocation).where(MfgStorageLocation.code == row["parent_code"]))
            parent_id = parent.id if parent else None
            if parent_id is None:
                raise ShopError(f"Parent {row['parent_code']} was not found", 404)
        saved = create_location(db, {"code": row["code"], "name": row["name"], "kind": row["kind"], "parent_id": parent_id})
        by_code[saved.code] = saved.id
        created.append({"id": str(saved.id), "code": saved.code, "inventoried": saved.inventoried_at is not None})
    return {"saved": True, "locations": created}


def mark_inventoried(db: Session, location_id, user_id) -> dict:
    row = db.get(MfgStorageLocation, location_id)
    if row is None:
        raise ShopError("Location not found", 404)
    row.inventoried_at = datetime.now(timezone.utc)
    row.inventoried_by = user_id
    db.commit()
    return {"id": str(row.id), "code": row.code, "inventoried": True}


def move_location(db: Session, location_id, parent_id) -> MfgStorageLocation:
    row = db.get(MfgStorageLocation, location_id)
    if row is None:
        raise ShopError("Location not found", 404)
    if parent_id:
        _location_parent(db, parent_id, row.id)
    row.parent_id = parent_id
    db.commit()
    return row


def register_equipment(db: Session, payload: dict) -> dict:
    row = create_equipment(db, payload)
    code = assign_code(db, {"code": f"EQ-{row.code}", "symbology": "qr", "record_type": "equipment", "record_id": str(row.id), "label": row.name})
    return {"id": str(row.id), "code": row.code, "qr": code.code}


def register_material(db: Session, payload: dict) -> MfgMaterial:
    category = db.scalar(select(MfgMaterialCategory).where(MfgMaterialCategory.code == (payload.get("category_code") or "").strip().upper()))
    if category is None:
        name = (payload.get("category_name") or "").strip()
        code = (payload.get("category_code") or "").strip().upper()
        if not code or not name:
            raise ShopError("Name the material category before saving a draft")
        category = MfgMaterialCategory(code=code, name=name)
        db.add(category)
        db.flush()
    try:
        return create_material(db, {**payload, "category_id": category.id, "status": payload.get("status") or "draft"})
    except LibraryError as exc:
        raise ShopError(str(exc), exc.status_code) from exc


def _thread_rows(text: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO(text or ""))
    rows = []
    for raw in reader:
        rows.append({key.strip(): (value or "").strip() for key, value in raw.items() if key})
    if not rows:
        raise ShopError("The thread file has no data rows")
    return rows


def preview_thread(db: Session, text: str) -> dict:
    rows = []
    for raw in _thread_rows(text):
        number = raw.get("color_number") or ""
        line_name = raw.get("line") or ""
        manufacturer = raw.get("manufacturer") or ""
        duplicate = False
        maker = db.scalar(select(MfgThreadManufacturer).where(MfgThreadManufacturer.name == manufacturer))
        if maker is not None:
            line = db.scalar(select(MfgThreadLine).where(MfgThreadLine.manufacturer_id == maker.id, MfgThreadLine.name == line_name))
            if line is not None and db.scalar(select(MfgThreadColor).where(MfgThreadColor.line_id == line.id, MfgThreadColor.manufacturer_color_number == number)):
                duplicate = True
        rows.append({**raw, "duplicate": duplicate, "ready": bool(manufacturer and line_name and number and raw.get("color_name"))})
    return {"saved": False, "rows": rows}


def import_thread(db: Session, text: str, confirm: bool) -> dict:
    preview = preview_thread(db, text)
    if not confirm:
        raise ShopError("Confirm the thread preview before importing", 409)
    if any(not row["ready"] or row["duplicate"] for row in preview["rows"]):
        raise ShopError("Fix missing fields and duplicates before importing", 409)
    saved = 0
    for raw in preview["rows"]:
        maker = db.scalar(select(MfgThreadManufacturer).where(MfgThreadManufacturer.name == raw["manufacturer"]))
        if maker is None:
            maker = MfgThreadManufacturer(code=raw["manufacturer"][:40].upper().replace(" ", "-"), name=raw["manufacturer"])
            db.add(maker)
            db.flush()
        line = db.scalar(select(MfgThreadLine).where(MfgThreadLine.manufacturer_id == maker.id, MfgThreadLine.name == raw["line"]))
        if line is None:
            use = raw.get("thread_use") or "both"
            if use not in {"sewing", "embroidery", "both"}:
                raise ShopError("Thread use must be sewing, embroidery, or both")
            line = MfgThreadLine(manufacturer_id=maker.id, name=raw["line"], thread_use=use)
            db.add(line)
            db.flush()
        db.add(MfgThreadColor(line_id=line.id, manufacturer_color_number=raw["color_number"], color_name=raw["color_name"]))
        saved += 1
    db.commit()
    return {"saved": True, "imported": saved}


def register_roll(db: Session, payload: dict, user_id) -> dict:
    if not payload.get("confirm"):
        raise ShopError("Confirm the roll before posting it", 409)
    item = db.scalar(select(MfgInventoryItem).where(MfgInventoryItem.code == (payload.get("item_code") or "").strip().upper()))
    if item is None:
        raise ShopError("Create the fabric item before registering a roll", 404)
    unit = create_physical(db, item.id, payload, user_id)
    return {"id": str(unit.id), "code": unit.code, "quantity_state": unit.quantity_state, "remaining": str(unit.remaining_qty)}


def intake(db: Session, payload: dict, user_id) -> dict:
    if not payload.get("confirm"):
        return {"saved": False, "item_code": payload.get("item_code"), "quantity": payload.get("quantity")}
    key = (payload.get("idempotency_key") or "").strip()
    if not key:
        raise ShopError("Intake needs an idempotency key")
    code = (payload.get("item_code") or "").strip().upper()
    item = db.scalar(select(MfgInventoryItem).where(MfgInventoryItem.code == code))
    if item is None:
        item = create_item(db, {"code": code, "name": payload.get("name") or code, "item_class": payload.get("item_class") or "consumable", "stock_unit": "ea"})
    location = db.scalar(select(MfgStorageLocation).where(MfgStorageLocation.code == (payload.get("location_code") or "").strip().upper()))
    if location is None:
        raise ShopError("Scan or choose a storage location first", 404)
    before = balances(db, item.id)
    row = post_transaction(db, {
        "item_id": item.id,
        "txn_type": "opening_balance",
        "quantity": payload.get("quantity"),
        "unit": payload.get("unit") or "ea",
        "unit_cost": payload.get("unit_cost"),
        "location_id": location.id,
        "idempotency_key": key,
        "reason": "opening intake",
    }, user_id)
    after = balances(db, item.id)
    return {"saved": True, "duplicate": str(before["on_hand"]) == str(after["on_hand"]) and row.idempotency_key == key, "on_hand": after["on_hand"], "ledger_id": str(row.id)}


def label_batch(db: Session, rows: list[dict]) -> list[dict]:
    labels = []
    for row in rows:
        try:
            saved = assign_code(db, row)
        except ScanError as exc:
            raise ShopError(str(exc), exc.status_code) from exc
        labels.append({"code": saved.code, "zpl": label_zpl(saved.code, saved.label)})
    return labels


def template_csv(name: str) -> str:
    if name not in TEMPLATES:
        raise ShopError("That import template is not configured", 404)
    return TEMPLATES[name]


def shop_summary(db: Session) -> dict:
    locations = int(db.scalar(select(func.count()).select_from(MfgStorageLocation)) or 0)
    inventoried = int(db.scalar(select(func.count()).select_from(MfgStorageLocation).where(MfgStorageLocation.inventoried_at.is_not(None))) or 0)
    drafts = int(db.scalar(select(func.count()).select_from(MfgMaterial).where(MfgMaterial.status == "draft")) or 0)
    rolls = int(db.scalar(select(func.count()).select_from(MfgPhysicalUnit).where(MfgPhysicalUnit.kind.in_(["roll", "partial_roll", "remnant"]))) or 0)
    return {
        "locations": locations,
        "locations_inventoried": inventoried,
        "locations_not_inventoried": locations - inventoried,
        "draft_materials": drafts,
        "rolls": rolls,
        "physical_units": int(db.scalar(select(func.count()).select_from(MfgPhysicalUnit)) or 0),
    }
