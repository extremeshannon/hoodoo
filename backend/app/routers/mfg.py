"""Manufacturing API and staff page. Shop routes are not registered here."""

from __future__ import annotations

import csv
import hashlib
import io
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, HTMLResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session, selectinload

from app.config import Settings, get_settings
from app.database import get_db
from app.deps import oauth2_scheme, user_from_bearer_or_session
from app.mfg.deps import IMPLEMENTED_SECTIONS, permission_codes, require_mfg, require_mfg_member, user_can
from app.mfg.models import (
    MfgFile,
    MfgFileAssociation,
    MfgFileCategory,
    MfgFileRelation,
    MfgFileVersion,
    MfgStorageLocation,
    MfgSupplier,
    MfgTag,
    MfgUnit,
)
from app.mfg.storage import (
    StorageError,
    discard_new_blob,
    download_headers,
    extension_of,
    original_filename,
    safe_storage_path,
    storage_root,
    write_upload,
)
from app.models import User

router = APIRouter(prefix="/mfg", tags=["manufacturing"])
page_router = APIRouter(tags=["manufacturing-pages"])
TPL = Path(__file__).resolve().parent.parent / "templates" / "mfg"

ASSOCIATION_TYPES = {"supplier", "storage_location"}
LOCKED = {"approved", "superseded"}


class StatusIn(BaseModel):
    status: str = Field(..., max_length=20)


class FilePatch(BaseModel):
    title: str | None = Field(None, max_length=255)
    description: str | None = None
    tags: list[str] | None = None


class BulkCategoryIn(BaseModel):
    file_ids: list[UUID] = Field(..., min_length=1, max_length=100)
    category_id: int


class RelationIn(BaseModel):
    source_version_id: UUID
    derived_version_id: UUID


class AssociationIn(BaseModel):
    file_version_id: UUID
    subject_type: str = Field(..., max_length=40)
    subject_id: UUID
    relationship: str = Field("reference", max_length=40)


class SupplierIn(BaseModel):
    code: str | None = Field(None, max_length=80)
    name: str = Field(..., min_length=1, max_length=255)
    contact_name: str | None = Field(None, max_length=255)
    email: str | None = Field(None, max_length=320)
    phone: str | None = Field(None, max_length=40)
    address: str | None = None
    notes: str | None = None
    active: bool = True


class LocationIn(BaseModel):
    code: str = Field(..., min_length=1, max_length=80)
    name: str = Field(..., min_length=1, max_length=255)
    kind: str = Field("bin", max_length=20)
    parent_id: UUID | None = None
    notes: str | None = None
    active: bool = True


class LimitIn(BaseModel):
    max_bytes: int = Field(..., gt=0, le=2 * 1024 * 1024 * 1024)


def _http(exc: StorageError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


def _integrity(exc: IntegrityError | ProgrammingError) -> HTTPException:
    message = str(getattr(exc, "orig", exc))
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=message.split("\n")[0][:300])


def _root() -> Path:
    try:
        return storage_root(get_settings().mfg_storage_root)
    except StorageError as exc:
        raise _http(exc) from exc


def _codes(db: Session, user: User) -> set[str]:
    return permission_codes(db, user.id)


def _version_out(row: MfgFileVersion) -> dict:
    return {
        "id": row.id,
        "file_id": row.file_id,
        "version_number": row.version_number,
        "revision_label": row.revision_label,
        "status": row.status,
        "file_role": row.file_role,
        "original_filename": row.original_filename,
        "mime_type": row.mime_type,
        "byte_size": row.byte_size,
        "sha256": row.sha256.strip() if isinstance(row.sha256, str) else row.sha256,
        "storage_key": row.storage_key,
        "uploaded_at": row.uploaded_at,
        "approved_at": row.approved_at,
        "notes": row.notes,
    }


def _file_out(row: MfgFile, *, duplicate: bool = False) -> dict:
    versions = list(row.versions or [])
    latest = versions[-1] if versions else None
    return {
        "id": row.id,
        "title": row.title,
        "description": row.description,
        "category_id": row.category_id,
        "category_code": row.category.code if row.category else None,
        "category_name": row.category.name if row.category else None,
        "tags": [tag.name for tag in row.tags],
        "created_at": row.created_at,
        "updated_at": row.updated_at,
        "latest": _version_out(latest) if latest else None,
        "version_count": len(versions),
        "duplicate": duplicate,
    }


def _load_file(db: Session, file_id: UUID) -> MfgFile:
    row = db.scalar(
        select(MfgFile)
        .where(MfgFile.id == file_id)
        .options(
            selectinload(MfgFile.versions),
            selectinload(MfgFile.tags),
            selectinload(MfgFile.category),
        )
    )
    if not row:
        raise HTTPException(status_code=404, detail="File not found")
    return row


def _category(db: Session, category_id: int) -> MfgFileCategory:
    row = db.get(MfgFileCategory, category_id)
    if not row:
        raise HTTPException(status_code=400, detail="Unknown file category")
    return row


def _normalize_tags(raw: list[str] | str | None) -> list[str]:
    if raw is None:
        return []
    parts = raw if isinstance(raw, list) else raw.split(",")
    names: list[str] = []
    for part in parts:
        name = " ".join(str(part).strip().lower().split())
        if not name:
            continue
        if len(name) > 80:
            raise HTTPException(status_code=400, detail="Tag is too long")
        if name not in names:
            names.append(name)
    return names[:40]


def _set_tags(db: Session, row: MfgFile, names: list[str]) -> None:
    tags: list[MfgTag] = []
    for name in names:
        tag = db.scalar(select(MfgTag).where(MfgTag.name == name))
        if tag is None:
            tag = MfgTag(name=name)
            db.add(tag)
            db.flush()
        tags.append(tag)
    row.tags = tags


def _limit(category: MfgFileCategory) -> int:
    ceiling = int(get_settings().mfg_upload_ceiling_bytes)
    return min(int(category.max_bytes), ceiling)


async def _accept_upload(db: Session, upload: UploadFile, category: MfgFileCategory):
    filename = original_filename(upload.filename)
    try:
        ext = extension_of(filename)
    except StorageError as exc:
        raise _http(exc) from exc
    allowed = {item.lower() for item in (category.extensions or [])}
    if ext not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f".{ext} is not accepted in {category.name}",
        )
    root = _root()
    created = False
    key = ""
    try:
        digest, size, key, created, mime = await write_upload(root, upload, _limit(category), ext)
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:h))"), {"h": digest})
        return filename, ext, digest, size, key, created, mime, root
    except StorageError as exc:
        raise _http(exc) from exc
    except Exception:
        discard_new_blob(root, key, created)
        raise


@router.get("/me")
def mfg_me(db: Session = Depends(get_db), user: User = Depends(require_mfg_member()), settings: Settings = Depends(get_settings)):
    from app.mfg.forge_lifecycle import is_forge_owner

    codes = _codes(db, user)
    sections = dict(IMPLEMENTED_SECTIONS)
    if not user_can(codes, "mfg.view"):
        for key in list(sections):
            sections[key] = False
    sections["products"] = sections["products"] and (user_can(codes, "mfg.products") or user_can(codes, "mfg.registry"))
    sections["purchasing"] = sections["purchasing"] and user_can(codes, "mfg.purchasing")
    sections["sales"] = sections["sales"] and user_can(codes, "mfg.sales")
    sections["inventory"] = sections["inventory"] and user_can(codes, "mfg.inventory")
    sections["reports"] = sections["reports"] and user_can(codes, "mfg.costs")
    sections["settings"] = bool(user_can(codes, "mfg.admin") or "mfg.backup" in codes)
    return {
        "id": user.id,
        "email": user.email,
        "username": user.username,
        "shop_role": user.role,
        "permissions": sorted(codes),
        "sections": sections,
        "can_download": user_can(codes, "mfg.download"),
        "can_upload": user_can(codes, "mfg.files"),
        "can_edit": user_can(codes, "mfg.edit"),
        "can_approve": user_can(codes, "mfg.approve"),
        "can_admin": user_can(codes, "mfg.admin"),
        "can_backup": "mfg.backup" in codes,
        "forge_owner": is_forge_owner(user, settings),
    }


@router.get("/summary")
def mfg_summary(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.view"))):
    files = db.scalar(select(func.count()).select_from(MfgFile)) or 0
    assigned = db.scalar(
        select(func.count(func.distinct(MfgFileVersion.file_id)))
        .join(MfgFileAssociation, MfgFileAssociation.file_version_id == MfgFileVersion.id)
    ) or 0
    return {
        "files": int(files),
        "unassigned": int(files) - int(assigned),
        "suppliers": int(db.scalar(select(func.count()).select_from(MfgSupplier)) or 0),
        "locations": int(db.scalar(select(func.count()).select_from(MfgStorageLocation)) or 0),
        "sections": IMPLEMENTED_SECTIONS,
    }


@router.get("/units")
def list_units(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.view"))):
    rows = db.scalars(select(MfgUnit).order_by(MfgUnit.id)).all()
    return [
        {
            "code": row.code,
            "name": row.name,
            "system": row.system,
            "dimension": row.dimension,
            "to_base_factor": str(row.to_base_factor),
        }
        for row in rows
    ]


@router.get("/file-categories")
def list_categories(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.view"))):
    rows = db.scalars(select(MfgFileCategory).order_by(MfgFileCategory.id)).all()
    return [
        {
            "id": row.id,
            "code": row.code,
            "name": row.name,
            "extensions": list(row.extensions or []),
            "max_bytes": row.max_bytes,
        }
        for row in rows
    ]


@router.patch("/file-categories/{category_id}")
def patch_category_limit(
    category_id: int,
    body: LimitIn,
    db: Session = Depends(get_db),
    _: User = Depends(require_mfg("mfg.admin")),
):
    row = _category(db, category_id)
    row.max_bytes = body.max_bytes
    db.commit()
    return {"id": row.id, "max_bytes": row.max_bytes}


@router.get("/files")
def list_files(
    q: str | None = None,
    tag: str | None = None,
    category_id: int | None = None,
    unassigned: bool = False,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(require_mfg("mfg.view")),
):
    stmt = select(MfgFile).options(
        selectinload(MfgFile.versions),
        selectinload(MfgFile.tags),
        selectinload(MfgFile.category),
    )
    if category_id is not None:
        stmt = stmt.where(MfgFile.category_id == category_id)
    if tag:
        stmt = stmt.where(MfgFile.tags.any(MfgTag.name == tag.strip().lower()))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                MfgFile.title.ilike(like),
                MfgFile.description.ilike(like),
                MfgFile.versions.any(MfgFileVersion.original_filename.ilike(like)),
                MfgFile.tags.any(MfgTag.name.ilike(like)),
            )
        )
    if unassigned:
        assigned_ids = select(MfgFileVersion.file_id).join(
            MfgFileAssociation, MfgFileAssociation.file_version_id == MfgFileVersion.id
        )
        stmt = stmt.where(MfgFile.id.not_in(assigned_ids))
    stmt = stmt.order_by(MfgFile.updated_at.desc()).offset(offset).limit(limit)
    return [_file_out(row) for row in db.scalars(stmt).unique().all()]


async def _upload_dropbox_files(category_id, description, tags, files, db, user):
    from app.mfg.connections import client_for, roots_for
    from app.mfg.linking import LinkError, store_new_bytes
    from app.mfg.secrets import SecretError

    category = _category(db, category_id)
    names = _normalize_tags(tags)
    try:
        client = client_for(db, "manufacturing")
        roots = roots_for(db)
    except SecretError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    results = []
    for upload in files:
        payload = await upload.read()
        try:
            file_row, _version = store_new_bytes(
                db,
                client,
                roots,
                upload.filename or "upload",
                payload,
                category,
                description,
                names,
                user.id,
            )
        except (LinkError, Exception) as exc:
            status_code = getattr(exc, "status_code", 400)
            raise HTTPException(status_code=status_code, detail=str(exc)[:300]) from exc
        results.append(_file_out(_load_file(db, file_row.id)))
    return {"items": results}


@router.post("/files", status_code=status.HTTP_201_CREATED)
async def upload_files(
    category_id: int = Form(...),
    description: str = Form(""),
    tags: str = Form(""),
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.files")),
):
    if not files:
        raise HTTPException(status_code=400, detail="Choose at least one file")
    if len(files) > 40:
        raise HTTPException(status_code=400, detail="Upload at most 40 files at once")
    from app.mfg.models import MfgStoragePolicy

    policy = db.get(MfgStoragePolicy, 1)
    if policy is not None and policy.default_provider == "dropbox":
        return await _upload_dropbox_files(category_id, description, tags, files, db, user)
    category = _category(db, category_id)
    names = _normalize_tags(tags)
    results = []
    for upload in files:
        filename, _ext, digest, size, key, created, mime, root = await _accept_upload(db, upload, category)
        try:
            found = db.execute(
                select(MfgFileVersion.file_id).where(MfgFileVersion.sha256 == digest).limit(1)
            ).first()
            if found:
                existing_file_id = found[0]
                db.rollback()
                results.append(_file_out(_load_file(db, existing_file_id), duplicate=True))
                continue
            row = MfgFile(
                category_id=category.id,
                title=filename,
                description=description.strip() or None,
                created_by=user.id,
            )
            db.add(row)
            db.flush()
            _set_tags(db, row, names)
            db.add(
                MfgFileVersion(
                    file_id=row.id,
                    version_number=1,
                    revision_label="1",
                    status="draft",
                    file_role="master_source",
                    original_filename=filename,
                    storage_key=key,
                    mime_type=mime,
                    byte_size=size,
                    sha256=digest,
                    uploaded_by=user.id,
                )
            )
            db.commit()
            results.append(_file_out(_load_file(db, row.id)))
        except Exception:
            db.rollback()
            discard_new_blob(root, key, created)
            raise
    return {"items": results}


@router.get("/files/{file_id}")
def get_file(file_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.view"))):
    row = _load_file(db, file_id)
    payload = _file_out(row)
    payload["versions"] = [_version_out(item) for item in row.versions]
    return payload


@router.patch("/files/{file_id}")
def patch_file(
    file_id: UUID,
    body: FilePatch,
    db: Session = Depends(get_db),
    _: User = Depends(require_mfg("mfg.edit")),
):
    row = _load_file(db, file_id)
    if any(item.status in LOCKED for item in row.versions):
        raise HTTPException(status_code=409, detail="Approved files keep their title, description, and tags")
    if body.title is not None:
        row.title = body.title.strip() or row.title
    if body.description is not None:
        row.description = body.description.strip() or None
    if body.tags is not None:
        _set_tags(db, row, _normalize_tags(body.tags))
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    return _file_out(_load_file(db, file_id))


@router.post("/files/categorize")
def categorize_files(
    body: BulkCategoryIn,
    db: Session = Depends(get_db),
    _: User = Depends(require_mfg("mfg.files")),
):
    category = _category(db, body.category_id)
    allowed = {item.lower() for item in category.extensions or []}
    rows = []
    for file_id in body.file_ids:
        row = _load_file(db, file_id)
        if any(item.status in LOCKED for item in row.versions):
            raise HTTPException(status_code=409, detail="Approved files cannot be recategorized")
        latest = row.versions[-1] if row.versions else None
        if latest is None:
            raise HTTPException(status_code=400, detail="File has no version")
        ext = extension_of(latest.original_filename)
        if ext not in allowed:
            raise HTTPException(status_code=400, detail=f"{latest.original_filename} does not belong in {category.name}")
        rows.append(row)
    for row in rows:
        row.category_id = category.id
        row.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"updated": len(rows)}


@router.post("/files/{file_id}/versions", status_code=status.HTTP_201_CREATED)
async def upload_version(
    file_id: UUID,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.files")),
):
    row = _load_file(db, file_id)
    category = row.category
    filename, _ext, digest, size, key, created, mime, root = await _accept_upload(db, file, category)
    try:
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:h))"), {"h": digest})
        number = max((item.version_number for item in row.versions), default=0) + 1
        version = MfgFileVersion(
            file_id=row.id,
            version_number=number,
            revision_label=str(number),
            status="draft",
            file_role="master_source",
            original_filename=filename,
            storage_key=key,
            mime_type=mime,
            byte_size=size,
            sha256=digest,
            uploaded_by=user.id,
        )
        db.add(version)
        db.flush()
        from app.mfg.patterns import flag_source_dependents

        flag_source_dependents(db, row.id, version.id)
        row.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(version)
        return _version_out(version)
    except Exception:
        db.rollback()
        discard_new_blob(root, key, created)
        raise


@router.post("/file-versions/{version_id}/status")
def set_version_status(
    version_id: UUID,
    body: StatusIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.view")),
):
    version = db.get(MfgFileVersion, version_id)
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
    target = body.status.strip()
    codes = _codes(db, user)
    if target == "in_review" and version.status == "draft":
        if not user_can(codes, "mfg.edit"):
            raise HTTPException(status_code=404, detail="Not found")
    elif target == "draft" and version.status == "in_review":
        if not user_can(codes, "mfg.edit"):
            raise HTTPException(status_code=404, detail="Not found")
    elif target == "archived" and version.status in {"draft", "in_review"}:
        if not user_can(codes, "mfg.edit"):
            raise HTTPException(status_code=404, detail="Not found")
    elif target == "approved" and version.status == "in_review":
        if not user_can(codes, "mfg.approve"):
            raise HTTPException(status_code=404, detail="Not found")
        if not version.storage_key or not version.sha256 or version.byte_size <= 0 or not version.original_filename:
            raise HTTPException(status_code=409, detail="Required file content is missing")
        try:
            from app.mfg.connections import client_for
            from app.mfg.linking import archive_if_remote
            from app.mfg.secrets import SecretError

            try:
                remote_client = client_for(db, "manufacturing")
            except SecretError:
                remote_client = None
            archive_if_remote(db, remote_client, version)
        except Exception as exc:
            status_code = getattr(exc, "status_code", 409)
            raise HTTPException(status_code=status_code, detail=str(exc)[:300]) from exc
        previous = db.scalars(
            select(MfgFileVersion).where(
                MfgFileVersion.file_id == version.file_id,
                MfgFileVersion.status == "approved",
                MfgFileVersion.id != version.id,
            )
        ).all()
        for item in previous:
            item.status = "superseded"
        version.approved_by = user.id
        version.approved_at = datetime.now(timezone.utc)
    else:
        raise HTTPException(status_code=409, detail="That status change is not available")
    version.status = target
    try:
        db.commit()
    except (IntegrityError, ProgrammingError) as exc:
        db.rollback()
        raise _integrity(exc) from exc
    db.refresh(version)
    return _version_out(version)


@router.delete("/file-versions/{version_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_version(
    version_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_mfg("mfg.files")),
):
    version = db.get(MfgFileVersion, version_id)
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
    key = version.storage_key
    file_id = version.file_id
    try:
        db.delete(version)
        db.flush()
        remaining = db.scalar(select(func.count()).select_from(MfgFileVersion).where(MfgFileVersion.file_id == file_id))
        if not remaining:
            parent = db.get(MfgFile, file_id)
            if parent:
                db.delete(parent)
        others = db.scalar(
            select(func.count()).select_from(MfgFileVersion).where(MfgFileVersion.storage_key == key)
        )
        db.commit()
    except (IntegrityError, ProgrammingError) as exc:
        db.rollback()
        raise _integrity(exc) from exc
    if not others:
        try:
            safe_storage_path(_root(), key).unlink(missing_ok=True)
        except StorageError:
            pass
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/file-versions/{version_id}/content")
def download_version(
    version_id: UUID,
    request: Request,
    db: Session = Depends(get_db),
    token: str | None = Depends(oauth2_scheme),
):
    user = user_from_bearer_or_session(db, token, request.session)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    if user.role not in ("staff", "admin") or not user_can(permission_codes(db, user.id), "mfg.download"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    return file_version_response(db, version_id)


_REMOTE_CACHE_MAX_BYTES = 2 * 1024 * 1024  # small images only (thumbnails, photographs); never large models
_remote_locks: dict[str, "threading.Lock"] = {}
_remote_locks_guard = threading.Lock()


def _remote_cache_path(remote) -> Path:
    """Cache key is the Dropbox file id and revision, so a changed file can never be served stale."""
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", f"{remote.remote_id}-{remote.rev or 'norev'}")
    return Path(_root()) / "remote-cache" / safe[:180]


def _remote_cache_lock(remote_id: str):
    with _remote_locks_guard:
        return _remote_locks.setdefault(remote_id, threading.Lock())


def _remote_cache_write(path: Path, payload: bytes) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
        tmp.write_bytes(payload)
        os.replace(tmp, path)
    except OSError:
        pass  # a full disk must never fail the request; the bytes are still returned


def file_version_response(db: Session, version_id: UUID):
    """Build the download after the calling route has authorized the exact version."""
    version = db.get(MfgFileVersion, version_id)
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
    try:
        path = safe_storage_path(_root(), version.storage_key)
    except StorageError as exc:
        raise _http(exc) from exc
    if not path.is_file():
        from app.mfg.connections import client_for
        from app.mfg.models import MfgRemoteFile
        from app.mfg.secrets import SecretError

        remote = db.scalar(select(MfgRemoteFile).where(MfgRemoteFile.file_version_id == version.id))
        if remote is None or remote.missing or remote.deleted_remote:
            raise HTTPException(status_code=404, detail="Stored file is missing")
        headers = download_headers(version.mime_type, version.original_filename)
        media_type = version.mime_type or "application/octet-stream"
        cached = _remote_cache_path(remote)
        cacheable = (version.mime_type or "").startswith("image/") and (version.byte_size or 0) <= _REMOTE_CACHE_MAX_BYTES
        if cacheable and cached.is_file():
            return FileResponse(cached, media_type=media_type, headers=headers)
        remote_id, rev, expected_sha = remote.remote_id, remote.rev, version.sha256
        db.rollback()  # do not hold a database transaction open while waiting on Dropbox
        try:
            with _remote_cache_lock(remote_id):
                if cacheable and cached.is_file():  # another request fetched it while this one waited
                    return FileResponse(cached, media_type=media_type, headers=headers)
                remote_client = client_for(db, "manufacturing")
                payload = b"".join(remote_client.download_id(remote_id, rev))
                if cacheable and len(payload) <= _REMOTE_CACHE_MAX_BYTES and hashlib.sha256(payload).hexdigest() == (expected_sha or "").lower():
                    _remote_cache_write(cached, payload)
        except (SecretError, Exception) as exc:
            if isinstance(exc, SecretError):
                raise HTTPException(status_code=409, detail="The approved copy is not on this server and Dropbox is not connected") from exc
            raise HTTPException(status_code=502, detail="Dropbox could not provide this file") from exc
        return Response(content=payload, media_type=media_type, headers=headers)
    return FileResponse(
        path,
        media_type=version.mime_type or "application/octet-stream",
        headers=download_headers(version.mime_type, version.original_filename),
    )


@router.post("/file-relations", status_code=status.HTTP_201_CREATED)
def create_relation(
    body: RelationIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.files")),
):
    source = db.get(MfgFileVersion, body.source_version_id)
    derived = db.get(MfgFileVersion, body.derived_version_id)
    if not source or not derived:
        raise HTTPException(status_code=404, detail="File version not found")
    if source.status in LOCKED or derived.status in LOCKED:
        raise HTTPException(status_code=409, detail="Approved file versions cannot gain new relationships")
    relation = MfgFileRelation(
        source_version_id=source.id,
        derived_version_id=derived.id,
        created_by=user.id,
    )
    derived.file_role = "derived_production"
    db.add(relation)
    try:
        db.commit()
    except (IntegrityError, ProgrammingError) as exc:
        db.rollback()
        raise _integrity(exc) from exc
    db.refresh(relation)
    return {"id": relation.id, "source_version_id": relation.source_version_id, "derived_version_id": relation.derived_version_id}


@router.delete("/file-relations/{relation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_relation(
    relation_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_mfg("mfg.files")),
):
    row = db.get(MfgFileRelation, relation_id)
    if not row:
        raise HTTPException(status_code=404, detail="Relationship not found")
    try:
        db.delete(row)
        db.commit()
    except (IntegrityError, ProgrammingError) as exc:
        db.rollback()
        raise _integrity(exc) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/file-associations", status_code=status.HTTP_201_CREATED)
def create_association(
    body: AssociationIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.files")),
):
    if body.subject_type not in ASSOCIATION_TYPES:
        raise HTTPException(status_code=400, detail="That record type cannot be linked yet")
    version = db.get(MfgFileVersion, body.file_version_id)
    if not version:
        raise HTTPException(status_code=404, detail="File version not found")
    if version.status in LOCKED:
        raise HTTPException(status_code=409, detail="Approved file versions cannot gain new associations")
    row = MfgFileAssociation(
        file_version_id=version.id,
        subject_type=body.subject_type,
        subject_id=body.subject_id,
        relationship=body.relationship.strip() or "reference",
        created_by=user.id,
    )
    db.add(row)
    try:
        db.commit()
    except (IntegrityError, ProgrammingError) as exc:
        db.rollback()
        raise _integrity(exc) from exc
    db.refresh(row)
    return {
        "id": row.id,
        "file_version_id": row.file_version_id,
        "subject_type": row.subject_type,
        "subject_id": row.subject_id,
        "relationship": row.relationship,
    }


@router.delete("/file-associations/{association_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_association(
    association_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_mfg("mfg.files")),
):
    row = db.get(MfgFileAssociation, association_id)
    if not row:
        raise HTTPException(status_code=404, detail="Association not found")
    try:
        db.delete(row)
        db.commit()
    except (IntegrityError, ProgrammingError) as exc:
        db.rollback()
        raise _integrity(exc) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/files/{file_id}/where-used")
def file_where_used(file_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.view"))):
    row = _load_file(db, file_id)
    version_ids = [item.id for item in row.versions]
    associations = db.scalars(
        select(MfgFileAssociation).where(MfgFileAssociation.file_version_id.in_(version_ids or [UUID(int=0)]))
    ).all()
    derived_from = db.scalars(
        select(MfgFileRelation).where(MfgFileRelation.derived_version_id.in_(version_ids or [UUID(int=0)]))
    ).all()
    derivatives = db.scalars(
        select(MfgFileRelation).where(MfgFileRelation.source_version_id.in_(version_ids or [UUID(int=0)]))
    ).all()
    return {
        "file_id": row.id,
        "associations": [
            {
                "id": item.id,
                "file_version_id": item.file_version_id,
                "subject_type": item.subject_type,
                "subject_id": item.subject_id,
                "relationship": item.relationship,
            }
            for item in associations
        ],
        "derived_from": [item.source_version_id for item in derived_from],
        "derivatives": [item.derived_version_id for item in derivatives],
    }


def _supplier_out(row: MfgSupplier) -> dict:
    return {
        "id": row.id,
        "code": row.code,
        "name": row.name,
        "contact_name": row.contact_name,
        "email": row.email,
        "phone": row.phone,
        "address": row.address,
        "notes": row.notes,
        "active": row.active,
    }


@router.get("/suppliers")
def list_suppliers(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.view"))):
    rows = db.scalars(select(MfgSupplier).order_by(MfgSupplier.name)).all()
    return [_supplier_out(row) for row in rows]


@router.post("/suppliers", status_code=status.HTTP_201_CREATED)
def create_supplier(body: SupplierIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.edit"))):
    row = MfgSupplier(**body.model_dump())
    if row.code:
        row.code = row.code.strip() or None
    db.add(row)
    try:
        db.commit()
    except (IntegrityError, ProgrammingError) as exc:
        db.rollback()
        raise _integrity(exc) from exc
    db.refresh(row)
    return _supplier_out(row)


@router.patch("/suppliers/{supplier_id}")
def patch_supplier(
    supplier_id: UUID,
    body: SupplierIn,
    db: Session = Depends(get_db),
    _: User = Depends(require_mfg("mfg.edit")),
):
    row = db.get(MfgSupplier, supplier_id)
    if not row:
        raise HTTPException(status_code=404, detail="Supplier not found")
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    try:
        db.commit()
    except (IntegrityError, ProgrammingError) as exc:
        db.rollback()
        raise _integrity(exc) from exc
    db.refresh(row)
    return _supplier_out(row)


@router.delete("/suppliers/{supplier_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_supplier(supplier_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.edit"))):
    row = db.get(MfgSupplier, supplier_id)
    if not row:
        raise HTTPException(status_code=404, detail="Supplier not found")
    try:
        db.delete(row)
        db.commit()
    except (IntegrityError, ProgrammingError) as exc:
        db.rollback()
        raise _integrity(exc) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/suppliers/{supplier_id}/where-used")
def supplier_where_used(supplier_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.view"))):
    if not db.get(MfgSupplier, supplier_id):
        raise HTTPException(status_code=404, detail="Supplier not found")
    rows = db.scalars(
        select(MfgFileAssociation).where(
            MfgFileAssociation.subject_type == "supplier",
            MfgFileAssociation.subject_id == supplier_id,
        )
    ).all()
    return {"supplier_id": supplier_id, "files": [row.file_version_id for row in rows]}


@router.get("/suppliers/export.csv")
def export_suppliers(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.view"))):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["code", "name", "contact_name", "email", "phone", "address", "notes", "active"])
    for row in db.scalars(select(MfgSupplier).order_by(MfgSupplier.name)).all():
        writer.writerow([row.code or "", row.name, row.contact_name or "", row.email or "", row.phone or "", row.address or "", row.notes or "", "true" if row.active else "false"])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="suppliers.csv"'},
    )


@router.post("/suppliers/import.csv")
async def import_suppliers(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _: User = Depends(require_mfg("mfg.edit")),
):
    raw = await file.read()
    if len(raw) > 1_000_000:
        raise HTTPException(status_code=413, detail="CSV is over 1 MB")
    try:
        text_body = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="CSV must be UTF-8") from exc
    reader = csv.DictReader(io.StringIO(text_body))
    if not reader.fieldnames or "name" not in {name.strip() for name in reader.fieldnames}:
        raise HTTPException(status_code=400, detail="CSV needs a name column")
    created = 0
    updated = 0
    for line in reader:
        name = (line.get("name") or "").strip()
        if not name:
            continue
        code = (line.get("code") or "").strip() or None
        active_raw = (line.get("active") or "true").strip().lower()
        payload = {
            "name": name,
            "contact_name": (line.get("contact_name") or "").strip() or None,
            "email": (line.get("email") or "").strip() or None,
            "phone": (line.get("phone") or "").strip() or None,
            "address": (line.get("address") or "").strip() or None,
            "notes": (line.get("notes") or "").strip() or None,
            "active": active_raw not in {"0", "false", "no"},
        }
        row = db.scalar(select(MfgSupplier).where(MfgSupplier.code == code)) if code else None
        if row:
            for key, value in payload.items():
                setattr(row, key, value)
            updated += 1
        else:
            db.add(MfgSupplier(code=code, **payload))
            created += 1
    try:
        db.commit()
    except (IntegrityError, ProgrammingError) as exc:
        db.rollback()
        raise _integrity(exc) from exc
    return {"created": created, "updated": updated}


def _location_out(row: MfgStorageLocation) -> dict:
    return {
        "id": row.id,
        "parent_id": row.parent_id,
        "code": row.code,
        "name": row.name,
        "kind": row.kind,
        "notes": row.notes,
        "active": row.active,
    }


@router.get("/locations")
def list_locations(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.view"))):
    rows = db.scalars(select(MfgStorageLocation).order_by(MfgStorageLocation.code)).all()
    return [_location_out(row) for row in rows]


@router.post("/locations", status_code=status.HTTP_201_CREATED)
def create_location(body: LocationIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.edit"))):
    if body.kind not in {"room", "rack", "bin", "shelf", "other"}:
        raise HTTPException(status_code=400, detail="Unknown location kind")
    row = MfgStorageLocation(**body.model_dump())
    db.add(row)
    try:
        db.commit()
    except (IntegrityError, ProgrammingError) as exc:
        db.rollback()
        raise _integrity(exc) from exc
    db.refresh(row)
    return _location_out(row)


@router.delete("/locations/{location_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_location(location_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.edit"))):
    row = db.get(MfgStorageLocation, location_id)
    if not row:
        raise HTTPException(status_code=404, detail="Location not found")
    try:
        db.delete(row)
        db.commit()
    except (IntegrityError, ProgrammingError) as exc:
        db.rollback()
        raise _integrity(exc) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/locations/{location_id}/where-used")
def location_where_used(location_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.view"))):
    if not db.get(MfgStorageLocation, location_id):
        raise HTTPException(status_code=404, detail="Location not found")
    rows = db.scalars(
        select(MfgFileAssociation).where(
            MfgFileAssociation.subject_type == "storage_location",
            MfgFileAssociation.subject_id == location_id,
        )
    ).all()
    return {"location_id": location_id, "files": [row.file_version_id for row in rows]}


def _page(name: str) -> HTMLResponse:
    path = TPL / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Not found")
    return HTMLResponse(path.read_text(encoding="utf-8"), headers={"Cache-Control": "no-store"})


@page_router.get("/manufacturing", response_class=HTMLResponse)
def manufacturing_page(request: Request):
    role = request.session.get("role") if hasattr(request, "session") else None
    if role not in ("staff", "admin"):
        raise HTTPException(status_code=401, detail="Staff access required")
    return _page("index.html")


@page_router.get("/manufacturing/branding.js")
def manufacturing_branding_script(request: Request):
    role = request.session.get("role") if hasattr(request, "session") else None
    if role not in ("staff", "admin"):
        raise HTTPException(status_code=401, detail="Staff access required")
    path = TPL / "branding.js"
    return FileResponse(path, media_type="text/javascript", headers={"Cache-Control": "no-store"})


@page_router.get("/manufacturing/products.js")
def manufacturing_products_script(request: Request):
    role = request.session.get("role") if hasattr(request, "session") else None
    if role not in ("staff", "admin"):
        raise HTTPException(status_code=401, detail="Staff access required")
    path = TPL / "products.js"
    return FileResponse(path, media_type="text/javascript", headers={"Cache-Control": "no-store"})


@page_router.get("/manufacturing/patterns.js")
def manufacturing_patterns_script(request: Request):
    role = request.session.get("role") if hasattr(request, "session") else None
    if role not in ("staff", "admin"):
        raise HTTPException(status_code=401, detail="Staff access required")
    path = TPL / "patterns.js"
    return FileResponse(path, media_type="text/javascript", headers={"Cache-Control": "no-store"})


@page_router.get("/manufacturing/library.js")
def manufacturing_library_script(request: Request):
    role = request.session.get("role") if hasattr(request, "session") else None
    if role not in ("staff", "admin"):
        raise HTTPException(status_code=401, detail="Staff access required")
    path = TPL / "library.js"
    return FileResponse(path, media_type="text/javascript", headers={"Cache-Control": "no-store"})


@page_router.get("/manufacturing/inventory.js")
def manufacturing_inventory_script(request: Request):
    role = request.session.get("role") if hasattr(request, "session") else None
    if role not in ("staff", "admin"):
        raise HTTPException(status_code=401, detail="Staff access required")
    path = TPL / "inventory.js"
    return FileResponse(path, media_type="text/javascript", headers={"Cache-Control": "no-store"})


@page_router.get("/manufacturing/sales.js")
def manufacturing_sales_script(request: Request):
    role = request.session.get("role") if hasattr(request, "session") else None
    if role not in ("staff", "admin"):
        raise HTTPException(status_code=401, detail="Staff access required")
    return FileResponse(TPL / "sales.js", media_type="text/javascript", headers={"Cache-Control": "no-store"})


@page_router.get("/manufacturing/equipment.js")
def manufacturing_equipment_script(request: Request):
    role = request.session.get("role") if hasattr(request, "session") else None
    if role not in ("staff", "admin"):
        raise HTTPException(status_code=401, detail="Staff access required")
    return FileResponse(TPL / "equipment.js", media_type="text/javascript", headers={"Cache-Control": "no-store"})


@page_router.get("/manufacturing/costing.js")
def manufacturing_costing_script(request: Request):
    role = request.session.get("role") if hasattr(request, "session") else None
    if role not in ("staff", "admin"):
        raise HTTPException(status_code=401, detail="Staff access required")
    return FileResponse(TPL / "costing.js", media_type="text/javascript", headers={"Cache-Control": "no-store"})


@page_router.get("/manufacturing/shop.js")
def manufacturing_shop_script(request: Request):
    role = request.session.get("role") if hasattr(request, "session") else None
    if role not in ("staff", "admin"):
        raise HTTPException(status_code=401, detail="Staff access required")
    return FileResponse(TPL / "shop.js", media_type="text/javascript", headers={"Cache-Control": "no-store"})


@page_router.get("/manufacturing/setup.js")
def manufacturing_setup_script(request: Request):
    role = request.session.get("role") if hasattr(request, "session") else None
    if role not in ("staff", "admin"):
        raise HTTPException(status_code=401, detail="Staff access required")
    return FileResponse(TPL / "setup.js", media_type="text/javascript", headers={"Cache-Control": "no-store"})


@page_router.get("/manufacturing/floor.js")
def manufacturing_floor_script(request: Request):
    role = request.session.get("role") if hasattr(request, "session") else None
    if role not in ("staff", "admin"):
        raise HTTPException(status_code=401, detail="Staff access required")
    return FileResponse(TPL / "floor.js", media_type="text/javascript", headers={"Cache-Control": "no-store"})


@page_router.get("/manufacturing/reports.js")
def manufacturing_reports_script(request: Request):
    role = request.session.get("role") if hasattr(request, "session") else None
    if role not in ("staff", "admin"):
        raise HTTPException(status_code=401, detail="Staff access required")
    return FileResponse(TPL / "reports.js", media_type="text/javascript", headers={"Cache-Control": "no-store"})


@page_router.get("/manufacturing/fulfillment.js")
def manufacturing_fulfillment_script(request: Request):
    role = request.session.get("role") if hasattr(request, "session") else None
    if role not in ("staff", "admin"):
        raise HTTPException(status_code=401, detail="Staff access required")
    return FileResponse(TPL / "fulfillment.js", media_type="text/javascript", headers={"Cache-Control": "no-store"})


@page_router.get("/manufacturing/production.js")
def manufacturing_production_script(request: Request):
    role = request.session.get("role") if hasattr(request, "session") else None
    if role not in ("staff", "admin"):
        raise HTTPException(status_code=401, detail="Staff access required")
    return FileResponse(TPL / "production.js", media_type="text/javascript", headers={"Cache-Control": "no-store"})


@page_router.get("/manufacturing/commerce.js")
def manufacturing_commerce_script(request: Request):
    role = request.session.get("role") if hasattr(request, "session") else None
    if role not in ("staff", "admin"):
        raise HTTPException(status_code=401, detail="Staff access required")
    return FileResponse(TPL / "commerce.js", media_type="text/javascript", headers={"Cache-Control": "no-store"})


@page_router.get("/manufacturing/configurator.js")
def manufacturing_configurator_script(request: Request):
    role = request.session.get("role") if hasattr(request, "session") else None
    if role not in ("staff", "admin"):
        raise HTTPException(status_code=401, detail="Staff access required")
    return FileResponse(TPL / "configurator.js", media_type="text/javascript", headers={"Cache-Control": "no-store"})


@page_router.get("/manufacturing/accounts.js")
def manufacturing_accounts_script(request: Request):
    role = request.session.get("role") if hasattr(request, "session") else None
    if role not in ("staff", "admin"):
        raise HTTPException(status_code=401, detail="Staff access required")
    return FileResponse(TPL / "accounts.js", media_type="text/javascript", headers={"Cache-Control": "no-store"})


@page_router.get("/manufacturing/app.js")
def manufacturing_script(request: Request):
    role = request.session.get("role") if hasattr(request, "session") else None
    if role not in ("staff", "admin"):
        raise HTTPException(status_code=401, detail="Staff access required")
    path = TPL / "app.js"
    return FileResponse(path, media_type="text/javascript", headers={"Cache-Control": "no-store"})
