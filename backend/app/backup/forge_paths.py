"""Canonical Dropbox paths under Hoodoo Forge/Backups (Phase 5 layout).

Legacy Hoodoo Backups app folders (/Database, /Website, …) remain readable; new writes use this tree.
"""

from __future__ import annotations

from app.mfg.dropbox_paths import PathRejected

FORGE_BACKUP_ROOT = "/Hoodoo Forge/Backups"

CATEGORY_FOLDERS = {
    "database": "01 Database",
    "website": "02 Website",
    "deployment": "03 Deployment",
    "configuration": "04 Configuration",
    "forge_command": "05 Forge Command",
    "manufacturing": "06 Manufacturing",
    "workstations": "07 Workstations",
    "recovery_docs": "08 Recovery Documentation",
    "archive": "99 Archive",
}

LEGACY_FOLDERS = {
    "database": "/Database",
    "website": "/Website",
    "configuration": "/Configuration",
    "manufacturing": "/Manufacturing Archive",
    "manifest": "/Backup Logs",
}


def _check_point(recovery_point: str) -> str:
    point = (recovery_point or "").strip()
    if not point.startswith("HAK-") or "/" in point or ".." in point:
        raise PathRejected("Invalid recovery point")
    return point


def canonical_archive_path(recovery_point: str, kind: str, *, ext: str = "hbak") -> str:
    point = _check_point(recovery_point)
    folder = CATEGORY_FOLDERS.get(kind)
    if folder is None:
        raise PathRejected("Unknown backup archive kind")
    return f"{FORGE_BACKUP_ROOT}/{folder}/{point}-{kind}.{ext}"


def canonical_manifest_path(recovery_point: str) -> str:
    point = _check_point(recovery_point)
    return f"{FORGE_BACKUP_ROOT}/{CATEGORY_FOLDERS['recovery_docs']}/{point}-manifest.json"


def deploy_bundle_path(deploy_label: str, filename: str) -> str:
    label = (deploy_label or "").strip()
    if not label.startswith("deploy-") or "/" in label or ".." in label:
        raise PathRejected("Invalid deploy label")
    name = filename.replace("\\", "/").split("/")[-1]
    if not name or name in {".", ".."}:
        raise PathRejected("Invalid filename")
    return f"{FORGE_BACKUP_ROOT}/{CATEGORY_FOLDERS['deployment']}/{label}/{name}"


def legacy_archive_path(recovery_point: str, kind: str) -> str:
    from app.mfg.dropbox_paths import named_backup_path

    return named_backup_path(recovery_point, kind if kind != "manifest" else "manifest")