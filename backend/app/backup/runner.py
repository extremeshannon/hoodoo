"""Run one backup generation and record it. Callers supply the dump and upload steps."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.backup.retention import Generation, removable_points
from app.backup.service import (
    BackupFailed,
    JobLock,
    build_tree_archive,
    encrypt_and_upload,
    make_point,
    next_slot,
    now_anchorage,
    sha256_file,
    verify_plaintext,
    write_manifest,
)
from app.backup.forge_paths import canonical_archive_path, canonical_manifest_path, legacy_archive_path
from app.mfg.dropbox_paths import named_backup_path
from app.mfg.models import MfgBackupRun, MfgRemoteFile


KINDS = ("database", "website", "configuration", "manufacturing")


def _record(db: Session, point: str, kind: str, uploaded, verified: bool = False, error: str | None = None) -> MfgBackupRun:
    row = MfgBackupRun(
        recovery_point=point,
        kind=kind,
        status="failed" if error else "succeeded",
        finished_at=datetime.now(timezone.utc),
        byte_size=None if uploaded is None else uploaded.size,
        sha256=None if uploaded is None else uploaded.sha256,
        dropbox_content_hash=None if uploaded is None else uploaded.content_hash,
        dropbox_path=None if uploaded is None else uploaded.path,
        verified=verified,
        error=(error or None),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def run_archive(
    db: Session,
    *,
    kind: str,
    point: str,
    work: Path,
    key: bytes,
    produce,
    upload,
    attempts: int = 3,
) -> MfgBackupRun:
    work.mkdir(parents=True, exist_ok=True)
    plain = work / f"{point}-{kind}.bin"
    cipher = work / f"{point}-{kind}.hbak"
    manifest = work / f"{point}-{kind}.json"
    last_error = "Backup failed"
    for _ in range(attempts):
        try:
            produce(plain)
            write_manifest(manifest, point, kind, sha256_file(plain), plain.stat().st_size)
            uploaded = encrypt_and_upload(
                source=plain,
                dest_cipher=cipher,
                key=key,
                recovery_point=point,
                kind=kind,
                upload=upload,
            )
            manifest.unlink(missing_ok=True)
            row = _record(db, point, kind, uploaded)
            try:
                publish_manifest(db, point, upload)
            except Exception as exc:
                row.error = f"Manifest upload failed: {exc}"[:300]
                db.commit()
            return row
        except Exception as exc:
            last_error = str(exc)[:300]
            plain.unlink(missing_ok=True)
            cipher.unlink(missing_ok=True)
    return _record(db, point, kind, None, error=last_error)


def publish_manifest(db: Session, point: str, upload) -> str:
    """Rewrite the one recovery manifest for this HAK generation."""
    rows = db.scalars(
        select(MfgBackupRun).where(MfgBackupRun.recovery_point == point, MfgBackupRun.status == "succeeded")
    ).all()
    body = {
        "recovery_point": point,
        "archives": [
            {
                "kind": row.kind,
                "path": row.dropbox_path,
                "sha256": row.sha256,
                "bytes": row.byte_size,
                "content_hash": row.dropbox_content_hash,
                "verified": row.verified,
            }
            for row in rows
            if row.kind in KINDS and row.dropbox_path
        ],
    }
    try:
        remote = canonical_manifest_path(point)
    except Exception:
        remote = named_backup_path(point, "manifest")
    payload = json.dumps(body, sort_keys=True).encode("utf-8")
    upload(remote, payload)
    return remote


def verify_generation(db: Session, point: str, metadata) -> MfgBackupRun:
    rows = db.scalars(select(MfgBackupRun).where(MfgBackupRun.recovery_point == point, MfgBackupRun.status == "succeeded")).all()
    found = {row.kind: row for row in rows if row.kind in KINDS}
    if set(found) != set(KINDS):
        return _record(db, point, "verify", None, error="Not every archive in this generation is present")
    if len({row.recovery_point for row in found.values()}) != 1:
        return _record(db, point, "verify", None, error="Recovery point does not match across archives")
    for row in found.values():
        meta = metadata(row.dropbox_path)
        if int(meta.get("size") or 0) != int(row.byte_size or 0) or meta.get("content_hash") != row.dropbox_content_hash:
            return _record(db, point, "verify", None, error=f"{row.kind} upload did not match the stored checksum")
        row.verified = True
    db.commit()
    return _record(db, point, "verify", None, verified=True)


def restore_check(db: Session, point: str, download, key: bytes, work: Path) -> MfgBackupRun:
    row = db.scalar(
        select(MfgBackupRun)
        .where(MfgBackupRun.recovery_point == point, MfgBackupRun.kind == "database", MfgBackupRun.verified.is_(True))
        .order_by(MfgBackupRun.finished_at.desc())
    )
    if row is None or not row.sha256 or not row.dropbox_path:
        return _record(db, point, "restore", None, error="No verified database archive to restore")
    cipher = work / "restore.hbak"
    cipher.write_bytes(download(row.dropbox_path))
    try:
        verify_plaintext(cipher, key, row.sha256, work)
    except BackupFailed as exc:
        return _record(db, point, "restore", None, error=str(exc))
    finally:
        cipher.unlink(missing_ok=True)
    return _record(db, point, "restore", None, verified=True)


def apply_retention(db: Session, delete_generation) -> list[str]:
    rows = db.scalars(select(MfgBackupRun).where(MfgBackupRun.kind == "verify", MfgBackupRun.verified.is_(True))).all()
    generations = []
    for row in rows:
        when = row.finished_at or row.started_at
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        generations.append(Generation(row.recovery_point, when.astimezone(now_anchorage().tzinfo), True))
    remove = sorted(removable_points(generations))
    for point in remove:
        for kind in (*KINDS, "manifest"):
            delete_generation(named_backup_path(point, kind))
        for row in db.scalars(select(MfgBackupRun).where(MfgBackupRun.recovery_point == point)).all():
            db.delete(row)
    db.commit()
    return remove


def manufacturing_index(db: Session, dest: Path) -> None:
    rows = db.scalars(select(MfgRemoteFile).where(MfgRemoteFile.archived_locally.is_(True))).all()
    dest.write_text(
        json.dumps(
            [
                {"remote_id": row.remote_id, "rev": row.rev, "path": row.path, "archived_locally": True}
                for row in rows
            ]
        ),
        encoding="utf-8",
    )


def website_archive(repo: Path, dest: Path, nginx: Path | None) -> None:
    extras = [nginx] if nginx and nginx.is_file() else []
    build_tree_archive(repo, dest, extras)


def configuration_archive(repo: Path, dest: Path, nginx: Path | None) -> None:
    """Deployment files only. Secret files are not archived."""
    import tarfile

    names = ("docker-compose.yml", "Dockerfile.api", ".env.example")
    with tarfile.open(dest, "w") as archive:
        for name in names:
            path = repo / name
            if path.is_file():
                archive.add(path, arcname=name)
        ops = repo / "ops"
        if ops.is_dir():
            for path in sorted(ops.rglob("*")):
                if not path.is_file() or "secret" in path.name.lower():
                    continue
                archive.add(path, arcname=str(path.relative_to(repo)))
        if nginx and nginx.is_file():
            archive.add(nginx, arcname="nginx/hoodooak.com")


def new_point() -> str:
    return make_point()


def scheduled_next() -> dict[str, str]:
    return {kind: next_slot(kind).isoformat() for kind in (*KINDS, "verify")}


def run_locked(lock_path: Path):
    return JobLock(lock_path)


def dump_postgres(database_url: str, dest: Path) -> None:
    import os
    import shutil
    import subprocess

    prepared = os.environ.get("MFG_PREPARED_DATABASE_DUMP", "").strip()
    if prepared and Path(prepared).is_file():
        dest.write_bytes(Path(prepared).read_bytes())
        Path(prepared).unlink(missing_ok=True)
        return
    libpq = database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    if not shutil.which("pg_dump"):
        raise BackupFailed("pg_dump is not installed")
    result = subprocess.run(["pg_dump", "--format=custom", "--file", str(dest), libpq], capture_output=True)
    if result.returncode != 0:
        raise BackupFailed("Database dump failed")


def execute_configured_job(kind: str) -> int:
    """Run one scheduled job with the configured key, database, and backup Dropbox app."""
    from app.config import get_settings
    from app.database import SessionLocal
    from app.mfg.connections import client_for
    from app.mfg.secrets import SecretError, load_key

    settings = get_settings()
    try:
        key = load_key(settings.mfg_backup_key_file)
    except SecretError:
        return 1
    work = Path(settings.mfg_backup_work_dir or "/var/lib/hoodoo/backup-work")
    work.mkdir(parents=True, exist_ok=True)
    marker = work / "recovery-point.txt"
    if kind == "database":
        point = new_point()
        marker.write_text(point, encoding="utf-8")
    elif marker.is_file():
        point = marker.read_text(encoding="utf-8").strip()
    else:
        raise BackupFailed("The database backup for this recovery point has not been created")
    db = SessionLocal()
    try:
        def upload(remote_path: str, payload: bytes):
            client = client_for(db, "backup", unrestricted=True)
            mode = "overwrite" if remote_path.endswith("-manifest.json") else "add"
            return client.upload(remote_path, payload, mode=mode)

        if kind == "database":
            row = run_archive(db, kind="database", point=point, work=work, key=key, produce=lambda dest: dump_postgres(settings.database_url, dest), upload=upload)
        elif kind in {"website", "configuration"}:
            repo = Path(settings.repo_root or ".").resolve()
            nginx = Path(settings.mfg_nginx_config)
            site = nginx if nginx.is_file() else None
            row = None
            if kind == "website":
                row = run_archive(
                    db,
                    kind="website",
                    point=point,
                    work=work,
                    key=key,
                    produce=lambda dest: website_archive(repo, dest, site),
                    upload=upload,
                )
            config_row = run_archive(
                db,
                kind="configuration",
                point=point,
                work=work,
                key=key,
                produce=lambda dest: configuration_archive(repo, dest, site),
                upload=upload,
            )
            if row is None or config_row.status != "succeeded":
                row = config_row
        elif kind == "manufacturing":
            root = Path(settings.mfg_storage_root or work)
            index = work / "approved-index.json"
            manufacturing_index(db, index)
            row = run_archive(
                db,
                kind="manufacturing",
                point=point,
                work=work,
                key=key,
                produce=lambda dest: build_tree_archive(root, dest, [index] if index.is_file() else None),
                upload=upload,
            )
        elif kind == "verify":
            row = verify_generation(db, point, lambda path: client_for(db, "backup", unrestricted=True).file_metadata(path))
            if row.verified:
                publish_manifest(db, point, upload)
        else:
            client = client_for(db, "backup", unrestricted=True)

            def _download(path: str) -> bytes:
                folder = path if path.startswith("/") else f"/{path}"
                headers = client._auth()
                headers["Dropbox-API-Arg"] = __import__("json").dumps({"path": folder})
                _response, payload = client._send("POST", "https://content.dropboxapi.com/2/files/download", headers, b"")
                return payload

            row = restore_check(db, point, _download, key, work)
        return 0 if row.status == "succeeded" or row.verified else 1
    except (SecretError, BackupFailed):
        return 1
    finally:
        db.close()
