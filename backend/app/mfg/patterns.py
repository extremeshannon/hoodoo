"""Pattern library. Files stay in the existing manufacturing file store."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.mfg.models import (
    MfgCuttingLayout,
    MfgCuttingLayoutPattern,
    MfgCuttingLayoutVariant,
    MfgFileRelation,
    MfgFileReviewFlag,
    MfgFileVersion,
    MfgPattern,
    MfgPatternAudit,
    MfgPatternCategory,
    MfgPatternGrading,
    MfgPatternGradingFile,
    MfgPatternPiece,
    MfgPatternPieceVariant,
    MfgPatternProduct,
    MfgPatternRevision,
    MfgPatternRevisionFile,
    MfgPatternSize,
    MfgPatternVariant,
    MfgProduct,
    MfgProductRelease,
    MfgProductVariant,
)

PATTERN_TYPES = {"master", "graded", "variant", "reusable", "template", "fixture"}
STATUSES = {"draft", "in_review", "approved", "superseded", "archived"}
RELATION_KINDS = {
    "master_source",
    "exported_from",
    "derived_from",
    "graded_from",
    "cutting_layout_from",
    "supersedes",
    "reference",
}
FILE_ROLES = {
    "clo3d",
    "clo_garment",
    "clo_material",
    "dxf",
    "svg",
    "pdf",
    "ai",
    "eps",
    "lightburn",
    "layout",
    "nesting",
    "photograph",
    "drawing",
    "size_chart",
    "grading",
    "preview",
    "reference",
}
FOLDER_FOR_ROLE = {
    "clo3d": "03 - CLO3D/Project Files",
    "clo_garment": "03 - CLO3D/Project Files",
    "clo_material": "03 - CLO3D/Project Files",
    "dxf": "04 - Patterns/Master Patterns",
    "svg": "04 - Patterns/Master Patterns",
    "pdf": "04 - Patterns/Master Patterns",
    "grading": "04 - Patterns/Graded Patterns",
    "ai": "02 - Artwork & Branding/Native Design Files",
    "eps": "02 - Artwork & Branding/Native Design Files",
    "lightburn": "05 - Cutting/Cut Files",
    "layout": "05 - Cutting/Markers",
    "nesting": "05 - Cutting/Markers",
    "photograph": "16 - Photography & Marketing",
    "drawing": "01 - Product Specifications",
    "size_chart": "01 - Product Specifications",
    "preview": "16 - Photography & Marketing",
    "reference": "04 - Patterns/Master Patterns",
}
OPEN = {"draft", "in_review"}


class PatternError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _code(value: str) -> str:
    code = (value or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9-]{2,40}", code):
        raise PatternError("Use 2 to 40 letters, numbers, or hyphens")
    return code


def _status(value: str | None, default: str = "draft") -> str:
    status = value or default
    if status not in STATUSES:
        raise PatternError("Unknown status")
    return status


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _audit(db: Session, pattern_id, actor_id, action: str, detail: dict | None = None) -> None:
    db.add(MfgPatternAudit(pattern_id=pattern_id, actor_id=actor_id, action=action, detail=detail))


def _pattern(db: Session, pattern_id) -> MfgPattern:
    row = db.get(MfgPattern, pattern_id)
    if row is None:
        raise PatternError("Pattern not found", 404)
    return row


def _working(db: Session, pattern_id) -> MfgPatternRevision | None:
    return db.scalar(
        select(MfgPatternRevision)
        .where(MfgPatternRevision.pattern_id == pattern_id, MfgPatternRevision.status.in_(tuple(OPEN)))
        .order_by(MfgPatternRevision.revision_number.desc())
        .limit(1)
    )


def _approved(db: Session, pattern_id) -> MfgPatternRevision | None:
    return db.scalar(
        select(MfgPatternRevision)
        .where(MfgPatternRevision.pattern_id == pattern_id, MfgPatternRevision.status == "approved")
        .order_by(MfgPatternRevision.revision_number.desc())
        .limit(1)
    )


def _editable(db: Session, pattern: MfgPattern, actor_id) -> MfgPatternRevision:
    working = _working(db, pattern.id)
    if working is not None:
        return working
    approved = _approved(db, pattern.id)
    if approved is None:
        raise PatternError("This pattern has no working revision", 409)
    return open_draft(db, pattern, actor_id, "Change after approval")


def suggested_folder(role: str, pattern_type: str | None = None) -> str:
    if role in {"dxf", "svg", "pdf"} and pattern_type == "graded":
        return "04 - Patterns/Graded Patterns"
    return FOLDER_FOR_ROLE.get(role, "04 - Patterns/Master Patterns")


def create_category(db: Session, payload: dict) -> MfgPatternCategory:
    row = MfgPatternCategory(code=_code(payload.get("code") or ""), name=(payload.get("name") or "").strip(), sort_order=int(payload.get("sort_order") or 0))
    if not row.name:
        raise PatternError("A category needs a name")
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise PatternError("That category code is already in use", 409) from exc
    return row


def list_categories(db: Session) -> list[MfgPatternCategory]:
    return list(db.scalars(select(MfgPatternCategory).order_by(MfgPatternCategory.sort_order, MfgPatternCategory.name)).all())


def create_pattern(db: Session, payload: dict, actor_id) -> MfgPattern:
    pattern_type = payload.get("pattern_type") or "master"
    if pattern_type not in PATTERN_TYPES:
        raise PatternError("Unknown pattern type")
    row = MfgPattern(
        code=_code(payload.get("code") or ""),
        name=(payload.get("name") or "").strip(),
        description=(payload.get("description") or None),
        category_id=payload.get("category_id"),
        pattern_type=pattern_type,
        master_pattern_id=payload.get("master_pattern_id"),
        notes=payload.get("notes") or None,
        created_by=actor_id,
    )
    if not row.name:
        raise PatternError("A pattern needs a name")
    if row.master_pattern_id is not None and db.get(MfgPattern, row.master_pattern_id) is None:
        raise PatternError("Master pattern not found", 404)
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise PatternError("That pattern code is already in use", 409) from exc
    revision = MfgPatternRevision(pattern_id=row.id, revision_number=1, status="draft", change_note="Initial draft", created_by=actor_id)
    db.add(revision)
    _audit(db, row.id, actor_id, "created", {"code": row.code})
    db.commit()
    db.refresh(row)
    return row


def update_pattern(db: Session, pattern_id, payload: dict, actor_id) -> MfgPattern:
    row = _pattern(db, pattern_id)
    if "name" in payload and payload["name"]:
        row.name = payload["name"].strip()
    if "description" in payload:
        row.description = payload.get("description") or None
    if "notes" in payload:
        row.notes = payload.get("notes") or None
    if payload.get("pattern_type"):
        if payload["pattern_type"] not in PATTERN_TYPES:
            raise PatternError("Unknown pattern type")
        row.pattern_type = payload["pattern_type"]
    if "category_id" in payload:
        row.category_id = payload.get("category_id")
    if "master_pattern_id" in payload:
        master = payload.get("master_pattern_id")
        if master is not None and db.get(MfgPattern, master) is None:
            raise PatternError("Master pattern not found", 404)
        row.master_pattern_id = master
    if payload.get("status"):
        row.status = _status(payload["status"])
    row.updated_at = _now()
    _audit(db, row.id, actor_id, "updated", {})
    db.commit()
    return row


def link_product(db: Session, pattern_id, product_id, actor_id) -> None:
    _pattern(db, pattern_id)
    if db.get(MfgProduct, product_id) is None:
        raise PatternError("Product not found", 404)
    db.add(MfgPatternProduct(pattern_id=pattern_id, product_id=product_id))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise PatternError("That product is already linked", 409) from exc
    _audit(db, pattern_id, actor_id, "product_linked", {"product_id": str(product_id)})
    db.commit()


def link_variant(db: Session, pattern_id, variant_id, actor_id) -> None:
    _pattern(db, pattern_id)
    if db.get(MfgProductVariant, variant_id) is None:
        raise PatternError("Variant not found", 404)
    db.add(MfgPatternVariant(pattern_id=pattern_id, variant_id=variant_id))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise PatternError("That variant is already linked", 409) from exc
    _audit(db, pattern_id, actor_id, "variant_linked", {"variant_id": str(variant_id)})
    db.commit()


def add_size(db: Session, pattern_id, payload: dict, actor_id) -> MfgPatternSize:
    _pattern(db, pattern_id)
    name = (payload.get("name") or "").strip()
    if not name:
        raise PatternError("A size needs a name")
    row = MfgPatternSize(pattern_id=pattern_id, name=name, sort_order=int(payload.get("sort_order") or 0), is_base=bool(payload.get("is_base")), notes=payload.get("notes") or None)
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise PatternError("That size name is already on this pattern", 409) from exc
    _audit(db, pattern_id, actor_id, "size_added", {"name": name})
    db.commit()
    return row


def _optional_text(payload: dict, key: str):
    if key not in payload:
        return None
    value = payload.get(key)
    if value is None or value == "":
        return None
    return value


def _optional_int(payload: dict, key: str):
    if key not in payload or payload.get(key) in (None, ""):
        return None
    return int(payload[key])


def add_piece(db: Session, pattern_id, payload: dict, actor_id) -> MfgPatternPiece:
    pattern = _pattern(db, pattern_id)
    revision = _editable(db, pattern, actor_id)
    row = MfgPatternPiece(
        pattern_id=pattern.id,
        revision_id=revision.id,
        piece_code=_code(payload.get("piece_code") or payload.get("code") or ""),
        name=(payload.get("name") or "").strip(),
        description=_optional_text(payload, "description"),
        size_id=payload.get("size_id"),
        cut_quantity=_optional_int(payload, "cut_quantity"),
        material_ref=_optional_text(payload, "material_ref"),
        material_layer=_optional_text(payload, "material_layer"),
        seam_allowance=_optional_text(payload, "seam_allowance"),
        units=_optional_text(payload, "units"),
        grain_direction=_optional_text(payload, "grain_direction"),
        stretch_direction=_optional_text(payload, "stretch_direction"),
        nap_direction=_optional_text(payload, "nap_direction"),
        cut_on_fold=payload.get("cut_on_fold") if "cut_on_fold" in payload else None,
        mirrored=payload.get("mirrored") if "mirrored" in payload else None,
        orientation=_optional_text(payload, "orientation"),
        notches=_optional_text(payload, "notches"),
        alignment_marks=_optional_text(payload, "alignment_marks"),
        finished_dimensions=_optional_text(payload, "finished_dimensions"),
        cutting_method=_optional_text(payload, "cutting_method"),
        notes=_optional_text(payload, "notes"),
    )
    if not row.name:
        raise PatternError("A piece needs a name")
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise PatternError("That piece code is already on this revision", 409) from exc
    _audit(db, pattern.id, actor_id, "piece_added", {"piece_code": row.piece_code, "revision": revision.revision_number})
    db.commit()
    return row


def update_piece(db: Session, pattern_id, piece_id, payload: dict, actor_id) -> MfgPatternPiece:
    pattern = _pattern(db, pattern_id)
    piece = db.get(MfgPatternPiece, piece_id)
    if piece is None or piece.pattern_id != pattern.id:
        raise PatternError("Piece not found", 404)
    revision = db.get(MfgPatternRevision, piece.revision_id)
    if revision is None or revision.status not in OPEN:
        raise PatternError("Approved pieces stay on their revision. Open a new draft to change them.", 409)
    for key in (
        "name",
        "description",
        "material_ref",
        "material_layer",
        "units",
        "grain_direction",
        "stretch_direction",
        "nap_direction",
        "orientation",
        "notches",
        "alignment_marks",
        "finished_dimensions",
        "cutting_method",
        "notes",
    ):
        if key in payload:
            setattr(piece, key, _optional_text(payload, key) if key != "name" else (payload.get("name") or piece.name))
    if "cut_quantity" in payload:
        piece.cut_quantity = _optional_int(payload, "cut_quantity")
    if "seam_allowance" in payload:
        piece.seam_allowance = _optional_text(payload, "seam_allowance")
    if "size_id" in payload:
        piece.size_id = payload.get("size_id")
    if "cut_on_fold" in payload:
        piece.cut_on_fold = payload.get("cut_on_fold")
    if "mirrored" in payload:
        piece.mirrored = payload.get("mirrored")
    piece.updated_at = _now()
    _audit(db, pattern.id, actor_id, "piece_updated", {"piece_id": str(piece.id)})
    db.commit()
    return piece


def open_draft(db: Session, pattern: MfgPattern, actor_id, note: str) -> MfgPatternRevision:
    latest = db.scalar(
        select(MfgPatternRevision).where(MfgPatternRevision.pattern_id == pattern.id).order_by(MfgPatternRevision.revision_number.desc()).limit(1)
    )
    number = (latest.revision_number if latest else 0) + 1
    revision = MfgPatternRevision(pattern_id=pattern.id, revision_number=number, status="draft", change_note=note, created_by=actor_id)
    db.add(revision)
    db.flush()
    if latest is not None:
        for piece in db.scalars(select(MfgPatternPiece).where(MfgPatternPiece.revision_id == latest.id)).all():
            db.add(
                MfgPatternPiece(
                    pattern_id=pattern.id,
                    revision_id=revision.id,
                    piece_code=piece.piece_code,
                    name=piece.name,
                    description=piece.description,
                    size_id=piece.size_id,
                    cut_quantity=piece.cut_quantity,
                    material_ref=piece.material_ref,
                    material_variant_id=piece.material_variant_id,
                    material_layer=piece.material_layer,
                    seam_allowance=piece.seam_allowance,
                    units=piece.units,
                    grain_direction=piece.grain_direction,
                    stretch_direction=piece.stretch_direction,
                    nap_direction=piece.nap_direction,
                    cut_on_fold=piece.cut_on_fold,
                    mirrored=piece.mirrored,
                    orientation=piece.orientation,
                    notches=piece.notches,
                    alignment_marks=piece.alignment_marks,
                    finished_dimensions=piece.finished_dimensions,
                    cutting_method=piece.cutting_method,
                    preview_version_id=piece.preview_version_id,
                    notes=piece.notes,
                    approval_status="draft",
                )
            )
        for pin in db.scalars(select(MfgPatternRevisionFile).where(MfgPatternRevisionFile.revision_id == latest.id)).all():
            db.add(MfgPatternRevisionFile(revision_id=revision.id, file_version_id=pin.file_version_id, role=pin.role))
    pattern.status = "draft"
    pattern.updated_at = _now()
    _audit(db, pattern.id, actor_id, "draft_opened", {"revision": number})
    db.commit()
    return revision


def set_revision_status(db: Session, pattern_id, revision_id, status: str, actor_id, effective_at=None) -> MfgPatternRevision:
    pattern = _pattern(db, pattern_id)
    revision = db.get(MfgPatternRevision, revision_id)
    if revision is None or revision.pattern_id != pattern.id:
        raise PatternError("Revision not found", 404)
    status = _status(status)
    if revision.status == "approved" and status != "approved":
        raise PatternError("An approved revision is immutable. Open a new draft.", 409)
    if status == "approved":
        for older in db.scalars(
            select(MfgPatternRevision).where(MfgPatternRevision.pattern_id == pattern.id, MfgPatternRevision.status == "approved", MfgPatternRevision.id != revision.id)
        ).all():
            older.status = "superseded"
        revision.status = "approved"
        revision.approved_by = actor_id
        revision.approved_at = _now()
        revision.effective_at = effective_at or revision.approved_at
        for piece in db.scalars(select(MfgPatternPiece).where(MfgPatternPiece.revision_id == revision.id)).all():
            piece.approval_status = "approved"
        pattern.status = "approved"
    else:
        revision.status = status
        if status in OPEN:
            pattern.status = status
    pattern.updated_at = _now()
    _audit(db, pattern.id, actor_id, "revision_status", {"revision": revision.revision_number, "status": status})
    db.commit()
    return revision


def attach_file(db: Session, pattern_id, file_version_id, role: str, actor_id) -> dict:
    pattern = _pattern(db, pattern_id)
    if role not in FILE_ROLES:
        raise PatternError("Unknown pattern file role")
    version = db.get(MfgFileVersion, file_version_id)
    if version is None:
        raise PatternError("File version not found", 404)
    revision = _editable(db, pattern, actor_id)
    db.add(MfgPatternRevisionFile(revision_id=revision.id, file_version_id=version.id, role=role))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise PatternError("That file is already attached with this role", 409) from exc
    _audit(db, pattern.id, actor_id, "file_attached", {"role": role, "version_id": str(version.id)})
    db.commit()
    return {"revision_id": revision.id, "suggested_folder": suggested_folder(role, pattern.pattern_type), "approved": False}


def add_relation(db: Session, source_version_id, derived_version_id, kind: str, actor_id) -> MfgFileRelation:
    if kind not in RELATION_KINDS:
        raise PatternError("Unknown file relationship")
    if source_version_id == derived_version_id:
        raise PatternError("A file cannot depend on itself")
    if db.get(MfgFileVersion, source_version_id) is None or db.get(MfgFileVersion, derived_version_id) is None:
        raise PatternError("Both file versions must already exist", 404)
    row = MfgFileRelation(source_version_id=source_version_id, derived_version_id=derived_version_id, kind=kind, created_by=actor_id)
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise PatternError("Those versions are already related", 409) from exc
    return row


def flag_source_dependents(db: Session, file_id, current_version_id) -> int:
    """A new source version asks dependents for review. Approved bytes stay approved."""
    older = list(
        db.scalars(select(MfgFileVersion.id).where(MfgFileVersion.file_id == file_id, MfgFileVersion.id != current_version_id)).all()
    )
    if not older:
        return 0
    rows = list(db.scalars(select(MfgFileRelation).where(MfgFileRelation.source_version_id.in_(older))).all())
    for row in rows:
        flag = db.get(MfgFileReviewFlag, row.id)
        if flag is None:
            db.add(MfgFileReviewFlag(relation_id=row.id, needs_review=True))
        else:
            flag.needs_review = True
    return len(rows)


def where_used(db: Session, file_id: UUID) -> dict:
    versions = list(db.scalars(select(MfgFileVersion).where(MfgFileVersion.file_id == file_id)).all())
    version_ids = [row.id for row in versions]
    patterns = []
    if version_ids:
        pins = db.execute(
            select(MfgPattern.id, MfgPattern.code, MfgPatternRevision.revision_number, MfgPatternRevisionFile.role)
            .join(MfgPatternRevision, MfgPatternRevision.pattern_id == MfgPattern.id)
            .join(MfgPatternRevisionFile, MfgPatternRevisionFile.revision_id == MfgPatternRevision.id)
            .where(MfgPatternRevisionFile.file_version_id.in_(version_ids))
        ).all()
        patterns = [{"id": item.id, "code": item.code, "revision": item.revision_number, "role": item.role} for item in pins]
    relations = []
    if version_ids:
        rows = db.scalars(
            select(MfgFileRelation).where(or_(MfgFileRelation.source_version_id.in_(version_ids), MfgFileRelation.derived_version_id.in_(version_ids)))
        ).all()
        relations = []
        for row in rows:
            flag = db.get(MfgFileReviewFlag, row.id)
            relations.append(
                {
                    "id": row.id,
                    "kind": row.kind,
                    "needs_review": bool(flag and flag.needs_review),
                    "source_version_id": row.source_version_id,
                    "derived_version_id": row.derived_version_id,
                }
            )
    return {"patterns": patterns, "relations": relations}


def add_grading(db: Session, pattern_id, payload: dict, actor_id) -> MfgPatternGrading:
    _pattern(db, pattern_id)
    row = MfgPatternGrading(
        pattern_id=pattern_id,
        base_size_id=payload.get("base_size_id"),
        size_range=_optional_text(payload, "size_range"),
        size_chart_note=_optional_text(payload, "size_chart_note"),
        revision_label=_optional_text(payload, "revision_label"),
        notes=_optional_text(payload, "notes"),
        status="draft",
    )
    db.add(row)
    db.commit()
    _audit(db, pattern_id, actor_id, "grading_added", {"id": str(row.id)})
    db.commit()
    return row


def attach_grading_file(db: Session, pattern_id, grading_id, file_version_id, size_id, actor_id) -> None:
    grading = db.get(MfgPatternGrading, grading_id)
    if grading is None or grading.pattern_id != pattern_id:
        raise PatternError("Grading record not found", 404)
    if grading.status == "approved":
        raise PatternError("An approved grading record is immutable", 409)
    if db.get(MfgFileVersion, file_version_id) is None:
        raise PatternError("File version not found", 404)
    db.add(MfgPatternGradingFile(grading_id=grading.id, file_version_id=file_version_id, size_id=size_id))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise PatternError("That file is already on this grading record", 409) from exc
    _audit(db, pattern_id, actor_id, "grading_file", {"grading_id": str(grading.id)})
    db.commit()


def create_layout(db: Session, payload: dict, actor_id) -> MfgCuttingLayout:
    product_id = payload.get("product_id")
    if product_id is not None and db.get(MfgProduct, product_id) is None:
        raise PatternError("Product not found", 404)
    revision_id = payload.get("pattern_revision_id")
    if revision_id is not None:
        revision = db.get(MfgPatternRevision, revision_id)
        if revision is None:
            raise PatternError("Pattern revision not found", 404)
        if revision.status != "approved":
            raise PatternError("A cutting layout can pin only an approved pattern revision", 409)
    name = (payload.get("name") or "").strip()
    if not name:
        raise PatternError("A layout needs a name")
    row = MfgCuttingLayout(
        product_id=product_id,
        name=name,
        material_ref=_optional_text(payload, "material_ref"),
        material_width=_optional_text(payload, "material_width"),
        layout_width=_optional_text(payload, "layout_width"),
        layout_height=_optional_text(payload, "layout_height"),
        units=_optional_text(payload, "units"),
        cut_quantity=_optional_int(payload, "cut_quantity"),
        cutting_method=_optional_text(payload, "cutting_method"),
        machine_ref=_optional_text(payload, "machine_ref"),
        estimated_usage=_optional_text(payload, "estimated_usage"),
        lightburn_version_id=payload.get("lightburn_version_id"),
        nesting_version_id=payload.get("nesting_version_id"),
        notes=_optional_text(payload, "notes"),
    )
    db.add(row)
    db.flush()
    if revision_id is not None:
        db.add(MfgCuttingLayoutPattern(layout_id=row.id, revision_id=revision_id))
    for variant_id in payload.get("variant_ids") or []:
        if db.get(MfgProductVariant, variant_id) is None:
            raise PatternError("Variant not found", 404)
        db.add(MfgCuttingLayoutVariant(layout_id=row.id, variant_id=variant_id))
    db.commit()
    return row


def _piece_out(row: MfgPatternPiece) -> dict:
    def field(value):
        if value is None or value == "":
            return {"state": "not_configured", "value": None}
        return {"state": "value", "value": value if not hasattr(value, "quantize") else str(value)}

    return {
        "id": row.id,
        "piece_code": row.piece_code,
        "name": row.name,
        "description": row.description,
        "size_id": row.size_id,
        "revision_id": row.revision_id,
        "cut_quantity": field(row.cut_quantity),
        "material_ref": field(row.material_ref),
        "material_layer": field(row.material_layer),
        "seam_allowance": field(row.seam_allowance),
        "units": field(row.units),
        "grain_direction": field(row.grain_direction),
        "stretch_direction": field(row.stretch_direction),
        "nap_direction": field(row.nap_direction),
        "cut_on_fold": field(row.cut_on_fold),
        "mirrored": field(row.mirrored),
        "orientation": field(row.orientation),
        "notches": field(row.notches),
        "alignment_marks": field(row.alignment_marks),
        "finished_dimensions": field(row.finished_dimensions),
        "cutting_method": field(row.cutting_method),
        "preview_version_id": row.preview_version_id,
        "notes": row.notes,
        "approval_status": row.approval_status,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def pattern_detail(db: Session, pattern_id) -> dict:
    row = _pattern(db, pattern_id)
    category = db.get(MfgPatternCategory, row.category_id) if row.category_id else None
    products = list(db.scalars(select(MfgPatternProduct.product_id).where(MfgPatternProduct.pattern_id == row.id)).all())
    variants = list(db.scalars(select(MfgPatternVariant.variant_id).where(MfgPatternVariant.pattern_id == row.id)).all())
    sizes = list(db.scalars(select(MfgPatternSize).where(MfgPatternSize.pattern_id == row.id).order_by(MfgPatternSize.sort_order)).all())
    revisions = list(db.scalars(select(MfgPatternRevision).where(MfgPatternRevision.pattern_id == row.id).order_by(MfgPatternRevision.revision_number)).all())
    pieces = list(db.scalars(select(MfgPatternPiece).where(MfgPatternPiece.pattern_id == row.id).order_by(MfgPatternPiece.piece_code)).all())
    working = _working(db, row.id)
    approved = _approved(db, row.id)
    files = []
    for revision in revisions:
        for pin in db.scalars(select(MfgPatternRevisionFile).where(MfgPatternRevisionFile.revision_id == revision.id)).all():
            version = db.get(MfgFileVersion, pin.file_version_id)
            files.append(
                {
                    "revision_number": revision.revision_number,
                    "revision_status": revision.status,
                    "role": pin.role,
                    "file_version_id": pin.file_version_id,
                    "filename": version.original_filename if version else None,
                    "suggested_folder": suggested_folder(pin.role, row.pattern_type),
                }
            )
    gradings = list(db.scalars(select(MfgPatternGrading).where(MfgPatternGrading.pattern_id == row.id)).all())
    audits = list(db.scalars(select(MfgPatternAudit).where(MfgPatternAudit.pattern_id == row.id).order_by(MfgPatternAudit.created_at)).all())
    return {
        "id": row.id,
        "code": row.code,
        "name": row.name,
        "description": row.description,
        "category": category.name if category else None,
        "category_id": row.category_id,
        "pattern_type": row.pattern_type,
        "master_pattern_id": row.master_pattern_id,
        "status": row.status,
        "notes": row.notes,
        "photograph_version_id": row.photograph_version_id,
        "product_ids": products,
        "variant_ids": variants,
        "sizes": [{"id": size.id, "name": size.name, "is_base": size.is_base, "sort_order": size.sort_order} for size in sizes],
        "working_revision": working.revision_number if working else None,
        "approved_revision": approved.revision_number if approved else None,
        "revisions": [
            {
                "id": item.id,
                "revision_number": item.revision_number,
                "status": item.status,
                "change_note": item.change_note,
                "created_at": item.created_at.isoformat(),
                "approved_at": item.approved_at.isoformat() if item.approved_at else None,
                "effective_at": item.effective_at.isoformat() if item.effective_at else None,
            }
            for item in revisions
        ],
        "pieces": [_piece_out(piece) for piece in pieces],
        "files": files,
        "gradings": [
            {
                "id": item.id,
                "base_size_id": item.base_size_id,
                "size_range": item.size_range,
                "size_chart_note": item.size_chart_note,
                "revision_label": item.revision_label,
                "status": item.status,
                "notes": item.notes,
            }
            for item in gradings
        ],
        "audit": [{"action": item.action, "detail": item.detail, "created_at": item.created_at.isoformat()} for item in audits],
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
    }


def search_patterns(db: Session, filters: dict) -> list[dict]:
    query = select(MfgPattern)
    if filters.get("q"):
        term = f"%{filters['q'].strip()}%"
        query = query.where(or_(MfgPattern.code.ilike(term), MfgPattern.name.ilike(term)))
    if filters.get("status"):
        query = query.where(MfgPattern.status == filters["status"])
    if filters.get("pattern_type"):
        query = query.where(MfgPattern.pattern_type == filters["pattern_type"])
    if filters.get("product_id"):
        query = query.join(MfgPatternProduct, MfgPatternProduct.pattern_id == MfgPattern.id).where(MfgPatternProduct.product_id == filters["product_id"])
    if filters.get("variant_id"):
        query = query.join(MfgPatternVariant, MfgPatternVariant.pattern_id == MfgPattern.id).where(MfgPatternVariant.variant_id == filters["variant_id"])
    if filters.get("size"):
        query = query.join(MfgPatternSize, MfgPatternSize.pattern_id == MfgPattern.id).where(MfgPatternSize.name.ilike(filters["size"]))
    rows = list(db.scalars(query.order_by(MfgPattern.code)).all())
    cards = []
    for row in rows:
        working = _working(db, row.id)
        approved = _approved(db, row.id)
        cards.append(
            {
                "id": row.id,
                "code": row.code,
                "name": row.name,
                "pattern_type": row.pattern_type,
                "status": row.status,
                "working_revision": working.revision_number if working else None,
                "approved_revision": approved.revision_number if approved else None,
                "updated_at": row.updated_at.isoformat(),
            }
        )
    return cards


def _pattern_ids_for_product(db: Session, product_id) -> list:
    return list(db.scalars(select(MfgPatternProduct.pattern_id).where(MfgPatternProduct.product_id == product_id)).all())


def product_pattern_summary(db: Session, product_id) -> dict:
    from app.mfg.products import list_cut_files

    ids = _pattern_ids_for_product(db, product_id)
    layout_count = len(list(db.scalars(select(MfgCuttingLayout).where(MfgCuttingLayout.product_id == product_id)).all()))
    cuts = list_cut_files(db, product_id)
    cut_metric = {
        "state": "value",
        "value": len(cuts),
        "files": [{"id": str(item["id"]), "title": item["title"], "version_id": item["version_id"], "path": item.get("dropbox_path")} for item in cuts],
    }
    if not ids:
        zero = {"state": "value", "value": 0}
        return {
            "pattern_pieces": zero,
            "master_patterns": zero,
            "graded_sizes": zero,
            "approved_pieces": zero,
            "draft_pieces": zero,
            "awaiting_review": zero,
            "cutting_layouts": {"state": "value", "value": layout_count},
            "cut_files": cut_metric,
            "missing_files": zero,
            "outdated_files": zero,
        }
    patterns = list(db.scalars(select(MfgPattern).where(MfgPattern.id.in_(ids))).all())
    pieces = list(db.scalars(select(MfgPatternPiece).where(MfgPatternPiece.pattern_id.in_(ids))).all())
    sizes = list(db.scalars(select(MfgPatternSize).where(MfgPatternSize.pattern_id.in_(ids))).all())
    missing = 0
    outdated = 0
    for pattern in patterns:
        approved = _approved(db, pattern.id)
        working = _working(db, pattern.id)
        current = working or approved
        if current is None:
            missing += 1
            continue
        pins = list(db.scalars(select(MfgPatternRevisionFile).where(MfgPatternRevisionFile.revision_id == current.id)).all())
        if not pins:
            missing += 1
        version_ids = [pin.file_version_id for pin in pins]
        if version_ids:
            outdated += int(
                db.scalar(
                    select(MfgFileReviewFlag.relation_id)
                    .join(MfgFileRelation, MfgFileRelation.id == MfgFileReviewFlag.relation_id)
                    .where(MfgFileRelation.derived_version_id.in_(version_ids), MfgFileReviewFlag.needs_review.is_(True))
                    .limit(1)
                )
                is not None
            )
    return {
        "pattern_pieces": {"state": "value", "value": len(pieces)},
        "master_patterns": {"state": "value", "value": sum(1 for row in patterns if row.pattern_type == "master")},
        "graded_sizes": {"state": "value", "value": len(sizes)},
        "approved_pieces": {"state": "value", "value": sum(1 for row in pieces if row.approval_status == "approved")},
        "draft_pieces": {"state": "value", "value": sum(1 for row in pieces if row.approval_status == "draft")},
        "awaiting_review": {"state": "value", "value": sum(1 for row in patterns if row.status == "in_review") + sum(1 for row in pieces if row.approval_status == "in_review")},
        "cutting_layouts": {"state": "value", "value": layout_count},
        "cut_files": cut_metric,
        "missing_files": {"state": "value", "value": missing},
        "outdated_files": {"state": "value", "value": outdated},
    }


def checklist_evidence(db: Session, product_id) -> dict[str, str]:
    """Pattern checklist progress comes from pattern records, not from a file upload alone."""
    ids = _pattern_ids_for_product(db, product_id)
    evidence: dict[str, str] = {}
    if not ids:
        layouts = list(db.scalars(select(MfgCuttingLayout).where(MfgCuttingLayout.product_id == product_id)).all())
        if layouts:
            evidence["pat_layouts"] = "complete" if any(row.status == "approved" for row in layouts) else "in_progress"
        return evidence
    patterns = list(db.scalars(select(MfgPattern).where(MfgPattern.id.in_(ids))).all())
    evidence["pat_master"] = "in_progress"
    if any(_approved(db, row.id) for row in patterns):
        evidence["pat_master"] = "complete"
        evidence["pat_approval"] = "awaiting_review"
    if any(row.pattern_type == "graded" or db.scalar(select(MfgPatternGrading.id).where(MfgPatternGrading.pattern_id == row.id).limit(1)) for row in patterns):
        evidence["pat_graded"] = "in_progress"
    if any(
        db.scalar(select(MfgPatternGrading.id).where(MfgPatternGrading.pattern_id == row.id, MfgPatternGrading.status == "approved").limit(1))
        for row in patterns
    ):
        evidence["pat_graded"] = "complete"
    export_roles = {"dxf", "svg", "pdf"}
    cutting_roles = {"lightburn", "layout", "nesting"}
    for pattern in patterns:
        revision = _working(db, pattern.id) or _approved(db, pattern.id)
        if revision is None:
            continue
        roles = set(db.scalars(select(MfgPatternRevisionFile.role).where(MfgPatternRevisionFile.revision_id == revision.id)).all())
        if roles & export_roles:
            evidence["pat_exports"] = "in_progress"
        if roles & cutting_roles:
            evidence["pat_cutting"] = "in_progress"
    layouts = list(db.scalars(select(MfgCuttingLayout).where(MfgCuttingLayout.product_id == product_id)).all())
    if layouts:
        evidence["pat_layouts"] = "complete" if any(row.status == "approved" for row in layouts) else "in_progress"
    return evidence


def releases_unchanged(db: Session, product_id) -> int:
    return int(db.scalar(select(MfgProductRelease.id).where(MfgProductRelease.product_id == product_id).limit(1)) is not None)


def sanitize_svg(raw: bytes) -> bytes:
    text = raw.decode("utf-8", errors="replace")
    text = re.sub(r"<script[\s\S]*?</script>", "", text, flags=re.I)
    text = re.sub(r"<foreignObject[\s\S]*?</foreignObject>", "", text, flags=re.I)
    text = re.sub(r"\son\w+\s*=\s*(\"[^\"]*\"|'[^']*')", "", text, flags=re.I)
    text = re.sub(r"(href|xlink:href)\s*=\s*([\"'])\s*javascript:[^\"']*", r"\1=\2", text, flags=re.I)
    if "<svg" not in text.lower():
        raise PatternError("This file is not an SVG preview", 415)
    return text.encode("utf-8")


def dxf_preview(raw: bytes) -> dict:
    text = raw.decode("latin-1", errors="ignore")
    if "SECTION" not in text.upper():
        return {"supported": False, "reason": "This DXF has no readable geometry section"}
    pairs = []
    lines = text.splitlines()
    index = 0
    while index + 1 < len(lines):
        code = lines[index].strip()
        value = lines[index + 1].strip()
        pairs.append((code, value))
        index += 2
    points = []
    entity = ""
    x = None
    for code, value in pairs:
        if code == "0":
            entity = value.upper()
            x = None
        if entity in {"LINE", "LWPOLYLINE", "POLYLINE"} and code == "10":
            x = value
        elif entity in {"LINE", "LWPOLYLINE", "POLYLINE"} and code == "20" and x is not None:
            try:
                points.append([float(x), float(value)])
            except ValueError:
                return {"supported": False, "reason": "DXF coordinates could not be read"}
            x = None
    if not points:
        return {"supported": False, "reason": "No line geometry was found in this DXF"}
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return {
        "supported": True,
        "entities": len(points),
        "bounds": {"min_x": min(xs), "min_y": min(ys), "max_x": max(xs), "max_y": max(ys)},
        "points": points[:200],
    }


def file_bytes(db: Session, version_id) -> tuple[MfgFileVersion, bytes]:
    from pathlib import Path

    from app.config import get_settings

    version = db.get(MfgFileVersion, version_id)
    if version is None:
        raise PatternError("File version not found", 404)
    path = Path(get_settings().mfg_storage_root) / version.storage_key
    if not path.is_file():
        raise PatternError("The stored file is not on this server", 404)
    return version, path.read_bytes()
