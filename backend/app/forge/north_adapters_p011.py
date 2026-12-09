"""Package 011: reports (live aggregates only)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.forge import north_live as live


def _base(db: Session) -> dict[str, Any]:
    counts = live.financial_counts(db)
    wo = live.sales_order_counts(db)
    return {
        "RPT_STATS": live.zero_stats(
            [
                ("shopping-cart", "Orders", "orange"),
                ("file-text", "Quotes", "blue"),
                ("factory", "Production", "green"),
            ]
        ),
        "RPT_SERIES": {},
        "RPT_TABLE": [],
        "RPT_LIBRARY": [],
        "RPT_SCHEDULES": [],
        "RI_ITEMS": [],
        "RI_STOCK": [],
        "RP_QUAL": [],
        "RP_WO": [],
        "RP_KPI": [],
        "RF_SERIES": [],
        "FIN_EMPTY": True,
        "RPT_NOTE": "No data for this period" if wo["total"] == 0 and sum(counts.values()) == 0 else "",
        **live.reports_shell(),
    }


def rpt_analytics_page(db: Session) -> dict[str, Any]:
    return {"title": "Analytics Dashboard", "sub": "analytics", **_base(db)}


def rpt_library_page(db: Session) -> dict[str, Any]:
    return {"title": "Report Library", "sub": "library", **_base(db)}


def rpt_builder_page(db: Session) -> dict[str, Any]:
    return {"title": "Report Builder", "sub": "builder", **_base(db)}


def rpt_financial_page(db: Session) -> dict[str, Any]:
    return {"title": "Financial Reports", "sub": "financial", **_base(db)}


def rpt_inventory_page(db: Session) -> dict[str, Any]:
    return {"title": "Inventory Reports", "sub": "inventory", **_base(db)}


def rpt_production_page(db: Session) -> dict[str, Any]:
    return {"title": "Production Reports", "sub": "production", **_base(db)}


def api_run_report(body: dict, db: Session):
    _ = body
    return {"rows": [], "note": "No data for this period", **_base(db)}