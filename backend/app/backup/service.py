"""Standalone Hoodoo backup jobs. The web process does not have to be running."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import tarfile
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from app.backup.crypto import decrypt_file, encrypt_file
from app.backup.retention import Generation, removable_points
from app.mfg.dropbox_api import content_hash
from app.backup.forge_paths import canonical_archive_path
from app.mfg.dropbox_paths import named_backup_path
from app.mfg.secrets import load_key

ANCHORAGE = ZoneInfo("America/Anchorage")
POINT_PREFIX = "HAK-"
EXCLUDES = {
    ".env",
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    "node_modules",
    "mfg-storage",
    "hoodoo-secrets",
    "incoming",
}


class BackupBusy(Exception):
    pass


class BackupFailed(Exception):
    pass


@dataclass
class Uploaded:
    path: str
    size: int
    content_hash: str
    sha256: str


def now_anchorage(clock: datetime | None = None) -> datetime:
    current = clock or datetime.now(ANCHORAGE)
    if current.tzinfo is None:
        current = current.replace(tzinfo=ANCHORAGE)
    return current.astimezone(ANCHORAGE)


def make_point(clock: datetime | None = None) -> str:
    return POINT_PREFIX + now_anchorage(clock).strftime("%Y%m%dT%H%M%S")


def next_slot(kind: str, clock: datetime | None = None) -> datetime:
    current = now_anchorage(clock)
    hours = {"database": (2, 0), "website": (2, 30), "manufacturing": (3, 0), "verify": (3, 20)}
    hour, minute = hours.get(kind, (2, 0))
    slot = current.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if slot <= current:
        slot += timedelta(days=1)
    return slot


class JobLock:
    def __init__(self, path: Path):
        self.path = path
        self.handle = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = self.path.open("a+")
        try:
            fcntl.flock(self.handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            self.handle.close()
            raise BackupBusy("A backup is already running") from exc
        return self

    def __exit__(self, exc_type, exc, tb):
        if self.handle:
            fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
            self.handle.close()
        return False


def sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            block = handle.read(1024 * 1024)
            if not block:
                break
            hasher.update(block)
    return hasher.hexdigest()


def write_manifest(path: Path, recovery_point: str, kind: str, plaintext_sha: str, byte_size: int) -> None:
    path.write_text(
        json.dumps(
            {
                "recovery_point": recovery_point,
                "kind": kind,
                "sha256": plaintext_sha,
                "bytes": byte_size,
            },
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    os.chmod(path, 0o600)


def encrypt_and_upload(
    *,
    source: Path,
    dest_cipher: Path,
    key: bytes,
    recovery_point: str,
    kind: str,
    upload,
) -> Uploaded:
    plaintext_sha = sha256_file(source)
    encrypt_file(source, dest_cipher, key)
    ciphertext = dest_cipher.read_bytes()
    try:
        remote = canonical_archive_path(recovery_point, kind)
    except Exception:
        remote = named_backup_path(recovery_point, kind)
    uploaded = upload(remote, ciphertext)
    remote_hash = (uploaded or {}).get("content_hash") or content_hash(ciphertext)
    if int((uploaded or {}).get("size") or len(ciphertext)) != len(ciphertext):
        raise BackupFailed(f"{kind} upload size did not match")
    if remote_hash != content_hash(ciphertext):
        raise BackupFailed(f"{kind} upload hash did not match")
    source.unlink(missing_ok=True)
    dest_cipher.unlink(missing_ok=True)
    display = (uploaded or {}).get("path_display") or remote
    return Uploaded(path=display, size=len(ciphertext), content_hash=remote_hash, sha256=plaintext_sha)


def verify_plaintext(cipher: Path, key: bytes, expected_sha: str, work: Path) -> None:
    restored = work / "restore-check.bin"
    try:
        actual = decrypt_file(cipher, restored, key)
    finally:
        restored.unlink(missing_ok=True)
    if actual != expected_sha:
        raise BackupFailed("Restored backup does not match its manifest")


def build_tree_archive(source: Path, dest: Path, extras: list[Path] | None = None) -> None:
    def skip(path: Path) -> bool:
        return any(part in EXCLUDES or part.endswith(".pyc") for part in path.parts)

    with tarfile.open(dest, "w") as archive:
        if source.is_dir():
            for path in sorted(source.rglob("*")):
                if skip(path) or not path.is_file():
                    continue
                archive.add(path, arcname=str(path.relative_to(source)))
        for extra in extras or []:
            if extra.is_file():
                archive.add(extra, arcname=f"config/{extra.name}")


def consistent(points: dict[str, str]) -> bool:
    values = [value for value in points.values() if value]
    return len(values) >= 3 and len(set(values)) == 1


def load_backup_key() -> bytes:
    from app.config import get_settings

    return load_key(get_settings().mfg_backup_key_file)
