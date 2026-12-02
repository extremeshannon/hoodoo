"""Branding customers. Folder creation never moves or deletes existing Dropbox files."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session, selectinload

from app.mfg.dropbox_api import DropboxApiError, DropboxClient
from app.mfg.dropbox_paths import PathRejected, enforce_roots
from app.mfg.folder_apply import create_missing, preview
from app.mfg.folder_catalog import BRANDING, TEMPLATES
from app.mfg.linking import LinkError, store_new_bytes, synchronize
from app.mfg.models import (
    MfgBrandingAddress,
    MfgBrandingAssociation,
    MfgBrandingAudit,
    MfgBrandingContact,
    MfgBrandingCustomer,
    MfgBrandingDesign,
    MfgBrandingDesignFile,
    MfgBrandingFile,
    MfgFile,
    MfgFileCategory,
    MfgFileVersion,
    MfgFolderTemplate,
    MfgRemoteFile,
)
from app.models import User

BRANDING_ROOT = "/Apps/Hoodoo/01 - Branding"
CODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{1,39}$")
TYPES = {"individual", "business", "organization", "internal"}
ADDRESS_KINDS = {"billing", "shipping"}
DESIGN_ROLES = {
    "original_artwork",
    "native_embroidery",
    "machine_stitch",
    "sewout",
    "proof",
    "approved",
}
ASSOCIATION_TABLES = {
    "shop_order": "orders",
    "shop_product": "products",
    "embroidery_job": "embroidery_jobs",
    "screenprint_job": "screenprint_jobs",
    "dyesub_job": "dyesub_jobs",
}
PLANNED_ASSOCIATIONS = {"quote", "invoice", "production"}
FOLDER_CATEGORIES = {
    "original customer files": "document",
    "vector artwork": "vector",
    "raster artwork": "raster",
    "logos": "raster",
    "brand guidelines": "document",
    "fonts": "document",
    "approved artwork": "vector",
    "native design files": "embroidery_design",
    "machine stitch files": "embroidery_stitch",
    "machine production files": "embroidery_stitch",
    "thread color charts": "document",
    "thread charts": "document",
    "placement guides": "document",
    "placement specifications": "document",
    "test sewouts": "photograph",
    "approved designs": "embroidery_design",
    "master designs": "screen_art",
    "color separations": "screen_art",
    "film positives": "screen_art",
    "separations": "screen_art",
    "ink specifications": "document",
    "master artwork": "dyesub_art",
    "print files": "dyesub_art",
    "color profiles": "document",
    "panel artwork": "dyesub_art",
    "production layouts": "dyesub_art",
    "projects": "clo3d",
    "project files": "clo3d",
    "patterns": "dxf",
    "textures": "raster",
    "avatars": "model_3d",
    "3d exports": "model_3d",
    "exports": "model_3d",
    "renders": "photograph",
    "06 - laser cutting & engraving": "lightburn",
    "cut files": "lightburn",
    "07 - embossing & patches": "emboss_art",
    "11 - photography": "photograph",
}


class BrandingError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def normalize_code(value: str) -> str:
    code = (value or "").strip().upper()
    if not CODE_RE.match(code):
        raise BrandingError("Customer code must be 2 to 40 letters, numbers, or hyphens")
    return code


def suggest_category_code(path: str) -> str | None:
    name = (path or "").rstrip("/").split("/")[-1].strip().lower()
    return FOLDER_CATEGORIES.get(name)


def template_preview() -> dict:
    rows = preview(BRANDING)
    return {
        "code": "branding_customer",
        "name": TEMPLATES["branding_customer"][0],
        "root": BRANDING_ROOT,
        "directories": rows,
    }


def _audit(db: Session, customer_id, actor_id, action: str, detail: dict | None = None) -> None:
    db.add(MfgBrandingAudit(customer_id=customer_id, actor_id=actor_id, action=action, detail=detail))


def _load(db: Session, customer_id: UUID) -> MfgBrandingCustomer:
    row = db.scalar(
        select(MfgBrandingCustomer)
        .where(MfgBrandingCustomer.id == customer_id)
        .options(selectinload(MfgBrandingCustomer.contacts), selectinload(MfgBrandingCustomer.addresses))
    )
    if row is None:
        raise BrandingError("Customer not found", 404)
    return row


def _contacts(db: Session, customer: MfgBrandingCustomer, rows: list[dict]) -> None:
    primary = 0
    for item in rows:
        if item.get("is_primary"):
            primary += 1
    if rows and primary == 0:
        rows[0]["is_primary"] = True
        primary = 1
    if primary > 1:
        raise BrandingError("A customer can have one primary contact")
    customer.contacts.clear()
    db.flush()
    for item in rows:
        name = (item.get("name") or "").strip()
        if not name:
            raise BrandingError("A contact needs a name")
        db.add(
            MfgBrandingContact(
                customer_id=customer.id,
                name=name,
                email=(item.get("email") or None),
                phone=(item.get("phone") or None),
                role_label=(item.get("role_label") or None),
                is_primary=bool(item.get("is_primary")),
            )
        )


def address_text(customer: MfgBrandingCustomer) -> str | None:
    rows = list(customer.addresses or [])
    chosen = next((item for item in rows if item.kind == "billing"), None)
    if chosen is None and rows:
        chosen = rows[0]
    if chosen is None:
        return None
    parts = [chosen.line1, chosen.line2, chosen.city, chosen.region, chosen.postal_code, chosen.country]
    return ", ".join(part for part in parts if part)


def _address_payload(text: str) -> dict:
    cleaned = text.strip()
    extra = cleaned[200:400].strip()
    return {"kind": "billing", "line1": cleaned[:200], "line2": extra or None}


def _addresses(db: Session, customer: MfgBrandingCustomer, rows: list[dict]) -> None:
    seen: set[str] = set()
    customer.addresses.clear()
    db.flush()
    for item in rows:
        kind = (item.get("kind") or "").strip().lower()
        if kind not in ADDRESS_KINDS:
            raise BrandingError("Address kind must be billing or shipping")
        if kind in seen:
            raise BrandingError("Only one billing address and one shipping address are stored")
        seen.add(kind)
        line1 = (item.get("line1") or "").strip()
        if not line1:
            raise BrandingError("An address needs a first line")
        db.add(
            MfgBrandingAddress(
                customer_id=customer.id,
                kind=kind,
                line1=line1,
                line2=item.get("line2") or None,
                city=item.get("city") or None,
                region=item.get("region") or None,
                postal_code=item.get("postal_code") or None,
                country=item.get("country") or None,
            )
        )


def _link_user(db: Session, user_id: UUID | None) -> None:
    if user_id is None:
        return
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise BrandingError("That website account does not exist", 404)
    taken = db.scalar(select(MfgBrandingCustomer).where(MfgBrandingCustomer.user_id == user_id))
    if taken is not None:
        raise BrandingError("That website account is already linked to a branding customer", 409)


def create_customer(db: Session, payload: dict, actor_id) -> MfgBrandingCustomer:
    code = normalize_code(payload.get("code") or "")
    name = (payload.get("display_name") or "").strip()
    kind = (payload.get("customer_type") or "").strip().lower()
    if not name:
        raise BrandingError("A display name is required")
    if kind not in TYPES:
        raise BrandingError("Customer type must be individual, business, organization, or internal")
    if db.scalar(select(MfgBrandingCustomer).where(MfgBrandingCustomer.code == code)):
        raise BrandingError("That customer code is already in use", 409)
    user_id = payload.get("user_id")
    _link_user(db, user_id)
    row = MfgBrandingCustomer(
        code=code,
        display_name=name,
        legal_name=(payload.get("legal_name") or None),
        customer_type=kind,
        website=(payload.get("website") or None),
        notes=(payload.get("notes") or None),
        web_access=bool(payload.get("web_access")),
        user_id=user_id,
        created_by=actor_id,
        sync_status="none",
    )
    db.add(row)
    db.flush()
    _contacts(db, row, list(payload.get("contacts") or []))
    addresses = list(payload.get("addresses") or [])
    address = (payload.get("address") or "").strip()
    if address and not addresses:
        addresses = [_address_payload(address)]
    _addresses(db, row, addresses)
    _audit(db, row.id, actor_id, "created", {"code": code})
    db.commit()
    return _load(db, row.id)


def update_customer(db: Session, customer_id: UUID, payload: dict, actor_id) -> MfgBrandingCustomer:
    row = _load(db, customer_id)
    if row.status == "archived":
        raise BrandingError("Archived customers stay on file. Restore is not available in this phase.", 409)
    if "display_name" in payload:
        name = (payload.get("display_name") or "").strip()
        if not name:
            raise BrandingError("A display name is required")
        row.display_name = name
    if "legal_name" in payload:
        row.legal_name = payload.get("legal_name") or None
    if "customer_type" in payload:
        kind = (payload.get("customer_type") or "").strip().lower()
        if kind not in TYPES:
            raise BrandingError("Customer type must be individual, business, organization, or internal")
        row.customer_type = kind
    if "status" in payload:
        status = (payload.get("status") or "").strip().lower()
        if status not in {"active", "inactive"}:
            raise BrandingError("Use archive to retire a customer")
        row.status = status
    if "website" in payload:
        row.website = payload.get("website") or None
    if "notes" in payload:
        row.notes = payload.get("notes") or None
    if "web_access" in payload:
        row.web_access = bool(payload.get("web_access"))
    if "address" in payload:
        kept = [
            {
                "kind": item.kind,
                "line1": item.line1,
                "line2": item.line2,
                "city": item.city,
                "region": item.region,
                "postal_code": item.postal_code,
                "country": item.country,
            }
            for item in row.addresses
            if item.kind != "billing"
        ]
        address = (payload.get("address") or "").strip()
        if address:
            kept.append(_address_payload(address))
        _addresses(db, row, kept)
    if "user_id" in payload:
        user_id = payload.get("user_id")
        if user_id != row.user_id:
            if user_id is not None:
                _link_user(db, user_id)
            row.user_id = user_id
    if "contacts" in payload:
        _contacts(db, row, list(payload.get("contacts") or []))
    if "addresses" in payload:
        _addresses(db, row, list(payload.get("addresses") or []))
    row.updated_at = datetime.now(timezone.utc)
    _audit(db, row.id, actor_id, "updated", {"fields": sorted(payload.keys())})
    db.commit()
    return _load(db, row.id)


def archive_customer(db: Session, customer_id: UUID, actor_id) -> MfgBrandingCustomer:
    row = _load(db, customer_id)
    row.status = "archived"
    row.updated_at = datetime.now(timezone.utc)
    _audit(db, row.id, actor_id, "archived", None)
    db.commit()
    return _load(db, row.id)


def search_customers(db: Session, q: str, status: str, customer_type: str, include_archived: bool) -> list[MfgBrandingCustomer]:
    stmt = select(MfgBrandingCustomer).options(selectinload(MfgBrandingCustomer.contacts))
    if not include_archived and status != "archived":
        stmt = stmt.where(MfgBrandingCustomer.status != "archived")
    if status:
        stmt = stmt.where(MfgBrandingCustomer.status == status)
    if customer_type:
        stmt = stmt.where(MfgBrandingCustomer.customer_type == customer_type)
    if q.strip():
        like = f"%{q.strip()}%"
        contact_ids = select(MfgBrandingContact.customer_id).where(MfgBrandingContact.email.ilike(like))
        stmt = stmt.where(
            or_(
                MfgBrandingCustomer.code.ilike(like),
                MfgBrandingCustomer.display_name.ilike(like),
                MfgBrandingCustomer.legal_name.ilike(like),
                MfgBrandingCustomer.id.in_(contact_ids),
            )
        )
    return list(db.scalars(stmt.order_by(MfgBrandingCustomer.display_name)).all())


def _template_version(db: Session) -> int:
    row = db.scalar(
        select(MfgFolderTemplate).where(
            MfgFolderTemplate.code == "branding_customer",
            MfgFolderTemplate.status == "published",
        )
    )
    if row is None:
        raise BrandingError("The branding folder template is not published", 409)
    return row.version


def _remember_folder(client: DropboxClient, path: str) -> tuple[str, str]:
    meta = client.metadata(path)
    if meta.get(".tag") != "folder":
        raise BrandingError("The Dropbox location must be a folder")
    remote_id = meta.get("id") or ""
    if not str(remote_id).startswith("id:"):
        raise BrandingError("Dropbox did not return a stable folder id")
    return remote_id, meta.get("path_display") or path


def apply_folders(db: Session, client: DropboxClient, roots: list[str], customer_id: UUID, mode: str, path: str | None, actor_id) -> dict:
    row = _load(db, customer_id)
    if row.status == "archived":
        raise BrandingError("Archived customers are not given new folders", 409)
    mode = (mode or "").strip().lower()
    if mode == "link":
        if row.dropbox_id and path and enforce_roots(path, roots) != (row.dropbox_path or ""):
            raise BrandingError("This customer already has a Dropbox folder. It was not moved.", 409)
        folder = enforce_roots(path or "", roots)
        remote_id, display = _remember_folder(client, folder)
        row.dropbox_id = remote_id
        row.dropbox_path = display
        row.sync_status = "linked"
        row.sync_error = None
        _audit(db, row.id, actor_id, "folder_linked", {"path": display, "dropbox_id": remote_id})
        db.commit()
        return {"path": display, "dropbox_id": remote_id, "created": [], "present": []}
    if mode != "create":
        raise BrandingError("Choose create or link")
    folder = row.dropbox_path or f"{BRANDING_ROOT}/{row.code}"
    folder = enforce_roots(folder, roots)
    try:
        remote_id, display = _remember_folder(client, folder)
    except DropboxApiError as exc:
        if "not_found" not in str(exc).lower():
            raise
        created = client.create_folder(folder)
        meta = created.get("metadata") or created
        remote_id = meta.get("id") or ""
        display = meta.get("path_display") or folder
        if not str(remote_id).startswith("id:"):
            remote_id, display = _remember_folder(client, folder)
    row.dropbox_id = remote_id
    row.dropbox_path = display
    row.template_version = _template_version(db)
    db.commit()
    try:
        result = create_missing(client, display, BRANDING)
    except (DropboxApiError, PathRejected) as exc:
        row.sync_status = "error"
        row.sync_error = str(exc)[:300]
        db.commit()
        raise
    row.sync_status = "ready"
    row.sync_error = None
    _audit(db, row.id, actor_id, "folders_created", {"path": display, "created": len(result["created"]), "present": len(result["present"])})
    db.commit()
    result["path"] = display
    result["dropbox_id"] = remote_id
    return result


def customer_files(db: Session, customer_id: UUID, q: str = "") -> list[dict]:
    _load(db, customer_id)
    stmt = (
        select(MfgFile, MfgBrandingFile.folder_label)
        .join(MfgBrandingFile, MfgBrandingFile.file_id == MfgFile.id)
        .where(MfgBrandingFile.customer_id == customer_id)
    )
    if q.strip():
        stmt = stmt.where(MfgFile.title.ilike(f"%{q.strip()}%"))
    rows = db.execute(stmt.order_by(MfgFile.title)).all()
    found = []
    for file_row, label in rows:
        latest = db.scalar(
            select(MfgFileVersion).where(MfgFileVersion.file_id == file_row.id).order_by(MfgFileVersion.version_number.desc())
        )
        remote = None
        if latest is not None:
            remote = db.scalar(select(MfgRemoteFile).where(MfgRemoteFile.file_version_id == latest.id))
        found.append(
            {
                "id": file_row.id,
                "title": file_row.title,
                "folder": label,
                "category_id": file_row.category_id,
                "version_id": None if latest is None else latest.id,
                "status": None if latest is None else latest.status,
                "dropbox_path": None if remote is None else remote.path,
            }
        )
    return found


def attach_file(db: Session, customer_id: UUID, file_id: UUID, folder_label: str | None, actor_id) -> None:
    if db.get(MfgFile, file_id) is None:
        raise BrandingError("File not found", 404)
    existing = db.scalar(
        select(MfgBrandingFile).where(MfgBrandingFile.customer_id == customer_id, MfgBrandingFile.file_id == file_id)
    )
    if existing is None:
        db.add(MfgBrandingFile(customer_id=customer_id, file_id=file_id, folder_label=folder_label))
        _audit(db, customer_id, actor_id, "file_linked", {"file_id": str(file_id)})
    elif folder_label:
        existing.folder_label = folder_label


def upload_customer_file(
    db: Session,
    client: DropboxClient,
    roots: list[str],
    customer_id: UUID,
    filename: str,
    payload: bytes,
    folder: str,
    category_id: int | None,
    description: str,
    tags: list[str],
    actor_id,
):
    row = _load(db, customer_id)
    if not row.dropbox_path:
        raise BrandingError("Link or create the customer Dropbox folder before uploading", 409)
    relative = (folder or "").strip().strip("/")
    if not relative:
        raise BrandingError("Choose the customer directory for this file")
    destination = enforce_roots(f"{row.dropbox_path.rstrip('/')}/{relative}", roots)
    if not destination.startswith(row.dropbox_path.rstrip("/")):
        raise BrandingError("That directory is outside this customer folder", 403)
    category = None
    if category_id is not None:
        category = db.get(MfgFileCategory, category_id)
    if category is None:
        code = suggest_category_code(relative) or "document"
        category = db.scalar(select(MfgFileCategory).where(MfgFileCategory.code == code))
    if category is None:
        raise BrandingError("Unknown file category")
    file_row, _version = store_new_bytes(
        db,
        client,
        roots,
        filename,
        payload,
        category,
        description,
        tags,
        actor_id,
        destination=destination,
    )
    attach_file(db, row.id, file_row.id, relative, actor_id)
    db.commit()
    return file_row


def link_existing_files(db: Session, client: DropboxClient, roots: list[str], customer_id: UUID, paths: list[str], category_id: int | None, actor_id) -> dict:
    from app.mfg.linking import link_paths

    row = _load(db, customer_id)
    if not row.dropbox_path:
        raise BrandingError("Link or create the customer Dropbox folder first", 409)
    for raw in paths:
        folder = enforce_roots(raw, roots)
        if not folder.startswith(row.dropbox_path.rstrip("/")):
            raise BrandingError("That file is outside this customer folder", 403)
    result = link_paths(
        db,
        client,
        paths,
        roots=roots,
        category_id=category_id,
        description="",
        tags=[],
        user_id=actor_id,
        recursive=False,
    )
    prefix = row.dropbox_path.rstrip("/")
    remotes = db.scalars(select(MfgRemoteFile)).all()
    for remote in remotes:
        if not (remote.path or "").startswith(prefix):
            continue
        version = db.get(MfgFileVersion, remote.file_version_id)
        if version is not None:
            attach_file(db, row.id, version.file_id, prefix, actor_id)
    db.commit()
    return result


def sync_customer(db: Session, client: DropboxClient, customer_id: UUID, actor_id):
    row = _load(db, customer_id)
    if not row.dropbox_path:
        raise BrandingError("This customer has no Dropbox folder", 409)
    try:
        run = synchronize(db, client, [row.dropbox_path], actor_id)
    except (LinkError, DropboxApiError, PathRejected) as exc:
        row.sync_status = "error"
        row.sync_error = str(exc)[:300]
        db.commit()
        raise
    row.sync_status = "ready"
    row.sync_error = None
    _audit(db, row.id, actor_id, "synchronized", {"linked": run.linked, "drafts": run.drafts_created, "missing": run.missing})
    db.commit()
    return run


def create_design(db: Session, customer_id: UUID, payload: dict, actor_id) -> MfgBrandingDesign:
    _load(db, customer_id)
    name = (payload.get("name") or "").strip()
    code = normalize_code(payload.get("design_code") or payload.get("code") or "")
    if not name:
        raise BrandingError("A design needs a name")
    row = MfgBrandingDesign(
        customer_id=customer_id,
        name=name,
        design_code=code,
        width_mm=payload.get("width_mm"),
        height_mm=payload.get("height_mm"),
        stitch_count=payload.get("stitch_count"),
        color_count=payload.get("color_count"),
        thread_sequence=payload.get("thread_sequence") or None,
        placement=payload.get("placement") or None,
        approval_status="draft",
        notes=payload.get("notes") or None,
    )
    db.add(row)
    _audit(db, customer_id, actor_id, "design_draft", {"design_code": code})
    db.commit()
    db.refresh(row)
    return row


def attach_design_file(db: Session, customer_id: UUID, design_id: UUID, file_id: UUID, role: str, actor_id) -> None:
    design = db.get(MfgBrandingDesign, design_id)
    if design is None or design.customer_id != customer_id:
        raise BrandingError("Design not found", 404)
    if role not in DESIGN_ROLES:
        raise BrandingError("Unknown design file role")
    attach_file(db, customer_id, file_id, role, actor_id)
    db.add(MfgBrandingDesignFile(design_id=design.id, file_id=file_id, role=role))
    _audit(db, customer_id, actor_id, "design_file", {"design_id": str(design_id), "role": role})
    db.commit()


def add_association(db: Session, customer_id: UUID, kind: str, target_id: str, label: str | None, actor_id) -> MfgBrandingAssociation:
    _load(db, customer_id)
    kind = (kind or "").strip().lower()
    target = (target_id or "").strip()
    if not target:
        raise BrandingError("A related record id is required")
    table = ASSOCIATION_TABLES.get(kind)
    if table:
        try:
            UUID(target)
        except ValueError as exc:
            raise BrandingError("That record id is not valid") from exc
        found = db.execute(text(f"SELECT 1 FROM {table} WHERE id = :id"), {"id": target}).first()
        if found is None:
            raise BrandingError("That record was not found", 404)
    elif kind not in PLANNED_ASSOCIATIONS:
        raise BrandingError("Unknown relationship")
    row = MfgBrandingAssociation(customer_id=customer_id, kind=kind, target_id=target, label=label)
    db.add(row)
    _audit(db, customer_id, actor_id, "association", {"kind": kind, "target_id": target})
    db.commit()
    db.refresh(row)
    return row
