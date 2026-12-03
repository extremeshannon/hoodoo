"""Product development checklist, lifecycle, and readiness.

Completion comes from requirement rows. Modules that do not exist yet are reported
as not implemented. Nothing here publishes a shop listing or calculates a cost.
"""

from __future__ import annotations

from datetime import datetime, timezone

import sqlalchemy as sa
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.mfg.models import (
    MfgChecklistItem,
    MfgChecklistSection,
    MfgChecklistTemplate,
    MfgFile,
    MfgFileVersion,
    MfgRevisionFile,
    MfgProduct,
    MfgProductCategory,
    MfgProductFile,
    MfgProductLifecycleEvent,
    MfgProductOption,
    MfgProductRelease,
    MfgProductRequirement,
    MfgProductRetailLink,
    MfgProductRevision,
    MfgProductTask,
    MfgProductVariant,
    MfgRequirementAudit,
    MfgRequirementFile,
    MfgRevisionRequirement,
    MfgTaskFile,
    MfgVariantFile,
    MfgVariantRetailLink,
)
from app.mfg.products import SUBJECTS, ProductError, _audit, _latest_revision, _open_draft, _product
from app.models import Product

LIFECYCLE_STAGES = (
    "concept",
    "design",
    "prototyping",
    "testing",
    "pre_production",
    "approved_for_production",
    "ready_for_sale",
    "active_production",
    "discontinued",
)
LIFECYCLE_LABELS = {
    "concept": "Concept",
    "design": "Design and Development",
    "prototyping": "Prototyping",
    "testing": "Testing and Validation",
    "pre_production": "Pre-production",
    "approved_for_production": "Approved for Production",
    "ready_for_sale": "Ready for Sale",
    "active_production": "Active Production",
    "discontinued": "Discontinued",
}
REQUIREMENT_STATUSES = {
    "not_started",
    "in_progress",
    "awaiting_review",
    "complete",
    "approved",
    "blocked",
    "not_applicable",
}
PRODUCTION_MILESTONES = ("design", "pattern", "material", "prototype", "manufacturing")
MILESTONE_LABELS = {
    "design": "Design readiness",
    "pattern": "Pattern readiness",
    "material": "Material readiness",
    "prototype": "Prototype readiness",
    "manufacturing": "Manufacturing readiness",
    "costing": "Costing readiness",
    "packaging": "Packaging readiness",
    "store": "Online store readiness",
}
PRESERVED_STATUSES = {"complete", "approved", "not_applicable", "blocked", "in_progress", "awaiting_review"}

# code, name, milestone, sort, items: code, title, required, needs_approval, auto_key, dependency
DEFAULT_SECTIONS = [
    ("specifications", "Product specifications", "design", 10, [
        ("spec_description", "Product description", True, False, "description", None),
        ("spec_technical", "Technical specifications", True, False, "specifications", None),
        ("spec_dimensions", "Dimensions", True, False, "dimensions", None),
        ("spec_size_chart", "Size chart", True, False, "size_chart", None),
        ("spec_options", "Product options", True, False, "options", None),
    ]),
    ("clo3d", "CLO3D and design", "design", 20, [
        ("clo_master", "Master design project", True, False, "clo3d", None),
        ("clo_materials", "Materials and textures", True, False, None, None),
        ("clo_export", "3D model export", True, False, None, None),
        ("clo_approval", "Design approval", True, True, "clo3d", "clo_master"),
    ]),
    ("patterns", "Patterns and cutting", "pattern", 30, [
        ("pat_master", "Master patterns", True, False, "pattern", None),
        ("pat_graded", "Graded patterns", True, False, None, None),
        ("pat_exports", "Pattern exports", True, False, None, None),
        ("pat_cutting", "Cutting files", True, False, "cutting", None),
        ("pat_layouts", "Cutting layouts", True, False, None, None),
        ("pat_test_cut", "Test cut completed", True, False, None, None),
        ("pat_approval", "Pattern approval", True, True, None, "pat_master"),
    ]),
    ("materials", "Materials and components", "material", 40, [
        ("mat_fabric", "Fabric specifications", True, False, "material", None),
        ("mat_thread", "Thread specifications", True, False, None, None),
        ("mat_hardware", "Hardware specifications", True, False, None, None),
        ("mat_suppliers", "Suppliers assigned", True, False, None, None),
        ("mat_availability", "Material availability", True, False, None, "mat_fabric"),
    ]),
    ("artwork", "Artwork and decoration", "design", 50, [
        ("art_artwork", "Artwork", True, False, "artwork", None),
        ("art_embroidery", "Embroidery designs", True, False, "embroidery", None),
        ("art_thread_sequence", "Thread color sequence", True, False, None, "art_embroidery"),
        ("art_screen", "Screen-printing files", True, False, "screen", None),
        ("art_dyesub", "Dye-sublimation files", True, False, "dyesub", None),
        ("art_placement", "Placement specifications", True, False, None, None),
        ("art_samples", "Test samples", True, False, None, None),
        ("art_approval", "Artwork approval", True, True, None, "art_artwork"),
    ]),
    ("instructions", "Manufacturing instructions", "manufacturing", 60, [
        ("ins_cutting", "Cutting instructions", True, False, None, None),
        ("ins_sewing", "Sewing instructions", True, False, None, None),
        ("ins_assembly", "Assembly instructions", True, False, None, None),
        ("ins_decoration", "Decoration instructions", True, False, None, None),
        ("ins_finishing", "Finishing instructions", True, False, None, None),
        ("ins_photos", "Instructional photographs", True, False, "instruction", None),
        ("ins_equipment", "Equipment settings", True, False, "equipment", None),
    ]),
    ("prototype", "Prototype and quality control", "prototype", 70, [
        ("pro_manufactured", "Prototype manufactured", True, False, None, None),
        ("pro_fit", "Fit testing", True, False, None, "pro_manufactured"),
        ("pro_functional", "Functional testing", True, False, None, "pro_manufactured"),
        ("pro_qc", "Quality inspection checklist", True, False, None, None),
        ("pro_approval", "Prototype approval", True, True, None, None),
    ]),
    ("bom", "BOM and costing", "costing", 80, [
        ("bom_list", "Bill of materials", True, False, None, None),
        ("bom_quantities", "Material quantities", True, False, None, "bom_list"),
        ("bom_material_costs", "Material costs", True, False, None, "bom_list"),
        ("bom_labor", "Labor estimate", True, False, None, None),
        ("bom_cost", "Manufacturing cost", True, False, None, "bom_material_costs"),
        ("bom_price", "Selling price", True, False, None, None),
    ]),
    ("packaging", "Packaging", "packaging", 90, [
        ("pkg_spec", "Packaging specifications", True, False, "packaging", None),
        ("pkg_labels", "Product labels", True, False, None, None),
        ("pkg_care", "Care instructions", True, False, None, None),
    ]),
    ("store", "Online store", "store", 100, [
        ("store_photos", "Product photographs", True, False, "photograph", None),
        ("store_description", "Product description", True, False, "description", None),
        ("store_listing", "Product listing", True, False, "retail_link", None),
        ("store_variants", "Variants and pricing", True, False, None, None),
        ("store_configurator", "Configurator assets where applicable", False, False, None, None),
        ("store_shipping", "Shipping information", True, False, None, None),
        ("store_approval", "Publishing approval", True, True, None, None),
    ]),
]


def seed_default_template(connection) -> None:
    found = connection.execute(
        sa.text("SELECT id FROM mfg_checklist_templates WHERE code = 'default' AND version = 1")
    ).first()
    if found:
        return
    template_id = connection.execute(
        sa.text(
            """
            INSERT INTO mfg_checklist_templates (code, name, scope, version, status, published_at)
            VALUES ('default', 'Default product development', 'global', 1, 'published', now())
            RETURNING id
            """
        )
    ).scalar_one()
    for code, name, milestone, sort_order, items in DEFAULT_SECTIONS:
        section_id = connection.execute(
            sa.text(
                """
                INSERT INTO mfg_checklist_sections (template_id, code, name, sort_order, milestone)
                VALUES (:template_id, :code, :name, :sort_order, :milestone)
                RETURNING id
                """
            ),
            {"template_id": template_id, "code": code, "name": name, "sort_order": sort_order, "milestone": milestone},
        ).scalar_one()
        for index, item in enumerate(items, start=1):
            connection.execute(
                sa.text(
                    """
                    INSERT INTO mfg_checklist_items
                      (section_id, code, title, sort_order, required, needs_approval, auto_key, dependency_code)
                    VALUES
                      (:section_id, :code, :title, :sort_order, :required, :needs_approval, :auto_key, :dependency_code)
                    """
                ),
                {
                    "section_id": section_id,
                    "code": item[0],
                    "title": item[1],
                    "sort_order": index,
                    "required": item[2],
                    "needs_approval": item[3],
                    "auto_key": item[4],
                    "dependency_code": item[5],
                },
            )


def ensure_default_template(db: Session) -> None:
    seed_default_template(db.connection())


def _done(row) -> bool:
    if row.needs_approval:
        return row.status == "approved"
    return row.status in {"complete", "approved"}


def _applicable(rows) -> list:
    return [row for row in rows if row.required and row.status != "not_applicable"]


def progress_percent(rows) -> int | None:
    applicable = _applicable(rows)
    if not applicable:
        return None
    done = sum(1 for row in applicable if _done(row))
    return int(round(100 * done / len(applicable)))


# Map template groups and mixed-process items to the file sections shown on the product.
CHECKLIST_SUBJECTS = {
    "specifications": "specification",
    "patterns": "pattern",
    "materials": "material",
    "instructions": "instruction",
    "prototype": "quality",
    "bom": "costing",
    "store": "photograph",
    "custom": "other",
}
ITEM_SUBJECTS = {
    "pat_cutting": "lightburn",
    "pat_test_cut": "lightburn",
    "pat_layouts": "layout",
    "art_embroidery": "embroidery",
    "art_thread_sequence": "embroidery",
    "art_screen": "screen",
    "art_dyesub": "dyesub",
    "ins_equipment": "equipment",
    "store_configurator": "clo3d",
}
SUBJECT_LABELS = {code: name for code, name, _folder in SUBJECTS}


def _checklist_subject(row: MfgProductRequirement) -> str:
    if row.section_code == "custom" and row.variant_id is not None:
        return "variant"
    return ITEM_SUBJECTS.get(row.item_code, CHECKLIST_SUBJECTS.get(row.section_code, row.section_code))


def _enabled_requirements(db: Session, product: MfgProduct) -> list[MfgProductRequirement]:
    subjects = set(product.enabled_subjects or ())
    if "cutting" in subjects:
        subjects.add("lightburn")
    return [row for row in _requirements(db, product.id) if _checklist_subject(row) in subjects]


def _scope(variant_id) -> str:
    return "product" if variant_id is None else str(variant_id)


def _requirements(db: Session, product_id) -> list[MfgProductRequirement]:
    return list(
        db.scalars(
            select(MfgProductRequirement)
            .where(MfgProductRequirement.product_id == product_id)
            .order_by(MfgProductRequirement.sort_order, MfgProductRequirement.title)
        ).all()
    )


def _template_for(db: Session, product: MfgProduct) -> MfgChecklistTemplate | None:
    category_template = db.scalar(
        select(MfgChecklistTemplate)
        .where(
            MfgChecklistTemplate.scope == "category",
            MfgChecklistTemplate.category_id == product.category_id,
            MfgChecklistTemplate.status == "published",
        )
        .order_by(MfgChecklistTemplate.version.desc())
        .limit(1)
    )
    if category_template is not None:
        return category_template
    return db.scalar(
        select(MfgChecklistTemplate)
        .where(
            MfgChecklistTemplate.scope == "global",
            MfgChecklistTemplate.code == "default",
            MfgChecklistTemplate.status == "published",
        )
        .order_by(MfgChecklistTemplate.version.desc())
        .limit(1)
    )


def apply_template(db: Session, product: MfgProduct, actor_id, template: MfgChecklistTemplate | None = None) -> int:
    ensure_default_template(db)
    template = template or _template_for(db, product)
    if template is None:
        raise ProductError("No published checklist template is available", 409)
    sections = list(
        db.scalars(select(MfgChecklistSection).where(MfgChecklistSection.template_id == template.id)).all()
    )
    existing = {(row.scope_key, row.item_code): row for row in _requirements(db, product.id) if row.variant_id is None}
    added = 0
    for section in sections:
        items = db.scalars(select(MfgChecklistItem).where(MfgChecklistItem.section_id == section.id)).all()
        for item in items:
            current = existing.get(("product", item.code))
            if current is not None:
                if current.status == "not_started":
                    current.title = item.title
                    current.required = item.required
                    current.needs_approval = item.needs_approval
                    current.milestone = section.milestone
                continue
            db.add(
                MfgProductRequirement(
                    product_id=product.id,
                    scope_key="product",
                    template_id=template.id,
                    template_item_id=item.id,
                    section_code=section.code,
                    section_name=section.name,
                    item_code=item.code,
                    title=item.title,
                    sort_order=section.sort_order * 100 + item.sort_order,
                    required=item.required,
                    needs_approval=item.needs_approval,
                    auto_key=item.auto_key,
                    dependency_code=item.dependency_code,
                    milestone=section.milestone,
                    source="template",
                )
            )
            added += 1
    db.flush()
    _audit(db, product.id, actor_id, "checklist_applied", {"template": template.code, "version": template.version, "added": added})
    return added


def apply_default_checklist(db: Session, product: MfgProduct, actor_id) -> int:
    if _requirements(db, product.id):
        return 0
    return apply_template(db, product, actor_id)


def _evidence(db: Session, product: MfgProduct) -> set[str]:
    found = set()
    if (product.description or "").strip():
        found.add("description")
    specs = product.specifications or {}
    if isinstance(specs, dict) and specs:
        found.add("specifications")
        if specs.get("dimensions"):
            found.add("dimensions")
        if specs.get("size_chart"):
            found.add("size_chart")
    if db.scalar(select(func.count()).select_from(MfgProductOption).where(MfgProductOption.product_id == product.id)):
        found.add("options")
    roles = set(db.scalars(select(MfgProductFile.role).where(MfgProductFile.product_id == product.id)).all())
    found.update(role for role in roles if role not in {"pattern", "cutting", "material"})
    if db.scalar(select(func.count()).select_from(MfgProductRetailLink).where(MfgProductRetailLink.product_id == product.id)):
        found.add("retail_link")
    return found


# Copied shop text and a retail link are not evidence that manufacturing work is done.
LISTING_KEYS = {"description", "specifications", "dimensions", "size_chart", "options", "retail_link"}


def evaluate_auto(db: Session, product: MfgProduct) -> None:
    evidence = _evidence(db, product)
    rows = [row for row in _enabled_requirements(db, product) if row.variant_id is None]
    by_code = {row.item_code: row for row in rows}
    for _pass in range(2):
        for row in rows:
            if not row.auto_key or row.auto_key in LISTING_KEYS or row.auto_key not in evidence:
                continue
            if row.status not in {"not_started", "in_progress"}:
                continue
            dependency = by_code.get(row.dependency_code)
            if dependency is not None and not (_done(dependency) or dependency.status == "not_applicable"):
                continue
            if row.needs_approval:
                row.status = "awaiting_review"
            else:
                row.status = "complete"
                row.completed_at = datetime.now(timezone.utc)
            row.updated_at = datetime.now(timezone.utc)
    _apply_pattern_checklist(db, product, rows)
    _apply_library_checklist(db, product, rows)


def _apply_pattern_checklist(db: Session, product: MfgProduct, rows) -> None:
    from app.mfg.patterns import checklist_evidence

    evidence = checklist_evidence(db, product.id)
    for row in rows:
        target = evidence.get(row.item_code)
        if not target or row.status not in {"not_started", "in_progress"}:
            continue
        if target == "in_progress":
            row.status = "in_progress"
        elif target == "awaiting_review" and row.needs_approval:
            row.status = "awaiting_review"
        elif target == "complete" and not row.needs_approval:
            row.status = "complete"
            row.completed_at = datetime.now(timezone.utc)
        row.updated_at = datetime.now(timezone.utc)


def _apply_library_checklist(db: Session, product: MfgProduct, rows) -> None:
    from app.mfg.library import checklist_library

    evidence = checklist_library(db, product.id)
    for row in rows:
        target = evidence.get(row.item_code)
        if target == "in_progress" and row.status == "not_started":
            row.status = "in_progress"
            row.updated_at = datetime.now(timezone.utc)


def _cost_metric(db: Session, product: MfgProduct) -> dict:
    from app.mfg.costing_models import MfgCostSnapshot

    snapshot = db.scalar(select(MfgCostSnapshot).where(MfgCostSnapshot.product_id == product.id).order_by(MfgCostSnapshot.calculated_at.desc()))
    if snapshot is None:
        return {"label": "Unit manufacturing cost", "state": "not_configured", "value": None}
    if snapshot.cost_state != "known" or snapshot.unit_cost is None:
        return {"label": "Unit manufacturing cost", "state": "unknown", "value": None, "missing": snapshot.missing}
    return {"label": "Unit manufacturing cost", "state": "value", "value": str(snapshot.unit_cost)}


def _production_order_metric(db: Session, product: MfgProduct) -> dict:
    from app.mfg.work_order_models import MfgWorkOrder

    count = int(db.scalar(select(func.count()).select_from(MfgWorkOrder).where(MfgWorkOrder.product_id == product.id)) or 0)
    if count == 0:
        return {"label": "Production orders", "state": "not_configured", "value": None}
    return {"label": "Production orders", "state": "value", "value": count}


def _listing_metric(db: Session, product: MfgProduct) -> dict:
    from app.mfg.commerce_models import MfgListing, MfgStoreSettings

    listing = db.scalar(select(MfgListing).where(MfgListing.product_id == product.id))
    settings = db.get(MfgStoreSettings, 1)
    public = bool(settings and settings.public_storefront)
    if listing is None:
        return {"label": "Store listing", "state": "not_configured", "value": None, "public_storefront": public}
    return {"label": "Store listing", "state": "value", "value": listing.status, "public_storefront": public}


def _configurator_metric(db: Session, product: MfgProduct) -> dict:
    from app.mfg.configurator import readiness

    row = readiness(db, product.id)
    if row["state"] != "value":
        return {"label": "Configurator", "state": "not_configured", "value": None, "published": False}
    label = row["mode"] + (" · unpublished" if not row["published"] else "")
    return {"label": "Configurator", "state": "value", "value": label, "published": row["published"], "missing_assets": row["missing_assets"]}


def _instruction_metric(db: Session, product: MfgProduct) -> dict:
    from app.mfg.equipment import product_instruction_summary

    summary = product_instruction_summary(db, product.id)
    return {"label": "Assembly steps", "state": "value", "value": summary["operations"]["value"]}


def _library_metric(db: Session, product: MfgProduct, key: str, label: str) -> dict:
    from app.mfg.library import product_library_counts

    counts = product_library_counts(db, product.id)
    value = counts[key]
    if not value:
        return {"label": label, "state": "not_configured", "value": None}
    return {"label": label, "state": "value", "value": value}


def _pattern_piece_metric(db: Session, product: MfgProduct) -> dict:
    from app.mfg.patterns import product_pattern_summary

    summary = product_pattern_summary(db, product.id)
    metric = dict(summary["pattern_pieces"])
    metric["label"] = "Pattern pieces"
    return metric


def _guard_dependency(rows, row, target: str) -> None:
    if target not in {"complete", "approved"} or not row.dependency_code:
        return
    dependency = next((item for item in rows if item.scope_key == row.scope_key and item.item_code == row.dependency_code), None)
    if dependency is not None and not (_done(dependency) or dependency.status == "not_applicable"):
        raise ProductError(f"Complete or approve {dependency.title} first.", 409)


def _touch_revision(db: Session, product: MfgProduct, actor_id, note: str) -> None:
    latest = _latest_revision(db, product.id)
    if latest is not None and latest.status == "approved":
        _open_draft(db, product, actor_id, note)


def set_requirement_status(db: Session, product_id, requirement_id, payload: dict, actor_id) -> MfgProductRequirement:
    product = _product(db, product_id)
    row = db.get(MfgProductRequirement, requirement_id)
    if row is None or row.product_id != product_id:
        raise ProductError("Requirement not found", 404)
    status = payload.get("status")
    if status is not None:
        if status not in REQUIREMENT_STATUSES or status == "approved":
            raise ProductError("Use approval for an approval requirement")
        if status == "complete" and row.needs_approval:
            raise ProductError("This requirement stays open until it is approved", 409)
        if status == "blocked" and not (payload.get("blocker") or row.blocker):
            raise ProductError("A blocked requirement needs a blocker description")
        _guard_dependency(_enabled_requirements(db, product), row, status)
        row.status = status
        if status == "complete":
            row.completed_at = datetime.now(timezone.utc)
            row.completed_by = actor_id
        if status == "not_applicable":
            row.blocker = None
    if "notes" in payload:
        row.notes = payload.get("notes") or None
    if "blocker" in payload:
        row.blocker = payload.get("blocker") or None
    if "due_at" in payload:
        row.due_at = payload.get("due_at")
    if "responsible_user_id" in payload:
        row.responsible_user_id = payload.get("responsible_user_id")
    row.updated_at = datetime.now(timezone.utc)
    db.add(MfgRequirementAudit(requirement_id=row.id, actor_id=actor_id, action="updated", detail={"status": row.status}))
    _touch_revision(db, product, actor_id, "Development requirement changed")
    product.updated_at = datetime.now(timezone.utc)
    db.commit()
    return row


def approve_requirement(db: Session, product_id, requirement_id, actor_id) -> MfgProductRequirement:
    product = _product(db, product_id)
    row = db.get(MfgProductRequirement, requirement_id)
    if row is None or row.product_id != product_id:
        raise ProductError("Requirement not found", 404)
    if not row.needs_approval:
        raise ProductError("This requirement is completed rather than approved", 409)
    if row.status == "not_applicable":
        raise ProductError("A requirement marked not applicable is not approved", 409)
    _guard_dependency(_enabled_requirements(db, product), row, "approved")
    row.status = "approved"
    row.approved_at = datetime.now(timezone.utc)
    row.approved_by = actor_id
    row.completed_at = row.completed_at or row.approved_at
    row.updated_at = row.approved_at
    db.add(MfgRequirementAudit(requirement_id=row.id, actor_id=actor_id, action="approved", detail=None))
    _touch_revision(db, product, actor_id, "Development requirement approved")
    product.updated_at = datetime.now(timezone.utc)
    db.commit()
    return row


def mark_section_not_applicable(db: Session, product_id, section_code: str, actor_id) -> int:
    product = _product(db, product_id)
    rows = [row for row in _enabled_requirements(db, product) if _checklist_subject(row) == section_code]
    if not rows:
        raise ProductError("Section not found", 404)
    for row in rows:
        row.status = "not_applicable"
        row.blocker = None
        row.updated_at = datetime.now(timezone.utc)
        db.add(MfgRequirementAudit(requirement_id=row.id, actor_id=actor_id, action="not_applicable", detail={"section": section_code}))
    _touch_revision(db, product, actor_id, "Development section marked not applicable")
    product.updated_at = datetime.now(timezone.utc)
    db.commit()
    return len(rows)


def add_requirement(db: Session, product_id, payload: dict, actor_id) -> MfgProductRequirement:
    product = _product(db, product_id)
    variant_id = payload.get("variant_id")
    if variant_id is not None:
        variant = db.get(MfgProductVariant, variant_id)
        if variant is None or variant.product_id != product_id:
            raise ProductError("Variant not found", 404)
    code = (payload.get("item_code") or "").strip().lower().replace(" ", "_")
    title = (payload.get("title") or "").strip()
    if len(code) < 2 or not title:
        raise ProductError("A requirement needs a code and a title")
    row = MfgProductRequirement(
        product_id=product_id,
        variant_id=variant_id,
        scope_key=_scope(variant_id),
        section_code=(payload.get("section_code") or "custom").strip(),
        section_name=(payload.get("section_name") or "Product-specific").strip(),
        item_code=code,
        title=title,
        required=bool(payload.get("required", True)),
        needs_approval=bool(payload.get("needs_approval", False)),
        milestone=payload.get("milestone") or None,
        source="variant" if variant_id is not None else "product",
        sort_order=10000,
    )
    db.add(row)
    try:
        db.flush()
    except sa.exc.IntegrityError as exc:
        db.rollback()
        raise ProductError("That requirement already exists", 409) from exc
    db.add(MfgRequirementAudit(requirement_id=row.id, actor_id=actor_id, action="added", detail={"source": row.source}))
    product.updated_at = datetime.now(timezone.utc)
    db.commit()
    return row


def link_requirement_file(db: Session, product_id, requirement_id, file_id, actor_id) -> None:
    row = db.get(MfgProductRequirement, requirement_id)
    if row is None or row.product_id != product_id:
        raise ProductError("Requirement not found", 404)
    if db.get(MfgFile, file_id) is None:
        raise ProductError("File not found", 404)
    db.add(MfgRequirementFile(requirement_id=row.id, file_id=file_id))
    try:
        db.commit()
    except sa.exc.IntegrityError as exc:
        db.rollback()
        raise ProductError("That file is already linked", 409) from exc
    db.add(MfgRequirementAudit(requirement_id=row.id, actor_id=actor_id, action="file_linked", detail={"file_id": str(file_id)}))
    db.commit()


def snapshot_requirements(db: Session, revision: MfgProductRevision) -> None:
    product = _product(db, revision.product_id)
    revision.snapshot = {**(revision.snapshot or {}), "subject_scoped_checklist": True}
    for row in _enabled_requirements(db, product):
        db.add(
            MfgRevisionRequirement(
                revision_id=revision.id,
                scope_key=row.scope_key,
                section_code=row.section_code,
                item_code=row.item_code,
                title=row.title,
                milestone=row.milestone,
                required=row.required,
                needs_approval=row.needs_approval,
                status=row.status,
                blocker=row.blocker,
                approved_at=row.approved_at,
                completed_at=row.completed_at,
            )
        )


def _gate(rows, revision: MfgProductRevision) -> tuple[bool, str]:
    if (revision.snapshot or {}).get("subject_scoped_checklist"):
        for row in _applicable(rows):
            if row.milestone in PRODUCTION_MILESTONES and not _done(row):
                return False, f"Production checklist still needs: {row.title}."
        return True, ""
    for milestone in PRODUCTION_MILESTONES:
        applicable = [row for row in _applicable(rows) if row.milestone == milestone]
        if not applicable:
            return False, MILESTONE_LABELS[milestone] + " is not configured"
        if any(not _done(row) for row in applicable):
            return False, MILESTONE_LABELS[milestone] + " still has open requirements"
    return True, ""


def grant_manufacturing_release(db: Session, product_id, actor_id, notes: str | None) -> MfgProductRelease:
    product = _product(db, product_id)
    revision = _latest_revision(db, product_id)
    if revision is None or revision.status != "approved":
        raise ProductError("Approve the current revision before granting a manufacturing release", 409)
    pinned = list(db.scalars(select(MfgRevisionRequirement).where(MfgRevisionRequirement.revision_id == revision.id)).all())
    if not pinned and not (revision.snapshot or {}).get("subject_scoped_checklist"):
        raise ProductError("This revision has no checklist snapshot", 409)
    allowed, message = _gate(pinned, revision)
    if not allowed:
        raise ProductError(message, 409)
    existing = db.scalar(
        select(MfgProductRelease).where(MfgProductRelease.product_id == product_id, MfgProductRelease.revision_id == revision.id)
    )
    if existing is not None:
        return existing
    unapproved_file = db.scalar(
        select(MfgRevisionFile.id)
        .join(MfgFileVersion, MfgFileVersion.id == MfgRevisionFile.file_version_id)
        .where(MfgRevisionFile.revision_id == revision.id, MfgFileVersion.approved_at.is_(None))
        .limit(1)
    )
    if unapproved_file is not None:
        raise ProductError("Create a new revision with approved file versions before granting a manufacturing release", 409)
    row = MfgProductRelease(
        product_id=product_id,
        revision_id=revision.id,
        approved_by=actor_id,
        approved_at=datetime.now(timezone.utc),
        notes=notes or None,
    )
    db.add(row)
    _audit(db, product.id, actor_id, "manufacturing_released", {"revision_number": revision.revision_number})
    db.commit()
    return row


def set_lifecycle(db: Session, product_id, stage: str, notes: str | None, actor_id) -> MfgProduct:
    product = _product(db, product_id)
    if stage not in LIFECYCLE_STAGES:
        raise ProductError("Unknown lifecycle stage")
    if stage == product.lifecycle_stage:
        return product
    view = _readiness(db, product)
    if stage in {"approved_for_production", "ready_for_sale", "active_production"} and not view["manufacturing_ready"]:
        raise ProductError("Manufacturing release is required before this stage. Completion percentage does not approve it.", 409)
    if stage == "ready_for_sale" and not view["milestones"]["store"]["ready"]:
        raise ProductError("Online store requirements are still open", 409)
    previous = product.lifecycle_stage
    product.lifecycle_stage = stage
    product.updated_at = datetime.now(timezone.utc)
    db.add(MfgProductLifecycleEvent(product_id=product.id, from_stage=previous, to_stage=stage, actor_id=actor_id, notes=notes or None))
    _audit(db, product.id, actor_id, "lifecycle", {"from": previous, "to": stage})
    db.commit()
    return product


def _milestone_state(rows, milestone: str) -> dict:
    applicable = [row for row in _applicable(rows) if row.milestone == milestone]
    if not applicable:
        return {"label": MILESTONE_LABELS[milestone], "state": "not_configured", "ready": False, "remaining": 0}
    remaining = sum(1 for row in applicable if not _done(row))
    return {
        "label": MILESTONE_LABELS[milestone],
        "state": "ready" if remaining == 0 else "incomplete",
        "ready": remaining == 0,
        "remaining": remaining,
    }


def _approved_revision(db: Session, product_id):
    return db.scalar(
        select(MfgProductRevision)
        .where(MfgProductRevision.product_id == product_id, MfgProductRevision.status == "approved")
        .order_by(MfgProductRevision.revision_number.desc())
        .limit(1)
    )


def _manufacturing_ready(db: Session, product_id) -> tuple[bool, MfgProductRevision | None]:
    revision = _approved_revision(db, product_id)
    if revision is None:
        return False, None
    release = db.scalar(
        select(MfgProductRelease).where(MfgProductRelease.product_id == product_id, MfgProductRelease.revision_id == revision.id)
    )
    if release is None:
        return False, revision
    pinned = list(db.scalars(select(MfgRevisionRequirement).where(MfgRevisionRequirement.revision_id == revision.id)).all())
    allowed, _message = _gate(pinned, revision)
    return allowed, revision


def _readiness(db: Session, product: MfgProduct) -> dict:
    rows = _enabled_requirements(db, product)
    milestones = {key: _milestone_state(rows, key) for key in MILESTONE_LABELS}
    ready, revision = _manufacturing_ready(db, product.id)
    milestones["manufacturing"] = {
        "label": MILESTONE_LABELS["manufacturing"],
        "state": "ready" if ready else milestones["manufacturing"]["state"],
        "ready": ready,
        "remaining": 0 if ready else milestones["manufacturing"]["remaining"],
        "explicit_approval": ready,
    }
    return {"milestones": milestones, "manufacturing_ready": ready, "approved_revision": revision}


def _metric_unimplemented(label: str) -> dict:
    return {"label": label, "state": "module_not_implemented", "value": None}


def _metrics(db: Session, product: MfgProduct) -> dict:
    variants = int(db.scalar(select(func.count()).select_from(MfgProductVariant).where(MfgProductVariant.product_id == product.id)) or 0)
    product_files = int(db.scalar(select(func.count()).select_from(MfgProductFile).where(MfgProductFile.product_id == product.id)) or 0)
    variant_files = int(
        db.scalar(
            select(func.count())
            .select_from(MfgVariantFile)
            .join(MfgProductVariant, MfgProductVariant.id == MfgVariantFile.variant_id)
            .where(MfgProductVariant.product_id == product.id)
        )
        or 0
    )
    from app.models import ProductVariant

    prices = []
    variant_prices = []
    shop_inventory = None
    links = list(db.scalars(select(MfgProductRetailLink).where(MfgProductRetailLink.product_id == product.id)).all())
    for link in links:
        retail = db.get(Product, link.retail_product_id)
        if retail is not None and retail.base_price is not None:
            prices.append({"retail_product_id": retail.id, "name": retail.name, "base_price": str(retail.base_price)})
    linked_variants = list(
        db.scalars(
            select(ProductVariant)
            .join(MfgVariantRetailLink, MfgVariantRetailLink.retail_variant_id == ProductVariant.id)
            .join(MfgProductVariant, MfgProductVariant.id == MfgVariantRetailLink.variant_id)
            .where(MfgProductVariant.product_id == product.id)
        ).all()
    )
    if linked_variants:
        variant_prices = [row.price for row in linked_variants if row.price is not None]
        shop_inventory = sum(int(row.inventory or 0) for row in linked_variants)
    if prices:
        retail_price = {"label": "Retail price", "state": "value", "value": prices, "source": "linked shop product"}
    elif variant_prices:
        low, high = min(variant_prices), max(variant_prices)
        shown = str(low) if low == high else f"{low}–{high}"
        retail_price = {"label": "Retail price", "state": "value", "value": shown, "source": "linked shop variants"}
    elif links:
        retail_price = {"label": "Retail price", "state": "not_configured", "value": None}
    else:
        retail_price = {"label": "Retail price", "state": "not_configured", "value": None}
    if shop_inventory is None:
        inventory = {"label": "Available inventory", "state": "not_configured", "value": None}
    else:
        inventory = {"label": "Available inventory", "state": "value", "value": shop_inventory, "source": "linked shop variants"}
    from app.mfg.inventory import product_stock

    manufacturing_inventory = product_stock(db, product.id)
    return {
        "pattern_pieces": _pattern_piece_metric(db, product),
        "assembly_steps": _instruction_metric(db, product),
        "materials": _library_metric(db, product, "materials", "Materials"),
        "thread_colors": _library_metric(db, product, "thread_colors", "Thread colors"),
        "embroidery_designs": {"label": "Embroidery designs", "state": "not_configured", "value": None},
        "estimated_labor": {"label": "Estimated manufacturing labor", "state": "not_configured", "value": None},
        "variants": {"label": "Product variants", "state": "value", "value": variants},
        "linked_files": {"label": "Linked files", "state": "value", "value": product_files + variant_files},
        "manufacturing_cost": _cost_metric(db, product),
        "configurator": _configurator_metric(db, product),
        "retail_price": retail_price,
        "inventory": inventory,
        "manufacturing_inventory": manufacturing_inventory,
        "production_orders": _production_order_metric(db, product),
        "store_listing": _listing_metric(db, product),
    }


def _photograph(db: Session, product_id) -> dict:
    link = db.scalar(
        select(MfgProductFile).where(MfgProductFile.product_id == product_id, MfgProductFile.role == "photograph").limit(1)
    )
    if link is None:
        return {"file_id": None, "version_id": None, "filename": None}
    version = db.scalar(
        select(MfgFileVersion).where(MfgFileVersion.file_id == link.file_id).order_by(MfgFileVersion.version_number.desc()).limit(1)
    )
    return {
        "file_id": link.file_id,
        "version_id": version.id if version else None,
        "filename": version.original_filename if version else None,
    }


def _sections(rows) -> list[dict]:
    order = []
    grouped: dict[str, list] = {}
    for row in rows:
        subject = _checklist_subject(row)
        if subject not in grouped:
            order.append(subject)
            grouped[subject] = []
        grouped[subject].append(row)
    sections = []
    for code in order:
        items = grouped[code]
        applicable = _applicable(items)
        optional = [item for item in items if not item.required and item.status != "not_applicable"]
        sections.append(
            {
                "code": code,
                "name": SUBJECT_LABELS[code],
                "progress": progress_percent(items),
                "remaining": sum(1 for item in applicable if not _done(item)),
                "optional_done": sum(1 for item in optional if _done(item)),
                "optional_total": len(optional),
                "items": [
                    {
                        "id": item.id,
                        "code": item.item_code,
                        "title": item.title,
                        "status": item.status,
                        "required": item.required,
                        "needs_approval": item.needs_approval,
                        "variant_id": item.variant_id,
                        "milestone": item.milestone,
                        "blocker": item.blocker,
                        "notes": item.notes,
                        "dependency_code": item.dependency_code,
                        "responsible_user_id": item.responsible_user_id,
                        "due_at": item.due_at.isoformat() if item.due_at else None,
                        "source": item.source,
                    }
                    for item in items
                ],
            }
        )
    return sections


def _actions(product: MfgProduct, rows, readiness: dict) -> list[str]:
    actions = []
    if not product.dropbox_path:
        actions.append("Link or create the Dropbox folder.")
    blocked = [row for row in rows if row.status == "blocked"]
    if blocked:
        actions.append("Resolve " + str(len(blocked)) + " blocked requirement" + ("" if len(blocked) == 1 else "s") + ".")
    if any(row.status == "awaiting_review" for row in rows):
        actions.append("Review requirements that are awaiting approval.")
    remaining = [row for row in _applicable(rows) if not _done(row)]
    if remaining:
        actions.append("Next requirement: " + remaining[0].title + ".")
    if not readiness["manufacturing_ready"] and not remaining:
        actions.append("Approve the current revision, then grant the manufacturing release.")
    if readiness["manufacturing_ready"] and not readiness["milestones"]["store"]["ready"]:
        actions.append("Manufacturing can be released while the online store requirements stay open.")
    if progress_percent(rows) is None:
        actions.append("Mark the requirements that do not apply, or add the requirements this product uses.")
    return actions[:6]


def development_view(db: Session, product_id) -> dict:
    product = _product(db, product_id)
    apply_default_checklist(db, product, None)
    evaluate_auto(db, product)
    db.commit()
    product = _product(db, product_id)
    rows = _enabled_requirements(db, product)
    readiness = _readiness(db, product)
    applicable = _applicable(rows)
    remaining = [row for row in applicable if not _done(row)]
    blocked = [row for row in rows if row.status == "blocked"]
    category = db.get(MfgProductCategory, product.category_id)
    working = _latest_revision(db, product.id)
    approved = readiness["approved_revision"]
    tasks = list(db.scalars(select(MfgProductTask).where(MfgProductTask.product_id == product.id).order_by(MfgProductTask.created_at)).all())
    events = list(
        db.scalars(
            select(MfgProductLifecycleEvent).where(MfgProductLifecycleEvent.product_id == product.id).order_by(MfgProductLifecycleEvent.created_at)
        ).all()
    )
    optional = [row for row in rows if not row.required and row.status != "not_applicable"]
    releases = list(db.scalars(select(MfgProductRelease).where(MfgProductRelease.product_id == product.id)).all())
    return {
        "id": product.id,
        "code": product.code,
        "name": product.name,
        "category": category.name if category else None,
        "category_id": product.category_id,
        "lifecycle_stage": product.lifecycle_stage,
        "lifecycle_label": LIFECYCLE_LABELS.get(product.lifecycle_stage, product.lifecycle_stage),
        "progress": progress_percent(rows),
        "optional_progress": int(round(100 * sum(1 for row in optional if _done(row)) / len(optional))) if optional else None,
        "remaining": len(remaining),
        "blocked": len(blocked),
        "awaiting_approval": sum(1 for row in rows if row.status == "awaiting_review"),
        "working_revision": working.revision_number if working else None,
        "working_revision_status": working.status if working else None,
        "approved_revision": approved.revision_number if approved else None,
        "manufacturing_ready": readiness["manufacturing_ready"],
        "store_ready": readiness["milestones"]["store"]["ready"],
        "milestones": readiness["milestones"],
        "metrics": _metrics(db, product),
        "pattern_summary": __import__("app.mfg.patterns", fromlist=["product_pattern_summary"]).product_pattern_summary(db, product.id),
        "photograph": _photograph(db, product.id),
        "dropbox_id": product.dropbox_id,
        "dropbox_path": product.dropbox_path,
        "sync_status": product.sync_status,
        "updated_at": product.updated_at.isoformat(),
        "outstanding": [{"id": row.id, "title": row.title, "status": row.status} for row in remaining[:12]],
        "blockers": [{"id": row.id, "title": row.title, "blocker": row.blocker} for row in blocked],
        "actions": _actions(product, rows, readiness),
        "sections": _sections(rows),
        "tasks": [
            {
                "id": task.id,
                "title": task.title,
                "status": task.status,
                "priority": task.priority,
                "blocker": task.blocker,
                "requirement_id": task.requirement_id,
                "assigned_user_id": task.assigned_user_id,
                "due_at": task.due_at.isoformat() if task.due_at else None,
            }
            for task in tasks
        ],
        "lifecycle_events": [
            {
                "from": event.from_stage,
                "to": event.to_stage,
                "notes": event.notes,
                "at": event.created_at.isoformat(),
                "actor_id": event.actor_id,
            }
            for event in events
        ],
        "releases": [
            {"revision_id": item.revision_id, "at": item.approved_at.isoformat(), "notes": item.notes}
            for item in releases
        ],
        "planned_modules": [
            "Pattern pieces",
            "Assembly steps",
            "Materials and thread libraries",
            "Embroidery design records",
            "Labor estimates",
            "Bills of materials and costing",
            "Manufacturing inventory",
            "Invoicing",
        ],
    }


def dashboard(db: Session, filters: dict) -> dict:
    products = list(db.scalars(select(MfgProduct).order_by(MfgProduct.name)).all())
    cards = []
    for product in products:
        rows = _enabled_requirements(db, product)
        readiness = _readiness(db, product)
        applicable = _applicable(rows)
        remaining = [row for row in applicable if not _done(row)]
        blocked = [row for row in rows if row.status == "blocked"]
        tasks = list(db.scalars(select(MfgProductTask).where(MfgProductTask.product_id == product.id)).all())
        category = db.get(MfgProductCategory, product.category_id)
        working = _latest_revision(db, product.id)
        approved = readiness["approved_revision"]
        assigned = {row.responsible_user_id for row in rows if row.responsible_user_id} | {
            task.assigned_user_id for task in tasks if task.assigned_user_id
        }
        cards.append(
            {
                "id": product.id,
                "code": product.code,
                "name": product.name,
                "category_id": product.category_id,
                "category": category.name if category else None,
                "status": product.status,
                "lifecycle_stage": product.lifecycle_stage,
                "lifecycle_label": LIFECYCLE_LABELS.get(product.lifecycle_stage, product.lifecycle_stage),
                "organization_stage": product.organization_stage,
                "file_count": int(
                    db.scalar(select(func.count()).select_from(MfgProductFile).where(MfgProductFile.product_id == product.id)) or 0
                ),
                "progress": progress_percent(rows),
                "working_revision": working.revision_number if working else None,
                "approved_revision": approved.revision_number if approved else None,
                "manufacturing_ready": readiness["manufacturing_ready"],
                "store_ready": readiness["milestones"]["store"]["ready"],
                "outstanding": len(remaining),
                "blocked": len(blocked) + sum(1 for task in tasks if task.status == "blocked"),
                "updated_at": product.updated_at.isoformat(),
                "assigned_user_ids": [str(item) for item in assigned],
                "photograph": _photograph(db, product.id),
                "dropbox_path": product.dropbox_path,
                "checklist_items": len(rows),
            }
        )
    db.commit()
    query = (filters.get("q") or "").strip().lower()
    selected = []
    for card in cards:
        if filters.get("status"):
            if card["status"] != filters["status"]:
                continue
        elif card["status"] == "archived" and not filters.get("include_archived"):
            continue
        if filters.get("category_id") and str(card["category_id"]) != str(filters["category_id"]):
            continue
        if filters.get("lifecycle") and card["lifecycle_stage"] != filters["lifecycle"]:
            continue
        if filters.get("manufacturing_ready") in {"true", "false"}:
            if card["manufacturing_ready"] != (filters["manufacturing_ready"] == "true"):
                continue
        if filters.get("store_ready") in {"true", "false"}:
            if card["store_ready"] != (filters["store_ready"] == "true"):
                continue
        if filters.get("blocked") == "true" and card["blocked"] < 1:
            continue
        if filters.get("missing") == "true" and card["outstanding"] < 1:
            continue
        if filters.get("assigned_user_id") and filters["assigned_user_id"] not in card["assigned_user_ids"]:
            continue
        progress = card["progress"]
        if filters.get("min_progress") not in {None, ""}:
            if progress is None or progress < int(filters["min_progress"]):
                continue
        if filters.get("max_progress") not in {None, ""}:
            if progress is None or progress > int(filters["max_progress"]):
                continue
        if query and query not in card["name"].lower() and query not in card["code"].lower() and query not in (card.get("category") or "").lower():
            continue
        organization = filters.get("organization") or ""
        if organization == "unassigned":
            if card.get("organization_stage"):
                continue
        elif organization in {"production", "in_work", "archive"} and card.get("organization_stage") != organization:
            continue
        selected.append(card)
    sort = filters.get("sort") or "name"
    if sort == "progress":
        selected.sort(key=lambda card: (-1 if card["progress"] is None else card["progress"], card["name"]))
    elif sort == "updated":
        selected.sort(key=lambda card: card["updated_at"], reverse=True)
    elif sort == "outstanding":
        selected.sort(key=lambda card: (-card["outstanding"], card["name"]))
    else:
        selected.sort(key=lambda card: card["name"].lower())
    development_stages = {"concept", "design", "testing", "pre_production"}
    open_cards = [card for card in cards if card["status"] != "archived"]
    counts = {
        "total": len(open_cards),
        "in_development": sum(1 for card in open_cards if card["lifecycle_stage"] in development_stages),
        "prototyping": sum(1 for card in open_cards if card["lifecycle_stage"] == "prototyping"),
        "approved_for_production": sum(1 for card in cards if card["lifecycle_stage"] == "approved_for_production"),
        "ready_for_sale": sum(1 for card in cards if card["lifecycle_stage"] == "ready_for_sale"),
        "blocked": sum(1 for card in open_cards if card["blocked"] > 0),
        "missing_dropbox": sum(1 for card in open_cards if not card.get("dropbox_path")),
        "missing_checklists": sum(1 for card in open_cards if not card.get("checklist_items")),
    }
    stage_counts = {
        "production": sum(1 for card in open_cards if card.get("organization_stage") == "production"),
        "in_work": sum(1 for card in open_cards if card.get("organization_stage") == "in_work"),
        "archive": sum(1 for card in open_cards if card.get("organization_stage") == "archive"),
        "unassigned": sum(1 for card in open_cards if not card.get("organization_stage")),
    }
    organization = filters.get("organization") or ""
    unassigned_products = [] if organization == "unassigned" else [card for card in open_cards if not card.get("organization_stage")]
    return {"counts": counts, "stage_counts": stage_counts, "products": selected, "unassigned_products": unassigned_products}


def create_template(db: Session, payload: dict, actor_id) -> MfgChecklistTemplate:
    code = (payload.get("code") or "").strip().lower()
    name = (payload.get("name") or "").strip()
    scope = payload.get("scope") or "global"
    if scope not in {"global", "category"} or len(code) < 2 or not name:
        raise ProductError("A template needs a code, a name, and a scope")
    category_id = payload.get("category_id")
    if scope == "category" and category_id is None:
        raise ProductError("A category template needs a category")
    version = int(
        db.scalar(select(func.max(MfgChecklistTemplate.version)).where(MfgChecklistTemplate.code == code)) or 0
    ) + 1
    template = MfgChecklistTemplate(
        code=code,
        name=name,
        scope=scope,
        category_id=category_id,
        version=version,
        status="published",
        published_at=datetime.now(timezone.utc),
    )
    db.add(template)
    db.flush()
    for index, section in enumerate(payload.get("sections") or [], start=1):
        section_row = MfgChecklistSection(
            template_id=template.id,
            code=section["code"],
            name=section["name"],
            sort_order=index * 10,
            milestone=section.get("milestone"),
        )
        db.add(section_row)
        db.flush()
        for item_index, item in enumerate(section.get("items") or [], start=1):
            db.add(
                MfgChecklistItem(
                    section_id=section_row.id,
                    code=item["code"],
                    title=item["title"],
                    sort_order=item_index,
                    required=bool(item.get("required", True)),
                    needs_approval=bool(item.get("needs_approval", False)),
                    auto_key=item.get("auto_key"),
                    dependency_code=item.get("dependency_code"),
                )
            )
    db.commit()
    return template


def list_templates(db: Session) -> list[dict]:
    ensure_default_template(db)
    db.commit()
    rows = list(db.scalars(select(MfgChecklistTemplate).order_by(MfgChecklistTemplate.code, MfgChecklistTemplate.version)).all())
    return [
        {
            "id": row.id,
            "code": row.code,
            "name": row.name,
            "scope": row.scope,
            "category_id": row.category_id,
            "version": row.version,
            "status": row.status,
        }
        for row in rows
    ]


def create_task(db: Session, product_id, payload: dict, actor_id) -> MfgProductTask:
    product = _product(db, product_id)
    title = (payload.get("title") or "").strip()
    if not title:
        raise ProductError("A task title is required")
    priority = payload.get("priority") or "normal"
    if priority not in {"low", "normal", "high"}:
        raise ProductError("Unknown task priority")
    requirement_id = payload.get("requirement_id")
    if requirement_id is not None:
        requirement = db.get(MfgProductRequirement, requirement_id)
        if requirement is None or requirement.product_id != product_id:
            raise ProductError("Requirement not found", 404)
    row = MfgProductTask(
        product_id=product_id,
        requirement_id=requirement_id,
        title=title,
        description=payload.get("description") or None,
        priority=priority,
        assigned_user_id=payload.get("assigned_user_id"),
        due_at=payload.get("due_at"),
        depends_on_task_id=payload.get("depends_on_task_id"),
        created_by=actor_id,
    )
    db.add(row)
    product.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return row


def update_task(db: Session, product_id, task_id, payload: dict, actor_id) -> MfgProductTask:
    row = db.get(MfgProductTask, task_id)
    if row is None or row.product_id != product_id:
        raise ProductError("Task not found", 404)
    if payload.get("status") == "done" and row.depends_on_task_id is not None:
        dependency = db.get(MfgProductTask, row.depends_on_task_id)
        if dependency is None or dependency.status != "done":
            raise ProductError("A task dependency is still open", 409)
    if "status" in payload and payload["status"] is not None:
        if payload["status"] not in {"open", "in_progress", "blocked", "done"}:
            raise ProductError("Unknown task status")
        if payload["status"] == "blocked" and not (payload.get("blocker") or row.blocker):
            raise ProductError("A blocked task needs a blocker reason")
        row.status = payload["status"]
        if row.status == "done":
            row.completed_at = datetime.now(timezone.utc)
            row.completion_notes = payload.get("completion_notes") or row.completion_notes
    if "blocker" in payload:
        row.blocker = payload.get("blocker") or None
    if "assigned_user_id" in payload:
        row.assigned_user_id = payload.get("assigned_user_id")
    if "priority" in payload and payload["priority"]:
        row.priority = payload["priority"]
    row.updated_at = datetime.now(timezone.utc)
    _audit(db, product_id, actor_id, "task_updated", {"task_id": str(row.id), "status": row.status})
    db.commit()
    return row


def link_task_file(db: Session, product_id, task_id, file_id) -> None:
    row = db.get(MfgProductTask, task_id)
    if row is None or row.product_id != product_id:
        raise ProductError("Task not found", 404)
    if db.get(MfgFile, file_id) is None:
        raise ProductError("File not found", 404)
    db.add(MfgTaskFile(task_id=row.id, file_id=file_id))
    try:
        db.commit()
    except sa.exc.IntegrityError as exc:
        db.rollback()
        raise ProductError("That file is already linked", 409) from exc


def revision_checklist(db: Session, product_id, revision_id) -> list[dict]:
    revision = db.get(MfgProductRevision, revision_id)
    if revision is None or revision.product_id != product_id:
        raise ProductError("Revision not found", 404)
    rows = list(db.scalars(select(MfgRevisionRequirement).where(MfgRevisionRequirement.revision_id == revision_id)).all())
    return [
        {"item_code": row.item_code, "title": row.title, "status": row.status, "required": row.required, "scope_key": row.scope_key}
        for row in rows
    ]


CORE_ITEMS = {
    "spec_description", "spec_technical", "spec_dimensions", "spec_size_chart", "spec_options",
    "pat_master", "pat_graded", "pat_exports", "pat_cutting", "pat_layouts", "pat_test_cut", "pat_approval",
    "mat_fabric", "mat_thread", "mat_hardware", "mat_suppliers", "mat_availability",
    "ins_cutting", "ins_sewing", "ins_assembly", "ins_decoration", "ins_finishing", "ins_photos", "ins_equipment",
    "pro_manufactured", "pro_fit", "pro_functional", "pro_qc", "pro_approval",
    "bom_list", "bom_quantities", "bom_material_costs", "bom_labor", "bom_cost", "bom_price",
    "pkg_spec", "pkg_labels", "pkg_care",
    "store_photos", "store_description", "store_listing", "store_variants", "store_configurator", "store_shipping", "store_approval",
}
PROCESS_ITEMS = {
    "cut_and_sew": CORE_ITEMS,
    "dog": CORE_ITEMS,
    "skydiving": CORE_ITEMS | {"clo_master", "clo_materials", "clo_export", "clo_approval", "art_artwork", "art_dyesub", "art_placement", "art_samples", "art_approval"},
    "embroidered": CORE_ITEMS | {"art_artwork", "art_embroidery", "art_thread_sequence", "art_placement", "art_samples", "art_approval"},
    "screen_print": CORE_ITEMS | {"art_artwork", "art_screen", "art_placement", "art_samples", "art_approval"},
    "dye_sublimation": CORE_ITEMS | {"art_artwork", "art_dyesub", "art_placement", "art_samples", "art_approval"},
    "purchased": {"spec_description", "spec_technical", "pkg_spec", "pkg_labels", "store_photos", "store_description", "store_listing", "store_shipping", "store_approval"},
    "general": CORE_ITEMS,
}
PROCESS_LABELS = {
    "cut_and_sew": "Cut-and-sew manufactured products",
    "dog": "Dog products",
    "skydiving": "Skydiving suits",
    "embroidered": "Embroidered apparel",
    "screen_print": "Screen-printed apparel",
    "dye_sublimation": "Dye-sublimated apparel",
    "purchased": "Purchased merchandise",
    "general": "General manufactured products",
}
PROCESS_PROPOSALS = {
    "UPC-CFG": ["cut_and_sew", "dog"],
    "TEE-PRM": ["screen_print"],
    "TEE-HVY": ["screen_print"],
    "TEE-PERF": ["dye_sublimation"],
    "JRSY-SUB": ["dye_sublimation"],
    "JRSY-MSH": ["screen_print"],
    "LAY-HOOD": ["embroidered", "screen_print"],
    "LAY-BNIE": ["embroidered"],
    "JS-FF": ["cut_and_sew", "skydiving", "dye_sublimation"],
    "JS-RW": ["cut_and_sew", "skydiving", "dye_sublimation"],
    "JS-FFJ": ["cut_and_sew", "skydiving", "dye_sublimation"],
    "JS-PNT": ["cut_and_sew", "skydiving"],
    "JS-CAM": ["cut_and_sew", "skydiving"],
    "JS-JMP": ["cut_and_sew", "skydiving", "dye_sublimation"],
}


def _proposal_for(code: str) -> list[str]:
    return list(PROCESS_PROPOSALS.get(code, ["general"]))


def _kept_items(processes: list[str]) -> set[str]:
    kept: set[str] = set()
    for name in processes:
        if name not in PROCESS_ITEMS:
            raise ProductError("Unknown manufacturing process")
        kept.update(PROCESS_ITEMS[name])
    return kept


def assignment_preview(db: Session) -> list[dict]:
    products = list(db.scalars(select(MfgProduct).where(MfgProduct.status != "archived").order_by(MfgProduct.name)).all())
    preview = []
    for product in products:
        processes = _proposal_for(product.code)
        kept = _kept_items(processes)
        rows = [row for row in _requirements(db, product.id) if row.variant_id is None]
        waive = [row.item_code for row in rows if row.item_code not in kept and row.status == "not_started"]
        category = db.get(MfgProductCategory, product.category_id)
        preview.append(
            {
                "id": product.id,
                "code": product.code,
                "name": product.name,
                "category": category.name if category else None,
                "processes": processes,
                "process_labels": [PROCESS_LABELS[name] for name in processes],
                "would_waive": sorted(waive),
                "applied": False,
            }
        )
    return preview


def apply_process_assignment(db: Session, product_ids: list, actor_id, processes: list[str] | None = None) -> dict:
    """Waive requirements the selected processes do not use. Nothing is marked complete."""
    updated = 0
    for product_id in product_ids:
        product = _product(db, product_id)
        chosen = processes or _proposal_for(product.code)
        kept = _kept_items(chosen)
        for row in _requirements(db, product.id):
            if row.item_code in kept or row.status != "not_started":
                continue
            row.status = "not_applicable"
            row.updated_at = datetime.now(timezone.utc)
            db.add(MfgRequirementAudit(requirement_id=row.id, actor_id=actor_id, action="not_applicable", detail={"processes": chosen}))
            updated += 1
        _audit(db, product.id, actor_id, "processes_assigned", {"processes": chosen})
    db.commit()
    return {"products": len(product_ids), "waived": updated}
