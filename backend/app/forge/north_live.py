"""Live data helpers for North UI (no reference mockup data)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.forge import service as forge_service
from app.mfg.business_models import MfgCustomer, MfgInventoryItem
from app.mfg.models import MfgProviderConnection
from app.mfg.development import _photograph
from app.mfg.models import MfgProduct, MfgProductCategory, MfgProductVariant
from app.mfg.sales_models import MfgInvoice, MfgPayment, MfgQuote, MfgSalesOrder
from app.mfg.work_order_models import MfgWorkOrder

AKST = ZoneInfo("America/Anchorage")
PLACEHOLDER_IMG = "/forge/north/static/img/placeholder.svg"
STATIC_PREFIX = "/forge/north/static"
MISSING = "—"

MOCK_MARKERS = (
    "HF-10458",
    "WO-10458",
    "Q-1047",
    "INV-001876",
    "UPC-100",
    "JER-200",
    "C-0017",
    "EQ-EMB-002",
    "AP-10458",
    "FORGE-WS01",
    "$128,740",
    "$186,420",
    "$182,460",
    "ASC Skydiving",
    "Alaska Air Sports",
    "HHIO",
    "Malfunction DZ",
    "412.6 GB",
    "$86,420",
    "$4,230",
    "$94,327",
    "1,842",
    "98.7%",
    "$124,980",
    "WO-250",
    "PAY-0",
    "Q-104",
    "TODO",
)

DELETED_MOCK_IMG_PREFIXES = (
    "thumb-upc",
    "paw-",
    "kb-",
    "wo-t",
    "q-jersey",
    "inv-l",
    "var-r",
    "fg-",
    "sf-",
)


def fmt_dt(value: datetime | None) -> str:
    if value is None:
        return MISSING
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    local = value.astimezone(AKST)
    stamp = local.strftime("%b %-d, %Y %-I:%M %p").replace("  ", " ")
    return f"{stamp} AKST"


def fmt_date(value: datetime | date | None) -> str:
    if value is None:
        return MISSING
    if isinstance(value, date) and not isinstance(value, datetime):
        return value.strftime("%b %d, %Y").replace(" 0", " ")
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(AKST).strftime("%b %d, %Y").replace(" 0", " ")


def fmt_money(amount: Decimal | float | int | None) -> str:
    if amount is None:
        return MISSING
    return f"${Decimal(amount):,.2f}"


def fmt_plain(value: Any) -> str:
    if value is None or value == "":
        return MISSING
    if isinstance(value, str):
        return value
    return str(value)


def product_by_code(db: Session, code: str) -> MfgProduct | None:
    key = code.strip()
    if not key:
        return None
    row = db.scalar(select(MfgProduct).where(func.upper(MfgProduct.code) == key.upper()))
    if row is not None:
        return row
    try:
        pid = UUID(key)
    except ValueError:
        return None
    return db.get(MfgProduct, pid)


def product_image_url(db: Session, product_id: UUID) -> str:
    photo = _photograph(db, product_id)
    vid = photo.get("version_id")
    if vid is not None:
        return f"/api/mfg/file-versions/{vid}/content"
    return PLACEHOLDER_IMG


def variant_count(db: Session, product_id: UUID) -> int:
    return int(
        db.scalar(
            select(func.count()).select_from(MfgProductVariant).where(MfgProductVariant.product_id == product_id)
        )
        or 0
    )


def product_tabs(code: str) -> list[tuple[str, str, str, str]]:
    base = f"/forge/products/{code}"
    return [
        ("overview", "Overview", "layout-grid", ""),
        ("variants", "Variants & Sizing", "tag", "/variants"),
        ("materials", "Materials & Colors", "layers", "/materials"),
        ("files", "Files & Artwork", "file-text", "/files"),
        ("production", "Production", "factory", "/production"),
        ("inventory", "Inventory", "archive", "/inventory"),
        ("orders", "Orders / Customers", "shopping-cart", "/orders"),
        ("history", "History", "history", "/history"),
    ]


def lookup_constants() -> dict[str, Any]:
    """Template lookup tables for macros (not sample business rows)."""
    return {
        "STAGES": {
            "Printing": ("st-blue", "printer"),
            "Cutting": ("st-blue", "scissors"),
            "Sewing": ("st-purple", "sewing-machine"),
            "Embroidery": ("st-purple", "embroidery"),
            "Assembly": ("st-teal", "wrench"),
            "QC": ("st-green", "shield-check"),
        },
        "OSTATUS": {
            "Draft": ("ost-muted", "file-text"),
            "Open": ("ost-blue", "clipboard-list"),
            "In Production": ("ost-purple", "factory"),
            "Ready to Ship": ("ost-green", "truck"),
            "Shipped": ("ost-green", "package-check"),
            "Cancelled": ("ost-red", "ban"),
        },
        "CUSTOMERS": {},
        "PROJ_ST": {
            "Active": ("pj-green", "circle-play"),
            "On Hold": ("pj-yellow", "pause"),
            "Complete": ("pj-green", "circle-check"),
        },
        "QST": {},
        "PRODUCT_TABS": [],
        "QUEUE_FILTERS": [("all", "All", 0)],
        "QUICK_ACTIONS": [
            ("clipboard-plus", "+ New Order", True, "/forge/orders/new"),
            ("package-plus", "Products", False, "/forge/products"),
        ],
        "APPS": [],
        "STATIONS": [],
        "COMMANDS": [],
        "CAT_ICON": {"Apparel": "shirt", "Manufacturing": "factory"},
        "VAR_TABS": [],
        "FILES_TABS": [],
        "MAT_CATS": [("layers", "All Materials", 0)],
        "MAT_TABS": [("swatch-book", "Materials")],
        "FOLDERS": [],
        "FILE_INFO": [],
        "APPROVAL": [],
        "REVISIONS": [],
        "FILE_SETS": [],
        "CONFIG_TABS": ["3D Configurator", "Details", "Variants & Sizing"],
    }


def nav_badges(db: Session) -> dict[str, int]:
    open_orders = int(db.scalar(select(func.count()).select_from(MfgSalesOrder)) or 0)
    open_wo = int(
        db.scalar(
            select(func.count()).select_from(MfgWorkOrder).where(MfgWorkOrder.status.not_in(("completed", "cancelled")))
        )
        or 0
    )
    return {"orders": open_orders, "approvals": 0, "production": open_wo}


def first_product_code(db: Session) -> str | None:
    row = db.scalar(
        select(MfgProduct.code).where(MfgProduct.status == "active").order_by(MfgProduct.name).limit(1)
    )
    return row


def first_work_order_no(db: Session) -> str | None:
    return db.scalar(select(MfgWorkOrder.number).order_by(MfgWorkOrder.number.desc()).limit(1))


def first_customer_id(db: Session) -> str | None:
    row = db.scalar(select(MfgCustomer.id).order_by(MfgCustomer.name).limit(1))
    return str(row) if row else None


def subnav(db: Session) -> dict[str, list[tuple[str, str, str]]]:
    code = first_product_code(db) or ""
    wo = first_work_order_no(db)
    cust = first_customer_id(db)
    prod_ws = f"/forge/products/{code}" if code else "/forge/products"
    inv_item = f"/forge/inventory/items/{db.scalar(select(MfgInventoryItem.code).limit(1)) or 'list'}"
    return {
        "production": [
            ("board", "Production Board", "/forge/production"),
            ("work-orders", "Work Orders", f"/forge/production/work-orders/{wo}" if wo else "/forge/production"),
            ("scheduling", "Scheduling", "/forge/production/scheduling"),
            ("shop-floor", "Shop Floor", "/forge/production/shop-floor"),
            ("finished-goods", "Finished Goods", "/forge/production/finished-goods"),
            ("history", "Production History", "/forge/production/history"),
        ],
        "inventory": [
            ("board", "Inventory Dashboard", "/forge/inventory"),
            ("items", "Inventory Items", inv_item if inv_item.endswith("list") else inv_item),
            ("rolls", "Material Rolls / Lots", "/forge/inventory/rolls"),
            ("movements", "Stock Movements", "/forge/inventory/movements"),
            ("adjustments", "Adjustments", "/forge/inventory/adjustments"),
        ],
        "customers": [
            ("directory", "Customer Directory", "/forge/customers"),
            ("workspace", "Customer Workspace", f"/forge/customers/{cust}" if cust else "/forge/customers"),
            ("branding", "Branding & Artwork", f"/forge/customers/{cust}/branding" if cust else "/forge/customers"),
            ("comms", "Communications", f"/forge/customers/{cust}/communications" if cust else "/forge/customers"),
            ("portal", "Customer Portal", f"/forge/customers/{cust}/portal" if cust else "/forge/customers"),
        ],
        "equipment": [
            ("dashboard", "Equipment Dashboard", "/forge/equipment"),
            ("machine", "Equipment Workspace", "/forge/equipment"),
            ("pm", "Preventive Maintenance", "/forge/equipment/maintenance"),
            ("history", "Maintenance History", "/forge/equipment/maintenance"),
        ],
        "quality": [
            ("dashboard", "QC Dashboard", "/forge/quality"),
            ("inspection", "Inspections", "/forge/quality"),
            ("defects", "Defects & Rework", "/forge/quality/defects"),
        ],
        "documents": [
            ("dashboard", "Document Dashboard", "/forge/documents"),
            ("explorer", "File Explorer (Dropbox)", "/forge/documents/explorer"),
            ("templates", "Templates", "/forge/documents/templates"),
            ("sops", "SOPs (Procedures)", "/forge/documents/sops"),
            ("design", "Design Library", "/forge/documents/design-library"),
            ("revisions", "Preview & Revisions", "/forge/documents/preview"),
        ],
        "monitor": [
            ("dashboard", "Monitor Dashboard", "/forge/monitor"),
            ("apps", "Applications", "/forge/monitor/apps"),
            ("agents", "AI Agents", "/forge/monitor/agents"),
            ("jobs", "Automation Jobs", "/forge/monitor/jobs"),
            ("logs", "System Logs", "/forge/monitor/logs"),
            ("health", "System Health", "/forge/monitor/health"),
        ],
        "financials": [
            ("dashboard", "Financial Dashboard", "/forge/financials"),
            ("quotes", "Quotes", "/forge/financials/quotes"),
            ("invoices", "Invoicing", "/forge/financials/invoices"),
            ("payments", "Payments", "/forge/financials/payments"),
        ],
        "reports": [
            ("analytics", "Analytics Dashboard", "/forge/reports"),
            ("library", "Report Library", "/forge/reports/library"),
            ("builder", "Report Builder", "/forge/reports/builder"),
            ("financial", "Financial Reports", "/forge/reports/financial"),
            ("inventory", "Inventory & Purchasing", "/forge/reports/inventory"),
            ("production", "Production Performance", "/forge/reports/production"),
        ],
    }


def zero_stats(labels: list[tuple[str, str, str]]) -> list[tuple[str, str, str, str]]:
    return [(ic, "0", label, tone) for ic, label, tone in labels]


def hstats_labels(labels: list[tuple[str, str, str]]) -> list[tuple[str, str, str, str]]:
    return zero_stats(labels)


def empty_linechart() -> dict[str, tuple[str, list[int]]]:
    return {"Activity": ("#FF7A00", [0, 0])}


def dropbox_quota(db: Session) -> dict[str, Any]:
    conn = db.scalar(select(MfgProviderConnection).where(MfgProviderConnection.purpose == "dropbox"))
    if conn is None or not conn.quota_allocated:
        return {"connected": conn is not None and conn.status == "connected", "label": MISSING, "pct": 0}
    used = int(conn.quota_used or 0)
    allocated = int(conn.quota_allocated)
    pct = min(100, int(100 * used / allocated)) if allocated else 0

    def _gb(n: int) -> str:
        return f"{n / (1024**3):.1f} GB"

    return {
        "connected": conn.status == "connected",
        "label": f"{_gb(used)} of {_gb(allocated)} ({pct}%)",
        "pct": pct,
    }


def remote_explorer(db: Session) -> dict[str, Any]:
    from app.mfg.models import MfgRemoteFile

    rows = db.scalars(select(MfgRemoteFile).where(MfgRemoteFile.deleted_remote.is_(False)).limit(400)).all()
    folders: list[str] = []
    seen: set[str] = set()
    files: list[tuple[str, str, str, str, str]] = []
    for row in rows:
        raw = (row.path or "").strip("/")
        if not raw:
            continue
        parts = raw.split("/")
        top = parts[0]
        if top and top not in seen:
            seen.add(top)
            folders.append(top)
        name = parts[-1]
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else "file"
        kind = "folder" if "." not in name else ext[:4]
        files.append((kind, name, ext.upper(), MISSING, fmt_date(row.updated_at)))
    cust_names = list(db.scalars(select(MfgCustomer.name).order_by(MfgCustomer.name).limit(50)).all())
    return {
        "DX_TREE": folders or [],
        "DX_FILES": files,
        "DX_CUSTOMER_FOLDERS": cust_names,
        "DX_EMPTY": not files,
    }


def doc_shell() -> dict[str, Any]:
    ph = PLACEHOLDER_IMG
    return {
        "TPL_CATS": [],
        "TEMPLATES": [],
        "TEMPLATES_EMPTY": True,
        "SOP_STATS": zero_stats(
            [("file-text", "SOPs", "orange"), ("check", "Approved", "green"), ("clock", "Due Review", "yellow")]
        ),
        "SOP_CATS": [],
        "SOPS": [],
        "SOP_ST": {},
        "SOPS_EMPTY": True,
        "DL_FILTERS": [],
        "DS_ST": {},
        "DESIGNS": [],
        "DESIGNS_EMPTY": True,
        "PLACEHOLDER": ph,
    }


def monitor_shell() -> dict[str, Any]:
    return {
        "APP_STATS": zero_stats(
            [
                ("layout-grid", "Applications", "orange"),
                ("play", "Running", "green"),
                ("square", "Stopped", "white"),
                ("triangle-alert", "Issues", "red"),
            ]
        ),
        "APPS2": [],
        "APPS2_EMPTY": True,
        "LOG_STATS": [
            ("list", "Events (24h)", "0", "", "orange"),
            ("shield-check", "Retention", "Compliant", "", "green"),
        ],
        "LOGS": [],
        "LOG_BREAK": [],
        "LOG_TREND": empty_linechart(),
        "HL_STATS": [
            ("activity", "Overall", MISSING, "", "orange"),
            ("bell", "Open Alerts", "0", "", "red"),
        ],
        "HL_ALERTS": [],
        "HL_OVERVIEW": [],
        "HL_NET": [],
        "HL_ENV": [],
        "HL_EVENTS": [],
        "HL_TREND": empty_linechart(),
    }


def fin_invoices_shell() -> dict[str, Any]:
    return {
        "INV_KPI": [],
        "INV_AGING": [],
        "INV_6M": [("—", 0, 0)],
        "FINV_TABS": [("list", "All Invoices", "")],
        "INV_CHART_MAX": 1,
    }


def fin_dashboard_extras() -> dict[str, Any]:
    return {
        "FIN_BAR_MAX": 1,
        "FIN_COST_LABEL": MISSING,
        "FIN_INV_STATUS": [],
        "FIN_FULFILL": [],
        "FIN_PROD_TOTAL": None,
    }


def report_tabs() -> list[tuple[str, str]]:
    return [
        ("Analytics Dashboard", "/forge/reports"),
        ("Report Library", "/forge/reports/library"),
        ("Report Builder", "/forge/reports/builder"),
        ("Financial Reports", "/forge/reports/financial"),
        ("Inventory & Purchasing", "/forge/reports/inventory"),
        ("Production Performance", "/forge/reports/production"),
    ]


def reports_shell() -> dict[str, Any]:
    return {
        "RA_TABS": report_tabs(),
        "RA_KPI": [],
        "RA_REV": [0, 0],
        "RA_DAYS": ["—", "—"],
        "RA_ORD": [0, 0],
        "RA_PROD": [],
        "RA_ORDERS": [],
        "RA_TOP": [],
        "RA_ACT": [],
        "RI_KPI": [],
        "RI_TREND": [],
        "RI_PO": [],
        "RI_ST": {},
        "RF_TABS": report_tabs(),
        "RF_KPI": [],
        "RF_TREND": [],
        "RF_CAT": [],
        "RF_COST": [],
        "RF_MONTHS": [],
        "RF_TOTAL_ROW": [],
        "RP_DAILY": [],
        "RP_MACH": [],
        "RP_COSTS": [],
        "RP_TREND": [],
        "RP_INSIGHTS": [],
        "RP_ACTIONS": [],
        "RPT_CHART_MAX": 1,
        "QUOTE_SUMMARY": [],
        "QUOTE_TOTAL": MISSING,
        "QUOTE_MARGIN": MISSING,
    }


def quote_detail_shell(number: str) -> dict[str, Any]:
    return {
        "QD": {
            "no": number,
            "title": MISSING,
            "cust": [],
            "det": [],
            "lines": [],
            "notes": [],
            "revs": [],
            "cost": [],
            "summary": [],
            "total": MISSING,
            "margin": MISSING,
        }
    }


def invoice_detail_shell(number: str, total: str = MISSING) -> dict[str, Any]:
    return {
        "v": {
            "no": number,
            "customer": MISSING,
            "lines": [],
            "summary": [],
            "total": total,
            "paid": MISSING,
            "balance": total,
        }
    }


def sales_order_counts(db: Session) -> dict[str, int]:
    total = int(db.scalar(select(func.count()).select_from(MfgSalesOrder)) or 0)
    by_status: dict[str, int] = {}
    for status, count in db.execute(
        select(MfgSalesOrder.status, func.count()).group_by(MfgSalesOrder.status)
    ).all():
        by_status[str(status)] = int(count)
    return {"total": total, "by_status": by_status}


def financial_counts(db: Session) -> dict[str, int]:
    return {
        "quotes": int(db.scalar(select(func.count()).select_from(MfgQuote)) or 0),
        "invoices": int(db.scalar(select(func.count()).select_from(MfgInvoice)) or 0),
        "payments": int(db.scalar(select(func.count()).select_from(MfgPayment)) or 0),
    }


def monitor_context(db: Session, user) -> dict[str, Any]:
    dash = forge_service.dashboard(db, user)
    workstations = dash.get("workstations") or []
    apps = dash.get("applications") or {}
    app_items = apps.get("items") if isinstance(apps, dict) else []
    events = dash.get("events") or []
    return {
        "monitor": dash,
        "workstations": workstations,
        "applications": app_items if isinstance(app_items, list) else [],
        "events": events[:12],
        "reported": bool(dash.get("reported")),
    }


def category_label(db: Session, product: MfgProduct) -> str:
    if product.category_id:
        cat = db.get(MfgProductCategory, product.category_id)
        if cat and cat.name:
            return cat.name
    return "Manufacturing"


def product_row(db: Session, product: MfgProduct) -> dict[str, Any]:
    vc = variant_count(db, product.id)
    code = product.code or str(product.id)[:8]
    return {
        "sku": code,
        "img": product_image_url(db, product.id),
        "img_is_url": True,
        "name": product.name,
        "sub": fmt_plain(product.description),
        "cat": category_label(db, product),
        "variants": vc,
        "inv": MISSING,
        "status": "Active" if product.status == "active" else product.status.title(),
        "updated": fmt_date(product.updated_at),
        "hero": product_image_url(db, product.id),
        "gallery": [],
        "details": {
            "Category": category_label(db, product),
            "Variants": str(vc),
            "Inventory (Total)": MISSING,
            "Last Updated": fmt_dt(product.updated_at),
        },
    }