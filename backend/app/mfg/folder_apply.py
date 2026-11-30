"""Create missing template directories. Existing Dropbox files and folders are left untouched."""

from __future__ import annotations

from app.mfg.dropbox_api import DropboxApiError
from app.mfg.folder_catalog import flattened


def preview(nodes) -> list[dict]:
    return [{"path": path, "required": required} for path, required in flattened(nodes)]


def create_missing(client, root: str, nodes, *, required_only: bool = False) -> dict:
    """Create only directories that are not already present under root.

    required_only leaves optional template directories for a later request.
    Existing directories are never renamed or deleted.
    """
    created: list[str] = []
    present: list[str] = []
    skipped: list[str] = []
    base = root.rstrip("/")
    for path, required in flattened(nodes):
        remote = f"{base}/{path}"
        if required_only and not required:
            skipped.append(remote)
            continue
        try:
            client.metadata(remote)
        except DropboxApiError as exc:
            if "not_found" not in str(exc).lower():
                raise
        else:
            present.append(remote)
            continue
        try:
            client.create_folder(remote)
        except DropboxApiError as exc:
            if "conflict" not in str(exc).lower():
                raise
            present.append(remote)
            continue
        created.append(remote)
    return {"created": created, "present": present, "skipped": skipped}
