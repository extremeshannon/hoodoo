"""Material and thread library API. Shop inventory is not changed here."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.mfg.deps import require_mfg
from app.mfg.library import (
    LibraryError,
    add_design_thread,
    add_substitution,
    create_material,
    create_material_variant,
    create_thread_color,
    create_thread_line,
    create_thread_manufacturer,
    create_thread_variant,
    record_thread,
    link_piece_material,
    list_material_categories,
    search_materials,
    search_threads,
)
from app.models import User

router = APIRouter(prefix="/mfg/library", tags=["manufacturing-library"])


class MaterialIn(BaseModel):
    category_id: UUID
    code: str
    name: str
    description: str | None = None
    notes: str | None = None


class VariantIn(BaseModel):
    code: str
    color: str | None = None
    width: str | None = None
    width_unit: str | None = None
    supplier_id: UUID | None = None
    supplier_part_number: str | None = None
    supplier: str | None = None
    denier: str | None = None
    purchase_cost: str | None = None
    buyer_part_number: str | None = None
    construction: str | None = None
    weight: str | None = None
    weight_unit: str | None = None
    content: str | None = None
    notes: str | None = None


class PieceLinkIn(BaseModel):
    piece_id: UUID
    variant_id: UUID


class ThreadIn(BaseModel):
    manufacturer_code: str
    manufacturer_name: str
    line: str
    thread_use: str = "sewing"
    color_number: str
    color_name: str
    size_system: str = "tex"
    size_label: str = "70"


class MakerIn(BaseModel):
    code: str
    name: str


class LineIn(BaseModel):
    manufacturer_id: UUID
    name: str
    thread_use: str


class ColorIn(BaseModel):
    line_id: UUID
    manufacturer_color_number: str
    color_name: str
    swatch_hex: str | None = None


class ThreadVariantIn(BaseModel):
    color_id: UUID
    size_label: str
    size_system: str
    composition: str | None = None
    construction: str | None = None
    spool_quantity: str | None = None
    supplier_part_number: str | None = None
    notes: str | None = None


class SubIn(BaseModel):
    variant_id: UUID
    substitute_variant_id: UUID
    notes: str | None = None


class DesignThreadIn(BaseModel):
    design_id: UUID
    sequence: int
    thread_variant_id: UUID | None = None
    color_name: str | None = None
    notes: str | None = None


def _http(exc: LibraryError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@router.get("/materials")
def get_materials(q: str = "", db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    return {"materials": search_materials(db, q), "categories": [{"id": row.id, "code": row.code, "name": row.name} for row in list_material_categories(db)]}


@router.post("/materials", status_code=201)
def post_material(body: MaterialIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = create_material(db, body.model_dump())
    except LibraryError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "code": row.code}


@router.post("/materials/pieces", status_code=201)
def post_piece_link(body: PieceLinkIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        link_piece_material(db, body.piece_id, body.variant_id)
    except LibraryError as exc:
        raise _http(exc) from exc
    return {"ok": True}


@router.post("/materials/{material_id}/variants", status_code=201)
def post_variant(material_id: UUID, body: VariantIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = create_material_variant(db, material_id, body.model_dump())
    except LibraryError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "code": row.code, "width": None if row.width is None else str(row.width)}


@router.get("/threads")
def get_threads(q: str = "", db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    return {"threads": search_threads(db, q)}


@router.post("/threads", status_code=201)
def post_thread(body: ThreadIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = record_thread(db, body.model_dump())
    except LibraryError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "size_system": row.size_system, "size_label": row.size_label}


@router.post("/threads/manufacturers", status_code=201)
def post_maker(body: MakerIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = create_thread_manufacturer(db, body.model_dump())
    except LibraryError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "code": row.code}


@router.post("/threads/lines", status_code=201)
def post_line(body: LineIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = create_thread_line(db, body.model_dump())
    except LibraryError as exc:
        raise _http(exc) from exc
    return {"id": row.id}


@router.post("/threads/colors", status_code=201)
def post_color(body: ColorIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = create_thread_color(db, body.model_dump())
    except LibraryError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "number": row.manufacturer_color_number}


@router.post("/threads/variants", status_code=201)
def post_thread_variant(body: ThreadVariantIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = create_thread_variant(db, body.model_dump())
    except LibraryError as exc:
        raise _http(exc) from exc
    return {"id": row.id}


@router.post("/threads/substitutions", status_code=201)
def post_sub(body: SubIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = add_substitution(db, body.variant_id, body.substitute_variant_id, body.notes)
    except LibraryError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "approved": row.approved}


@router.post("/threads/designs", status_code=201)
def post_design_thread(body: DesignThreadIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = add_design_thread(db, body.design_id, body.model_dump())
    except LibraryError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "sequence": row.sequence}
