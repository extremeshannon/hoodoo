"""Link Dropbox files and register draft revisions without rewriting approved versions."""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

import app.models  # noqa: F401  registers users before mfg_files.created_by is resolved

from app.mfg.dropbox_api import DropboxApiError, DropboxClient
from app.mfg.dropbox_paths import PathRejected, enforce_roots, is_under_root, normalize_dropbox_path
from app.mfg.models import (
    MfgFile,
    MfgFileCategory,
    MfgFileVersion,
    MfgRemoteFile,
    MfgSyncRun,
    MfgTag,
)
from app.mfg.storage import (
    STRUCTURED_DOCUMENT_EXTENSIONS, STRUCTURED_DOCUMENT_MAX_BYTES, StorageError,
    discard_new_blob, original_filename, safe_storage_path, sniff_extension, storage_root,
)
from app.config import get_settings


log = logging.getLogger(__name__)


def public_sync_error(message: str) -> str:
    """Operator text. The traceback stays in the service log."""
    if "mfg_files.created_by" in message and "users" in message:
        return (
            "Synchronization could not record the file author because the user table was not loaded. "
            "Run synchronization again after the manufacturing service includes that table. "
            "Technical detail is in the service log."
        )
    return message


class LinkError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _category_for_name(db: Session, filename: str, category_id: int | None) -> MfgFileCategory:
    if category_id is not None:
        category = db.get(MfgFileCategory, category_id)
        if category is None:
            raise LinkError("Unknown file category", 404)
        return category
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    rows = db.scalars(select(MfgFileCategory).order_by(MfgFileCategory.id)).all()
    for category in rows:
        if ext in {item.lower() for item in category.extensions or []}:
            return category
    raise LinkError(f"{filename} has no matching file category", 400)


def _hash_bytes(chunks: list[bytes]) -> tuple[str, int, bytes]:
    hasher = hashlib.sha256()
    size = 0
    prefix = b""
    for chunk in chunks:
        hasher.update(chunk)
        size += len(chunk)
        if len(prefix) < 4096:
            prefix += chunk[: 4096 - len(prefix)]
    return hasher.hexdigest(), size, prefix


def _new_version(
    db: Session,
    file_row: MfgFile,
    *,
    filename: str,
    digest: str,
    size: int,
    mime: str,
    user_id,
    remote_id: str,
    path: str,
    rev: str,
    content_hash: str | None,
) -> MfgFileVersion:
    number = max((item.version_number for item in file_row.versions), default=0) + 1
    version = MfgFileVersion(
        file_id=file_row.id,
        version_number=number,
        revision_label=str(number),
        status="draft",
        file_role="master_source",
        original_filename=filename,
        storage_key=f"{digest[:2]}/{digest}",
        mime_type=mime,
        byte_size=size,
        sha256=digest,
        uploaded_by=user_id,
    )
    db.add(version)
    db.flush()
    from app.mfg.patterns import flag_source_dependents

    flag_source_dependents(db, file_row.id, version.id)
    db.add(
        MfgRemoteFile(
            file_version_id=version.id,
            remote_id=remote_id,
            path=path,
            rev=rev,
            content_hash=content_hash,
        )
    )
    file_row.updated_at = datetime.now(timezone.utc)
    return version


def _tags(db: Session, file_row: MfgFile, names: list[str]) -> None:
    file_row.tags.clear()
    for name in names:
        clean = name.strip().lower()
        if not clean:
            continue
        tag = db.scalar(select(MfgTag).where(MfgTag.name == clean))
        if tag is None:
            tag = MfgTag(name=clean)
            db.add(tag)
            db.flush()
        file_row.tags.append(tag)


INCOMING_FOLDER = "10 - Incoming Files"


def store_new_bytes(
    db: Session,
    client: DropboxClient,
    roots: list[str],
    filename: str,
    payload: bytes,
    category: MfgFileCategory,
    description: str,
    tags: list[str],
    user_id,
    destination: str | None = None,
):
    """Upload a new working file into Dropbox. Bytes are not kept locally until approval."""
    if not roots:
        raise LinkError("Choose a manufacturing root before uploading", 409)
    safe_name = original_filename(filename)
    ext = safe_name.rsplit(".", 1)[-1].lower() if "." in safe_name else ""
    if not payload:
        raise LinkError("Empty file")
    if len(payload) > int(category.max_bytes):
        raise LinkError("File exceeds the size limit for this category", 413)
    mime = sniff_extension(ext, payload if ext in STRUCTURED_DOCUMENT_EXTENSIONS else payload[:4096])
    digest = hashlib.sha256(payload).hexdigest()
    folder = destination or f"{roots[0].rstrip('/')}/{INCOMING_FOLDER}"
    target = enforce_roots(f"{folder.rstrip('/')}/{safe_name}", roots)
    meta = client.upload(target, payload)
    remote_id = meta.get("id") or ""
    rev = meta.get("rev") or ""
    if not str(remote_id).startswith("id:") or not rev:
        raise LinkError("Dropbox did not return a file id for the upload")
    file_row = MfgFile(
        category_id=category.id,
        title=safe_name,
        description=description.strip() or None,
        created_by=user_id,
    )
    db.add(file_row)
    db.flush()
    _tags(db, file_row, tags)
    version = _new_version(
        db,
        file_row,
        filename=safe_name,
        digest=digest,
        size=len(payload),
        mime=mime,
        user_id=user_id,
        remote_id=remote_id,
        path=meta.get("path_display") or target,
        rev=rev,
        content_hash=meta.get("content_hash"),
    )
    db.commit()
    return file_row, version


def add_version_bytes(db: Session, client: DropboxClient, roots: list[str], file_row: MfgFile, filename: str, payload: bytes, user_id, destination: str):
    """Store another version beside the current Dropbox file. The existing file is not overwritten."""
    if not roots:
        raise LinkError("Choose a manufacturing root before uploading", 409)
    if not payload:
        raise LinkError("Empty file")
    category = db.get(MfgFileCategory, file_row.category_id)
    if category is None:
        raise LinkError("Unknown file category")
    if len(payload) > int(category.max_bytes):
        raise LinkError("File exceeds the size limit for this category", 413)
    safe_name = original_filename(filename)
    ext = safe_name.rsplit(".", 1)[-1].lower() if "." in safe_name else ""
    stem = safe_name[: -(len(ext) + 1)] if ext else safe_name
    number = max((item.version_number for item in file_row.versions), default=0) + 1
    versioned = f"{stem} (v{number}).{ext}" if ext else f"{stem} (v{number})"
    mime = sniff_extension(ext, payload if ext in STRUCTURED_DOCUMENT_EXTENSIONS else payload[:4096])
    digest = hashlib.sha256(payload).hexdigest()
    target = enforce_roots(f"{destination.rstrip('/')}/{versioned}", roots)
    try:
        existing = client.metadata(target)
    except DropboxApiError as exc:
        if "not_found" not in str(exc).lower():
            raise LinkError("The destination folder could not be checked") from exc
        existing = None
    if existing and existing.get(".tag") == "file":
        raise LinkError("A file with that version name is already in this folder", 409)
    meta = client.upload(target, payload)
    remote_id = meta.get("id") or ""
    rev = meta.get("rev") or ""
    if not str(remote_id).startswith("id:") or not rev:
        raise LinkError("Dropbox did not return a file id for the upload")
    version = _new_version(
        db,
        file_row,
        filename=versioned,
        digest=digest,
        size=len(payload),
        mime=mime,
        user_id=user_id,
        remote_id=remote_id,
        path=meta.get("path_display") or target,
        rev=rev,
        content_hash=meta.get("content_hash"),
    )
    db.commit()
    return version


def link_paths(
    db: Session,
    client: DropboxClient,
    paths: list[str],
    *,
    roots: list[str],
    category_id: int | None,
    description: str,
    tags: list[str],
    user_id,
    recursive: bool,
) -> dict:
    linked = 0
    errors: list[str] = []
    for raw in paths:
        try:
            folder = enforce_roots(raw, roots)
        except PathRejected as exc:
            errors.append(str(exc))
            continue
        try:
            meta = client.metadata(folder)
        except DropboxApiError as exc:
            errors.append(str(exc))
            continue
        entries = [meta]
        if meta.get(".tag") == "folder":
            if not recursive:
                errors.append(f"{folder} is a folder. Choose recursive import to link its files.")
                continue
            entries = [item for item in client.list_folder(folder, recursive=True) if item.get(".tag") == "file"]
        for entry in entries:
            if entry.get(".tag") != "file":
                continue
            try:
                _link_entry(db, client, entry, roots, category_id, description, tags, user_id)
                linked += 1
            except (LinkError, PathRejected, DropboxApiError) as exc:
                errors.append(str(exc))
    db.commit()
    return {"linked": linked, "errors": errors}


def _sniff_remote(ext, chunks, size, prefix):
    if ext in STRUCTURED_DOCUMENT_EXTENSIONS:
        if size > STRUCTURED_DOCUMENT_MAX_BYTES:
            raise LinkError("Evidence document exceeds the size limit", 413)
        prefix = b"".join(chunks)
    try:
        return sniff_extension(ext, prefix)
    except StorageError as exc:
        raise LinkError(str(exc), exc.status_code) from exc


def _link_entry(db, client, entry, roots, category_id, description, tags, user_id) -> None:
    path = enforce_roots(entry.get("path_display") or entry.get("path_lower") or "", roots)
    remote_id = entry.get("id") or ""
    rev = entry.get("rev") or ""
    if not remote_id.startswith("id:") or not rev:
        raise LinkError("Dropbox did not return a stable file id")
    existing = db.scalar(select(MfgRemoteFile).where(MfgRemoteFile.remote_id == remote_id).limit(1))
    if existing is not None:
        return
    filename = original_filename(entry.get("name") or path)
    category = _category_for_name(db, filename, category_id)
    ext = filename.rsplit(".", 1)[-1].lower()
    chunks = list(client.download_id(remote_id, rev))
    digest, size, prefix = _hash_bytes(chunks)
    if size <= 0:
        raise LinkError(f"{filename} is empty")
    if size > int(category.max_bytes):
        raise LinkError(f"{filename} exceeds the size limit for {category.name}", 413)
    mime = _sniff_remote(ext, chunks, size, prefix)
    file_row = MfgFile(
        category_id=category.id,
        title=filename,
        description=description.strip() or None,
        created_by=user_id,
    )
    db.add(file_row)
    db.flush()
    _tags(db, file_row, tags)
    _new_version(
        db,
        file_row,
        filename=filename,
        digest=digest,
        size=size,
        mime=mime,
        user_id=user_id,
        remote_id=remote_id,
        path=path,
        rev=rev,
        content_hash=entry.get("content_hash"),
    )


# Bounded transactions: no savepoints (begin_nested) — those held row locks for the whole crawl.
SYNC_COMMIT_EVERY = 20
SYNC_ITERATION_FLUSH_EVERY = 250
MARK_MISSING_BATCH = 300


def _flush_run_counters(db: Session, run_id, stats: dict) -> None:
    from sqlalchemy import update

    db.execute(
        update(MfgSyncRun)
        .where(MfgSyncRun.id == run_id)
        .values(
            linked=stats["linked"],
            drafts_created=stats["drafts_created"],
            renamed=stats["renamed"],
            missing=stats["missing"],
        )
    )


def _maybe_log_lock_pressure(db: Session, *, label: str) -> None:
    import os

    if os.environ.get("SYNC_LOCK_MONITOR", "").lower() not in {"1", "true", "yes"}:
        return
    try:
        from sqlalchemy import text

        row = db.execute(
            text("SELECT count(*) FROM pg_locks WHERE pid = pg_backend_pid() AND granted")
        ).scalar()
        log.info("mfg_sync_locks %s granted=%s", label, row)
    except Exception:
        pass


def _peek_unchanged(current: MfgRemoteFile | None, entry: dict, path: str) -> bool:
    if current is None:
        return False
    rev = entry.get("rev") or ""
    if current.rev == rev and current.content_hash == entry.get("content_hash") and current.path == path:
        return True
    return False


def _iter_entries(client: DropboxClient, folder: str, *, cursor: str | None):
    if hasattr(client, "iter_folder_pages"):
        yield from client.iter_folder_pages(folder, recursive=True, cursor=cursor)
        return
    yield client.list_folder(folder, recursive=True), "", False


def synchronize(db: Session, client: DropboxClient, roots: list[str], user_id) -> MfgSyncRun:
    from app.mfg.sync_state import clear_checkpoint, load_state, root_cursor, save_checkpoint, save_root_cursor

    if not roots:
        raise LinkError("Choose at least one manufacturing root before synchronizing", 409)

    state = load_state(db)
    checkpoint = dict(state.checkpoint or {}) if isinstance(state.checkpoint, dict) else {}
    run = MfgSyncRun(status="running")
    db.add(run)
    db.commit()
    run_id = run.id

    stats = {"linked": 0, "drafts_created": 0, "renamed": 0, "missing": 0}
    seen: set[str] = set()
    skipped: list[str] = []
    not_ingested = 0
    changed_since_commit = 0
    iterations = 0
    full_crawl_any = False

    try:
        linked_paths = db.scalars(select(MfgRemoteFile.path)).all()
        ingest_roots = [root for root in roots if any(is_under_root(item, root) for item in linked_paths)]

        for root in roots:
            folder = normalize_dropbox_path(root)
            meta = root_cursor(state, folder)
            incremental = meta.get("mode") == "incremental" and bool(meta.get("cursor"))
            resume_root = checkpoint.get("root") == folder
            start_cursor = None
            if resume_root and checkpoint.get("cursor"):
                start_cursor = checkpoint["cursor"]
            elif incremental and not checkpoint.get("force_full"):
                start_cursor = meta.get("cursor")
            else:
                full_crawl_any = True

            final_cursor = start_cursor or ""
            for entries, page_cursor, has_more in _iter_entries(client, folder, cursor=start_cursor):
                if page_cursor:
                    final_cursor = page_cursor
                for entry in entries:
                    iterations += 1
                    tag = entry.get(".tag")
                    remote_id = entry.get("id") or ""
                    if tag == "deleted":
                        _mark_deleted(db, remote_id or entry.get("path_lower") or "")
                        stats["missing"] += 1
                        _flush_run_counters(db, run_id, stats)
                        db.commit()
                        continue
                    if tag != "file" or not remote_id:
                        continue
                    seen.add(remote_id)
                    path_raw = entry.get("path_display") or ""
                    try:
                        path = enforce_roots(path_raw, roots)
                    except PathRejected:
                        continue
                    current = _latest_remote(db, remote_id)
                    if _peek_unchanged(current, entry, path):
                        continue
                    try:
                        outcome = _apply_remote_change(db, client, entry, roots, user_id, ingest_roots)
                    except LinkError as exc:
                        db.rollback()
                        skipped.append(f"{entry.get('name') or path}: {exc}")
                        continue
                    wrote = False
                    if outcome == "not_ingested":
                        not_ingested += 1
                    elif outcome == "renamed":
                        stats["renamed"] += 1
                        wrote = True
                    elif outcome == "draft":
                        stats["drafts_created"] += 1
                        wrote = True
                    elif outcome == "linked":
                        stats["linked"] += 1
                        wrote = True

                    if wrote:
                        _flush_run_counters(db, run_id, stats)
                        db.commit()
                        changed_since_commit += 1

                    if changed_since_commit >= SYNC_COMMIT_EVERY or iterations % SYNC_ITERATION_FLUSH_EVERY == 0:
                        save_checkpoint(
                            db,
                            state,
                            {
                                "run_id": str(run_id),
                                "root": folder,
                                "cursor": page_cursor or final_cursor,
                                "full_crawl": full_crawl_any or not incremental,
                                "resume": True,
                            },
                        )
                        changed_since_commit = 0
                        _maybe_log_lock_pressure(db, label=f"iter={iterations}")

                if has_more and page_cursor:
                    save_checkpoint(
                        db,
                        state,
                        {
                            "run_id": str(run_id),
                            "root": folder,
                            "cursor": page_cursor,
                            "full_crawl": full_crawl_any or not incremental,
                            "resume": True,
                        },
                    )

            if final_cursor:
                save_root_cursor(
                    db,
                    state,
                    folder,
                    cursor=final_cursor,
                    mode="incremental" if not full_crawl_any else "incremental",
                )
                db.commit()

        if full_crawl_any:
            stats["missing"] += _mark_missing_isolated(roots, seen)

        notes = []
        if skipped:
            notes.append(f"{len(skipped)} files could not be linked (first: {skipped[0]})")
        if not_ingested:
            notes.append(f"{not_ingested} files in roots without linked files were left unlinked")
        run = db.get(MfgSyncRun, run_id)
        if run is None:
            raise LinkError("Synchronization run record was lost", 500)
        run.linked = stats["linked"]
        run.drafts_created = stats["drafts_created"]
        run.renamed = stats["renamed"]
        run.missing = stats["missing"]
        run.error = "; ".join(notes)[:300] if notes else None
        run.status = "succeeded"
        run.finished_at = datetime.now(timezone.utc)
        db.commit()
        clear_checkpoint(db, state)
        return run
    except Exception as exc:
        log.exception("Manufacturing file synchronization failed")
        db.rollback()
        started = db.get(MfgSyncRun, run_id)
        message = public_sync_error(str(exc))[:300]
        if started is not None:
            started.status = "failed"
            started.error = message
            started.finished_at = datetime.now(timezone.utc)
            started.linked = stats["linked"]
            started.drafts_created = stats["drafts_created"]
            started.renamed = stats["renamed"]
            started.missing = stats["missing"]
            db.commit()
        raise


def _latest_remote(db: Session, remote_id: str) -> MfgRemoteFile | None:
    rows = db.scalars(select(MfgRemoteFile).where(MfgRemoteFile.remote_id == remote_id)).all()
    if not rows:
        return None
    versions = {row.file_version_id: row for row in rows}
    latest = db.scalars(
        select(MfgFileVersion).where(MfgFileVersion.id.in_(versions)).order_by(MfgFileVersion.version_number.desc())
    ).first()
    if latest is None:
        return None
    return versions.get(latest.id)


def _apply_remote_change(db, client, entry, roots, user_id, ingest_roots=None) -> str:
    remote_id = entry["id"]
    path = enforce_roots(entry.get("path_display") or "", roots)
    rev = entry.get("rev") or ""
    current = _latest_remote(db, remote_id)
    if current is None:
        if ingest_roots is not None and not any(is_under_root(path, root) for root in ingest_roots):
            return "not_ingested"
        _link_entry(db, client, entry, roots, None, "", [], user_id)
        return "linked"
    version = db.get(MfgFileVersion, current.file_version_id)
    if version is None:
        return ""
    if current.rev == rev and current.content_hash == entry.get("content_hash"):
        if current.path != path:
            current.path = path
            current.missing = False
            current.deleted_remote = False
            current.updated_at = datetime.now(timezone.utc)
            return "renamed"
        current.missing = False
        return ""
    file_row = db.get(MfgFile, version.file_id)
    if file_row is None:
        return ""
    filename = original_filename(entry.get("name") or path)
    chunks = list(client.download_id(remote_id, rev))
    digest, size, prefix = _hash_bytes(chunks)
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
    mime = _sniff_remote(ext, chunks, size, prefix) if ext != "bin" else "application/octet-stream"
    if version.status == "draft" and version.sha256.strip() == digest:
        current.path = path
        current.rev = rev
        current.content_hash = entry.get("content_hash")
        current.missing = False
        current.deleted_remote = False
        current.updated_at = datetime.now(timezone.utc)
        return "renamed"
    if version.status == "approved":
        _archive_version(db, client, version, current)
    elif version.status == "draft":
        version.status = "archived"
    _new_version(
        db,
        file_row,
        filename=filename,
        digest=digest,
        size=size,
        mime=mime,
        user_id=user_id,
        remote_id=remote_id,
        path=path,
        rev=rev,
        content_hash=entry.get("content_hash"),
    )
    return "draft"


def _mark_deleted(db: Session, remote_id: str) -> None:
    if not remote_id:
        return
    rows = db.scalars(select(MfgRemoteFile).where(MfgRemoteFile.remote_id == remote_id)).all()
    for row in rows:
        row.deleted_remote = True
        row.missing = True
        row.updated_at = datetime.now(timezone.utc)


def _mark_missing_batched(db: Session, roots: list[str], seen: set[str]) -> int:
    count = 0
    pending = 0
    for row in db.scalars(select(MfgRemoteFile).where(MfgRemoteFile.deleted_remote.is_(False))):
        try:
            enforce_roots(row.path, roots)
        except PathRejected:
            continue
        if row.remote_id in seen:
            continue
        if row.missing:
            continue
        row.missing = True
        row.updated_at = datetime.now(timezone.utc)
        count += 1
        pending += 1
        if pending >= MARK_MISSING_BATCH:
            db.commit()
            pending = 0
            _maybe_log_lock_pressure(db, label="mark_missing")
    if pending:
        db.commit()
    return count


def _mark_missing_isolated(roots: list[str], seen: set[str]) -> int:
    from app.database import SessionLocal

    isolated = SessionLocal()
    try:
        return _mark_missing_batched(isolated, roots, seen)
    finally:
        isolated.close()


def _mark_missing(db: Session, roots: list[str], seen: set[str]) -> int:
    return _mark_missing_batched(db, roots, seen)


def unlink_version(db: Session, version_id) -> None:
    """Remove the website link. The Dropbox file itself is left in place."""
    remote = db.scalar(select(MfgRemoteFile).where(MfgRemoteFile.file_version_id == version_id))
    if remote is None:
        raise LinkError("This version is not linked to Dropbox", 404)
    version = db.get(MfgFileVersion, version_id)
    if version and version.status in {"approved", "superseded"}:
        raise LinkError("An approved revision stays linked to its archived copy", 409)
    db.delete(remote)
    db.commit()


def _archive_version(db: Session, client: DropboxClient, version: MfgFileVersion, remote: MfgRemoteFile) -> None:
    root = storage_root(get_settings().mfg_storage_root)
    path = safe_storage_path(root, version.storage_key)
    if path.is_file():
        remote.archived_locally = True
        return
    chunks = list(client.download_id(remote.remote_id, remote.rev))
    digest = hashlib.sha256(b"".join(chunks)).hexdigest()
    if digest != version.sha256.strip():
        raise LinkError("The archived copy does not match the approved checksum", 409)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".partial")
    try:
        temporary.write_bytes(b"".join(chunks))
        temporary.replace(path)
    except Exception:
        temporary.unlink(missing_ok=True)
        discard_new_blob(root, version.storage_key, True)
        raise
    remote.archived_locally = True


def archive_if_remote(db: Session, client: DropboxClient | None, version: MfgFileVersion) -> None:
    remote = db.scalar(select(MfgRemoteFile).where(MfgRemoteFile.file_version_id == version.id))
    if remote is None:
        return
    if client is None:
        raise LinkError("Dropbox is not connected, so the approved copy cannot be archived", 409)
    _archive_version(db, client, version, remote)
