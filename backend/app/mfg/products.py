"""Manufacturing products. Shop prices, inventory, and publishing are not changed here."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.mfg.branding import suggest_category_code
from app.mfg.dropbox_api import DropboxApiError, DropboxClient
from app.mfg.dropbox_paths import PathRejected, enforce_roots
from app.mfg.folder_apply import create_missing, preview
from app.mfg.folder_catalog import TEMPLATES, flattened
from app.mfg.linking import LinkError, link_paths, store_new_bytes, synchronize
from app.mfg.models import (
    MfgBrandingCustomer,
    MfgFile,
    MfgFileCategory,
    MfgFileRelation,
    MfgFileVersion,
    MfgFolderTemplate,
    MfgProduct,
    MfgProductAudit,
    MfgProductCategory,
    MfgProductCustomer,
    MfgProductFile,
    MfgProductOption,
    MfgProductOptionValue,
    MfgProductRelease,
    MfgProductRetailLink,
    MfgProductRevision,
    MfgProductVariant,
    MfgRemoteFile,
    MfgRevisionFile,
    MfgUnit,
    MfgVariantFile,
    MfgVariantOptionValue,
    MfgVariantRetailLink,
)
from app.models import Product, ProductVariant

PRODUCT_ROOT = "/Apps/Hoodoo/02 - Products"
PRODUCT_TYPES = {"manufactured", "purchased", "blank", "subassembly", "custom", "prototype"}
FULFILLMENT_TYPES = {"stocked", "made_to_order", "configured", "quote_required"}
MANUFACTURING_STATUSES = {"development", "ready", "on_hold", "discontinued"}
FILE_ROLES = {
    "photograph",
    "pattern",
    "clo3d",
    "cutting",
    "lightburn",
    "artwork",
    "embroidery",
    "screen",
    "dyesub",
    "emboss",
    "material",
    "instruction",
    "equipment",
    "packaging",
    "quality",
    "specification",
    "layout",
    "variant",
    "costing",
    "research",
    "release",
    "other",
}
ORGANIZATION_STAGES = {"production", "in_work", "archive"}
SUBJECTS = (
    ("specification", "Product specifications", "01 - Product Specifications"),
    ("artwork", "Artwork and branding", "02 - Artwork & Branding/Original Artwork"),
    ("clo3d", "CLO3D projects", "03 - CLO3D/Project Files"),
    ("pattern", "Patterns", "04 - Patterns/Master Patterns"),
    ("lightburn", "Cut files", "05 - Cutting/Cut Files"),
    ("layout", "Cutting layouts and markers", "05 - Cutting/Markers"),
    ("embroidery", "Embroidery", "06 - Embroidery/Machine Production Files"),
    ("screen", "Screen printing", "07 - Screen Printing/Separations"),
    ("dyesub", "Dye sublimation", "08 - Dye Sublimation/Print Files"),
    ("emboss", "Embossing and engraving", "09 - Embossing & Engraving/Machine Production Files"),
    ("material", "Materials and components", "10 - Materials & Components/Fabric"),
    ("instruction", "Manufacturing instructions", "11 - Manufacturing Instructions"),
    ("variant", "Variant-specific files", "12 - Variants"),
    ("equipment", "Equipment and settings", "13 - Equipment & Settings"),
    ("quality", "Quality control", "14 - Quality Control"),
    ("packaging", "Packaging", "15 - Packaging"),
    ("photograph", "Photography and marketing", "16 - Photography & Marketing"),
    ("costing", "Costing and pricing", "17 - Costing & Pricing"),
    ("research", "Research and development", "18 - Research & Development"),
    ("release", "Approved releases", "19 - Approved Releases"),
    ("other", "Other product files", "99 - Archive"),
)
PLANNED = ("bill of materials", "costing", "inventory", "purchasing", "invoicing", "production orders")


class ProductError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _code(value: str, label: str, *, short: bool = False) -> str:
    code = (value or "").strip().upper()
    pattern = r"^[A-Za-z0-9][A-Za-z0-9-]{0,39}$" if short else r"^[A-Za-z0-9][A-Za-z0-9-]{1,39}$"
    if not re.fullmatch(pattern, code):
        minimum = "1" if short else "2"
        raise ProductError(f"{label} must be {minimum} to 40 letters, numbers, or hyphens")
    return code


def _segment(value: str) -> str:
    cleaned = re.sub(r"[\\/:*?\"<>|]+", " ", value or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        raise ProductError("A folder name is required")
    return cleaned[:120]


def _audit(db: Session, product_id, actor_id, action: str, detail: dict | None = None) -> None:
    db.add(MfgProductAudit(product_id=product_id, actor_id=actor_id, action=action, detail=detail))


def _category(db: Session, category_id: UUID) -> MfgProductCategory:
    row = db.get(MfgProductCategory, category_id)
    if row is None:
        raise ProductError("Category not found", 404)
    return row


def _product(db: Session, product_id: UUID) -> MfgProduct:
    row = db.get(MfgProduct, product_id)
    if row is None:
        raise ProductError("Product not found", 404)
    return row


def _template_nodes(code: str):
    if code == "master" or code not in TEMPLATES:
        raise ProductError("Choose a product or branding folder template", 409)
    return TEMPLATES[code][1]


def list_categories(db: Session, include_archived: bool) -> list[MfgProductCategory]:
    stmt = select(MfgProductCategory)
    if not include_archived:
        stmt = stmt.where(MfgProductCategory.status != "archived")
    return list(db.scalars(stmt.order_by(MfgProductCategory.sort_order, MfgProductCategory.name)).all())


def create_category(db: Session, payload: dict) -> MfgProductCategory:
    parent_id = payload.get("parent_id")
    if parent_id is not None:
        _category(db, parent_id)
    template_code = (payload.get("template_code") or "product").strip()
    _template_nodes(template_code)
    row = MfgProductCategory(
        parent_id=parent_id,
        code=_code(payload.get("code") or "", "Category code"),
        name=(payload.get("name") or "").strip(),
        description=payload.get("description") or None,
        template_code=template_code,
        sort_order=int(payload.get("sort_order") or 0),
    )
    if not row.name:
        raise ProductError("A category name is required")
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ProductError("That category code is already in use", 409) from exc
    return row


def update_category(db: Session, category_id: UUID, payload: dict) -> MfgProductCategory:
    row = _category(db, category_id)
    if "name" in payload:
        name = (payload.get("name") or "").strip()
        if not name:
            raise ProductError("A category name is required")
        row.name = name
    if "description" in payload:
        row.description = payload.get("description") or None
    if "template_code" in payload:
        template_code = (payload.get("template_code") or "product").strip()
        _template_nodes(template_code)
        row.template_code = template_code
    if "sort_order" in payload:
        row.sort_order = int(payload.get("sort_order") or 0)
    if "parent_id" in payload:
        parent_id = payload.get("parent_id")
        if parent_id == row.id:
            raise ProductError("A category cannot contain itself")
        seen = set()
        current = parent_id
        while current is not None:
            if current in seen or current == row.id:
                raise ProductError("A category cannot contain itself")
            seen.add(current)
            parent = _category(db, current)
            current = parent.parent_id
        row.parent_id = parent_id
    if payload.get("status") == "archived":
        row.status = "archived"
    elif payload.get("status") == "active":
        row.status = "active"
    row.updated_at = datetime.now(timezone.utc)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ProductError("That category could not be saved", 409) from exc
    return row


def template_preview(db: Session, category_id: UUID | None) -> dict:
    code = "product"
    if category_id is not None:
        code = _category(db, category_id).template_code
    nodes = _template_nodes(code)
    return {"code": code, "name": TEMPLATES[code][0], "root": PRODUCT_ROOT, "directories": preview(nodes)}


def _snapshot(row: MfgProduct) -> dict:
    return {
        "code": row.code,
        "name": row.name,
        "description": row.description,
        "specifications": row.specifications,
        "product_type": row.product_type,
        "fulfillment_type": row.fulfillment_type,
        "status": row.status,
        "manufacturing_status": row.manufacturing_status,
        "lifecycle_stage": row.lifecycle_stage,
        "notes": row.notes,
    }


def _latest_revision(db: Session, product_id: UUID) -> MfgProductRevision | None:
    return db.scalar(
        select(MfgProductRevision)
        .where(MfgProductRevision.product_id == product_id)
        .order_by(MfgProductRevision.revision_number.desc())
        .limit(1)
    )


def _open_draft(db: Session, product: MfgProduct, actor_id, change_notes: str) -> MfgProductRevision:
    latest = _latest_revision(db, product.id)
    if latest is not None and latest.status in {"draft", "in_review"}:
        latest.change_notes = change_notes
        return latest
    number = 1 if latest is None else latest.revision_number + 1
    revision = MfgProductRevision(
        product_id=product.id,
        revision_number=number,
        description=product.description,
        change_notes=change_notes,
        status="draft",
        created_by=actor_id,
    )
    db.add(revision)
    return revision


def create_product(db: Session, payload: dict, actor_id, *, registry: bool = False, commit: bool = True) -> MfgProduct:
    category = _category(db, payload["category_id"])
    if category.status != "active":
        raise ProductError("Choose an active category", 409)
    kind = (payload.get("product_type") or "").strip()
    fulfillment = (payload.get("fulfillment_type") or "").strip()
    if kind not in PRODUCT_TYPES:
        raise ProductError("Unknown product type")
    if fulfillment not in FULFILLMENT_TYPES:
        raise ProductError("Unknown fulfillment type")
    manufacturing_status = (payload.get("manufacturing_status") or "development").strip()
    if manufacturing_status not in MANUFACTURING_STATUSES:
        raise ProductError("Unknown manufacturing status")
    code = _code(payload.get("code") or "", "Product code")
    if code.startswith("HF-") and not registry:
        raise ProductError("Use the product registry to allocate a permanent identifier", 409)
    row = MfgProduct(
        category_id=category.id,
        code=code,
        name=(payload.get("name") or "").strip(),
        description=payload.get("description") or None,
        specifications=payload.get("specifications") or None,
        product_type=kind,
        fulfillment_type=fulfillment,
        unit_id=payload.get("unit_id"),
        manufacturing_status=manufacturing_status,
        notes=payload.get("notes") or None,
        created_by=actor_id,
    )
    if not row.name:
        raise ProductError("A product name is required")
    if row.unit_id is not None and db.get(MfgUnit, row.unit_id) is None:
        raise ProductError("Unknown unit of measure")
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ProductError("That product code is already in use", 409) from exc
    _open_draft(db, row, actor_id, "Initial draft")
    from app.mfg.development import apply_default_checklist

    apply_default_checklist(db, row, actor_id)
    _audit(db, row.id, actor_id, "created", {"code": row.code})
    if commit:
        db.commit()
    return row


def update_product(db: Session, product_id: UUID, payload: dict, actor_id) -> MfgProduct:
    row = _product(db, product_id)
    if row.status == "archived":
        raise ProductError("Archived products are not edited. Create a new product instead.", 409)
    changed = []
    if "name" in payload:
        name = (payload.get("name") or "").strip()
        if not name:
            raise ProductError("A product name is required")
        row.name = name
        changed.append("name")
    if "description" in payload:
        row.description = payload.get("description") or None
        changed.append("description")
    if "specifications" in payload:
        row.specifications = payload.get("specifications") or None
        changed.append("specifications")
    if "product_type" in payload:
        kind = (payload.get("product_type") or "").strip()
        if kind not in PRODUCT_TYPES:
            raise ProductError("Unknown product type")
        row.product_type = kind
        changed.append("product_type")
    if "fulfillment_type" in payload:
        fulfillment = (payload.get("fulfillment_type") or "").strip()
        if fulfillment not in FULFILLMENT_TYPES:
            raise ProductError("Unknown fulfillment type")
        row.fulfillment_type = fulfillment
        changed.append("fulfillment_type")
    if "manufacturing_status" in payload:
        status = (payload.get("manufacturing_status") or "").strip()
        if status not in MANUFACTURING_STATUSES:
            raise ProductError("Unknown manufacturing status")
        row.manufacturing_status = status
        changed.append("manufacturing_status")
    if "status" in payload:
        status = (payload.get("status") or "").strip()
        if status not in {"active", "inactive"}:
            raise ProductError("Use archive to retire a product")
        row.status = status
        changed.append("status")
    if "notes" in payload:
        row.notes = payload.get("notes") or None
        changed.append("notes")
    if "enabled_subjects" in payload:
        chosen = []
        for role in payload.get("enabled_subjects") or []:
            clean = _role(str(role))
            if clean not in chosen:
                chosen.append(clean)
        row.enabled_subjects = chosen
        changed.append("enabled_subjects")
    if "unit_id" in payload:
        unit_id = payload.get("unit_id")
        if unit_id is not None and db.get(MfgUnit, unit_id) is None:
            raise ProductError("Unknown unit of measure")
        row.unit_id = unit_id
        changed.append("unit_id")
    if "category_id" in payload and payload.get("category_id") != row.category_id:
        category = _category(db, payload["category_id"])
        if category.status != "active":
            raise ProductError("Choose an active category", 409)
        row.category_id = category.id
        changed.append("category_id")
    if changed:
        row.updated_at = datetime.now(timezone.utc)
        _open_draft(db, row, actor_id, "Working copy changed: " + ", ".join(changed))
        _audit(db, row.id, actor_id, "updated", {"fields": changed})
    db.commit()
    return row


def archive_product(db: Session, product_id: UUID, actor_id) -> MfgProduct:
    row = _product(db, product_id)
    row.status = "archived"
    row.updated_at = datetime.now(timezone.utc)
    _audit(db, row.id, actor_id, "archived", None)
    db.commit()
    return row


def search_products(db: Session, q: str, category_id: str, status: str, manufacturing_status: str, include_archived: bool) -> list[MfgProduct]:
    stmt = select(MfgProduct)
    if not include_archived and status != "archived":
        stmt = stmt.where(MfgProduct.status != "archived")
    if status:
        stmt = stmt.where(MfgProduct.status == status)
    if manufacturing_status:
        stmt = stmt.where(MfgProduct.manufacturing_status == manufacturing_status)
    if category_id:
        stmt = stmt.where(MfgProduct.category_id == UUID(category_id))
    if q.strip():
        like = f"%{q.strip()}%"
        variant_ids = select(MfgProductVariant.product_id).where(MfgProductVariant.sku.ilike(like))
        stmt = stmt.where(or_(MfgProduct.code.ilike(like), MfgProduct.name.ilike(like), MfgProduct.id.in_(variant_ids)))
    return list(db.scalars(stmt.order_by(MfgProduct.name)).all())


def add_option(db: Session, product_id: UUID, code: str, name: str, actor_id) -> MfgProductOption:
    _product(db, product_id)
    row = MfgProductOption(product_id=product_id, code=_code(code, "Option code", short=True), name=(name or "").strip())
    if not row.name:
        raise ProductError("An option name is required")
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ProductError("That option already exists on this product", 409) from exc
    _audit(db, product_id, actor_id, "option_added", {"code": row.code})
    db.commit()
    return row


def add_option_value(db: Session, product_id: UUID, option_id: UUID, code: str, label: str, actor_id) -> MfgProductOptionValue:
    option = db.get(MfgProductOption, option_id)
    if option is None or option.product_id != product_id:
        raise ProductError("Option not found", 404)
    row = MfgProductOptionValue(option_id=option.id, code=_code(code, "Value code", short=True), label=(label or "").strip())
    if not row.label:
        raise ProductError("A value label is required")
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ProductError("That value already exists", 409) from exc
    _audit(db, product_id, actor_id, "option_value_added", {"option": option.code, "code": row.code})
    db.commit()
    return row


def _combination(pairs: list[tuple[str, str]]) -> str | None:
    if not pairs:
        return None
    return "|".join(f"{code}={value}" for code, value in sorted(pairs))


def create_variant(db: Session, product_id: UUID, sku: str, description: str | None, option_value_ids: list[UUID], actor_id) -> MfgProductVariant:
    _product(db, product_id)
    clean_sku = _code(sku, "SKU", short=True)
    pairs: list[tuple[str, str]] = []
    seen_options = set()
    selections = []
    for value_id in option_value_ids:
        value = db.get(MfgProductOptionValue, value_id)
        option = None if value is None else db.get(MfgProductOption, value.option_id)
        if value is None or option is None or option.product_id != product_id:
            raise ProductError("Choose option values from this product")
        if option.id in seen_options:
            raise ProductError("A variant can use each option only once")
        seen_options.add(option.id)
        pairs.append((option.code, value.code))
        selections.append((option.id, value.id))
    existing = db.scalar(select(MfgProductVariant.id).where(MfgProductVariant.sku == clean_sku))
    if existing is not None:
        raise ProductError("That SKU is already in use", 409)
    key = _combination(pairs)
    if key is not None:
        duplicate = db.scalar(
            select(MfgProductVariant.id).where(
                MfgProductVariant.product_id == product_id,
                MfgProductVariant.combination_key == key,
            )
        )
        if duplicate is not None:
            raise ProductError("That combination of options already exists", 409)
    row = MfgProductVariant(product_id=product_id, sku=clean_sku, description=description or None, combination_key=key)
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ProductError("That variant could not be saved", 409) from exc
    for option_id, value_id in selections:
        db.add(MfgVariantOptionValue(variant_id=row.id, option_id=option_id, option_value_id=value_id))
    _audit(db, product_id, actor_id, "variant_created", {"sku": clean_sku})
    db.commit()
    return row


def _template_version(db: Session, code: str) -> int:
    row = db.scalar(select(MfgFolderTemplate).where(MfgFolderTemplate.code == code, MfgFolderTemplate.status == "published"))
    if row is None:
        raise ProductError("That folder template is not published", 409)
    return row.version


def _remember_folder(client: DropboxClient, path: str) -> tuple[str, str]:
    meta = client.metadata(path)
    if meta.get(".tag") != "folder":
        raise ProductError("The Dropbox location must be a folder")
    remote_id = meta.get("id") or ""
    if not str(remote_id).startswith("id:"):
        raise ProductError("Dropbox did not return a stable folder id")
    return remote_id, meta.get("path_display") or path


def _ensure_folder(client: DropboxClient, path: str) -> tuple[str, str]:
    try:
        return _remember_folder(client, path)
    except DropboxApiError as exc:
        if "not_found" not in str(exc).lower():
            raise
    created = client.create_folder(path)
    meta = created.get("metadata") or created
    remote_id = meta.get("id") or ""
    display = meta.get("path_display") or path
    if not str(remote_id).startswith("id:"):
        return _remember_folder(client, path)
    return remote_id, display


def folder_plan(db: Session) -> list[dict]:
    """Proposed product folders. This does not create or change anything in Dropbox."""
    rows = list(db.scalars(select(MfgProduct).where(MfgProduct.status != "archived").order_by(MfgProduct.code)).all())
    plan = []
    for row in rows:
        plan.append(
            {
                "id": row.id,
                "code": row.code,
                "name": row.name,
                "category_id": row.category_id,
                "proposed_path": default_product_path(db, row),
                "dropbox_path": row.dropbox_path,
                "linked": bool(row.dropbox_path),
            }
        )
    return plan


def default_product_path(db: Session, product: MfgProduct) -> str:
    category = _category(db, product.category_id)
    return f"{PRODUCT_ROOT}/{_segment(category.name)}/{product.code} - {_segment(product.name)}"


def apply_folders(db: Session, client: DropboxClient, roots: list[str], product_id: UUID, mode: str, path: str | None, actor_id) -> dict:
    row = _product(db, product_id)
    if row.status == "archived":
        raise ProductError("Archived products are not given new folders", 409)
    category = _category(db, row.category_id)
    nodes = _template_nodes(category.template_code)
    mode = (mode or "").strip().lower()
    if mode == "link":
        if row.dropbox_id and path and enforce_roots(path, roots) != (row.dropbox_path or ""):
            raise ProductError("This product already has a Dropbox folder. It was not moved.", 409)
        folder = enforce_roots(path or "", roots)
        remote_id, display = _remember_folder(client, folder)
        row.dropbox_id = remote_id
        row.dropbox_path = display
        row.sync_status = "linked"
        row.sync_error = None
        _audit(db, row.id, actor_id, "folder_linked", {"path": display})
        db.commit()
        return {"path": display, "dropbox_id": remote_id, "created": [], "present": [], "skipped": []}
    if mode != "create":
        raise ProductError("Choose create or link")
    folder = row.dropbox_path or default_product_path(db, row)
    folder = enforce_roots(folder, roots)
    parent = folder.rsplit("/", 1)[0]
    enforce_roots(parent, roots)
    _ensure_folder(client, parent)
    remote_id, display = _ensure_folder(client, folder)
    row.dropbox_id = remote_id
    row.dropbox_path = display
    row.template_version = _template_version(db, category.template_code)
    db.commit()
    try:
        result = create_missing(client, display, nodes, required_only=True)
    except (DropboxApiError, PathRejected) as exc:
        row.sync_status = "error"
        row.sync_error = str(exc)[:300]
        db.commit()
        raise
    row.sync_status = "ready"
    row.sync_error = None
    _audit(db, row.id, actor_id, "folders_created", {"path": display, "created": len(result["created"])})
    db.commit()
    result["path"] = display
    result["dropbox_id"] = remote_id
    return result


def create_optional_folder(db: Session, client: DropboxClient, roots: list[str], product_id: UUID, relative: str, actor_id) -> dict:
    row = _product(db, product_id)
    if not row.dropbox_path:
        raise ProductError("Create or link the product folder first", 409)
    category = _category(db, row.category_id)
    nodes = _template_nodes(category.template_code)
    wanted = (relative or "").strip().strip("/")
    allowed = {path for path, required in flattened(nodes) if not required}
    if wanted not in allowed:
        raise ProductError("That directory is not an optional part of this template")
    target = enforce_roots(f"{row.dropbox_path.rstrip('/')}/{wanted}", roots)
    if not target.startswith(row.dropbox_path.rstrip("/")):
        raise ProductError("That directory is outside this product folder", 403)
    remote_id, display = _ensure_folder(client, target)
    _audit(db, row.id, actor_id, "optional_folder", {"path": display})
    db.commit()
    return {"path": display, "dropbox_id": remote_id}


def browse_product_folder(client: DropboxClient, roots: list[str], product: MfgProduct, relative: str) -> list[dict]:
    if not product.dropbox_path:
        raise ProductError("This product has no Dropbox folder", 409)
    folder = product.dropbox_path if not relative else f"{product.dropbox_path.rstrip('/')}/{relative.strip().strip('/')}"
    folder = enforce_roots(folder, roots)
    if not folder.startswith(product.dropbox_path.rstrip("/")):
        raise ProductError("That directory is outside this product folder", 403)
    entries = []
    for entry in client.list_folder(folder):
        if entry.get(".tag") == "deleted":
            continue
        entries.append({"name": entry.get("name"), "tag": entry.get(".tag"), "path": entry.get("path_display"), "id": entry.get("id")})
    return entries


def _role(role: str) -> str:
    clean = (role or "other").strip().lower()
    if clean not in FILE_ROLES:
        raise ProductError("Unknown file role")
    return clean


def _file_out(db: Session, file_row: MfgFile, role: str, inherited: bool, link=None, version=None) -> dict:
    latest = version
    if latest is None:
        latest = db.scalar(select(MfgFileVersion).where(MfgFileVersion.file_id == file_row.id).order_by(MfgFileVersion.version_number.desc()))
    remote = None if latest is None else db.scalar(select(MfgRemoteFile).where(MfgRemoteFile.file_version_id == latest.id))
    category = db.get(MfgFileCategory, file_row.category_id) if file_row.category_id else None
    return {
        "id": file_row.id,
        "link_id": None if link is None else link.id,
        "title": file_row.title,
        "description": file_row.description,
        "role": role,
        "inherited": inherited,
        "scope": "shared" if link is None or link.__class__.__name__ == "MfgProductFile" else "variant",
        "variant_id": getattr(link, "variant_id", None),
        "organization_stage": None if link is None else link.organization_stage,
        "category_id": file_row.category_id,
        "category": None if category is None else category.name,
        "version_id": None if latest is None else latest.id,
        "version_number": None if latest is None else latest.version_number,
        "status": None if latest is None else latest.status,
        "byte_size": None if latest is None else latest.byte_size,
        "mime_type": None if latest is None else latest.mime_type,
        "added_at": None if latest is None or latest.uploaded_at is None else latest.uploaded_at.isoformat(),
        "dropbox_id": None if remote is None else remote.remote_id,
        "dropbox_path": None if remote is None else remote.path,
        "missing": bool(remote and remote.missing) or latest is None,
    }


def product_files(db: Session, product_id: UUID, q: str = "", variant_id: UUID | None = None) -> dict:
    _product(db, product_id)
    stmt = select(MfgFile, MfgProductFile).join(MfgProductFile, MfgProductFile.file_id == MfgFile.id).where(MfgProductFile.product_id == product_id)
    if q.strip():
        stmt = stmt.where(MfgFile.title.ilike(f"%{q.strip()}%"))
    shared = [_file_out(db, file_row, link.role, False, link) for file_row, link in db.execute(stmt.order_by(MfgFile.title)).all()]
    overrides = []
    if variant_id is not None:
        variant = db.get(MfgProductVariant, variant_id)
        if variant is None or variant.product_id != product_id:
            raise ProductError("Variant not found", 404)
        rows = db.execute(
            select(MfgFile, MfgVariantFile).join(MfgVariantFile, MfgVariantFile.file_id == MfgFile.id).where(MfgVariantFile.variant_id == variant_id)
        ).all()
        overrides = [_file_out(db, file_row, link.role, False, link) for file_row, link in rows]
    overridden = {item["role"] for item in overrides}
    inherited = [dict(item, inherited=True) for item in shared if item["role"] not in overridden]
    return {"shared": shared, "overrides": overrides, "effective": inherited + overrides}


def _organization_stage(value: str | None) -> str:
    stage = (value or "").strip().lower()
    if stage not in ORGANIZATION_STAGES:
        raise ProductError("Choose Production, In work, or Archive")
    return stage


def attach_product_file(db: Session, product_id: UUID, file_id: UUID, role: str, actor_id, organization_stage: str | None = None, *, commit: bool = True) -> None:
    if db.get(MfgFile, file_id) is None:
        raise ProductError("File not found", 404)
    clean = _role(role)
    stage = _organization_stage(organization_stage) if organization_stage else None
    existing = db.scalar(
        select(MfgProductFile).where(MfgProductFile.product_id == product_id, MfgProductFile.file_id == file_id, MfgProductFile.role == clean)
    )
    if existing is None:
        db.add(MfgProductFile(product_id=product_id, file_id=file_id, role=clean, organization_stage=stage))
        product = _product(db, product_id)
        enabled = list(product.enabled_subjects or [])
        if clean not in enabled:
            product.enabled_subjects = enabled + [clean]
        _audit(db, product_id, actor_id, "file_linked", {"file_id": str(file_id), "role": clean, "organization_stage": stage})
        if commit:
            db.commit()
        else:
            db.flush()


def attach_variant_file(db: Session, product_id: UUID, variant_id: UUID, file_id: UUID, role: str, actor_id) -> None:
    variant = db.get(MfgProductVariant, variant_id)
    if variant is None or variant.product_id != product_id:
        raise ProductError("Variant not found", 404)
    if db.get(MfgFile, file_id) is None:
        raise ProductError("File not found", 404)
    clean = _role(role)
    existing = db.scalar(
        select(MfgVariantFile).where(MfgVariantFile.variant_id == variant_id, MfgVariantFile.file_id == file_id, MfgVariantFile.role == clean)
    )
    if existing is None:
        db.add(MfgVariantFile(variant_id=variant_id, file_id=file_id, role=clean))
        _audit(db, product_id, actor_id, "variant_file_linked", {"variant_id": str(variant_id), "file_id": str(file_id), "role": clean})
        db.commit()


def _category_for_upload(db: Session, category_id: int | None, folder: str) -> MfgFileCategory:
    category = db.get(MfgFileCategory, category_id) if category_id is not None else None
    if category is None:
        code = suggest_category_code(folder) or "document"
        category = db.scalar(select(MfgFileCategory).where(MfgFileCategory.code == code))
    if category is None:
        raise ProductError("Unknown file category")
    return category


def upload_product_file(
    db, client, roots, product_id, filename, payload, folder, category_id, description, tags, role, actor_id, organization_stage: str | None = None
):
    row = _product(db, product_id)
    if not row.dropbox_path:
        raise ProductError("Link or create the product Dropbox folder before uploading", 409)
    relative = (folder or "").strip().strip("/")
    if not relative:
        raise ProductError("Choose the product directory for this file")
    destination = enforce_roots(f"{row.dropbox_path.rstrip('/')}/{relative}", roots)
    if not destination.startswith(row.dropbox_path.rstrip("/")):
        raise ProductError("That directory is outside this product folder", 403)
    stage = _organization_stage(organization_stage or "in_work")
    leaf = (filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    target = f"{destination.rstrip('/')}/{leaf}"
    try:
        existing = client.metadata(target)
    except DropboxApiError as exc:
        if "not_found" not in str(exc).lower():
            raise ProductError("The destination folder could not be checked") from exc
        existing = None
    if existing and existing.get(".tag") == "file":
        raise ProductError("A file with that name is already in this folder. Upload it as a new version instead.", 409)
    category = _category_for_upload(db, category_id, relative)
    file_row, _version = store_new_bytes(db, client, roots, filename, payload, category, description, tags, actor_id, destination=destination)
    attach_product_file(db, product_id, file_row.id, role, actor_id, organization_stage=stage)
    return file_row


def upload_new_version(db, client, roots, product_id, link_id, scope, filename, payload, actor_id):
    """Add a draft version beside the current Dropbox file. Approved pins are left alone."""
    link = _link_for_product(db, product_id, link_id, scope)
    row = _product(db, product_id)
    if not row.dropbox_path:
        raise ProductError("Link or create the product Dropbox folder before uploading", 409)
    file_row = db.get(MfgFile, link.file_id)
    if file_row is None:
        raise ProductError("File not found", 404)
    _label, folder = subject_folder(link.role)
    destination = enforce_roots(f"{row.dropbox_path.rstrip('/')}/{folder}", roots)
    if not destination.startswith(row.dropbox_path.rstrip("/")):
        raise ProductError("That directory is outside this product folder", 403)
    from app.mfg.linking import add_version_bytes

    version = add_version_bytes(db, client, roots, file_row, filename, payload, actor_id, destination)
    _audit(db, product_id, actor_id, "file_version_uploaded", {"file_id": str(file_row.id), "version_id": str(version.id)})
    db.commit()
    return version


CUT_FOLDER = "05 - Cutting/Cut Files"


def list_cut_files(db: Session, product_id: UUID) -> list[dict]:
    revision_id = db.scalar(
        select(MfgProductRelease.revision_id)
        .where(MfgProductRelease.product_id == product_id)
        .order_by(MfgProductRelease.approved_at.desc(), MfgProductRelease.id.desc())
        .limit(1)
    )
    if revision_id is None:
        return []
    rows = db.execute(
        select(MfgFile, MfgFileVersion, MfgProductFile)
        .join(MfgFileVersion, MfgFileVersion.file_id == MfgFile.id)
        .join(MfgRevisionFile, MfgRevisionFile.file_version_id == MfgFileVersion.id)
        .join(MfgProductFile, (MfgProductFile.file_id == MfgFile.id) & (MfgProductFile.role == MfgRevisionFile.role))
        .where(
            MfgRevisionFile.revision_id == revision_id,
            MfgRevisionFile.role.in_(("lightburn", "cutting")),
            MfgFileVersion.approved_at.is_not(None),
            MfgProductFile.product_id == product_id,
            MfgProductFile.organization_stage.is_distinct_from("archive"),
        )
        .order_by(MfgFile.title)
    ).all()
    return [_file_out(db, file, link.role, False, link, version) for file, version, link in rows]


def adopt_cut_files(db, client, roots, product_id, actor_id) -> list[dict]:
    """Link LightBurn files already sitting in the product cut-files folder. Nothing is moved."""
    row = _product(db, product_id)
    if row.dropbox_path and client is not None:
        folder = f"{row.dropbox_path.rstrip('/')}/{CUT_FOLDER}"
        try:
            folder = enforce_roots(folder, roots)
            entries = client.list_folder(folder, recursive=False)
        except (PathRejected, DropboxApiError, LinkError):
            entries = []
        for entry in entries:
            if entry.get(".tag") != "file":
                continue
            name = entry.get("name") or ""
            if not name.lower().endswith((".lbrn", ".lbrn2")):
                continue
            path = entry.get("path_display") or ""
            remote_id = entry.get("id") or ""
            if not path or not remote_id:
                continue
            try:
                link_paths(db, client, [path], roots=roots, category_id=None, description="", tags=[], user_id=actor_id, recursive=False)
            except (LinkError, PathRejected, DropboxApiError):
                continue
            remote = db.scalar(select(MfgRemoteFile).where(MfgRemoteFile.remote_id == remote_id).limit(1))
            if remote is None:
                continue
            version = db.get(MfgFileVersion, remote.file_version_id)
            if version is not None:
                attach_product_file(db, product_id, version.file_id, "lightburn", actor_id)
    return list_cut_files(db, product_id)


def link_product_files(db, client, roots, product_id, paths, role, actor_id, organization_stage: str | None = None) -> dict:
    row = _product(db, product_id)
    if not row.dropbox_path:
        raise ProductError("Link or create the product Dropbox folder first", 409)
    prefix = row.dropbox_path.rstrip("/")
    for path in paths:
        folder = enforce_roots(path, roots)
        if not folder.startswith(prefix):
            raise ProductError("Only files already inside this product folder can be linked", 403)
    result = link_paths(db, client, paths, roots=roots, category_id=None, description="", tags=[], user_id=actor_id, recursive=False)
    clean = _role(role)
    stage = _organization_stage(organization_stage) if organization_stage else None
    for path in paths:
        remote = db.scalar(select(MfgRemoteFile).where(MfgRemoteFile.path == path))
        if remote is None:
            continue
        version = db.get(MfgFileVersion, remote.file_version_id)
        if version is not None:
            attach_product_file(db, product_id, version.file_id, clean, actor_id, organization_stage=stage)
    return result


def where_used(db: Session, file_id: UUID) -> dict:
    products = db.execute(
        select(MfgProduct.id, MfgProduct.code, MfgProductFile.role)
        .join(MfgProductFile, MfgProductFile.product_id == MfgProduct.id)
        .where(MfgProductFile.file_id == file_id)
    ).all()
    variants = db.execute(
        select(MfgProductVariant.id, MfgProductVariant.sku, MfgVariantFile.role, MfgProductVariant.product_id)
        .join(MfgVariantFile, MfgVariantFile.variant_id == MfgProductVariant.id)
        .where(MfgVariantFile.file_id == file_id)
    ).all()
    return {
        "products": [{"id": item.id, "code": item.code, "role": item.role} for item in products],
        "variants": [{"id": item.id, "sku": item.sku, "role": item.role, "product_id": item.product_id} for item in variants],
    }


def relate_versions(db: Session, product_id: UUID, source_version_id: UUID, derived_version_id: UUID, actor_id) -> None:
    _product(db, product_id)
    if source_version_id == derived_version_id:
        raise ProductError("A file cannot be derived from itself")
    source = db.get(MfgFileVersion, source_version_id)
    derived = db.get(MfgFileVersion, derived_version_id)
    if source is None or derived is None:
        raise ProductError("Both file versions must already exist", 404)
    db.add(MfgFileRelation(source_version_id=source.id, derived_version_id=derived.id, created_by=actor_id))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ProductError("Those versions are already related", 409) from exc
    _audit(db, product_id, actor_id, "file_relation", {"source": str(source_version_id), "derived": str(derived_version_id)})
    db.commit()


def sync_product(db: Session, client: DropboxClient, product_id: UUID, actor_id):
    row = _product(db, product_id)
    if not row.dropbox_path:
        raise ProductError("This product has no Dropbox folder", 409)
    run = synchronize(db, client, [row.dropbox_path], actor_id)
    row.sync_status = run.status
    row.sync_error = run.error
    db.commit()
    return run


def list_revisions(db: Session, product_id: UUID) -> list[MfgProductRevision]:
    _product(db, product_id)
    return list(
        db.scalars(select(MfgProductRevision).where(MfgProductRevision.product_id == product_id).order_by(MfgProductRevision.revision_number)).all()
    )


def create_revision(db: Session, product_id: UUID, description: str | None, change_notes: str | None, actor_id) -> MfgProductRevision:
    product = _product(db, product_id)
    revision = _open_draft(db, product, actor_id, change_notes or "New draft")
    if description is not None and revision.status == "draft":
        revision.description = description
    _audit(db, product_id, actor_id, "revision_draft", {"revision_number": revision.revision_number})
    db.commit()
    db.refresh(revision)
    return revision


def update_revision(db: Session, product_id: UUID, revision_id: UUID, payload: dict, actor_id) -> MfgProductRevision:
    revision = db.get(MfgProductRevision, revision_id)
    if revision is None or revision.product_id != product_id:
        raise ProductError("Revision not found", 404)
    if revision.status in {"approved", "superseded", "archived"}:
        raise ProductError("An approved revision is kept as it was. Create a new draft.", 409)
    if "description" in payload:
        revision.description = payload.get("description") or None
    if "change_notes" in payload:
        revision.change_notes = payload.get("change_notes") or None
    if payload.get("status") == "in_review" and revision.status == "draft":
        revision.status = "in_review"
    elif payload.get("status") == "draft" and revision.status == "in_review":
        revision.status = "draft"
    elif payload.get("status") == "archived" and revision.status in {"draft", "in_review"}:
        revision.status = "archived"
    elif "status" in payload and payload.get("status") not in {None, revision.status}:
        raise ProductError("That revision status change is not available", 409)
    _audit(db, product_id, actor_id, "revision_updated", {"revision_number": revision.revision_number})
    db.commit()
    return revision


def approve_revision(db: Session, client: DropboxClient | None, product_id: UUID, revision_id: UUID, actor_id) -> MfgProductRevision:
    product = _product(db, product_id)
    revision = db.get(MfgProductRevision, revision_id)
    if revision is None or revision.product_id != product_id:
        raise ProductError("Revision not found", 404)
    if revision.status not in {"draft", "in_review"}:
        raise ProductError("Only a draft or in-review revision can be approved", 409)
    from app.mfg.linking import archive_if_remote

    pins = []
    for link in db.scalars(
        select(MfgProductFile).where(
            MfgProductFile.product_id == product_id,
            MfgProductFile.organization_stage.is_distinct_from("archive"),
        )
    ):
        version = db.scalar(
            select(MfgFileVersion)
            .where(MfgFileVersion.file_id == link.file_id, MfgFileVersion.status == "approved")
            .order_by(MfgFileVersion.version_number.desc())
            .limit(1)
        )
        if version is None:
            file = db.get(MfgFile, link.file_id)
            raise ProductError(f"Approve a file version for {file.title} before approving the product revision.", 409)
        pins.append((version, link.role))
    for version, _role in pins:
        archive_if_remote(db, client, version)
    for previous in db.scalars(
        select(MfgProductRevision).where(MfgProductRevision.product_id == product_id, MfgProductRevision.status == "approved")
    ).all():
        previous.status = "superseded"
    revision.status = "approved"
    revision.snapshot = _snapshot(product)
    revision.approved_by = actor_id
    revision.approved_at = datetime.now(timezone.utc)
    revision.effective_at = revision.effective_at or revision.approved_at
    for version, role in pins:
        db.add(MfgRevisionFile(revision_id=revision.id, file_version_id=version.id, role=role))
    from app.mfg.development import snapshot_requirements

    snapshot_requirements(db, revision)
    _audit(db, product_id, actor_id, "revision_approved", {"revision_number": revision.revision_number, "files": len(pins)})
    db.commit()
    return revision


def revision_pins(db: Session, product_id: UUID, revision_id: UUID) -> list[MfgRevisionFile]:
    revision = db.get(MfgProductRevision, revision_id)
    if revision is None or revision.product_id != product_id:
        raise ProductError("Revision not found", 404)
    return list(db.scalars(select(MfgRevisionFile).where(MfgRevisionFile.revision_id == revision_id)).all())


def retail_catalog(db: Session) -> list[dict]:
    products = list(db.scalars(select(Product).options(selectinload(Product.variants)).order_by(Product.name)).all())
    return [
        {
            "id": product.id,
            "name": product.name,
            "sku": product.sku,
            "slug": product.slug,
            "variants": [{"id": variant.id, "label": variant.label, "slug": variant.variant_slug} for variant in product.variants],
        }
        for product in products
    ]


def link_retail_product(db: Session, product_id: UUID, retail_product_id: int, actor_id) -> None:
    _product(db, product_id)
    if db.get(Product, retail_product_id) is None:
        raise ProductError("Retail product not found", 404)
    db.add(MfgProductRetailLink(product_id=product_id, retail_product_id=retail_product_id))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ProductError("That retail product is already linked", 409) from exc
    _audit(db, product_id, actor_id, "retail_linked", {"retail_product_id": retail_product_id})
    db.commit()


def link_retail_variant(db: Session, product_id: UUID, variant_id: UUID, retail_variant_id: int, actor_id) -> None:
    variant = db.get(MfgProductVariant, variant_id)
    if variant is None or variant.product_id != product_id:
        raise ProductError("Variant not found", 404)
    retail = db.get(ProductVariant, retail_variant_id)
    if retail is None:
        raise ProductError("Retail variant not found", 404)
    linked = db.scalar(
        select(MfgProductRetailLink).where(
            MfgProductRetailLink.product_id == product_id,
            MfgProductRetailLink.retail_product_id == retail.product_id,
        )
    )
    if linked is None:
        raise ProductError("Link the retail product before linking one of its variants", 409)
    db.add(MfgVariantRetailLink(variant_id=variant_id, retail_variant_id=retail_variant_id))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ProductError("That retail variant is already linked", 409) from exc
    _audit(db, product_id, actor_id, "retail_variant_linked", {"variant_id": str(variant_id), "retail_variant_id": retail_variant_id})
    db.commit()


def link_customer(db: Session, product_id: UUID, customer_id: UUID, notes: str | None, actor_id) -> None:
    _product(db, product_id)
    if db.get(MfgBrandingCustomer, customer_id) is None:
        raise ProductError("Branding customer not found", 404)
    db.add(MfgProductCustomer(product_id=product_id, customer_id=customer_id, notes=notes or None))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ProductError("That customer is already linked to this product", 409) from exc
    _audit(db, product_id, actor_id, "customer_linked", {"customer_id": str(customer_id)})
    db.commit()


def set_organization_stage(db: Session, product_id: UUID, stage: str, notes: str | None, actor_id) -> MfgProduct:
    """Move a product between filing stages. Lifecycle, approval, price, and stock stay as they are."""
    row = _product(db, product_id)
    chosen = _organization_stage(stage)
    previous = row.organization_stage
    row.organization_stage = chosen
    _audit(
        db,
        product_id,
        actor_id,
        "organization_stage",
        {"previous": previous, "stage": chosen, "notes": (notes or "").strip() or None},
    )
    db.commit()
    return row


def _link_for_product(db: Session, product_id: UUID, link_id: UUID, scope: str):
    if scope == "variant":
        link = db.get(MfgVariantFile, link_id)
        if link is None:
            raise ProductError("File association not found", 404)
        variant = db.get(MfgProductVariant, link.variant_id)
        if variant is None or variant.product_id != product_id:
            raise ProductError("File association not found", 404)
        return link
    link = db.get(MfgProductFile, link_id)
    if link is None or link.product_id != product_id:
        raise ProductError("File association not found", 404)
    return link


def _approved_release_warning(db: Session, file_id: UUID) -> str | None:
    pinned = db.scalar(
        select(MfgRevisionFile.id)
        .join(MfgFileVersion, MfgFileVersion.id == MfgRevisionFile.file_version_id)
        .join(MfgProductRevision, MfgProductRevision.id == MfgRevisionFile.revision_id)
        .where(MfgFileVersion.file_id == file_id, MfgProductRevision.status == "approved")
    )
    if pinned is None:
        return None
    return "An approved manufacturing release still references this file. Archiving the association does not change that release."


def set_file_stage(db: Session, product_id: UUID, link_id: UUID, scope: str, stage: str, notes: str | None, actor_id) -> dict:
    link = _link_for_product(db, product_id, link_id, scope)
    chosen = _organization_stage(stage)
    previous = link.organization_stage
    warning = _approved_release_warning(db, link.file_id) if chosen == "archive" else None
    link.organization_stage = chosen
    _audit(
        db,
        product_id,
        actor_id,
        "file_organization_stage",
        {
            "link_id": str(link.id),
            "file_id": str(link.file_id),
            "scope": "variant" if scope == "variant" else "product",
            "previous": previous,
            "stage": chosen,
            "notes": (notes or "").strip() or None,
            "warning": warning,
        },
    )
    db.commit()
    return {"link_id": link.id, "file_id": link.file_id, "previous": previous, "organization_stage": chosen, "warning": warning}


def set_file_stages(db: Session, product_id: UUID, items: list[dict], stage: str, notes: str | None, actor_id) -> dict:
    chosen = _organization_stage(stage)
    changed = []
    failures = []
    for item in items:
        try:
            link_id = UUID(str(item.get("link_id")))
        except (TypeError, ValueError):
            failures.append({"link_id": item.get("link_id"), "error": "Unknown file association"})
            continue
        try:
            changed.append(set_file_stage(db, product_id, link_id, item.get("scope") or "product", chosen, notes, actor_id))
        except ProductError as exc:
            failures.append({"link_id": str(link_id), "error": str(exc)})
    return {"stage": chosen, "changed": changed, "failures": failures}


def file_dashboard(db: Session, product_id: UUID, stage: str) -> dict:
    chosen = _organization_stage(stage)
    bundle = product_files(db, product_id)
    variant_rows = db.execute(
        select(MfgFile, MfgVariantFile)
        .join(MfgVariantFile, MfgVariantFile.file_id == MfgFile.id)
        .join(MfgProductVariant, MfgProductVariant.id == MfgVariantFile.variant_id)
        .where(MfgProductVariant.product_id == product_id)
    ).all()
    variant_items = [_file_out(db, file_row, link.role, False, link) for file_row, link in variant_rows]
    rows = []
    seen = set()
    for item in bundle["shared"] + variant_items:
        key = (item["scope"], str(item["link_id"]))
        if key in seen:
            continue
        seen.add(key)
        rows.append(item)
    counts = {name: sum(1 for item in rows if item["organization_stage"] == name) for name in ORGANIZATION_STAGES}
    unassigned = [item for item in rows if not item["organization_stage"]]
    grouped = []
    subject_counts = {}
    subject_roles = {role for role, _label, _folder in SUBJECTS}
    for item in rows:
        role = item["role"]
        item["subject"] = "lightburn" if role == "cutting" else role if role in subject_roles else "other"
    for role, label, folder in SUBJECTS:
        subject_rows = [item for item in rows if item["subject"] == role]
        files = [item for item in subject_rows if item["organization_stage"] == chosen]
        subject_counts[role] = {
            name: sum(1 for item in subject_rows if item["organization_stage"] == name)
            for name in ORGANIZATION_STAGES
        }
        grouped.append({"role": role, "label": label, "folder": folder, "count": len(files), "files": files})
    return {"stage": chosen, "counts": counts, "subject_counts": subject_counts, "unassigned": unassigned, "subjects": grouped}


def unlink_file(db: Session, product_id: UUID, link_id: UUID, scope: str, actor_id) -> None:
    """Remove this product's association. The stored file and its Dropbox object stay."""
    link = _link_for_product(db, product_id, link_id, scope)
    file_id = link.file_id
    db.delete(link)
    _audit(db, product_id, actor_id, "file_unlinked", {"link_id": str(link_id), "file_id": str(file_id), "scope": scope})
    db.commit()


def set_file_description(db: Session, product_id: UUID, link_id: UUID, scope: str, description: str, actor_id) -> None:
    link = _link_for_product(db, product_id, link_id, scope)
    file_row = db.get(MfgFile, link.file_id)
    if file_row is None:
        raise ProductError("File not found", 404)
    file_row.description = (description or "").strip() or None
    _audit(db, product_id, actor_id, "file_description", {"file_id": str(file_row.id)})
    db.commit()


def subject_folder(role: str) -> tuple[str, str]:
    clean = _role(role)
    if clean == "cutting":
        clean = "lightburn"
    for code, label, folder in SUBJECTS:
        if code == clean:
            return label, folder
    return "Other product files", "99 - Archive"


def summary(db: Session) -> dict:
    return {
        "products": int(db.scalar(select(func.count(MfgProduct.id)).where(MfgProduct.status != "archived")) or 0),
        "variants": int(db.scalar(select(func.count(MfgProductVariant.id))) or 0),
        "categories": int(db.scalar(select(func.count(MfgProductCategory.id)).where(MfgProductCategory.status == "active")) or 0),
        "planned": list(PLANNED),
    }
