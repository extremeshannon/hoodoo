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
    from sqlalchemy import func

    from app.mfg.sales_models import MfgQuote, MfgSalesOrder

    rows = db.scalars(select(MfgCustomer).order_by(MfgCustomer.name)).all()
    open_orders = dict(
        db.execute(
            select(MfgSalesOrder.customer_id, func.count())
            .where(MfgSalesOrder.status.in_(("open", "partial")))
            .group_by(MfgSalesOrder.customer_id)
        ).all()
    )
    quotes = dict(db.execute(select(MfgQuote.customer_id, func.count()).group_by(MfgQuote.customer_id)).all())
    directory = []
    for row in rows:
        directory.append(
            (
                str(row.id),
                live.PLACEHOLDER_IMG,
                row.name,
                row.kind.title(),
                live.MISSING,
                live.MISSING,
                live.MISSING,
                int(quotes.get(row.id, 0)),
                int(open_orders.get(row.id, 0)),
                live.MISSING,
                live.fmt_date(row.created_at),
                live.MISSING,
            )
        )
    first_id = str(rows[0].id) if rows else None
    return {
        "title": "Customer Directory",
        "FIRST_CUSTOMER_ID": first_id,
        "SD_STATS": live.stats(
            [
                ("users", "Customers", "orange"),
                ("briefcase", "Active Projects", "blue"),
                ("shopping-cart", "Open Orders", "green"),
            ],
            {"Customers": len(directory), "Open Orders": live.sales_order_counts(db)["total"]},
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


def _customer_record(db: Session, row: MfgCustomer) -> dict[str, Any]:
    from app.mfg.sales_models import MfgCustomerAddress, MfgCustomerContact, MfgQuote, MfgSalesOrder

    contacts = db.scalars(select(MfgCustomerContact).where(MfgCustomerContact.customer_id == row.id)).all()
    addresses = db.scalars(select(MfgCustomerAddress).where(MfgCustomerAddress.customer_id == row.id)).all()
    first = contacts[0] if contacts else None
    orders = db.scalars(
        select(MfgSalesOrder).where(MfgSalesOrder.customer_id == row.id).order_by(MfgSalesOrder.created_at.desc())
    ).all()
    quotes = db.scalars(select(MfgQuote).where(MfgQuote.customer_id == row.id).order_by(MfgQuote.created_at.desc())).all()
    return {
        "id": str(row.id),
        "name": row.name,
        "kind": row.kind.title(),
        "added": live.fmt_date(row.created_at),
        "notes": live.fmt_plain(row.notes),
        "contact": first.name if first else live.MISSING,
        "email": (first.email if first and first.email else live.MISSING),
        "phone": (first.phone if first and first.phone else live.MISSING),
        "contacts": [(c.name, c.email or live.MISSING, c.phone or live.MISSING) for c in contacts],
        "addresses": [(a.kind.title(), a.lines.replace("\n", ", ")) for a in addresses],
        "orders": [(o.number, o.status.title(), live.fmt_date(o.created_at)) for o in orders],
        "quotes": [(q.number, q.status.replace("_", " ").title(), live.fmt_date(q.created_at)) for q in quotes],
    }


CUSTOMER_TABS = [
    ("overview", "Overview", ""),
    ("branding", "Branding & Artwork", "/branding"),
    ("communications", "Communications", "/communications"),
    ("portal", "Portal View", "/portal"),
]


def customer_workspace_page(db: Session, customer_id: str) -> dict[str, Any] | None:
    row = _load_customer(db, customer_id)
    if row is None:
        return None
    c = _customer_record(db, row)
    return {
        "title": row.name,
        "c": c,
        "CUST_TAB": "overview",
        "CUSTOMER_TABS": CUSTOMER_TABS,
        "CUSTOMERS": _customers_map(db),
    }


def branding_page(db: Session, customer_id: str) -> dict[str, Any] | None:
    base = customer_workspace_page(db, customer_id)
    if base is None:
        return None
    base["title"] = f"{base['c']['name']} — Branding & Artwork"
    base["CUST_TAB"] = "branding"
    return base


def communications_page(db: Session, customer_id: str) -> dict[str, Any] | None:
    base = customer_workspace_page(db, customer_id)
    if base is None:
        return None
    base["title"] = f"{base['c']['name']} — Communications"
    base["CUST_TAB"] = "communications"
    return base


def customer_portal_page(db: Session, customer_id: str) -> dict[str, Any] | None:
    base = customer_workspace_page(db, customer_id)
    if base is None:
        return None
    base["title"] = f"{base['c']['name']} — Portal"
    base["CUST_TAB"] = "portal"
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
    """Proof revisions sent to customers, newest first, linking to the staff preview of each."""
    from app.forge import north_adapters_p002 as p002
    from app.mfg.sales_models import MfgQuoteProofRevision

    ids = db.scalars(select(MfgQuoteProofRevision.id).order_by(MfgQuoteProofRevision.created_at.desc()).limit(100)).all()
    proofs = [p002.portal_page(db, str(i))["proof"] for i in ids]
    counts = {k: sum(1 for p in proofs if p["decision"] == k) for k in ("Pending", "Approved", "Changes Requested")}
    return {
        "title": "Product Approval & Customer Review",
        "PROOFS": proofs,
        "PA_STATS": [
            ("clock", str(counts["Pending"]), "Awaiting Customer", "orange"),
            ("circle-check", str(counts["Approved"]), "Approved", "green"),
            ("pencil", str(counts["Changes Requested"]), "Changes Requested", "red"),
        ],
        "CUSTOMERS": _customers_map(db),
    }