"""Dropbox folders under Hoodoo Forge Product Masters for the apparel product line."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.mfg.batch01 import _handoff_path, permanent_id_for
from app.mfg.dropbox_api import DropboxApiError, DropboxClient
from app.mfg.dropbox_paths import PathRejected, enforce_roots
from app.mfg.folder_apply import create_missing
from app.mfg.folder_catalog import APPAREL_PRODUCT_MASTER
from app.mfg.models import MfgProduct
from app.mfg.products import ProductError, _audit, _ensure_folder, _segment

APPAREL_MASTERS_ROOT = "/Hoodoo Forge/Product Masters/APP - Apparel"

BATCH_KEY_BY_PERMANENT: dict[str, str] = {
    "HF-APP-TSH-006": "RAG-M-LS",
    "HF-APP-TSH-007": "RAG-M-QRT",
    "HF-APP-TSH-008": "RAG-M-SS",
    "HF-APP-TSH-009": "RAG-W-LS",
    "HF-APP-TSH-010": "RAG-W-QRT",
    "HF-APP-TSH-011": "RAG-W-SS",
    "HF-APP-TSH-012": "RAG-Y-LS",
    "HF-APP-BRA-001": "BRA-001",
    "HF-APP-PNT-001": "PNT-001",
    "HF-APP-POL-001": "POL-001",
    "HF-APP-POL-002": "POL-002",
    "HF-APP-POL-003": "POL-003",
    "HF-APP-SWT-001": "SWT-001",
    "HF-APP-SWT-002": "SWT-002",
    "HF-APP-SWT-003": "SWT-003",
    "HF-APP-HDY-001": "HDY-001",
    "HF-APP-JSY-001": "JSY-001",
}

BATCH02_KEY_BY_PERMANENT: dict[str, str] = {
    "HF-APP-TSH-013": "RAG-Y-QRT",
    "HF-APP-TSH-014": "RAG-Y-SS",
    "HF-APP-TSH-015": "SET-M-QRT",
    "HF-APP-TSH-016": "SET-K-SS",
    "HF-APP-TSH-017": "SET-K-QRT",
    "HF-APP-TSH-018": "SET-K-LS",
    "HF-APP-TSH-019": "SET-W-SS",
    "HF-APP-TSH-020": "SET-W-QRT",
    "HF-APP-TSH-021": "SET-W-LS",
    "HF-APP-TSH-022": "RAG-W-QRT-ST",
    "HF-APP-HDY-002": "HDY-W",
    "HF-APP-HDY-003": "HDY-Y",
}

def _handoff_roots_by_batch_key() -> dict[str, str]:
    try:
        path = _handoff_path()
    except FileNotFoundError:
        return {}
    handoff = json.loads(path.read_text())
    roots: dict[str, str] = {}
    for product in handoff.get("products") or []:
        key = product.get("key")
        if not key:
            continue
        for file in product.get("files") or []:
            dropbox = file.get("dropbox") or ""
            match = re.match(r"(/Hoodoo Forge/Product Masters/APP - Apparel/[^/]+)", dropbox)
            if match:
                roots[key] = match.group(1)
                break
    return roots


def _batch02_handoff_path() -> Path:
    backend_root = Path(__file__).resolve().parents[2]
    for rel in ("data/cursor/BATCH-02_HANDOFF.json",):
        candidate = backend_root / rel
        if candidate.is_file():
            return candidate
    docs = backend_root.parent / "docs/hoodoo-forge/cursor/BATCH-02_HANDOFF.json"
    if docs.is_file():
        return docs
    raise FileNotFoundError("BATCH-02_HANDOFF.json")


def _handoff_roots_by_permanent() -> dict[str, str]:
    try:
        path = _handoff_path()
    except FileNotFoundError:
        return {}
    handoff = json.loads(path.read_text())
    by_key = _handoff_roots_by_batch_key()
    out: dict[str, str] = {}
    for product in handoff.get("products") or []:
        key = product.get("key")
        pid = permanent_id_for(product)
        if pid and key and key in by_key:
            out[pid.upper()] = by_key[key]
    for permanent, batch_key in BATCH_KEY_BY_PERMANENT.items():
        if permanent in out:
            continue
        if batch_key in by_key:
            out[permanent] = by_key[batch_key]
    try:
        b02 = json.loads(_batch02_handoff_path().read_text())
        b02_keys: dict[str, str] = {}
        for product in b02.get("products") or []:
            key = product.get("key")
            if not key:
                continue
            for file in product.get("files") or []:
                dropbox = file.get("dropbox") or ""
                match = re.match(r"(/Hoodoo Forge/Product Masters/APP - Apparel/[^/]+)", dropbox)
                if match:
                    b02_keys[key] = match.group(1)
                    break
        for permanent, batch_key in BATCH02_KEY_BY_PERMANENT.items():
            if batch_key in b02_keys:
                out[permanent] = b02_keys[batch_key]
    except FileNotFoundError:
        pass
    return out


def permanent_id_for_product(db: Session, product: MfgProduct) -> str | None:
    row = db.execute(
        text(
            "SELECT permanent_id FROM mfg_registry_products "
            "WHERE product_id=:pid AND retired_at IS NULL"
        ),
        {"pid": product.id},
    ).scalar_one_or_none()
    if row:
        return str(row).upper()
    if product.code.upper().startswith("HF-APP-"):
        return product.code.upper()
    return None


def canonical_apparel_root(*, label: str, name: str) -> str:
    return f"{APPAREL_MASTERS_ROOT}/{label} - {_segment(name)}"


def resolve_apparel_root(db: Session, product: MfgProduct) -> str:
    handoff = _handoff_roots_by_permanent()
    permanent = permanent_id_for_product(db, product)
    if permanent and permanent in handoff:
        return handoff[permanent]
    label = permanent or product.code
    return canonical_apparel_root(label=label, name=product.name or product.code)


def _folder_exists(client: DropboxClient, path: str) -> bool:
    try:
        meta = client.metadata(path)
    except DropboxApiError as exc:
        if "not_found" in str(exc).lower():
            return False
        raise
    return meta.get(".tag") == "folder"


def provision_product_master_folders(
    db: Session,
    client: DropboxClient,
    roots: list[str],
    product: MfgProduct,
    actor_id,
    *,
    required_only: bool = False,
    skip_if_linked: bool = True,
) -> dict[str, Any]:
    if product.status == "archived":
        return {"skipped": "archived"}
    target = resolve_apparel_root(db, product)
    target = enforce_roots(target, roots)
    parent = target.rsplit("/", 1)[0]
    enforce_roots(parent, roots)

    if skip_if_linked and product.dropbox_path and product.dropbox_path.rstrip("/") == target.rstrip("/"):
        result = create_missing(client, product.dropbox_path, APPAREL_PRODUCT_MASTER, required_only=required_only)
        result["path"] = product.dropbox_path
        result["dropbox_id"] = product.dropbox_id
        result["action"] = "subfolders_only"
        _audit(db, product.id, actor_id, "folders_topped_up", {"created": len(result["created"])})
        db.commit()
        return result

    if skip_if_linked and product.dropbox_path and product.dropbox_path.rstrip("/") != target.rstrip("/"):
        raise ProductError(
            f"{product.code} is linked to {product.dropbox_path}; resolved target is {target}",
            409,
        )

    link_existing = _folder_exists(client, target)
    if link_existing:
        remote_id, display = _ensure_folder(client, target)
    else:
        _ensure_folder(client, parent)
        remote_id, display = _ensure_folder(client, target)

    product.dropbox_id = remote_id
    product.dropbox_path = display
    try:
        result = create_missing(client, display, APPAREL_PRODUCT_MASTER, required_only=required_only)
    except (DropboxApiError, PathRejected) as exc:
        product.sync_status = "error"
        product.sync_error = str(exc)[:300]
        db.commit()
        raise
    product.sync_status = "ready"
    product.sync_error = None
    action = "folder_linked" if link_existing else "folders_created"
    _audit(db, product.id, actor_id, action, {"path": display, "created": len(result["created"])})
    db.commit()
    result["path"] = display
    result["dropbox_id"] = remote_id
    result["action"] = action
    return result


def apparel_products_query():
    return (
        select(MfgProduct)
        .where(MfgProduct.status != "archived")
        .where(
            MfgProduct.code.like("HF-APP-%") | MfgProduct.code.like("INTAKE-APP-%"),
        )
        .order_by(MfgProduct.code)
    )


def provision_all_apparel(
    db: Session,
    client: DropboxClient | None,
    roots: list[str],
    actor_id,
    *,
    required_only: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    rows = list(db.scalars(apparel_products_query()).all())
    report: dict[str, Any] = {"products": [], "errors": []}
    for row in rows:
        entry: dict[str, Any] = {"code": row.code, "id": str(row.id)}
        try:
            target = resolve_apparel_root(db, row)
            entry["target"] = target
            if dry_run:
                entry["action"] = "dry_run"
                if row.dropbox_path:
                    entry["current"] = row.dropbox_path
                report["products"].append(entry)
                continue
            result = provision_product_master_folders(
                db,
                client,
                roots,
                row,
                actor_id,
                required_only=required_only,
                skip_if_linked=True,
            )
            entry.update({k: result.get(k) for k in ("action", "path", "created", "present", "skipped")})
            if "skipped" in result and len(result) == 1:
                entry["action"] = result["skipped"]
        except Exception as exc:  # noqa: BLE001 — bulk report
            entry["error"] = str(exc)[:500]
            report["errors"].append(entry)
        report["products"].append(entry)
    report["count"] = len(rows)
    return report