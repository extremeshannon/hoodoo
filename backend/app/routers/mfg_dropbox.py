"""Dropbox connection, file linking, and backup controls."""

from __future__ import annotations

import base64
import hashlib
import secrets
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.backup.runner import apply_retention, restore_check, run_archive, scheduled_next, verify_generation
from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user
from app.mfg.connections import (
    callback_url,
    client_for,
    connection_for,
    disconnect,
    finish_oauth,
    public_connection,
    roots_for,
    set_default_provider,
    start_oauth,
)
from app.mfg.deps import permission_codes, require_mfg, require_mfg_any, user_can
from app.mfg.dropbox_api import DropboxApiError
from app.mfg.dropbox_paths import PathRejected, enforce_roots, normalize_dropbox_path
from app.mfg.linking import LinkError, link_paths, synchronize, unlink_version
from app.mfg.models import (
    MfgBackupRun,
    MfgFileVersion,
    MfgProviderConnection,
    MfgProviderRoot,
    MfgRemoteFile,
    MfgStoragePolicy,
    MfgSyncRun,
)
from app.mfg.secrets import SecretError
from app.models import User

router = APIRouter(prefix="/mfg", tags=["manufacturing-dropbox"])


class RootIn(BaseModel):
    paths: list[str] = Field(default_factory=list)
    replace: bool = False


class LinkIn(BaseModel):
    paths: list[str]
    category_id: int | None = None
    description: str = ""
    tags: list[str] = Field(default_factory=list)
    recursive: bool = False


class BackupIn(BaseModel):
    kind: str = "all"


def _http(exc: Exception) -> HTTPException:
    status_code = getattr(exc, "status_code", 400)
    return HTTPException(status_code=status_code, detail=str(exc)[:300])


def _canonical_purpose(purpose: str) -> str:
    if purpose == "backups":
        return "backup"
    return purpose


def _purpose_user(purpose: str, db: Session, user: User) -> None:
    purpose = _canonical_purpose(purpose)
    if purpose not in {"manufacturing", "backup"}:
        raise HTTPException(status_code=404, detail="Not found")
    codes = permission_codes(db, user.id)
    required = "mfg.backup" if purpose == "backup" else "mfg.admin"
    if user.role not in {"staff", "admin"} or not user_can(codes, required):
        raise HTTPException(status_code=404, detail="Not found")


def _challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


@router.post("/dropbox/{purpose}/connect")
def connect_dropbox(
    purpose: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    purpose = _canonical_purpose(purpose)
    _purpose_user(purpose, db, user)
    verifier = secrets.token_urlsafe(64)
    state = secrets.token_urlsafe(32)
    try:
        url = start_oauth(db, purpose, user.id, verifier, _challenge(verifier), state)
    except SecretError as exc:
        raise _http(exc) from exc
    return {"authorize_url": url, "callback_url": callback_url(purpose)}


@router.get("/dropbox/{purpose}/callback", response_class=HTMLResponse)
def dropbox_callback(purpose: str, request: Request, state: str = "", code: str = "", db: Session = Depends(get_db)):
    purpose = _canonical_purpose(purpose)
    if purpose not in {"manufacturing", "backup"}:
        raise HTTPException(status_code=404, detail="Not found")
    session_user = (request.session or {}).get("uid")
    try:
        finish_oauth(db, purpose, state, code, str(session_user) if session_user else None)
    except (SecretError, DropboxApiError) as exc:
        detail = str(exc)[:180]
        return HTMLResponse(
            f"<p>Dropbox was not connected. {detail}</p><p><a href=\"/manufacturing\">Return</a></p>",
            status_code=400,
        )
    return HTMLResponse("<p>Dropbox is connected.</p><p><a href=\"/manufacturing\">Return to manufacturing</a></p>")


@router.post("/dropbox/{purpose}/disconnect")
def disconnect_dropbox(
    purpose: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    purpose = _canonical_purpose(purpose)
    _purpose_user(purpose, db, user)
    disconnect(db, purpose)
    return {"status": "disconnected"}


@router.get("/settings/storage")
def storage_settings(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.admin"))):
    row = db.scalar(select(MfgProviderConnection).where(MfgProviderConnection.purpose == "manufacturing"))
    policy = db.get(MfgStoragePolicy, 1)
    if row and row.status == "connected":
        try:
            client = client_for(db, "manufacturing")
            usage = client.space_usage()
            row.quota_used = usage["used"]
            row.quota_allocated = usage["allocated"]
            row.quota_checked_at = datetime.now(timezone.utc)
            db.commit()
        except (SecretError, DropboxApiError) as exc:
            row.last_error = str(exc)[:300]
            db.commit()
    from app.mfg.linking import public_sync_error

    errors = [
        public_sync_error(item.error)
        for item in db.scalars(
            select(MfgSyncRun).where(MfgSyncRun.error.is_not(None)).order_by(MfgSyncRun.started_at.desc()).limit(5)
        ).all()
        if item.error
    ]
    pending = (
        db.scalar(
            select(func.count())
            .select_from(MfgFileVersion)
            .join(MfgRemoteFile, MfgRemoteFile.file_version_id == MfgFileVersion.id)
            .where(MfgFileVersion.status == "draft")
        )
        or 0
    )
    missing = (
        db.scalar(
            select(func.count())
            .select_from(MfgRemoteFile)
            .where((MfgRemoteFile.missing.is_(True)) | (MfgRemoteFile.deleted_remote.is_(True)))
        )
        or 0
    )
    return {
        "connection": public_connection(row)["status"] if row else "disconnected",
        "account": row.account_label if row else None,
        "roots": roots_for(db, "manufacturing"),
        "default_provider": policy.default_provider if policy else "local",
        "quota": {
            "used": row.quota_used if row else None,
            "allocated": row.quota_allocated if row else None,
            "available": (
                None
                if not row or row.quota_allocated is None or row.quota_used is None
                else max(row.quota_allocated - row.quota_used, 0)
            ),
        },
        "last_sync": row.last_sync_at.isoformat() if row and row.last_sync_at else None,
        "files_linked": int(db.scalar(select(func.count()).select_from(MfgRemoteFile)) or 0),
        "pending_revisions": int(pending),
        "missing_files": int(missing),
        "errors": errors,
        "callback_url": callback_url("manufacturing"),
    }


@router.get("/dropbox/folders")
def browse_folders(
    path: str = "",
    choose: bool = False,
    db: Session = Depends(get_db),
    _: User = Depends(require_mfg("mfg.admin")),
):
    try:
        roots = roots_for(db)
        client = client_for(db, "manufacturing", unrestricted=choose or not roots)
        if choose or not roots:
            entries = client.list_folder(normalize_dropbox_path(path) if path else "")
        else:
            folder = enforce_roots(path, roots) if path else roots[0]
            entries = client.list_folder(folder)
    except (SecretError, DropboxApiError, PathRejected) as exc:
        raise _http(exc) from exc
    return {
        "entries": [
            {"name": item.get("name"), "path": item.get("path_display"), "tag": item.get(".tag")}
            for item in entries
            if item.get(".tag") in {"folder", "file"}
        ]
    }


@router.post("/dropbox/roots")
def save_roots(
    body: RootIn,
    db: Session = Depends(get_db),
    _: User = Depends(require_mfg("mfg.admin")),
):
    try:
        client = client_for(db, "manufacturing", unrestricted=True)
        checked = []
        for raw in body.paths:
            folder = normalize_dropbox_path(raw)
            meta = client.metadata(folder)
            if meta.get(".tag") != "folder":
                raise HTTPException(status_code=400, detail="A manufacturing root must be a folder")
            checked.append((folder, meta.get("id")))
        row = connection_for(db, "manufacturing")
        if body.replace:
            for old in db.scalars(select(MfgProviderRoot).where(MfgProviderRoot.connection_id == row.id)).all():
                db.delete(old)
            db.flush()
        for folder, remote_id in checked:
            exists = db.scalar(
                select(MfgProviderRoot).where(
                    MfgProviderRoot.connection_id == row.id,
                    MfgProviderRoot.dropbox_path == folder,
                )
            )
            if exists:
                continue
            db.add(MfgProviderRoot(connection_id=row.id, dropbox_path=folder, dropbox_id=remote_id))
        db.commit()
        set_default_provider(db)
    except (SecretError, DropboxApiError, PathRejected) as exc:
        raise _http(exc) from exc
    return {"roots": roots_for(db)}


@router.delete("/dropbox/roots/{root_id}")
def delete_root(root_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.admin"))):
    row = db.get(MfgProviderRoot, root_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Root not found")
    db.delete(row)
    db.commit()
    set_default_provider(db)
    return {"roots": roots_for(db)}


@router.post("/dropbox/link")
def link_dropbox_files(
    body: LinkIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_mfg_any("mfg.admin", "mfg.registry")),
):
    try:
        client = client_for(db, "manufacturing")
        result = link_paths(
            db,
            client,
            body.paths,
            roots=roots_for(db),
            category_id=body.category_id,
            description=body.description,
            tags=body.tags,
            user_id=user.id,
            recursive=body.recursive,
        )
    except (SecretError, DropboxApiError, PathRejected, LinkError) as exc:
        raise _http(exc) from exc
    return result


@router.post("/dropbox/sync")
def sync_dropbox(db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.admin"))):
    row = connection_for(db, "manufacturing")
    try:
        client = client_for(db, "manufacturing")
        run = synchronize(db, client, roots_for(db), user.id)
        row.last_sync_at = datetime.now(timezone.utc)
        row.last_error = run.error
        db.commit()
    except (SecretError, DropboxApiError, PathRejected, LinkError) as exc:
        row.last_error = str(exc)[:300]
        db.commit()
        raise _http(exc) from exc
    return {
        "status": run.status,
        "linked": run.linked,
        "drafts_created": run.drafts_created,
        "renamed": run.renamed,
        "missing": run.missing,
        "error": run.error,
    }


@router.delete("/dropbox/links/{version_id}")
def unlink_dropbox_file(version_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.files"))):
    try:
        unlink_version(db, version_id)
    except LinkError as exc:
        raise _http(exc) from exc
    return {"removed": True, "dropbox_deleted": False}


@router.get("/settings/backup")
def backup_settings(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _purpose_user("backup", db, user)
    row = db.scalar(select(MfgProviderConnection).where(MfgProviderConnection.purpose == "backup"))
    runs = db.scalars(select(MfgBackupRun).order_by(MfgBackupRun.started_at.desc()).limit(40)).all()

    def latest(kind: str):
        found = next((item for item in runs if item.kind == kind), None)
        if found is None:
            return {"status": "not_run", "bytes": None, "verified": False}
        return {
            "status": found.status,
            "bytes": found.byte_size,
            "verified": found.verified,
            "at": found.finished_at.isoformat() if found.finished_at else None,
        }

    success = next((item for item in runs if item.kind == "verify" and item.verified), None)
    restore = next((item for item in runs if item.kind == "restore" and item.verified), None)
    points = {item.recovery_point for item in runs if item.kind == "verify" and item.verified}
    return {
        "connection": public_connection(row)["status"] if row else "disconnected",
        "account": row.account_label if row else None,
        "last_success": success.finished_at.isoformat() if success and success.finished_at else None,
        "next_scheduled": scheduled_next(),
        "database": latest("database"),
        "website": latest("website"),
        "configuration": latest("configuration"),
        "manufacturing": latest("manufacturing"),
        "integrity": (
            "passed"
            if success
            else ("failed" if any(item.kind == "verify" and item.status == "failed" for item in runs) else "not_run")
        ),
        "last_restore_verification": restore.finished_at.isoformat() if restore and restore.finished_at else None,
        "retention": {
            "verified_generations": len(points),
            "daily_kept": min(len(points), 7),
            "weekly_kept": min(len(points), 4),
            "monthly_kept": min(len(points), 3),
        },
        "errors": [item.error for item in runs if item.error][:5],
        "callback_url": callback_url("backup"),
    }


@router.post("/backups/run")
def run_backup(
    body: BackupIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _purpose_user("backup", db, user)
    kind = body.kind.strip()
    if kind not in {"database", "website", "manufacturing", "verify", "restore", "all"}:
        raise HTTPException(status_code=400, detail="Unknown backup action")
    from app.backup.runner import execute_configured_job

    steps = ["database", "website", "manufacturing", "verify"] if kind == "all" else [kind]
    code = 0
    for step in steps:
        code = execute_configured_job(step) or code
    if code != 0:
        raise HTTPException(status_code=409, detail="Backup did not finish. Check the encryption key and backup Dropbox connection.")
    marker = Path(get_settings().mfg_backup_work_dir or "/var/lib/hoodoo/backup-work") / "recovery-point.txt"
    point = marker.read_text(encoding="utf-8").strip() if marker.is_file() else None
    return {"accepted": True, "recovery_point": point, "kind": kind, "runner": "hoodoo-backup"}


def manual_archive(db: Session, kind: str, point: str, work, key: bytes, produce, upload):
    return run_archive(db, kind=kind, point=point, work=work, key=key, produce=produce, upload=upload)


def manual_verify(db: Session, point: str, metadata):
    return verify_generation(db, point, metadata)


def manual_restore(db: Session, point: str, download, key: bytes, work):
    return restore_check(db, point, download, key, work)


def manual_retention(db: Session, delete_generation):
    return apply_retention(db, delete_generation)
