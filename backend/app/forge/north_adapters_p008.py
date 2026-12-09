"""Package 008: documents (live data only)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.forge import north_live as live
from app.mfg.models import MfgRemoteFile


def _base(db: Session) -> dict[str, Any]:
    files = int(db.scalar(select(func.count()).select_from(MfgRemoteFile)) or 0)
    shell = live.doc_shell()
    explorer = live.remote_explorer(db)
    quota = live.dropbox_quota(db)
    return {
        "DOC_STATS": [
            ("folder", str(files), "Indexed files", "orange", ""),
            ("cloud", str(len(explorer["DX_TREE"])), "Top folders", "blue", ""),
            ("hard-drive", quota["label"], "Storage", "white", ""),
        ],
        "DOC_TREE": [],
        "DOC_RECENT": [],
        "DOC_APPROVALS": [],
        "DOC_TEMPLATES": [],
        "DOC_SOPS": [],
        "DOC_DESIGN": [],
        "DOC_EMPTY": files == 0,
        "DOC_NOTE": f"{files} remote file records." if files else "No Dropbox files indexed yet.",
        "DX_QUOTA": quota,
        **explorer,
        **shell,
    }


def doc_dashboard_page(db: Session) -> dict[str, Any]:
    return {"title": "Document Management Dashboard", "sub": "dashboard", **_base(db)}


def doc_explorer_page(db: Session) -> dict[str, Any]:
    return {"title": "File Explorer", "sub": "explorer", **_base(db)}


def doc_preview_page(db: Session, version_id: str | None = None) -> dict[str, Any]:
    """Preview one stored file version (newest by default) and list its revisions."""
    from uuid import UUID

    from app.mfg.models import MfgFile, MfgFileVersion, MfgProduct, MfgProductFile

    recent = db.scalars(select(MfgFileVersion).order_by(MfgFileVersion.uploaded_at.desc()).limit(12)).all()
    current = None
    if version_id:
        try:
            current = db.get(MfgFileVersion, UUID(version_id))
        except ValueError:
            current = None
    if current is None and recent:
        current = recent[0]

    def card(v) -> dict[str, Any]:
        name = v.original_filename or ""
        url = f"/api/mfg/file-versions/{v.id}/content"
        is_image = name.lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".gif")) and live.version_servable(db, v)
        return {
            "id": str(v.id),
            "filename": name,
            "ext": (name.rsplit(".", 1)[-1].upper() if "." in name else "FILE")[:5],
            "url": url,
            "preview": url if is_image else live.PLACEHOLDER_IMG,
            "is_image": is_image,
            "revision": v.revision_label or f"v{v.version_number}",
            "status": (v.status or "").replace("_", " ").title(),
            "uploaded": live.fmt_dt(v.uploaded_at),
            "size": f"{v.byte_size / 1_048_576:.1f} MB" if v.byte_size else live.MISSING,
            "mime": v.mime_type or live.MISSING,
        }

    cur = None
    revs: list[dict[str, Any]] = []
    if current is not None:
        cur = card(current)
        f = db.get(MfgFile, current.file_id)
        cur["title"] = f.title if f else cur["filename"]
        product = db.execute(
            select(MfgProduct.code, MfgProduct.name)
            .join(MfgProductFile, MfgProductFile.product_id == MfgProduct.id)
            .where(MfgProductFile.file_id == current.file_id)
            .limit(1)
        ).first()
        cur["product"] = product.name if product else live.MISSING
        cur["product_code"] = product.code if product else ""
        revs = [
            card(v)
            for v in db.scalars(
                select(MfgFileVersion)
                .where(MfgFileVersion.file_id == current.file_id)
                .order_by(MfgFileVersion.version_number.desc())
            ).all()
        ]
    return {
        "title": "Preview & Revisions",
        "sub": "preview",
        **_base(db),
        "PV": cur,
        "PV_REVS": revs,
        "PV_RECENT": [card(v) for v in recent],
    }


def doc_templates_page(db: Session) -> dict[str, Any]:
    return {"title": "Templates", "sub": "templates", **_base(db)}


def doc_sops_page(db: Session) -> dict[str, Any]:
    return {"title": "SOPs", "sub": "sops", **_base(db)}


def doc_design_page(db: Session) -> dict[str, Any]:
    return {"title": "Design Library", "sub": "design", **_base(db)}