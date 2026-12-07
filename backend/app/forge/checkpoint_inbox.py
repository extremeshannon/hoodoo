"""Large manufacturing checkpoint handoff (BASE -> Dropbox) without Claude 25MB chat uploads.

Preferred path: Dropbox Desktop sync on HOODOO-BASE into the issued inbox folder, then complete registration.
Optional path: authorized HOODOO-BASE agent posts chunks to the API (server uploads via manufacturing Dropbox session).
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime
from typing import Any

CHECKPOINT_INBOX = "/Hoodoo Forge/Development Status/Claude/Checkpoints/Inbox"
PRODUCT_LIBRARY_ROOT = "/Hoodoo Forge/Products"


def issue_checkpoint(*, title: str, product_id: str = "", computer: str = "HOODOO-BASE") -> dict[str, Any]:
    if computer != "HOODOO-BASE":
        raise ValueError("checkpoints_only_from_base")
    checkpoint_id = f"cp-{datetime.now(UTC).strftime('%Y%m%d')}-{uuid.uuid4().hex[:8]}"
    folder = f"{CHECKPOINT_INBOX}/{checkpoint_id}"
    library_hint = f"{PRODUCT_LIBRARY_ROOT}/{product_id.strip('/')}" if product_id else PRODUCT_LIBRARY_ROOT
    return {
        "schema": "forge.checkpoint.issue.v1",
        "checkpoint_id": checkpoint_id,
        "computer": computer,
        "title": title[:200],
        "dropbox_inbox_folder": folder,
        "product_library_root": library_hint,
        "instructions": [
            "Copy checkpoint files into the inbox folder using Dropbox Desktop on HOODOO-BASE (no size limit).",
            "Do not use Claude chat file upload for large binaries.",
            "When sync completes, POST /api/v1/forge/command/checkpoints/complete with file manifest.",
        ],
    }


def upload_chunk(db, *, checkpoint_id: str, filename: str, offset: int, payload: bytes, finish: bool) -> dict[str, Any]:
    from app.mfg.connections import client_for

    if ".." in checkpoint_id or "/" in checkpoint_id:
        raise ValueError("invalid_checkpoint_id")
    safe = filename.replace("\\", "/").split("/")[-1]
    if not safe:
        raise ValueError("invalid_filename")
    remote = f"{CHECKPOINT_INBOX}/{checkpoint_id}/{safe}"
    if offset != 0:
        raise ValueError("multipart_offset_use_desktop_sync")
    client = client_for(db, "manufacturing", unrestricted=True)
    try:
        client.create_folder(f"{CHECKPOINT_INBOX}/{checkpoint_id}")
    except Exception:
        pass
    client.upload(remote, payload, mode="overwrite")
    return {"path": remote, "bytes": len(payload), "finish": finish}


def complete_checkpoint(db, *, checkpoint_id: str, files: list[dict[str, Any]]) -> dict[str, Any]:
    from app.mfg.connections import client_for

    client = client_for(db, "manufacturing", unrestricted=True)
    verified = []
    for item in files:
        name = str(item.get("name") or "").replace("\\", "/").split("/")[-1]
        path = f"{CHECKPOINT_INBOX}/{checkpoint_id}/{name}"
        meta = client.metadata(path)
        if meta.get(".tag") != "file":
            raise ValueError(f"missing:{name}")
        size = int(meta.get("size") or 0)
        if item.get("sha256"):
            # Dropbox content hash differs from sha256; record declared sha for owner verification workflows.
            pass
        verified.append({"name": name, "path": path, "bytes": size, "declared_sha256": item.get("sha256")})
    return {
        "schema": "forge.checkpoint.complete.v1",
        "checkpoint_id": checkpoint_id,
        "verified_files": verified,
        "completed_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()