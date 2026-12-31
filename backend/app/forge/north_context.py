"""North UI template context: navigation, user, and static reference constants."""

from __future__ import annotations

from typing import Any

from fastapi import Request

from app.database import SessionLocal
from app.deps import session_user
from app.forge import north_adapters_p001 as p001
from app.forge import north_live as live
from app.models import User

# Reference NAV shape: (key, label, icon, href) — hrefs are Forge-prefixed.
_NAV_LIVE: list[tuple[str, str, str, str]] = [
    ("dashboard", "Dashboard", "house", "/forge"),
    ("orders", "Orders", "shopping-cart", "/forge/orders"),
    ("approvals", "Approvals", "circle-check-big", "/forge/approvals"),
    ("products", "Products", "box", "/forge/products"),
    ("pricing", "Pricing", "tag", "/forge/pricing"),
    ("design", "Design", "pencil-ruler", "/forge/documents/design-library"),
    ("materials", "Materials", "layers", "/forge/materials"),
    ("inventory", "Inventory", "archive", "/forge/inventory"),
    ("purchasing", "Purchasing", "shopping-cart", "/forge/purchasing"),
    ("production", "Production", "factory", "/forge/production"),
    ("embroidery", "Embroidery", "spool", "/forge/embroidery"),
    ("quality", "Quality", "shield-check", "/forge/quality"),
    ("customers", "Customers", "users", "/forge/customers"),
    ("equipment", "Equipment", "cog", "/forge/equipment"),
    ("qr", "QR & Stock", "qr-code", "/forge/qr"),
    ("documents", "Documents", "file-text", "/forge/documents"),
    ("financials", "Financials", "dollar-sign", "/forge/financials"),
    ("reports", "Reports", "chart-no-axes-column-increasing", "/forge/reports"),
    ("monitor", "Monitor", "activity", "/forge/monitor"),
    ("command", "Command", "code", "/forge/command"),
    ("settings", "Settings", "settings", "/forge/settings"),
    ("help", "Help", "circle-help", "/forge/help"),
    ("devcenter", "Dev Center", "list-checks", "/forge/dev-center"),  # admin only (see template_context)
]

_SUBNAV_INV: list[tuple[str, str, str]] = [
    ("board", "Inventory Dashboard", "/forge/inventory"),
    ("items", "Inventory Items", "/forge/inventory/items/UPC-001"),
    ("rolls", "Material Rolls / Lots", "/forge/inventory/rolls"),
    ("movements", "Stock Movements", "/forge/inventory/movements"),
    ("adjustments", "Adjustments", "/forge/inventory/adjustments"),
]

_SUBNAV_PUR: list[tuple[str, str, str]] = [
    ("orders", "Purchase Orders", "/forge/purchasing"),
    ("receiving", "Receiving", "/forge/purchasing/receiving"),
    ("suppliers", "Suppliers", "/forge/purchasing/suppliers"),
    ("alerts", "Reorder Alerts", "/forge/purchasing/alerts"),
    ("spend", "Spend Analysis", "/forge/purchasing/spend"),
]

_SUBNAV_CUST: list[tuple[str, str, str]] = [
    ("directory", "Customer Directory", "/forge/customers"),
    ("inquiries", "Web Inquiries", "/forge/customers/web-inquiries"),
    ("workspace", "Customer Workspace", "/forge/customers/C-0017"),
    ("branding", "Branding & Artwork", "/forge/customers/C-0017/branding"),
    ("comms", "Communications", "/forge/customers/C-0017/communications"),
    ("portal", "Customer Portal", "/forge/customers/C-0017/portal"),
]

_SUBNAV_EQ: list[tuple[str, str, str]] = [
    ("dashboard", "Equipment Dashboard", "/forge/equipment"),
    ("machine", "Equipment Workspace", "/forge/equipment/EQ-EMB-002"),
    ("pm", "Preventive Maintenance", "/forge/equipment/maintenance"),
    ("history", "Maintenance History", "/forge/equipment/EQ-EMB-002/history"),
]

_SUBNAV_QLT: list[tuple[str, str, str]] = [
    ("dashboard", "QC Dashboard", "/forge/quality"),
    ("inspection", "Inspections", "/forge/quality/inspections/WO-8841"),
    ("defects", "Defects & Rework", "/forge/quality/defects"),
]

_SUBNAV_DOC: list[tuple[str, str, str]] = [
    ("dashboard", "Document Dashboard", "/forge/documents"),
    ("explorer", "File Explorer (Dropbox)", "/forge/documents/explorer"),
    ("templates", "Templates", "/forge/documents/templates"),
    ("sops", "SOPs (Procedures)", "/forge/documents/sops"),
    ("design", "Design Library", "/forge/documents/design-library"),
    ("revisions", "Preview & Revisions", "/forge/documents/preview"),
]

_SUBNAV_MON: list[tuple[str, str, str]] = [
    ("dashboard", "Monitor Dashboard", "/forge/monitor"),
    ("workstation", "Workstation Monitor", "/forge/monitor/workstations/FORGE-WS01"),
    ("apps", "Application Status", "/forge/monitor/applications"),
    ("agents", "AI Agent Status", "/forge/monitor/agents"),
    ("command", "Command Center", "/forge/command"),
    ("jobs", "Automation Jobs", "/forge/monitor/jobs"),
    ("logs", "Activity Logs", "/forge/monitor/logs"),
    ("health", "System Health & Alerts", "/forge/monitor/health"),
]

_SUBNAV_FIN: list[tuple[str, str, str]] = [
    ("dashboard", "Financial Dashboard", "/forge/financials"),
    ("quotes", "Quotes & Estimates", "/forge/financials/quotes"),
    ("quote", "Quote Detail", "/forge/financials/quotes/Q-1047"),
    ("invoicing", "Invoicing", "/forge/financials/invoices"),
    ("invoice", "Invoice Detail", "/forge/financials/invoices/INV-001876"),
    ("payments", "Payments & Credits", "/forge/financials/payments"),
]

_SUBNAV_RPT: list[tuple[str, str, str]] = [
    ("analytics", "Analytics Dashboard", "/forge/reports"),
    ("library", "Report Library", "/forge/reports/library"),
    ("builder", "Report Builder", "/forge/reports/builder"),
    ("financial", "Financial Reports", "/forge/reports/financial"),
    ("inventory", "Inventory & Purchasing", "/forge/reports/inventory"),
    ("production", "Production Performance", "/forge/reports/production"),
]

_SUBNAV: dict[str, list[tuple[str, str, str]]] = {
    "orders": [
        ("all", "Shop Orders", "/forge/orders"),
        ("web", "Web Orders", "/forge/orders/web"),
        ("emails", "Store Emails", "/forge/orders/emails"),
    ],
    "production": [
        ("board", "Production Board", "/forge/production"),
        ("work-orders", "Work Orders", "/forge/production/work-orders/WO-10458"),
        ("scheduling", "Scheduling", "/forge/production/scheduling"),
        ("shop-floor", "Shop Floor", "/forge/production/shop-floor"),
        ("finished-goods", "Finished Goods", "/forge/production/finished-goods"),
        ("history", "Production History", "/forge/production/history"),
    ],
    "inventory": _SUBNAV_INV,
    "purchasing": _SUBNAV_PUR,
    "customers": _SUBNAV_CUST,
    "equipment": _SUBNAV_EQ,
    "quality": _SUBNAV_QLT,
    "documents": _SUBNAV_DOC,
    "monitor": _SUBNAV_MON,
    "financials": _SUBNAV_FIN,
    "reports": _SUBNAV_RPT,
}

_NAV_BADGES: dict[str, int] = {"orders": 12, "approvals": 5}


def _user_block(request: Request, user: User | None = None) -> dict[str, str]:
    if user is None and "session" in request.scope:
        with SessionLocal() as db:
            user = session_user(db, request.session)
    if user is None:
        return {"name": "Staff", "role": "Signed out", "initials": "—"}
    name = (user.full_name or user.email or "Staff").strip()
    parts = name.split()
    initials = "".join(p[0].upper() for p in parts[:2]) or "S"
    role = "Admin" if user.role == "admin" else "Staff"
    return {"name": name, "role": role, "initials": initials}


def _is_admin(request: Request, user: User | None) -> bool:
    if user is None and "session" in request.scope:
        with SessionLocal() as db:
            user = session_user(db, request.session)
    return bool(user and user.role == "admin")


def template_context(
    request: Request,
    *,
    active: str,
    page_ctx: dict[str, Any],
    user: User | None = None,
) -> dict[str, Any]:
    """Build `D` namespace plus uppercase globals for templates."""
    base = p001.reference_constants()
    with SessionLocal() as db:
        subnav = live.subnav(db)
        badges = live.nav_badges(db)
    base.update(
        {
            "NAV": [n for n in _NAV_LIVE if n[0] != "devcenter" or _is_admin(request, user)],
            "SUBNAV": subnav,
            "NAV_BADGES": badges,
            "USER": _user_block(request, user),
            "NOTIFICATIONS": p001.notifications(),
        }
    )
    base.update(page_ctx)
    return base