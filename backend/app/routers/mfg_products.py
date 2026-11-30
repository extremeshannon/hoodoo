"""Manufacturing product API. These routes do not change shop prices, inventory, or publishing."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.mfg.connections import client_for, roots_for
from app.mfg.deps import require_mfg
from app.mfg.dropbox_api import DropboxApiError
from app.mfg.dropbox_paths import PathRejected
from app.mfg.linking import LinkError
from app.mfg.models import (
    MfgProduct,
    MfgProductAudit,
    MfgProductCustomer,
    MfgProductOption,
    MfgProductOptionValue,
    MfgProductRetailLink,
    MfgProductRevision,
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


def _product_out(db: Session, row, *, detail: bool = False) -> dict:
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
        "notes": row.notes,
        "dropbox_id": row.dropbox_id,
        "dropbox_path": row.dropbox_path,
        "template_version": row.template_version,
        "sync_status": row.sync_status,
        "sync_error": row.sync_error,
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
        "published_to_store": False,
    }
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
    return [_product_out(db, row) for row in rows]


@router.post("", status_code=201)
def post_product(body: ProductIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    try:
        row = create_product(db, body.model_dump(), user.id)
    except ProductError as exc:
        raise _http(exc) from exc
    return _product_out(db, row, detail=True)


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
    upload: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.products")),
):
    client, roots = _client(db)
    payload = await upload.read()
    try:
        file_row = upload_product_file(
            db, client, roots, product_id, upload.filename or "upload", payload, folder, category_id, description, [], role, user.id
        )
    except (ProductError, DropboxApiError, PathRejected, LinkError) as exc:
        raise _http(exc) from exc
    return {"id": file_row.id, "title": file_row.title}


@router.post("/{product_id}/files/link")
def post_link(product_id: UUID, body: FileLinkIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    client, roots = _client(db)
    try:
        return link_product_files(db, client, roots, product_id, body.paths, body.role, user.id)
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
