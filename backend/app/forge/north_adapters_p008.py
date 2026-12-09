"""Package 008: documents (live data only)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.forge import north_live as live
from app.mfg.models import MfgRemoteFile


def _base(db: Session) -> dict[str, Any]:
    files = int(db.scalar(select(func.count()).select_from(MfgRemoteFile)) or 0)
    return {
        "DOC_STATS": [
            ("folder", "0", "Indexed files", "orange", ""),
            ("cloud", "0", "Dropbox paths", "blue", ""),
            ("hard-drive", live.MISSING, "Storage", "white", ""),
        ],
        "DOC_TREE": [],
        "DOC_RECENT": [],
        "DOC_APPROVALS": [],
        "DOC_TEMPLATES": [],
        "DOC_SOPS": [],
        "DOC_DESIGN": [],
        "DOC_EMPTY": files == 0,
        "DOC_NOTE": f"{files} remote file records." if files else "No Dropbox files indexed yet.",
    }


def doc_dashboard_page(db: Session) -> dict[str, Any]:
    return {"title": "Document Management Dashboard", "sub": "dashboard", **_base(db)}


def doc_explorer_page(db: Session) -> dict[str, Any]:
    return {"title": "File Explorer", "sub": "explorer", **_base(db)}


def doc_preview_page(db: Session) -> dict[str, Any]:
    return {"title": "Preview & Revisions", "sub": "preview", **_base(db)}


def doc_templates_page(db: Session) -> dict[str, Any]:
    return {"title": "Templates", "sub": "templates", **_base(db)}


def doc_sops_page(db: Session) -> dict[str, Any]:
    return {"title": "SOPs", "sub": "sops", **_base(db)}


def doc_design_page(db: Session) -> dict[str, Any]:
    return {"title": "Design Library", "sub": "design", **_base(db)}