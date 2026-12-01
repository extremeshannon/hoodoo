"""Branding customer API. Shop customers never receive these routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.mfg.branding import (
    address_text,
    BrandingError,
    _load,
    add_association,
    apply_folders,
    archive_customer,
    attach_design_file,
    create_customer,
    create_design,
    customer_files,
    link_existing_files,
    search_customers,
    suggest_category_code,
    sync_customer,
    template_preview,
    update_customer,
    upload_customer_file,
)
from app.mfg.connections import client_for, roots_for
from app.mfg.deps import require_mfg
from app.mfg.dropbox_api import DropboxApiError
from app.mfg.dropbox_paths import PathRejected
from app.mfg.linking import LinkError
from app.mfg.models import MfgBrandingAssociation, MfgBrandingAudit, MfgBrandingCustomer, MfgBrandingDesign, MfgBrandingDesignFile
from app.mfg.secrets import SecretError
from app.models import User

router = APIRouter(prefix="/mfg/branding", tags=["manufacturing-branding"])


class ContactIn(BaseModel):
    name: str = Field(max_length=200)
    email: str | None = None
    phone: str | None = None
    role_label: str | None = None
    is_primary: bool = False


class AddressIn(BaseModel):
    kind: str
    line1: str = Field(max_length=200)
    line2: str | None = None
    city: str | None = None
    region: str | None = None
    postal_code: str | None = None
    country: str | None = None


class CustomerIn(BaseModel):
    code: str
    display_name: str
    legal_name: str | None = None
    customer_type: str
    website: str | None = None
    notes: str | None = None
    address: str | None = None
    web_access: bool = False
    user_id: UUID | None = None
    contacts: list[ContactIn] = []
    addresses: list[AddressIn] = []


class CustomerPatch(BaseModel):
    display_name: str | None = None
    legal_name: str | None = None
    customer_type: str | None = None
    status: str | None = None
    website: str | None = None
    notes: str | None = None
    address: str | None = None
    web_access: bool | None = None
    user_id: UUID | None = None
    contacts: list[ContactIn] | None = None
    addresses: list[AddressIn] | None = None


class FolderIn(BaseModel):
    mode: str
    path: str | None = None


class LinkFilesIn(BaseModel):
    paths: list[str]
    category_id: int | None = None


class DesignIn(BaseModel):
    name: str
    design_code: str
    width_mm: float | None = None
    height_mm: float | None = None
    stitch_count: int | None = None
    color_count: int | None = None
    thread_sequence: list[dict] | None = None
    placement: str | None = None
    notes: str | None = None


class DesignFileIn(BaseModel):
    file_id: UUID
    role: str


class AssociationIn(BaseModel):
    kind: str
    target_id: str
    label: str | None = None


def _http(exc: Exception) -> HTTPException:
    status_code = getattr(exc, "status_code", 400)
    return HTTPException(status_code=status_code, detail=str(exc)[:300])


def _customer_out(row) -> dict:
    return {
        "id": row.id,
        "code": row.code,
        "display_name": row.display_name,
        "legal_name": row.legal_name,
        "customer_type": row.customer_type,
        "status": row.status,
        "website": row.website,
        "notes": row.notes,
        "address": address_text(row),
        "web_access": row.web_access,
        "logo_file_id": row.logo_file_id,
        "user_id": row.user_id,
        "dropbox_id": row.dropbox_id,
        "dropbox_path": row.dropbox_path,
        "template_version": row.template_version,
        "sync_status": row.sync_status,
        "sync_error": row.sync_error,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
        "contacts": [
            {
                "id": item.id,
                "name": item.name,
                "email": item.email,
                "phone": item.phone,
                "role_label": item.role_label,
                "is_primary": item.is_primary,
            }
            for item in (row.contacts or [])
        ],
        "addresses": [
            {
                "kind": item.kind,
                "line1": item.line1,
                "line2": item.line2,
                "city": item.city,
                "region": item.region,
                "postal_code": item.postal_code,
                "country": item.country,
            }
            for item in (row.addresses or [])
        ],
    }


@router.get("/template")
def branding_template(_: User = Depends(require_mfg("mfg.branding"))):
    return template_preview()


@router.get("/suggest")
def branding_suggest(path: str, _: User = Depends(require_mfg("mfg.branding"))):
    return {"category_code": suggest_category_code(path)}


@router.get("/designs")
def list_designs(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.view"))):
    rows = db.execute(
        select(MfgBrandingDesign, MfgBrandingCustomer.code)
        .join(MfgBrandingCustomer, MfgBrandingCustomer.id == MfgBrandingDesign.customer_id)
        .order_by(MfgBrandingCustomer.code, MfgBrandingDesign.design_code)
    ).all()
    return [
        {"id": design.id, "customer_code": code, "design_code": design.design_code, "name": design.name, "approval_status": design.approval_status}
        for design, code in rows
    ]


@router.get("/customers")
def list_customers(
    q: str = "",
    status: str = "",
    customer_type: str = "",
    include_archived: bool = False,
    db: Session = Depends(get_db),
    _: User = Depends(require_mfg("mfg.branding")),
):
    rows = search_customers(db, q, status, customer_type, include_archived)
    return [_customer_out(row) for row in rows]


@router.post("/customers", status_code=201)
def post_customer(body: CustomerIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.branding"))):
    try:
        row = create_customer(db, body.model_dump(), user.id)
    except BrandingError as exc:
        raise _http(exc) from exc
    try:
        apply_folders(db, client_for(db, "manufacturing"), roots_for(db), row.id, "create", None, user.id)
    except (BrandingError, SecretError, DropboxApiError, PathRejected) as exc:
        row = _load(db, row.id)
        row.sync_status = "error"
        row.sync_error = str(exc)[:300]
        db.commit()
    return _customer_out(_load(db, row.id))


@router.get("/customers/{customer_id}")
def get_customer(customer_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.branding"))):
    from app.mfg.branding import _load

    try:
        row = _load(db, customer_id)
    except BrandingError as exc:
        raise _http(exc) from exc
    payload = _customer_out(row)
    payload["audit"] = [
        {"action": item.action, "detail": item.detail, "at": item.created_at, "actor_id": item.actor_id}
        for item in db.scalars(
            select(MfgBrandingAudit).where(MfgBrandingAudit.customer_id == row.id).order_by(MfgBrandingAudit.created_at.desc())
        ).all()
    ]
    payload["designs"] = [
        {
            "id": item.id,
            "name": item.name,
            "design_code": item.design_code,
            "approval_status": item.approval_status,
            "stitch_count": item.stitch_count,
            "color_count": item.color_count,
            "placement": item.placement,
            "revision_label": item.revision_label,
            "files": [
                {"file_id": link.file_id, "role": link.role}
                for link in db.scalars(select(MfgBrandingDesignFile).where(MfgBrandingDesignFile.design_id == item.id)).all()
            ],
        }
        for item in db.scalars(select(MfgBrandingDesign).where(MfgBrandingDesign.customer_id == row.id)).all()
    ]
    payload["associations"] = [
        {"id": item.id, "kind": item.kind, "target_id": item.target_id, "label": item.label}
        for item in db.scalars(select(MfgBrandingAssociation).where(MfgBrandingAssociation.customer_id == row.id)).all()
    ]
    payload["files"] = customer_files(db, row.id)
    payload["planned"] = ["invoicing", "inventory", "production orders", "thread library"]
    return payload


@router.patch("/customers/{customer_id}")
def patch_customer(
    customer_id: UUID,
    body: CustomerPatch,
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.branding")),
):
    try:
        row = update_customer(db, customer_id, body.model_dump(exclude_unset=True), user.id)
    except BrandingError as exc:
        raise _http(exc) from exc
    return _customer_out(row)


@router.post("/customers/{customer_id}/archive")
def post_archive(customer_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.branding"))):
    try:
        row = archive_customer(db, customer_id, user.id)
    except BrandingError as exc:
        raise _http(exc) from exc
    return _customer_out(row)


@router.post("/customers/{customer_id}/folders")
def post_folders(
    customer_id: UUID,
    body: FolderIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.branding")),
):
    try:
        client = client_for(db, "manufacturing")
        result = apply_folders(db, client, roots_for(db), customer_id, body.mode, body.path, user.id)
    except (BrandingError, SecretError, DropboxApiError, PathRejected) as exc:
        raise _http(exc) from exc
    return result


@router.post("/customers/{customer_id}/sync")
def post_sync(customer_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.branding"))):
    try:
        run = sync_customer(db, client_for(db, "manufacturing"), customer_id, user.id)
    except (BrandingError, SecretError, DropboxApiError, PathRejected, LinkError) as exc:
        raise _http(exc) from exc
    return {"status": run.status, "linked": run.linked, "drafts_created": run.drafts_created, "missing": run.missing}


@router.get("/customers/{customer_id}/files")
def get_files(
    customer_id: UUID,
    q: str = "",
    db: Session = Depends(get_db),
    _: User = Depends(require_mfg("mfg.branding")),
):
    try:
        return customer_files(db, customer_id, q)
    except BrandingError as exc:
        raise _http(exc) from exc


@router.post("/customers/{customer_id}/files/link")
def post_link_files(
    customer_id: UUID,
    body: LinkFilesIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.branding")),
):
    try:
        return link_existing_files(db, client_for(db, "manufacturing"), roots_for(db), customer_id, body.paths, body.category_id, user.id)
    except (BrandingError, SecretError, DropboxApiError, PathRejected, LinkError) as exc:
        raise _http(exc) from exc


@router.post("/customers/{customer_id}/files", status_code=201)
async def post_file(
    customer_id: UUID,
    folder: str = Form(...),
    category_id: int | None = Form(None),
    description: str = Form(""),
    tags: str = Form(""),
    upload: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.branding")),
):
    payload = await upload.read()
    try:
        file_row = upload_customer_file(
            db,
            client_for(db, "manufacturing"),
            roots_for(db),
            customer_id,
            upload.filename or "upload",
            payload,
            folder,
            category_id,
            description,
            [part.strip() for part in tags.split(",") if part.strip()],
            user.id,
        )
    except (BrandingError, SecretError, DropboxApiError, PathRejected, LinkError) as exc:
        raise _http(exc) from exc
    return {"id": file_row.id, "title": file_row.title, "category_id": file_row.category_id}


@router.post("/customers/{customer_id}/designs", status_code=201)
def post_design(
    customer_id: UUID,
    body: DesignIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.branding")),
):
    try:
        row = create_design(db, customer_id, body.model_dump(), user.id)
    except BrandingError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "design_code": row.design_code, "approval_status": row.approval_status}


@router.post("/customers/{customer_id}/designs/{design_id}/files", status_code=201)
def post_design_file(
    customer_id: UUID,
    design_id: UUID,
    body: DesignFileIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.branding")),
):
    try:
        attach_design_file(db, customer_id, design_id, body.file_id, body.role, user.id)
    except BrandingError as exc:
        raise _http(exc) from exc
    return {"attached": True}


@router.post("/customers/{customer_id}/associations", status_code=201)
def post_association(
    customer_id: UUID,
    body: AssociationIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.branding")),
):
    try:
        row = add_association(db, customer_id, body.kind, body.target_id, body.label, user.id)
    except BrandingError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "kind": row.kind, "target_id": row.target_id, "planned": row.kind in {"quote", "invoice", "production"}}
