"""Manufacturing product API. These routes do not change shop prices, inventory, or publishing."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import bindparam, func, select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.mfg.connections import client_for, roots_for
from app.mfg.deps import require_mfg
from app.mfg.dropbox_api import DropboxApiError
from app.mfg.dropbox_paths import PathRejected
from app.mfg.linking import LinkError
from app.mfg.models import (
    MfgProduct,
    MfgProductAudit,
    MfgProductChangeLog,
    MfgProductCustomer,
    MfgProductOption,
    MfgProductOptionValue,
    MfgProductRetailLink,
    MfgProductRevision,
    MfgProductSizing,
    MfgProductVariant,
    MfgUnit,
    MfgVariantOptionValue,
    MfgVariantRetailLink,
)
from app.mfg.products import (
    FILE_ROLES,
    FULFILLMENT_TYPES,
    MANUFACTURING_STATUSES,
    PLANNED,
    PRODUCT_TYPES,
    ProductError,
    add_option,
    add_option_value,
    apply_folders,
    approve_revision,
    archive_product,
    attach_variant_file,
    browse_product_folder,
    create_category,
    create_optional_folder,
    create_product,
    create_revision,
    create_variant,
    folder_plan,
    link_customer,
    link_product_files,
    link_retail_product,
    link_retail_variant,
    list_categories,
    list_revisions,
    product_files,
    relate_versions,
    retail_catalog,
    revision_pins,
    search_products,
    summary,
    sync_product,
    template_preview,
    update_category,
    update_product,
    update_revision,
    file_dashboard,
    set_file_stage,
    set_file_stages,
    set_file_description,
    set_organization_stage,
    subject_folder,
    unlink_file,
    upload_new_version,
    upload_product_file,
    where_used,
)
from app.mfg.secrets import SecretError
from app.models import User

router = APIRouter(prefix="/mfg/products", tags=["manufacturing-products"])


class CategoryIn(BaseModel):
    code: str
    name: str
    description: str | None = None
    parent_id: UUID | None = None
    template_code: str = "product"
    sort_order: int = 0


class CategoryPatch(BaseModel):
    name: str | None = None
    description: str | None = None
    parent_id: UUID | None = None
    template_code: str | None = None
    sort_order: int | None = None
    status: str | None = None


class ProductIn(BaseModel):
    category_id: UUID
    code: str
    name: str
    description: str | None = None
    specifications: dict | None = None
    product_type: str
    fulfillment_type: str
    unit_id: int | None = None
    manufacturing_status: str = "development"
    notes: str | None = None


class ProductPatch(BaseModel):
    category_id: UUID | None = None
    name: str | None = None
    description: str | None = None
    specifications: dict | None = None
    product_type: str | None = None
    fulfillment_type: str | None = None
    unit_id: int | None = None
    status: str | None = None
    manufacturing_status: str | None = None
    notes: str | None = None
    enabled_subjects: list[str] | None = None


class OptionIn(BaseModel):
    code: str
    name: str


class ValueIn(BaseModel):
    code: str
    label: str


class VariantIn(BaseModel):
    sku: str
    description: str | None = None
    option_value_ids: list[UUID] = Field(default_factory=list)


class FolderIn(BaseModel):
    mode: str
    path: str | None = None


class OptionalFolderIn(BaseModel):
    path: str


class FileLinkIn(BaseModel):
    paths: list[str]
    role: str = "other"
    organization_stage: str | None = None


class StageIn(BaseModel):
    stage: str
    notes: str | None = None


class FileStageIn(BaseModel):
    stage: str
    scope: str = "product"
    notes: str | None = None


class FileStageItem(BaseModel):
    link_id: UUID
    scope: str = "product"


class BulkStageIn(BaseModel):
    items: list[FileStageItem] = Field(default_factory=list)
    stage: str
    notes: str | None = None


class VariantFileIn(BaseModel):
    file_id: UUID
    role: str


class RelationIn(BaseModel):
    source_version_id: UUID
    derived_version_id: UUID


class RevisionIn(BaseModel):
    description: str | None = None
    change_notes: str | None = None


class RevisionPatch(BaseModel):
    description: str | None = None
    change_notes: str | None = None
    status: str | None = None


class RetailIn(BaseModel):
    retail_product_id: int


class RetailVariantIn(BaseModel):
    retail_variant_id: int


class CustomerIn(BaseModel):
    customer_id: UUID
    notes: str | None = None


def _http(exc: Exception) -> HTTPException:
    status_code = getattr(exc, "status_code", 400)
    return HTTPException(status_code=status_code, detail=str(exc)[:300])


def _client(db: Session):
    try:
        return client_for(db, "manufacturing"), roots_for(db)
    except SecretError as exc:
        raise HTTPException(status_code=409, detail="Dropbox is not connected") from exc


def _variant_out(db: Session, row: MfgProductVariant) -> dict:
    selections = db.scalars(select(MfgVariantOptionValue).where(MfgVariantOptionValue.variant_id == row.id)).all()
    values = []
    for item in selections:
        value = db.get(MfgProductOptionValue, item.option_value_id)
        option = db.get(MfgProductOption, item.option_id)
        if value is not None and option is not None:
            values.append({"option": option.name, "option_code": option.code, "value": value.label, "value_id": value.id})
    retail = db.scalars(select(MfgVariantRetailLink).where(MfgVariantRetailLink.variant_id == row.id)).all()
    return {
        "id": row.id,
        "sku": row.sku,
        "description": row.description,
        "active": row.active,
        "options": values,
        "dropbox_id": row.dropbox_id,
        "dropbox_path": row.dropbox_path,
        "retail_variant_ids": [item.retail_variant_id for item in retail],
    }


def _active_identities(db: Session, product_ids: list[UUID]) -> dict:
    if not product_ids:
        return {}
    rows = db.execute(
        text(
            """
            SELECT product_id, permanent_id
            FROM mfg_registry_products
            WHERE retired_at IS NULL AND product_id IN :ids
            """
        ).bindparams(bindparam("ids", expanding=True)),
        {"ids": product_ids},
    ).all()
    return {row.product_id: row.permanent_id for row in rows}


_MISSING_IDENTITY = object()


def _product_out(db: Session, row, *, detail: bool = False, permanent_id: str | None | object = _MISSING_IDENTITY) -> dict:
    if permanent_id is _MISSING_IDENTITY:
        permanent_id = _active_identities(db, [row.id]).get(row.id)
    body = {
        "id": row.id,
        "category_id": row.category_id,
        "code": row.code,
        "name": row.name,
        "description": row.description,
        "specifications": row.specifications,
        "product_type": row.product_type,
        "fulfillment_type": row.fulfillment_type,
        "unit_id": row.unit_id,
        "status": row.status,
        "manufacturing_status": row.manufacturing_status,
        "lifecycle_stage": row.lifecycle_stage,
        "audience_for": row.audience_for,
        "fit": row.apparel_fit,
        "sleeve_construction": row.sleeve_construction,
        "sleeve_length": row.sleeve_length,
        "hem": row.apparel_hem,
        "pocket": row.pocket,
        "collar_options": list(row.collar_options or []),
        "default_collar": row.default_collar,
        "id_category_mismatch": bool(row.id_category_mismatch),
        "organization_stage": row.organization_stage,
        "enabled_subjects": list(row.enabled_subjects or []),
        "notes": row.notes,
        "dropbox_id": row.dropbox_id,
        "dropbox_path": row.dropbox_path,
        "template_version": row.template_version,
        "sync_status": row.sync_status,
        "sync_error": row.sync_error,
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
        "published_to_store": False,
        "permanent_id": permanent_id,
    }
    if detail:
        reg = db.execute(
            text(
                "SELECT permanent_id, intake_id, classification FROM mfg_registry_products WHERE product_id=:id AND retired_at IS NULL"
            ),
            {"id": row.id},
        ).mappings().one_or_none()
        if reg:
            body["intake_id"] = reg["intake_id"]
            if permanent_id is None:
                body["permanent_id"] = reg["permanent_id"]
            classification = reg["classification"] or {}
            body["registry_category"] = classification.get("category")
            body["registry_product_type"] = classification.get("product_type")
            body["id_status"] = (
                "permanent"
                if reg["permanent_id"]
                else ("provisional" if reg["intake_id"] else "unassigned")
            )
    if detail:
        sizing = db.scalar(select(MfgProductSizing).where(MfgProductSizing.product_id == row.id))
        if sizing:
            body["sizing_preview_path"] = f"/forge/preview/{sizing.permanent_id}"
            body["sizing_preview_status"] = sizing.preview_status
            meta = sizing.sizing_meta or {}
            body["design_theme"] = meta.get("design_theme")
            if sizing.preview_images:
                body["sizing_thumb_asset"] = sizing.preview_images[0].get("asset_key")
    if not detail:
        return body
    options = db.scalars(select(MfgProductOption).where(MfgProductOption.product_id == row.id).order_by(MfgProductOption.sort_order)).all()
    body["options"] = [
        {
            "id": option.id,
            "code": option.code,
            "name": option.name,
            "values": [
                {"id": value.id, "code": value.code, "label": value.label}
                for value in db.scalars(select(MfgProductOptionValue).where(MfgProductOptionValue.option_id == option.id)).all()
            ],
        }
        for option in options
    ]
    variants = db.scalars(select(MfgProductVariant).where(MfgProductVariant.product_id == row.id).order_by(MfgProductVariant.sku)).all()
    body["variants"] = [_variant_out(db, variant) for variant in variants]
    body["revisions"] = [
        {
            "id": revision.id,
            "revision_number": revision.revision_number,
            "description": revision.description,
            "change_notes": revision.change_notes,
            "status": revision.status,
            "snapshot": revision.snapshot,
            "created_at": revision.created_at.isoformat(),
            "approved_at": revision.approved_at.isoformat() if revision.approved_at else None,
            "effective_at": revision.effective_at.isoformat() if revision.effective_at else None,
            "pins": [
                {"file_version_id": pin.file_version_id, "role": pin.role}
                for pin in revision_pins(db, row.id, revision.id)
            ],
        }
        for revision in list_revisions(db, row.id)
    ]
    body["retail_products"] = [
        item.retail_product_id
        for item in db.scalars(select(MfgProductRetailLink).where(MfgProductRetailLink.product_id == row.id)).all()
    ]
    body["customers"] = [
        {"customer_id": item.customer_id, "notes": item.notes}
        for item in db.scalars(select(MfgProductCustomer).where(MfgProductCustomer.product_id == row.id)).all()
    ]
    body["audit"] = [
        {"action": item.action, "detail": item.detail, "at": item.created_at.isoformat()}
        for item in db.scalars(select(MfgProductAudit).where(MfgProductAudit.product_id == row.id).order_by(MfgProductAudit.created_at)).all()
    ]
    body["files"] = product_files(db, row.id)
    body["planned"] = list(PLANNED)
    body["file_roles"] = sorted(FILE_ROLES)
    return body


@router.get("/summary")
def product_summary(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    return summary(db)


@router.get("/meta")
def product_meta(_: User = Depends(require_mfg("mfg.products"))):
    return {
        "product_types": sorted(PRODUCT_TYPES),
        "fulfillment_types": sorted(FULFILLMENT_TYPES),
        "manufacturing_statuses": sorted(MANUFACTURING_STATUSES),
        "file_roles": sorted(FILE_ROLES),
        "planned": list(PLANNED),
    }


@router.get("/units")
def product_units(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    rows = db.scalars(select(MfgUnit).order_by(MfgUnit.code)).all()
    return [{"id": row.id, "code": row.code, "name": row.name} for row in rows]


@router.get("/template")
def product_template(category_id: UUID | None = None, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        return template_preview(db, category_id)
    except ProductError as exc:
        raise _http(exc) from exc


@router.get("/retail")
def product_retail(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    return retail_catalog(db)


@router.get("/where-used")
def product_where_used(file_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    return where_used(db, file_id)


@router.get("/categories")
def get_categories(include_archived: bool = False, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    return [
        {
            "id": row.id,
            "parent_id": row.parent_id,
            "code": row.code,
            "name": row.name,
            "description": row.description,
            "template_code": row.template_code,
            "sort_order": row.sort_order,
            "status": row.status,
        }
        for row in list_categories(db, include_archived)
    ]


@router.post("/categories", status_code=201)
def post_category(body: CategoryIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = create_category(db, body.model_dump())
    except ProductError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "code": row.code, "name": row.name, "template_code": row.template_code, "sort_order": row.sort_order}


@router.patch("/categories/{category_id}")
def patch_category(category_id: UUID, body: CategoryPatch, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = update_category(db, category_id, body.model_dump(exclude_unset=True))
    except ProductError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "name": row.name, "sort_order": row.sort_order, "status": row.status, "template_code": row.template_code}


@router.get("")
def get_products(
    q: str = "",
    category_id: str = "",
    status: str = "",
    manufacturing_status: str = "",
    include_archived: bool = False,
    db: Session = Depends(get_db),
    _: User = Depends(require_mfg("mfg.products")),
):
    try:
        rows = search_products(db, q, category_id, status, manufacturing_status, include_archived)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Unknown category") from exc
    ids = [row.id for row in rows]
    counts = {}
    if ids:
        counts = dict(
            db.execute(
                select(MfgProductVariant.product_id, func.count())
                .where(MfgProductVariant.product_id.in_(ids))
                .group_by(MfgProductVariant.product_id)
            ).all()
        )
    identities = _active_identities(db, ids)
    listed = []
    for row in rows:
        body = _product_out(db, row, permanent_id=identities.get(row.id))
        body["variant_count"] = int(counts.get(row.id, 0))
        listed.append(body)
    return listed


@router.post("", status_code=201)
def post_product(body: ProductIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    try:
        row = create_product(db, body.model_dump(), user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return _product_out(db, row, detail=True)


class TemplateIn(BaseModel):
    code: str
    name: str
    scope: str = "global"
    category_id: UUID | None = None
    sections: list[dict] = Field(default_factory=list)


class RequirementIn(BaseModel):
    item_code: str
    title: str
    section_code: str = "custom"
    section_name: str = "Product-specific"
    required: bool = True
    needs_approval: bool = False
    milestone: str | None = None
    variant_id: UUID | None = None


class RequirementPatch(BaseModel):
    status: str | None = None
    notes: str | None = None
    blocker: str | None = None
    due_at: str | None = None
    responsible_user_id: UUID | None = None


class FileIdIn(BaseModel):
    file_id: UUID
    role: str | None = None


class LifecycleIn(BaseModel):
    stage: str
    notes: str | None = None


class ForgeOwnerEditIn(BaseModel):
    name: str | None = None
    description: str | None = None
    notes: str | None = None
    audience_for: str | None = None
    fit: str | None = None
    sleeve_construction: str | None = None
    sleeve_length: str | None = None
    hem: str | None = None
    pocket: str | None = None
    collar_options: list[str] | None = None
    default_collar: str | None = None
    registry_category: str | None = None
    registry_product_type: str | None = None
    lifecycle_stage: str | None = None
    physical_sample_validated: bool = False
    reason: str = Field(min_length=3)


class ReleaseIn(BaseModel):
    notes: str | None = None


class TaskIn(BaseModel):
    title: str
    description: str | None = None
    priority: str = "normal"
    requirement_id: UUID | None = None
    assigned_user_id: UUID | None = None
    depends_on_task_id: UUID | None = None


class TaskPatch(BaseModel):
    status: str | None = None
    blocker: str | None = None
    assigned_user_id: UUID | None = None
    priority: str | None = None
    completion_notes: str | None = None


@router.get("/dashboard")
def get_dashboard(
    q: str = "",
    category_id: str = "",
    lifecycle: str = "",
    status: str = "",
    manufacturing_ready: str = "",
    store_ready: str = "",
    blocked: str = "",
    missing: str = "",
    assigned_user_id: str = "",
    min_progress: str = "",
    max_progress: str = "",
    sort: str = "name",
    include_archived: bool = False,
    organization: str = "",
    db: Session = Depends(get_db),
    _: User = Depends(require_mfg("mfg.products")),
):
    from app.mfg.development import dashboard

    return dashboard(
        db,
        {
            "q": q,
            "category_id": category_id,
            "lifecycle": lifecycle,
            "status": status,
            "manufacturing_ready": manufacturing_ready,
            "store_ready": store_ready,
            "blocked": blocked,
            "missing": missing,
            "assigned_user_id": assigned_user_id,
            "min_progress": min_progress,
            "max_progress": max_progress,
            "sort": sort,
            "include_archived": include_archived,
            "organization": organization,
        },
    )


class AssignmentIn(BaseModel):
    product_ids: list[UUID] = Field(default_factory=list)
    processes: list[str] = Field(default_factory=list)


@router.get("/checklist-assignments")
def get_assignments(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    from app.mfg.development import assignment_preview

    return {"assignments": assignment_preview(db)}


@router.post("/checklist-assignments")
def post_assignments(body: AssignmentIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    from app.mfg.development import apply_process_assignment

    if not body.product_ids:
        raise HTTPException(status_code=400, detail="Choose at least one product")
    try:
        return apply_process_assignment(db, body.product_ids, user.id, body.processes or None)
    except ProductError as exc:
        raise _http(exc) from exc


@router.get("/folders/plan")
def get_folder_plan(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    return {"folders": folder_plan(db)}


@router.get("/checklist-templates")
def get_templates(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    from app.mfg.development import list_templates

    return list_templates(db)


@router.post("/checklist-templates", status_code=201)
def post_template(body: TemplateIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    from app.mfg.development import create_template

    try:
        row = create_template(db, body.model_dump(), user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "code": row.code, "version": row.version, "scope": row.scope}


@router.get("/{product_id}")
def get_product(product_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    row = db.get(MfgProduct, product_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return _product_out(db, row, detail=True)


@router.patch("/{product_id}")
def patch_product(product_id: UUID, body: ProductPatch, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    try:
        row = update_product(db, product_id, body.model_dump(exclude_unset=True), user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return _product_out(db, row, detail=True)


@router.post("/{product_id}/archive")
def post_archive(product_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    try:
        row = archive_product(db, product_id, user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return _product_out(db, row)


@router.post("/{product_id}/options", status_code=201)
def post_option(product_id: UUID, body: OptionIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    try:
        row = add_option(db, product_id, body.code, body.name, user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "code": row.code, "name": row.name}


@router.post("/{product_id}/options/{option_id}/values", status_code=201)
def post_value(
    product_id: UUID,
    option_id: UUID,
    body: ValueIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.products")),
):
    try:
        row = add_option_value(db, product_id, option_id, body.code, body.label, user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "code": row.code, "label": row.label}


@router.post("/{product_id}/variants", status_code=201)
def post_variant(product_id: UUID, body: VariantIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    try:
        row = create_variant(db, product_id, body.sku, body.description, body.option_value_ids, user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return _variant_out(db, row)


@router.post("/{product_id}/folders")
def post_folders(product_id: UUID, body: FolderIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    client, roots = _client(db)
    try:
        return apply_folders(db, client, roots, product_id, body.mode, body.path, user.id)
    except (ProductError, DropboxApiError, PathRejected, SecretError) as exc:
        raise _http(exc) from exc


@router.post("/{product_id}/folders/optional")
def post_optional(product_id: UUID, body: OptionalFolderIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    client, roots = _client(db)
    try:
        return create_optional_folder(db, client, roots, product_id, body.path, user.id)
    except (ProductError, DropboxApiError, PathRejected) as exc:
        raise _http(exc) from exc


@router.get("/{product_id}/browse")
def get_browse(product_id: UUID, path: str = "", db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    from app.mfg.products import _product

    client, roots = _client(db)
    try:
        return {"entries": browse_product_folder(client, roots, _product(db, product_id), path)}
    except (ProductError, DropboxApiError, PathRejected) as exc:
        raise _http(exc) from exc


@router.post("/{product_id}/sync")
def post_sync(product_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    client, _roots = _client(db)
    try:
        run = sync_product(db, client, product_id, user.id)
    except (ProductError, DropboxApiError, LinkError) as exc:
        raise _http(exc) from exc
    return {"status": run.status, "linked": run.linked, "renamed": run.renamed, "missing": run.missing, "error": run.error}


class DescriptionIn(BaseModel):
    description: str = ""
    scope: str = "product"


@router.patch("/{product_id}/organization-stage")
def patch_organization_stage(
    product_id: UUID, body: StageIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))
):
    try:
        row = set_organization_stage(db, product_id, body.stage, body.notes, user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return _product_out(db, row)


@router.get("/{product_id}/file-dashboard")
def get_file_dashboard(
    product_id: UUID,
    stage: str = "production",
    db: Session = Depends(get_db),
    _: User = Depends(require_mfg("mfg.products")),
):
    try:
        return file_dashboard(db, product_id, stage)
    except ProductError as exc:
        raise _http(exc) from exc


@router.patch("/{product_id}/file-links/{link_id}/stage")
def patch_file_stage(
    product_id: UUID,
    link_id: UUID,
    body: FileStageIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.products")),
):
    try:
        return set_file_stage(db, product_id, link_id, body.scope, body.stage, body.notes, user.id)
    except ProductError as exc:
        raise _http(exc) from exc


@router.post("/{product_id}/file-links/stages")
def post_file_stages(
    product_id: UUID, body: BulkStageIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))
):
    try:
        return set_file_stages(db, product_id, [item.model_dump() for item in body.items], body.stage, body.notes, user.id)
    except ProductError as exc:
        raise _http(exc) from exc


@router.delete("/{product_id}/file-links/{link_id}")
def delete_file_link(
    product_id: UUID,
    link_id: UUID,
    scope: str = "product",
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.products")),
):
    try:
        unlink_file(db, product_id, link_id, scope, user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return {"removed": True}


@router.post("/{product_id}/file-links/{link_id}/versions", status_code=201)
async def post_file_version(
    product_id: UUID,
    link_id: UUID,
    scope: str = Form("product"),
    upload: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.products")),
):
    client, roots = _client(db)
    payload = await upload.read()
    try:
        version = upload_new_version(db, client, roots, product_id, link_id, scope, upload.filename or "upload", payload, user.id)
    except (ProductError, DropboxApiError, PathRejected, LinkError) as exc:
        raise _http(exc) from exc
    return {"id": version.id, "version_number": version.version_number}


@router.patch("/{product_id}/file-links/{link_id}/description")
def patch_file_description(
    product_id: UUID,
    link_id: UUID,
    body: DescriptionIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.products")),
):
    try:
        set_file_description(db, product_id, link_id, body.scope, body.description, user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return {"saved": True}


@router.get("/{product_id}/files")
def get_files(
    product_id: UUID,
    q: str = "",
    variant_id: UUID | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_mfg("mfg.products")),
):
    try:
        return product_files(db, product_id, q, variant_id)
    except ProductError as exc:
        raise _http(exc) from exc


@router.post("/{product_id}/files", status_code=201)
async def post_file(
    product_id: UUID,
    folder: str = Form(...),
    role: str = Form("other"),
    category_id: int | None = Form(None),
    description: str = Form(""),
    organization_stage: str = Form("in_work"),
    upload: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.products")),
):
    client, roots = _client(db)
    payload = await upload.read()
    try:
        file_row = upload_product_file(
            db,
            client,
            roots,
            product_id,
            upload.filename or "upload",
            payload,
            folder,
            category_id,
            description,
            [],
            role,
            user.id,
            organization_stage,
        )
    except (ProductError, DropboxApiError, PathRejected, LinkError) as exc:
        raise _http(exc) from exc
    return {"id": file_row.id, "title": file_row.title}


@router.post("/{product_id}/files/link")
def post_link(product_id: UUID, body: FileLinkIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    client, roots = _client(db)
    try:
        return link_product_files(
            db, client, roots, product_id, body.paths, body.role, user.id, body.organization_stage or "in_work"
        )
    except (ProductError, DropboxApiError, PathRejected, LinkError) as exc:
        raise _http(exc) from exc


@router.post("/{product_id}/variants/{variant_id}/files", status_code=201)
def post_variant_file(
    product_id: UUID,
    variant_id: UUID,
    body: VariantFileIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.products")),
):
    try:
        attach_variant_file(db, product_id, variant_id, body.file_id, body.role, user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return {"linked": True}


@router.post("/{product_id}/file-relations", status_code=201)
def post_relation(product_id: UUID, body: RelationIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    try:
        relate_versions(db, product_id, body.source_version_id, body.derived_version_id, user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return {"related": True}


@router.post("/{product_id}/revisions", status_code=201)
def post_revision(product_id: UUID, body: RevisionIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    try:
        row = create_revision(db, product_id, body.description, body.change_notes, user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "revision_number": row.revision_number, "status": row.status}


@router.patch("/{product_id}/revisions/{revision_id}")
def patch_revision(
    product_id: UUID,
    revision_id: UUID,
    body: RevisionPatch,
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.products")),
):
    try:
        row = update_revision(db, product_id, revision_id, body.model_dump(exclude_unset=True), user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status, "description": row.description, "snapshot": row.snapshot}


@router.post("/{product_id}/revisions/{revision_id}/approve")
def post_approve(
    product_id: UUID,
    revision_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.approve")),
):
    client = None
    try:
        client, _roots = _client(db)
    except HTTPException:
        client = None
    try:
        row = approve_revision(db, client, product_id, revision_id, user.id)
    except (ProductError, LinkError, DropboxApiError) as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status, "revision_number": row.revision_number, "snapshot": row.snapshot}


@router.post("/{product_id}/retail", status_code=201)
def post_retail(product_id: UUID, body: RetailIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    try:
        link_retail_product(db, product_id, body.retail_product_id, user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return {"linked": True}


@router.post("/{product_id}/variants/{variant_id}/retail", status_code=201)
def post_retail_variant(
    product_id: UUID,
    variant_id: UUID,
    body: RetailVariantIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.products")),
):
    try:
        link_retail_variant(db, product_id, variant_id, body.retail_variant_id, user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return {"linked": True}


@router.post("/{product_id}/customers", status_code=201)
def post_customer(product_id: UUID, body: CustomerIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    try:
        link_customer(db, product_id, body.customer_id, body.notes, user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return {"linked": True}


@router.get("/{product_id}/cut-files")
def get_cut_files(product_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    from app.mfg.products import adopt_cut_files

    client = None
    roots: list[str] = []
    try:
        client, roots = _client(db)
    except HTTPException:
        client = None
    try:
        files = adopt_cut_files(db, client, roots, product_id, user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return {"files": files}


@router.get("/{product_id}/development")
def get_development(product_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    from app.mfg.development import development_view
    from app.mfg.products import adopt_cut_files

    try:
        client, roots = _client(db)
        adopt_cut_files(db, client, roots, product_id, user.id)
    except HTTPException:
        pass
    except ProductError:
        pass
    try:
        return development_view(db, product_id)
    except ProductError as exc:
        raise _http(exc) from exc


@router.post("/{product_id}/checklist/apply")
def post_apply_checklist(product_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    from app.mfg.development import apply_template

    row = db.get(MfgProduct, product_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Product not found")
    try:
        added = apply_template(db, row, user.id)
        db.commit()
    except ProductError as exc:
        raise _http(exc) from exc
    return {"added": added}


@router.post("/{product_id}/requirements", status_code=201)
def post_requirement(product_id: UUID, body: RequirementIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    from app.mfg.development import add_requirement

    try:
        row = add_requirement(db, product_id, body.model_dump(), user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "item_code": row.item_code, "status": row.status}


@router.patch("/{product_id}/requirements/{requirement_id}")
def patch_requirement(
    product_id: UUID,
    requirement_id: UUID,
    body: RequirementPatch,
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.products")),
):
    from app.mfg.development import set_requirement_status

    try:
        row = set_requirement_status(db, product_id, requirement_id, body.model_dump(exclude_unset=True), user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status}


@router.post("/{product_id}/requirements/{requirement_id}/approve")
def post_requirement_approval(
    product_id: UUID,
    requirement_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.approve")),
):
    from app.mfg.development import approve_requirement

    try:
        row = approve_requirement(db, product_id, requirement_id, user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status}


@router.post("/{product_id}/requirements/{requirement_id}/files", status_code=201)
def post_requirement_file(
    product_id: UUID,
    requirement_id: UUID,
    body: FileIdIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.products")),
):
    from app.mfg.development import link_requirement_file

    try:
        link_requirement_file(db, product_id, requirement_id, body.file_id, user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return {"linked": True}


@router.post("/{product_id}/sections/{section_code}/not-applicable")
def post_section_na(
    product_id: UUID,
    section_code: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.products")),
):
    from app.mfg.development import mark_section_not_applicable

    try:
        count = mark_section_not_applicable(db, product_id, section_code, user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return {"updated": count}


@router.get("/{product_id}/change-log")
def get_change_log(product_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    rows = db.scalars(
        select(MfgProductChangeLog).where(MfgProductChangeLog.product_id == product_id).order_by(MfgProductChangeLog.changed_at.desc()).limit(100)
    ).all()
    return {
        "entries": [
            {
                "id": str(row.id),
                "field": row.field,
                "old_value": row.old_value,
                "new_value": row.new_value,
                "reason": row.reason,
                "changed_by": str(row.changed_by) if row.changed_by else None,
                "changed_at": row.changed_at.isoformat(),
            }
            for row in rows
        ]
    }


@router.patch("/{product_id}/forge-owner-edit")
def forge_owner_edit(
    product_id: UUID,
    body: ForgeOwnerEditIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.products")),
    settings=Depends(get_settings),
):
    from app.mfg.forge_lifecycle import apply_owner_edit, is_forge_owner

    if not is_forge_owner(user, settings):
        raise HTTPException(403, "Owner or site admin only")
    row = db.get(MfgProduct, product_id)
    if row is None:
        raise HTTPException(404, "Product not found")
    try:
        apply_owner_edit(db, row, body.model_dump(exclude_unset=True), user.id, settings)
    except ProductError as exc:
        raise _http(exc) from exc
    return _product_out(db, row, detail=True)


@router.post("/{product_id}/lifecycle")
def post_lifecycle(product_id: UUID, body: LifecycleIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    from app.mfg.development import set_lifecycle

    try:
        row = set_lifecycle(db, product_id, body.stage, body.notes, user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return {"lifecycle_stage": row.lifecycle_stage}


@router.post("/{product_id}/releases/manufacturing")
def post_release(product_id: UUID, body: ReleaseIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.approve"))):
    from app.mfg.development import grant_manufacturing_release

    try:
        row = grant_manufacturing_release(db, product_id, user.id, body.notes)
    except ProductError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "revision_id": row.revision_id}


@router.get("/{product_id}/revisions/{revision_id}/requirements")
def get_revision_requirements(
    product_id: UUID,
    revision_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_mfg("mfg.products")),
):
    from app.mfg.development import revision_checklist

    try:
        return revision_checklist(db, product_id, revision_id)
    except ProductError as exc:
        raise _http(exc) from exc


@router.post("/{product_id}/files/attach", status_code=201)
def post_attach_file(product_id: UUID, body: FileIdIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    from app.mfg.products import attach_product_file

    try:
        attach_product_file(db, product_id, body.file_id, body.role or "other", user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return {"linked": True}


@router.post("/{product_id}/tasks", status_code=201)
def post_task(product_id: UUID, body: TaskIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    from app.mfg.development import create_task

    try:
        row = create_task(db, product_id, body.model_dump(), user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status}


@router.patch("/{product_id}/tasks/{task_id}")
def patch_task(
    product_id: UUID,
    task_id: UUID,
    body: TaskPatch,
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.products")),
):
    from app.mfg.development import update_task

    try:
        row = update_task(db, product_id, task_id, body.model_dump(exclude_unset=True), user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status}


@router.post("/{product_id}/tasks/{task_id}/files", status_code=201)
def post_task_file(
    product_id: UUID,
    task_id: UUID,
    body: FileIdIn,
    db: Session = Depends(get_db),
    _: User = Depends(require_mfg("mfg.products")),
):
    from app.mfg.development import link_task_file

    try:
        link_task_file(db, product_id, task_id, body.file_id)
    except ProductError as exc:
        raise _http(exc) from exc
    return {"linked": True}


@router.get("/{product_id}/build-directions")
def get_build_directions(product_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.view"))):
    """Per-variant build directions: cut list, steps by section, diagrams (file version ids)."""
    from app.mfg.build_directions import product_build_directions

    return {"instructions": product_build_directions(db, product_id)}
