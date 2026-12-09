"""Package 005: customers (live data only)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.forge import north_live as live
from app.mfg.business_models import MfgCustomer


def _customers_map(db: Session) -> dict[str, str]:
    rows = db.scalars(select(MfgCustomer).order_by(MfgCustomer.name).limit(200)).all()
    return {r.name: "person" for r in rows}


def customers_directory_page(db: Session) -> dict[str, Any]:
    rows = db.scalars(select(MfgCustomer).order_by(MfgCustomer.name)).all()
    directory = []
    for row in rows:
        directory.append(
            (
                str(row.id),
                live.PLACEHOLDER_IMG,
                row.name,
                live.MISSING,
                live.MISSING,
                live.MISSING,
                live.MISSING,
                0,
                0,
                live.MISSING,
                live.fmt_date(row.created_at),
                live.MISSING,
            )
        )
    first_id = str(rows[0].id) if rows else None
    return {
        "title": "Customer Directory",
        "FIRST_CUSTOMER_ID": first_id,
        "SD_STATS": live.zero_stats(
            [
                ("users", "Customers", "orange"),
                ("briefcase", "Active Projects", "blue"),
                ("shopping-cart", "Open Orders", "green"),
            ]
        ),
        "SD_ST": [],
        "DIRECTORY": directory,
        "DIRECTORY_EMPTY": not directory,
        "CUSTOMERS": _customers_map(db),
    }


def _load_customer(db: Session, customer_id: str) -> MfgCustomer | None:
    from uuid import UUID

    try:
        return db.get(MfgCustomer, UUID(customer_id))
    except ValueError:
        return None


def customer_workspace_page(db: Session, customer_id: str) -> dict[str, Any] | None:
    row = _load_customer(db, customer_id)
    if row is None:
        return None
    c = {"id": str(row.id), "name": row.name, "kind": row.kind}
    return {
        "title": row.name,
        "c": c,
        "CUST_TABS": [("user", "Overview", None)],
        "CUSTOMERS": _customers_map(db),
    }


def branding_page(db: Session, customer_id: str) -> dict[str, Any] | None:
    base = customer_workspace_page(db, customer_id)
    if base is None:
        return None
    base["title"] = f"{base['c']['name']} — Branding & Artwork"
    base.update({"BL_TABS": [], "BL_STATS": [], "BL_FOLDERS": [], "BL_FILES": [], "BL_ST": {}})
    return base


def communications_page(db: Session, customer_id: str) -> dict[str, Any] | None:
    base = customer_workspace_page(db, customer_id)
    if base is None:
        return None
    base["title"] = f"{base['c']['name']} — Communications"
    base.update({"CM_TABS": [], "CM_KIND": {}, "COMMS": [], "CM_SUMMARY": [], "CM_RELATED": []})
    return base


def customer_portal_page(db: Session, customer_id: str) -> dict[str, Any] | None:
    base = customer_workspace_page(db, customer_id)
    if base is None:
        return None
    base["title"] = f"{base['c']['name']} — Portal"
    base["p"] = {"projects": [], "orders": []}
    base["PST2"] = {}
    return base


def customer_branding_page(db: Session, customer_id: str) -> dict[str, Any] | None:
    return branding_page(db, customer_id)


def customer_communications_page(db: Session, customer_id: str) -> dict[str, Any] | None:
    return communications_page(db, customer_id)


def customer_portal_view_page(db: Session, customer_id: str) -> dict[str, Any] | None:
    return customer_portal_page(db, customer_id)


def api_customers_list(db: Session) -> list[dict[str, Any]]:
    rows = db.scalars(select(MfgCustomer).order_by(MfgCustomer.name).limit(100)).all()
    return [{"id": str(r.id), "name": r.name} for r in rows]


def api_customer_detail(db: Session, cid: str) -> dict[str, Any]:
    page = customer_workspace_page(db, cid)
    return page or {}


def product_approval_page(db: Session) -> dict[str, Any]:
    return {
        "title": "Product Approval & Customer Review",
        "PA_STATS": [],
        "PA_TABS": [],
        "PA_QUEUE": [],
        "PA_STEPS": [],
        "PA_DETAILS": [],
        "QUEUE_EMPTY": True,
        "CUSTOMERS": _customers_map(db),
    }