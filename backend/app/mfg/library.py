"""Material and thread catalogs. This does not purchase, cost, or change shop inventory."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.mfg.models import (
    MfgBrandingDesign,
    MfgDesignThreadStep,
    MfgFabricSpec,
    MfgMaterial,
    MfgMaterialCategory,
    MfgMaterialVariant,
    MfgPatternPiece,
    MfgPatternProduct,
    MfgProductCustomer,
    MfgSupplier,
    MfgThreadColor,
    MfgThreadLine,
    MfgThreadManufacturer,
    MfgThreadSubstitution,
    MfgThreadVariant,
)


class LibraryError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _code(value: str) -> str:
    code = (value or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9-]{2,40}", code):
        raise LibraryError("Use 2 to 40 letters, numbers, or hyphens")
    return code


def _blank(value):
    if value is None or value == "":
        return None
    return value


def list_material_categories(db: Session) -> list[MfgMaterialCategory]:
    return list(db.scalars(select(MfgMaterialCategory).order_by(MfgMaterialCategory.sort_order)).all())


def create_material(db: Session, payload: dict) -> MfgMaterial:
    category = db.get(MfgMaterialCategory, payload.get("category_id"))
    if category is None:
        raise LibraryError("Material category not found", 404)
    row = MfgMaterial(
        category_id=category.id,
        code=_code(payload.get("code") or ""),
        name=(payload.get("name") or "").strip(),
        description=_blank(payload.get("description")),
        default_unit_id=payload.get("default_unit_id"),
        notes=_blank(payload.get("notes")),
        status=(payload.get("status") or "active").strip(),
    )
    if row.status not in {"draft", "active", "inactive"}:
        raise LibraryError("Material status must be draft, active, or inactive")
    if not row.name:
        raise LibraryError("A material needs a name")
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise LibraryError("That material code is already in use", 409) from exc
    return row


def _denier(value):
    if value is None or str(value).strip() == "":
        return None
    text = str(value).strip()
    if not text.isdigit() or int(text) < 1:
        raise LibraryError("Denier must be a whole number")
    return int(text)


def _cost(value):
    if value is None or str(value).strip() == "":
        return None
    try:
        amount = Decimal(str(value).strip()).quantize(Decimal("0.01"))
    except InvalidOperation as exc:
        raise LibraryError("Purchase cost must be a number") from exc
    if amount < 0:
        raise LibraryError("Purchase cost cannot be negative")
    return amount


def _supplier(db: Session, payload: dict):
    if payload.get("supplier_id"):
        supplier = db.get(MfgSupplier, payload["supplier_id"])
        if supplier is None:
            raise LibraryError("Supplier not found", 404)
        return supplier
    name = (payload.get("supplier") or "").strip()
    if not name:
        return None
    found = db.scalar(select(MfgSupplier).where(MfgSupplier.name.ilike(name)))
    if found is not None:
        return found
    base = re.sub(r"[^A-Z0-9]", "", name.upper())[:12] or "SUPPLIER"
    code = base
    number = 2
    while db.scalar(select(MfgSupplier).where(MfgSupplier.code == code)):
        code = f"{base[:10]}-{number}"
        number += 1
    row = MfgSupplier(code=code, name=name)
    db.add(row)
    db.flush()
    return row


def create_material_variant(db: Session, material_id, payload: dict) -> MfgMaterialVariant:
    if db.get(MfgMaterial, material_id) is None:
        raise LibraryError("Material not found", 404)
    supplier = _supplier(db, payload)
    row = MfgMaterialVariant(
        material_id=material_id,
        code=_code(payload.get("code") or ""),
        color=_blank(payload.get("color")),
        width=_blank(payload.get("width")),
        width_unit=_blank(payload.get("width_unit")),
        supplier_id=None if supplier is None else supplier.id,
        supplier_part_number=_blank(payload.get("supplier_part_number")),
        notes=_blank(payload.get("notes")),
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise LibraryError("That variant code is already on this material", 409) from exc
    denier = _denier(payload.get("denier"))
    cost = _cost(payload.get("purchase_cost"))
    buyer_part = _blank(payload.get("buyer_part_number"))
    if any(payload.get(key) for key in ("construction", "weight", "weight_unit", "content")) or denier is not None or cost is not None or buyer_part:
        db.add(
            MfgFabricSpec(
                variant_id=row.id,
                construction=_blank(payload.get("construction")),
                weight=_blank(payload.get("weight")),
                weight_unit=_blank(payload.get("weight_unit")),
                content=_blank(payload.get("content")),
                denier=denier,
                purchase_cost=cost,
                buyer_part_number=buyer_part,
            )
        )
    db.commit()
    return row


def search_materials(db: Session, q: str) -> list[dict]:
    query = select(MfgMaterial, MfgMaterialCategory).join(MfgMaterialCategory, MfgMaterialCategory.id == MfgMaterial.category_id)
    if q.strip():
        term = f"%{q.strip()}%"
        query = query.where(or_(MfgMaterial.code.ilike(term), MfgMaterial.name.ilike(term)))
    rows = []
    for material, category in db.execute(query.order_by(MfgMaterial.code)).all():
        variants = list(db.scalars(select(MfgMaterialVariant).where(MfgMaterialVariant.material_id == material.id)).all())
        rows.append(
            {
                "id": material.id,
                "code": material.code,
                "name": material.name,
                "category": category.name,
                "category_code": category.code,
                "description": material.description,
                "variants": [_variant_out(db, item) for item in variants],
            }
        )
    return rows


def _variant_out(db: Session, item: MfgMaterialVariant) -> dict:
    spec = db.get(MfgFabricSpec, item.id)
    supplier = db.get(MfgSupplier, item.supplier_id) if item.supplier_id else None
    return {
        "id": item.id,
        "code": item.code,
        "color": item.color,
        "width": None if item.width is None else str(item.width),
        "width_unit": item.width_unit,
        "supplier_part_number": item.supplier_part_number,
        "denier": None if spec is None else spec.denier,
        "purchase_cost": None if spec is None or spec.purchase_cost is None else str(spec.purchase_cost),
        "supplier": None if supplier is None else supplier.name,
        "buyer_part_number": None if spec is None else spec.buyer_part_number,
    }


def link_piece_material(db: Session, piece_id, variant_id) -> None:
    piece = db.get(MfgPatternPiece, piece_id)
    variant = db.get(MfgMaterialVariant, variant_id)
    if piece is None or variant is None:
        raise LibraryError("Piece or material variant not found", 404)
    piece.material_variant_id = variant.id
    if not piece.material_ref:
        material = db.get(MfgMaterial, variant.material_id)
        piece.material_ref = material.name if material else None
    db.commit()


def create_thread_manufacturer(db: Session, payload: dict) -> MfgThreadManufacturer:
    row = MfgThreadManufacturer(code=_code(payload.get("code") or ""), name=(payload.get("name") or "").strip())
    if not row.name:
        raise LibraryError("A manufacturer needs a name")
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise LibraryError("That manufacturer code is already in use", 409) from exc
    return row


def create_thread_line(db: Session, payload: dict) -> MfgThreadLine:
    if payload.get("thread_use") not in {"sewing", "embroidery", "both"}:
        raise LibraryError("Thread use must be sewing, embroidery, or both")
    if db.get(MfgThreadManufacturer, payload.get("manufacturer_id")) is None:
        raise LibraryError("Manufacturer not found", 404)
    row = MfgThreadLine(manufacturer_id=payload["manufacturer_id"], name=(payload.get("name") or "").strip(), thread_use=payload["thread_use"])
    if not row.name:
        raise LibraryError("A thread line needs a name")
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise LibraryError("That line already exists for this manufacturer", 409) from exc
    return row


def create_thread_color(db: Session, payload: dict) -> MfgThreadColor:
    number = (payload.get("manufacturer_color_number") or "").strip()
    name = (payload.get("color_name") or "").strip()
    if not number or not name:
        raise LibraryError("A thread color needs a manufacturer number and a name")
    if db.get(MfgThreadLine, payload.get("line_id")) is None:
        raise LibraryError("Thread line not found", 404)
    swatch = _blank(payload.get("swatch_hex"))
    if swatch and not re.fullmatch(r"#[0-9A-Fa-f]{6}", swatch):
        raise LibraryError("A swatch must be a #RRGGBB color")
    row = MfgThreadColor(line_id=payload["line_id"], manufacturer_color_number=number, color_name=name, swatch_hex=swatch)
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise LibraryError("That color number is already on this line", 409) from exc
    return row


def record_thread(db: Session, payload: dict) -> MfgThreadVariant:
    """Save one thread color at a size. Tex 70 is the size used when none is given."""
    code = _code(payload.get("manufacturer_code") or "")
    maker_name = (payload.get("manufacturer_name") or "").strip()
    if not maker_name:
        raise LibraryError("A manufacturer needs a name")
    use = payload.get("thread_use") or "sewing"
    if use not in {"sewing", "embroidery", "both"}:
        raise LibraryError("Thread use must be sewing, embroidery, or both")
    line_name = (payload.get("line") or "").strip()
    if not line_name:
        raise LibraryError("A thread line needs a name")
    number = (payload.get("color_number") or payload.get("manufacturer_color_number") or "").strip()
    color_name = (payload.get("color_name") or "").strip()
    if not number or not color_name:
        raise LibraryError("A thread color needs a manufacturer number and a name")
    size_system = payload.get("size_system") or "tex"
    if size_system not in {"tex", "wt", "denier", "commercial", "ticket", "other"}:
        raise LibraryError("Unknown size system")
    size_label = (payload.get("size_label") or "70").strip()
    if not size_label:
        raise LibraryError("A thread variant needs a size label")
    maker = db.scalar(select(MfgThreadManufacturer).where(MfgThreadManufacturer.code == code))
    if maker is None:
        maker = MfgThreadManufacturer(code=code, name=maker_name)
        db.add(maker)
        db.flush()
    line = db.scalar(select(MfgThreadLine).where(MfgThreadLine.manufacturer_id == maker.id, MfgThreadLine.name == line_name))
    if line is None:
        line = MfgThreadLine(manufacturer_id=maker.id, name=line_name, thread_use=use)
        db.add(line)
        db.flush()
    color = db.scalar(
        select(MfgThreadColor).where(MfgThreadColor.line_id == line.id, MfgThreadColor.manufacturer_color_number == number)
    )
    if color is None:
        color = MfgThreadColor(line_id=line.id, manufacturer_color_number=number, color_name=color_name)
        db.add(color)
        db.flush()
    existing = db.scalar(
        select(MfgThreadVariant).where(
            MfgThreadVariant.color_id == color.id,
            MfgThreadVariant.construction == "",
            MfgThreadVariant.size_system == size_system,
            MfgThreadVariant.size_label == size_label,
        )
    )
    if existing is not None:
        db.commit()
        return existing
    row = MfgThreadVariant(color_id=color.id, construction="", size_label=size_label, size_system=size_system)
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise LibraryError("That size is already recorded for this color", 409) from exc
    return row


def create_thread_variant(db: Session, payload: dict) -> MfgThreadVariant:
    if payload.get("size_system") not in {"tex", "wt", "denier", "commercial", "ticket", "other"}:
        raise LibraryError("Unknown size system")
    if db.get(MfgThreadColor, payload.get("color_id")) is None:
        raise LibraryError("Thread color not found", 404)
    label = (payload.get("size_label") or "").strip()
    if not label:
        raise LibraryError("A thread variant needs a size label")
    row = MfgThreadVariant(
        color_id=payload["color_id"],
        composition=_blank(payload.get("composition")),
        construction=(payload.get("construction") or "").strip(),
        size_label=label,
        size_system=payload["size_system"],
        spool_quantity=_blank(payload.get("spool_quantity")),
        supplier_id=payload.get("supplier_id"),
        supplier_part_number=_blank(payload.get("supplier_part_number")),
        notes=_blank(payload.get("notes")),
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise LibraryError("That size is already recorded for this color", 409) from exc
    return row


def add_substitution(db: Session, variant_id, substitute_id, notes: str | None) -> MfgThreadSubstitution:
    if db.get(MfgThreadVariant, variant_id) is None or db.get(MfgThreadVariant, substitute_id) is None:
        raise LibraryError("Thread variant not found", 404)
    row = MfgThreadSubstitution(variant_id=variant_id, substitute_variant_id=substitute_id, approved=False, notes=_blank(notes))
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise LibraryError("That substitution is already recorded", 409) from exc
    return row


def search_threads(db: Session, q: str) -> list[dict]:
    query = (
        select(MfgThreadColor, MfgThreadLine, MfgThreadManufacturer)
        .join(MfgThreadLine, MfgThreadLine.id == MfgThreadColor.line_id)
        .join(MfgThreadManufacturer, MfgThreadManufacturer.id == MfgThreadLine.manufacturer_id)
    )
    if q.strip():
        term = f"%{q.strip()}%"
        query = query.where(or_(MfgThreadColor.manufacturer_color_number.ilike(term), MfgThreadColor.color_name.ilike(term), MfgThreadManufacturer.name.ilike(term)))
    cards = []
    for color, line, maker in db.execute(query.order_by(MfgThreadManufacturer.name, MfgThreadColor.manufacturer_color_number)).all():
        variants = list(db.scalars(select(MfgThreadVariant).where(MfgThreadVariant.color_id == color.id)).all())
        cards.append(
            {
                "id": color.id,
                "manufacturer": maker.name,
                "line": line.name,
                "thread_use": line.thread_use,
                "number": color.manufacturer_color_number,
                "color_name": color.color_name,
                "swatch_hex": color.swatch_hex,
                "variants": [
                    {"id": item.id, "size_label": item.size_label, "size_system": item.size_system, "composition": item.composition, "spool_quantity": None if item.spool_quantity is None else str(item.spool_quantity)}
                    for item in variants
                ],
            }
        )
    return cards


def add_design_thread(db: Session, design_id, payload: dict) -> MfgDesignThreadStep:
    design = db.get(MfgBrandingDesign, design_id)
    if design is None:
        raise LibraryError("Design not found", 404)
    variant_id = payload.get("thread_variant_id")
    if variant_id is not None and db.get(MfgThreadVariant, variant_id) is None:
        raise LibraryError("Thread variant not found", 404)
    sequence = int(payload.get("sequence") or 0)
    if sequence < 1:
        raise LibraryError("A thread step needs a sequence starting at 1")
    row = MfgDesignThreadStep(design_id=design.id, sequence=sequence, thread_variant_id=variant_id, color_name=_blank(payload.get("color_name")), notes=_blank(payload.get("notes")))
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise LibraryError("That sequence is already used on this design", 409) from exc
    return row


def product_library_counts(db: Session, product_id) -> dict:
    pattern_ids = list(db.scalars(select(MfgPatternProduct.pattern_id).where(MfgPatternProduct.product_id == product_id)).all())
    materials = 0
    if pattern_ids:
        materials = len(
            list(
                db.scalars(
                    select(MfgPatternPiece.material_variant_id).where(
                        MfgPatternPiece.pattern_id.in_(pattern_ids),
                        MfgPatternPiece.material_variant_id.is_not(None),
                    )
                ).all()
            )
        )
    customer_ids = list(db.scalars(select(MfgProductCustomer.customer_id).where(MfgProductCustomer.product_id == product_id)).all())
    threads = 0
    if customer_ids:
        design_ids = list(db.scalars(select(MfgBrandingDesign.id).where(MfgBrandingDesign.customer_id.in_(customer_ids))).all())
        if design_ids:
            threads = len(
                list(
                    db.scalars(
                        select(MfgDesignThreadStep.id).where(
                            MfgDesignThreadStep.design_id.in_(design_ids),
                            MfgDesignThreadStep.thread_variant_id.is_not(None),
                        )
                    ).all()
                )
            )
    return {"materials": materials, "thread_colors": threads}


def checklist_library(db: Session, product_id) -> dict[str, str]:
    counts = product_library_counts(db, product_id)
    evidence = {}
    if counts["materials"]:
        evidence["mat_fabric"] = "in_progress"
    if counts["thread_colors"]:
        evidence["mat_thread"] = "in_progress"
    return evidence
