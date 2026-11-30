"""Dropbox path rules. Every manufacturing file operation stays inside a configured root."""

from __future__ import annotations


class PathRejected(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.status_code = 403


def normalize_dropbox_path(path: str | None) -> str:
    raw = (path or "").replace("\\", "/").strip()
    if raw in {"", "/"}:
        return ""
    if raw.startswith("id:"):
        raise PathRejected("A Dropbox id is not a folder path")
    parts: list[str] = []
    for part in raw.split("/"):
        if part in {"", "."}:
            continue
        if part == "..":
            raise PathRejected("That path leaves the manufacturing roots")
        parts.append(part)
    if not parts:
        return ""
    return "/" + "/".join(parts)


def is_under_root(path: str, root: str) -> bool:
    folder = normalize_dropbox_path(path)
    base = normalize_dropbox_path(root)
    if not base:
        return False
    return folder.casefold() == base.casefold() or folder.casefold().startswith(base.casefold() + "/")


def enforce_roots(path: str, roots: list[str]) -> str:
    folder = normalize_dropbox_path(path)
    if not roots or not any(is_under_root(folder, root) for root in roots):
        raise PathRejected("That path is outside the configured manufacturing roots")
    return folder


def safe_backup_name(recovery_point: str, filename: str) -> str:
    point = (recovery_point or "").strip()
    name = filename.replace("\\", "/").split("/")[-1]
    if not point.startswith("HAK-") or "/" in point or ".." in point:
        raise PathRejected("Invalid recovery point")
    if not name or name in {".", ".."} or "/" in name or "\\" in name:
        raise PathRejected("Invalid backup filename")
    return f"/{point}/{name}"
