"""Pattern library API. Shop prices, inventory, and publishing are not changed here."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.mfg.deps import require_mfg
from app.mfg.patterns import (
    FILE_ROLES,
    PatternError,
    add_grading,
    add_piece,
    add_relation,
    add_size,
    attach_file,
    attach_grading_file,
    create_category,
    create_layout,
    create_pattern,
    dxf_preview,
    file_bytes,
    link_product,
    link_variant,
    list_categories,
    open_draft,
    pattern_detail,
    product_pattern_summary,
    sanitize_svg,
    search_patterns,
    set_revision_status,
    update_pattern,
    update_piece,
    where_used,
)
from app.models import User

router = APIRouter(prefix="/mfg/patterns", tags=["manufacturing-patterns"])


class CategoryIn(BaseModel):
    code: str
    name: str
    sort_order: int = 0


class PatternIn(BaseModel):
    code: str
    name: str
    description: str | None = None
    category_id: UUID | None = None
    pattern_type: str = "master"
    master_pattern_id: UUID | None = None
    notes: str | None = None


class PatternPatch(BaseModel):
    name: str | None = None
    description: str | None = None
    notes: str | None = None
    pattern_type: str | None = None
    category_id: UUID | None = None
    master_pattern_id: UUID | None = None
    status: str | None = None


class LinkIn(BaseModel):
    product_id: UUID | None = None
    variant_id: UUID | None = None


class SizeIn(BaseModel):
    name: str
    sort_order: int = 0
    is_base: bool = False
    notes: str | None = None


class PiecePatch(BaseModel):
    name: str | None = None
    description: str | None = None
    size_id: UUID | None = None
    cut_quantity: int | None = None
    material_ref: str | None = None
    seam_allowance: str | None = None
    units: str | None = None
    grain_direction: str | None = None
    finished_dimensions: str | None = None
    notes: str | None = None


class PieceIn(BaseModel):
    piece_code: str
    name: str
    description: str | None = None
    size_id: UUID | None = None
    cut_quantity: int | None = None
    material_ref: str | None = None
    material_layer: str | None = None
    seam_allowance: str | None = None
    units: str | None = None
    grain_direction: str | None = None
    stretch_direction: str | None = None
    nap_direction: str | None = None
    cut_on_fold: bool | None = None
    mirrored: bool | None = None
    orientation: str | None = None
    notches: str | None = None
    alignment_marks: str | None = None
    finished_dimensions: str | None = None
    cutting_method: str | None = None
    notes: str | None = None


class RevisionIn(BaseModel):
    status: str
    effective_at: str | None = None


class FileIn(BaseModel):
    file_version_id: UUID
    role: str


class RelationIn(BaseModel):
    source_version_id: UUID
    derived_version_id: UUID
    kind: str = "derived_from"


class GradingIn(BaseModel):
    base_size_id: UUID | None = None
    size_range: str | None = None
    size_chart_note: str | None = None
    revision_label: str | None = None
    notes: str | None = None


class GradingFileIn(BaseModel):
    file_version_id: UUID
    size_id: UUID | None = None


class LayoutIn(BaseModel):
    name: str
    product_id: UUID | None = None
    pattern_revision_id: UUID | None = None
    variant_ids: list[UUID] = Field(default_factory=list)
    material_ref: str | None = None
    material_width: str | None = None
    layout_width: str | None = None
    layout_height: str | None = None
    units: str | None = None
    cut_quantity: int | None = None
    cutting_method: str | None = None
    machine_ref: str | None = None
    estimated_usage: str | None = None
    lightburn_version_id: UUID | None = None
    nesting_version_id: UUID | None = None
    notes: str | None = None


def _http(exc: PatternError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@router.get("")
def get_patterns(
    q: str = "",
    product_id: str = "",
    variant_id: str = "",
    size: str = "",
    status: str = "",
    pattern_type: str = "",
    db: Session = Depends(get_db),
    _: User = Depends(require_mfg("mfg.products")),
):
    return {
        "patterns": search_patterns(
            db,
            {"q": q, "product_id": product_id or None, "variant_id": variant_id or None, "size": size, "status": status, "pattern_type": pattern_type},
        )
    }


@router.post("", status_code=201)
def post_pattern(body: PatternIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    try:
        row = create_pattern(db, body.model_dump(), user.id)
    except PatternError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "code": row.code}


@router.get("/categories")
def get_categories(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    return [{"id": row.id, "code": row.code, "name": row.name} for row in list_categories(db)]


@router.post("/categories", status_code=201)
def post_category(body: CategoryIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.admin"))):
    try:
        row = create_category(db, body.model_dump())
    except PatternError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "code": row.code}


@router.get("/roles")
def get_roles(_: User = Depends(require_mfg("mfg.products"))):
    return {"roles": sorted(FILE_ROLES)}


@router.post("/relations", status_code=201)
def post_relation(body: RelationIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    try:
        row = add_relation(db, body.source_version_id, body.derived_version_id, body.kind, user.id)
    except PatternError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "kind": row.kind, "needs_review": False}


@router.get("/files/{version_id}/where-used")
def get_where_used(version_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    from app.mfg.models import MfgFileVersion

    version = db.get(MfgFileVersion, version_id)
    if version is None:
        raise HTTPException(status_code=404, detail="File version not found")
    return where_used(db, version.file_id)


@router.get("/files/{version_id}/preview")
def get_preview(version_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.view"))):
    try:
        version, raw = file_bytes(db, version_id)
    except PatternError as exc:
        raise _http(exc) from exc
    name = version.original_filename.lower()
    if name.endswith(".svg") or "svg" in (version.mime_type or ""):
        try:
            clean = sanitize_svg(raw)
        except PatternError as exc:
            raise _http(exc) from exc
        return Response(content=clean, media_type="image/svg+xml")
    if name.endswith(".pdf") or version.mime_type == "application/pdf":
        return Response(content=raw, media_type="application/pdf")
    if name.endswith((".png", ".jpg", ".jpeg", ".webp")):
        return Response(content=raw, media_type=version.mime_type or "application/octet-stream")
    if name.endswith(".dxf"):
        return dxf_preview(raw)
    return {"supported": False, "reason": "Use an associated preview image or PDF. Native CLO3D and LightBurn editing is not available."}


@router.post("/layouts", status_code=201)
def post_layout(body: LayoutIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = create_layout(db, body.model_dump(), None)
    except PatternError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status}


@router.get("/cut-files")
def get_cut_files(db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    from app.mfg.connections import client_for, roots_for
    from app.mfg.products import ProductError, adopt_cut_files, search_products
    from app.mfg.secrets import SecretError

    client = None
    roots: list[str] = []
    try:
        client, roots = client_for(db, "manufacturing"), roots_for(db)
    except SecretError:
        client = None
    rows = []
    for product in search_products(db, "", "", "", "", False):
        try:
            files = adopt_cut_files(db, client, roots, product.id, user.id)
        except (ProductError, SecretError):
            continue
        for item in files:
            rows.append(
                {
                    "product_id": product.id,
                    "code": product.code,
                    "name": product.name,
                    "title": item["title"],
                    "version_id": item["version_id"],
                    "path": item.get("dropbox_path"),
                }
            )
    return {"files": rows}


@router.get("/products/{product_id}/summary")
def get_product_summary(product_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    return product_pattern_summary(db, product_id)


@router.get("/{pattern_id}")
def get_pattern(pattern_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        return pattern_detail(db, pattern_id)
    except PatternError as exc:
        raise _http(exc) from exc


@router.patch("/{pattern_id}")
def patch_pattern(pattern_id: UUID, body: PatternPatch, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    try:
        row = update_pattern(db, pattern_id, body.model_dump(exclude_unset=True), user.id)
    except PatternError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status}


@router.post("/{pattern_id}/products", status_code=201)
def post_product_link(pattern_id: UUID, body: LinkIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    if body.product_id is None:
        raise HTTPException(status_code=400, detail="Choose a product")
    try:
        link_product(db, pattern_id, body.product_id, user.id)
    except PatternError as exc:
        raise _http(exc) from exc
    return {"ok": True}


@router.post("/{pattern_id}/variants", status_code=201)
def post_variant_link(pattern_id: UUID, body: LinkIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    if body.variant_id is None:
        raise HTTPException(status_code=400, detail="Choose a variant")
    try:
        link_variant(db, pattern_id, body.variant_id, user.id)
    except PatternError as exc:
        raise _http(exc) from exc
    return {"ok": True}


@router.post("/{pattern_id}/sizes", status_code=201)
def post_size(pattern_id: UUID, body: SizeIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    try:
        row = add_size(db, pattern_id, body.model_dump(), user.id)
    except PatternError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "name": row.name}


@router.post("/{pattern_id}/pieces", status_code=201)
def post_piece(pattern_id: UUID, body: PieceIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    try:
        row = add_piece(db, pattern_id, body.model_dump(), user.id)
    except PatternError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "piece_code": row.piece_code, "seam_allowance": None if row.seam_allowance is None else str(row.seam_allowance)}


@router.patch("/{pattern_id}/pieces/{piece_id}")
def patch_piece(pattern_id: UUID, piece_id: UUID, body: PiecePatch, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    try:
        row = update_piece(db, pattern_id, piece_id, body.model_dump(exclude_unset=True), user.id)
    except PatternError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "approval_status": row.approval_status}


@router.post("/{pattern_id}/revisions/{revision_id}")
def post_revision_status(pattern_id: UUID, revision_id: UUID, body: RevisionIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.approve"))):
    try:
        row = set_revision_status(db, pattern_id, revision_id, body.status, user.id)
    except PatternError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status, "revision_number": row.revision_number}


@router.post("/{pattern_id}/drafts", status_code=201)
def post_draft(pattern_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    from app.mfg.patterns import _pattern

    try:
        pattern = _pattern(db, pattern_id)
        row = open_draft(db, pattern, user.id, "New draft")
    except PatternError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "revision_number": row.revision_number, "status": row.status}


@router.post("/{pattern_id}/files", status_code=201)
def post_file(pattern_id: UUID, body: FileIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    try:
        return attach_file(db, pattern_id, body.file_version_id, body.role, user.id)
    except PatternError as exc:
        raise _http(exc) from exc


@router.post("/{pattern_id}/gradings", status_code=201)
def post_grading(pattern_id: UUID, body: GradingIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    try:
        row = add_grading(db, pattern_id, body.model_dump(), user.id)
    except PatternError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status}


@router.post("/{pattern_id}/gradings/{grading_id}/files", status_code=201)
def post_grading_file(pattern_id: UUID, grading_id: UUID, body: GradingFileIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    try:
        attach_grading_file(db, pattern_id, grading_id, body.file_version_id, body.size_id, user.id)
    except PatternError as exc:
        raise _http(exc) from exc
    return {"ok": True}
