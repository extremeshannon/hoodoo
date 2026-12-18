"""Build directions for a product: per-variant cut list, steps by section, and diagrams.

Stored on the existing instruction records (mfg_instructions -> revision -> steps), plus
mfg_instruction_cut_items and mfg_instruction_images. Read-only here; the newest revision is shown
(approved first, else the draft). Nothing missing is invented: unwritten steps carry pending=True.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.mfg.equipment_models import (
    MfgInstruction,
    MfgInstructionCutItem,
    MfgInstructionImage,
    MfgInstructionRevision,
    MfgInstructionStep,
)
from app.mfg.models import MfgFileVersion, MfgProductVariant

CUT_ORDER = ["Webbing", "Straps: Bag 1", "Straps: Bag 2", "Vinyl", "Velcro", "Parts", "Miscellaneous"]


def _revision(db: Session, instruction_id) -> MfgInstructionRevision | None:
    rows = list(
        db.scalars(
            select(MfgInstructionRevision)
            .where(MfgInstructionRevision.instruction_id == instruction_id)
            .order_by(MfgInstructionRevision.revision.desc())
        ).all()
    )
    approved = [r for r in rows if r.status == "approved"]
    return approved[0] if approved else (rows[0] if rows else None)


def _variant(db: Session, variant_id) -> dict | None:
    if variant_id is None:
        return None
    v = db.get(MfgProductVariant, variant_id)
    if v is None:
        return None
    return {"id": str(v.id), "sku": v.sku, "description": v.description, "active": v.active}


def product_build_directions(db: Session, product_id: UUID) -> list[dict]:
    out = []
    instructions = db.scalars(
        select(MfgInstruction).where(MfgInstruction.product_id == product_id).order_by(MfgInstruction.code)
    ).all()
    for ins in instructions:
        rev = _revision(db, ins.id)
        steps, cut, images = [], [], []
        if rev is not None:
            steps = list(db.scalars(select(MfgInstructionStep).where(MfgInstructionStep.revision_id == rev.id).order_by(MfgInstructionStep.position)).all())
            cut = list(db.scalars(select(MfgInstructionCutItem).where(MfgInstructionCutItem.revision_id == rev.id).order_by(MfgInstructionCutItem.position)).all())
            images = list(db.scalars(select(MfgInstructionImage).where(MfgInstructionImage.revision_id == rev.id).order_by(MfgInstructionImage.section, MfgInstructionImage.position)).all())
        sections: list[dict] = []
        by_name: dict[str, dict] = {}

        def section(name: str) -> dict:
            key = name or "General"
            if key not in by_name:
                by_name[key] = {"name": key, "steps": [], "images": []}
                sections.append(by_name[key])
            return by_name[key]

        for s in steps:
            section(s.section or "General")["steps"].append(
                {"id": str(s.id), "position": s.position, "group": s.group_label, "depth": s.depth or 0,
                 "text": s.body, "title": s.title, "pending": bool(s.pending)}
            )
        for im in images:
            ver = db.get(MfgFileVersion, im.file_version_id)
            section(im.section)["images"].append(
                {"id": str(im.id), "version_id": str(im.file_version_id), "caption": im.caption,
                 "filename": None if ver is None else ver.original_filename,
                 "mime_type": None if ver is None else ver.mime_type}
            )
        groups: dict[str, list] = {}
        per_set = ins.units_per_set or None
        for c in cut:
            set_qty = None
            if per_set and c.quantity and c.quantity.strip().isdigit():
                set_qty = str(int(c.quantity) * (1 if c.applies_to else per_set))
            groups.setdefault(c.category, []).append(
                {"quantity": c.quantity, "size": c.size, "description": c.description, "note": c.note, "pending": bool(c.pending),
                 "applies_to": c.applies_to, "set_quantity": set_qty}
            )
        cut_list = [{"category": k, "items": groups[k]} for k in sorted(groups, key=lambda k: (CUT_ORDER.index(k) if k in CUT_ORDER else 99, k))]
        pending = sum(1 for s in steps if s.pending) + sum(1 for c in cut if c.pending)
        out.append({
            "id": str(ins.id),
            "code": ins.code,
            "name": ins.name,
            "kind": ins.kind,
            "notes": ins.notes,
            "units_per_set": per_set,
            "variant": _variant(db, ins.variant_id),
            "revision": None if rev is None else {"id": str(rev.id), "number": rev.revision, "status": rev.status},
            "cut_list": cut_list,
            "sections": sections,
            "pending_count": pending,
        })
    return out
