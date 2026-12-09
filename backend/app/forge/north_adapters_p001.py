"""Package 001 view-models: reference dict shapes from live Forge / Mfg data."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.forge import service
from app.mfg.models import MfgProduct
from app.models import User

# --- static reference slices (mockup chrome until wired) ---

def reference_constants() -> dict[str, Any]:
    """Shapes copied from North data.py for dashboard chrome not yet in DB."""
    return {
        "STAGES": {
            "Printing": ("st-blue", "printer"),
            "Cutting": ("st-blue", "scissors"),
            "Sewing": ("st-purple", "sewing-machine"),
            "Embroidery": ("st-purple", "embroidery"),
            "Assembly": ("st-teal", "wrench"),
            "QC": ("st-green", "shield-check"),
        },
        "QUEUE_FILTERS": [
            ("all", "All", 10),
            ("Cutting", "Cut", 2),
            ("Printing", "Print", 2),
            ("Sewing", "Sew", 4),
            ("Assembly", "Assembly", 1),
            ("QC", "QC", 1),
        ],
        "QUICK_ACTIONS": [
            ("clipboard-plus", "+ New Order", True),
            ("package-plus", "New Product", False),
            ("scan-barcode", "Scan Barcode", False),
            ("clipboard-list", "Create Checklist", False),
            ("upload", "Upload Files", False),
            ("cube-3d", "Open in CLO3D", False),
        ],
        "APPS": [
            ("clo", "clo", "CLO3D", "Not operational", "TODO"),
            ("Ai", "ai", "Illustrator", "Not operational", "TODO"),
            ("Ps", "ps", "Photoshop", "Not operational", "TODO"),
            ("Id", "id", "InDesign", "Not operational", "TODO"),
            ("W", "ws", "Wasatch RIP", "Not operational", "TODO"),
            ("LB", "lb", "LightBurn", "Not operational", "TODO"),
        ],
        "STATIONS": [
            ("sewing-machine", "Sewing 01", "TODO", "—"),
            ("printer", "Epson SC6200", "TODO", "—"),
            ("laser", "Laser CO₂ (80W)", "TODO", "—"),
        ],
        "COMMANDS": [
            ("play", "Start Shift", True),
            ("pause", "Pause Production", False),
            ("square", "Stop Jobs", False),
            ("refresh-cw", "Requeue", False),
            ("calendar", "Schedule", False),
            ("settings", "System Tools", False),
        ],
        "CAT_ICON": {"Snow": "snowflake", "Apparel": "shirt", "Skydiving": "orbit", "Apparel Manufacturing": "shirt"},
        "PRODUCT_TABS": [
            ("overview", "Overview", "layout-grid", ""),
            ("variants", "Variants & Sizing", "tag", "/variants"),
            ("materials", "Materials & Colors", "layers", "/materials"),
            ("files", "Files & Artwork", "file-text", "/files"),
            ("production", "Production", "factory", "/production"),
            ("inventory", "Inventory", "archive", "/inventory"),
            ("orders", "Orders / Customers", "shopping-cart", "/orders"),
            ("history", "History", "history", "/history"),
        ],
        "VAR_TABS": [
            ("overview", "Overview", "layout-grid", ""),
            ("variants", "Variants & Sizing", "layers", "/variants"),
            ("bom", "BOM / Materials", "printer", "/materials"),
            ("files", "Files & Artwork (18)", "file-text", "/files"),
        ],
        "FILES_TABS": [
            ("overview", "Overview", "layout-grid", ""),
            ("variants", "Variants & Sizing", "pencil-ruler", "/variants"),
            ("files", "Files & Artwork (42)", "file-text", "/files"),
        ],
        "MAT_CATS": [("layers", "All Materials", 0)],
        "MAT_TABS": [("swatch-book", "Materials")],
        "FOLDERS": [],
        "FILE_INFO": [],
        "APPROVAL": [],
        "REVISIONS": [],
        "FILE_SETS": [],
        "CONFIG_TABS": ["3D Configurator", "Details", "Variants & Sizing"],
    }


def notifications() -> list[dict[str, str]]:
    return [
        {
            "icon": "triangle-alert",
            "tone": "warning",
            "text": "TODO: wire live notifications",
            "time": "—",
        }
    ]


def dashboard_page(db: Session, user: User) -> dict[str, Any]:
    home = service.home_summary(db, user)
    sections = home.get("sections") or {}
    orders = sections.get("orders") or {}
    production = sections.get("production") or {}

    def kpi(label: str, value: Any, *, href: str, delta: str = "TODO") -> dict[str, Any]:
        display = value if value is not None else "—"
        return {
            "label": label,
            "value": display,
            "icon": "shopping-cart",
            "delta": delta,
            "dir": "ok",
            "tone": "orange",
            "href": href,
        }

    shop_orders = orders.get("shop_orders")
    sales_orders = orders.get("sales_orders")
    kpis = [
        kpi("Open Orders", (shop_orders or 0) + (sales_orders or 0), href="/forge/orders", delta="from stored orders"),
        kpi("In Production", "TODO", href="/forge/production", delta="work-order stages not mapped"),
        kpi("Awaiting Materials", "TODO", href="/forge/materials", delta="inventory module not wired"),
        kpi("Ready to Ship", "TODO", href="/forge/orders", delta="fulfillment not wired"),
    ]

    queue: list[dict[str, Any]] = []
    for idx, item in enumerate((home.get("modules") or [])[:5]):
        queue.append(
            {
                "no": f"#{idx + 1:04d}",
                "img": f"q-{idx + 1}",
                "product": item.get("name") or "Module",
                "sub": (item.get("note") or "")[:48],
                "variant": "—",
                "qty": 1,
                "stage": "QC",
                "due": "TODO",
            }
        )
    if not queue:
        queue = [
            {
                "no": "#—",
                "img": "q-1",
                "product": "No production queue rows",
                "sub": "TODO: map work orders to mockup queue",
                "variant": "—",
                "qty": 0,
                "stage": "QC",
                "due": "—",
            }
        ]

    attention = [
        {
            "icon": "triangle-alert",
            "tone": "plain",
            "title": "Development library",
            "sub": "Lifecycle / apparel tools: /forge/products?view=development",
            "tag": "Live",
            "tagc": "tag-orange",
        }
    ]
    monitor = home.get("monitoring") or {}
    mon_note = monitor.get("note") or ""
    return {
        "title": "Manufacturing Dashboard",
        "KPIS": kpis,
        "QUEUE": queue,
        "ATTENTION": attention,
        "monitor_note": mon_note,
    }


def _product_row(db: Session, row: MfgProduct) -> dict[str, Any]:
    code = (row.code or "").upper()
    cat = "Apparel" if code.startswith("HF-APP") or code.startswith("INTAKE-APP") else "Manufacturing"
    return {
        "sku": code or str(row.id)[:8],
        "img": "thumb-upc100",
        "name": row.name or code,
        "sub": row.description or "—",
        "cat": cat,
        "variants": 0,
        "inv": "TODO",
        "status": "Active" if row.status != "archived" else "Archived",
        "updated": row.updated_at.astimezone(UTC).strftime("%b %d, %Y") if row.updated_at else "—",
        "hero": "paw-hero",
        "gallery": ["paw-g1", "paw-g2", "paw-g3"],
        "details": {
            "Category": cat,
            "Variants": "TODO",
            "Inventory (Total)": "TODO",
            "Last Updated": row.updated_at.isoformat() if row.updated_at else "—",
        },
    }


def products_page(db: Session) -> dict[str, Any]:
    rows = db.scalars(select(MfgProduct).where(MfgProduct.status != "archived").order_by(MfgProduct.name).limit(50)).all()
    products = [_product_row(db, r) for r in rows]
    if not products:
        products = [
            {
                "sku": "TODO",
                "img": "thumb-upc100",
                "name": "No manufacturing products",
                "sub": "Create via /forge/products?view=records",
                "cat": "—",
                "variants": 0,
                "inv": 0,
                "status": "Active",
                "updated": "—",
            }
        ]
    stats = [
        ("box", "Total Products", str(len(products)), None, "orange"),
        ("layers", "Variants", "TODO", None, "orange"),
        ("tag", "Categories", "TODO", None, "orange"),
        ("box", "Active", str(len(products)), None, "green"),
    ]
    return {"title": "Products", "PRODUCTS": products, "PRODUCT_STATS": stats}


_DEMO_PAW: dict[str, Any] = {
    "sku": "UPC-100",
    "name": "Ultimate Paw Covers",
    "status": "Active",
    "rev": "v2.4",
    "sub": "Snowmachine Handlebar Gauntlets",
    "category": "Snowmachine Products",
    "updated": "Dec 4, 2026",
    "description": "Insulated, weatherproof handlebar gauntlets for snowmachines.",
    "production": [("Standard Lead Time", "3-5 Days"), ("Build Method", "Sew / Assembly")],
    "inventory": {"on_hand": 14, "allocated": 6, "available": 8, "reorder": 10, "readiness": 92},
    "variants": [
        ("Standard – Black/Orange", "UPC-100-S-BO", "S", "Blk / Org"),
        ("Standard – Black", "UPC-100-M-BK", "M", "Black"),
    ],
    "materials": [("Primary Fabric", "CORDURA® 1000D – Black")],
    "colorways": ["#FF7900", "#111214", "#8A8D91"],
    "key_materials": [("CORDURA®", "46 yd")],
    "file_tiles": [("cube-3d", "CLO3D", 2, "clo"), ("Ai", "Artwork", 3, "ai")],
    "refs": [("Development library", "/forge/products?view=development")],
    "gallery": ["paw-w1", "paw-w2", "paw-w3", "paw-w4", "paw-w5", "paw-w6"],
}


def product_detail(db: Session, sku: str) -> dict[str, Any] | None:
    if sku.upper() == "UPC-100":
        return {"p": dict(_DEMO_PAW), "tab": "overview"}
    row = db.scalar(select(MfgProduct).where(MfgProduct.code == sku))
    if row is None:
        return None
    base = _product_row(db, row)
    paw = {
        "sku": base["sku"],
        "name": base["name"],
        "status": base["status"],
        "rev": "TODO",
        "sub": base["sub"],
        "category": base["cat"],
        "updated": base["updated"],
        "description": row.description or "TODO: product description",
        "production": [("Build Method", "TODO")],
        "inventory": {"on_hand": "TODO", "allocated": "TODO", "available": "TODO", "reorder": "TODO", "readiness": 0},
        "variants": [],
        "materials": [],
        "colorways": ["#FF7900", "#111214"],
        "key_materials": [],
        "file_tiles": [],
        "refs": [("Lifecycle", f"/forge/products/{row.id}?view=development")],
        "gallery": base.get("gallery") or ["paw-w1"],
    }
    return {"p": paw, "tab": "overview"}


def variants_page(db: Session, sku: str) -> dict[str, Any] | None:
    detail = product_detail(db, sku)
    if detail is None:
        return None
    detail["title"] = "Variants & Sizing"
    if sku.upper() == "UPC-100":
        detail["VARIANTS"] = [
            {
                "img": "var-r1",
                "name": "Paw Covers – Large",
                "color": "Black / Orange",
                "sku": "UPC-100-L-BO",
                "size": "L",
                "sw": "bo",
                "cw": "Blk/Org",
                "mat": "CORDURA® 1000D",
                "inv": 14,
                "status": "Active",
                "price": "$94.00",
            }
        ]
        detail["SIZING"] = [("L", "≤ 32\"", "Standard"), ("XL", "32\" – 34\"", "+ Extra Room")]
    else:
        detail["VARIANTS"] = []
        detail["SIZING"] = [("TODO", "—", "—")]
    return detail


def materials_page(db: Session, sku: str | None) -> dict[str, Any]:
    return {
        "title": "Materials, Thread & Colors",
        "MATERIALS": [
            {
                "img": "mat-1",
                "name": "CORDURA® 1000D",
                "sub": "Nylon Fabric – Black",
                "code": "CORD-1000-BLK",
                "inv": "TODO",
            }
        ],
        "MAT_DETAIL": [("Code:", "CORD-1000-BLK"), ("Inventory:", "TODO: Mfg materials")],
        "COLORS": [("Black", "#0E0F10"), ("Orange", "#FF6A00")],
        "ASSIGNED": [("Outer Shell", "asg-1", "CORDURA® 1000D", "Black", "CORD-1000-BLK")],
        "MAT_CATS": [("layers", "All Materials", 148), ("swatch-book", "Fabrics", 67)],
    }


def files_page(db: Session, sku: str) -> dict[str, Any] | None:
    detail = product_detail(db, sku)
    if detail is None:
        return None
    detail["title"] = "Files & Artwork"
    if sku.upper() == "UPC-100":
        detail["FOLDERS"] = [("01 CLO3D Models", True), ("02 Illustrator Artwork (8)", True)]
        detail["FILE_INFO"] = [("File Name", "UPC-100_Gauntlet_Art_v2.4.ai"), ("Updated", "Dec 4, 2026")]
        detail["FILE_SETS"] = reference_constants()["FILE_SETS"] or []
    else:
        detail["FOLDERS"] = [("Linked files", True)]
        detail["FILE_INFO"] = [("Product", detail["p"]["name"])]
    return detail


def configurator_page(db: Session, sku: str) -> dict[str, Any]:
    return {
        "title": "3D Configurator",
        "C": {
            "selects": {
                "fit": ["Athletic", "Slim"],
                "size": ["S", "M", "L", "XL", "XXL"],
                "primary": ["Polyester Interlock (220g)"],
            },
            "colors": ["#FF6A00", "#141516", "#5B5E62", "#F4F4F4"],
            "layers": [("logo", "Logo Chest"), ("wm", "Logo Sleeve (L)")],
            "inventory": [("#FF6A00", "Orange", "38.5 yd", "12.0 yd", "26.5 yd")],
            "thumbs": ["jer-t1", "jer-t2", "jer-t3", "jer-t4", "jer-t5", "jer-t6"],
        },
    }


def resolve_sku_for_configurator(sku: str) -> bool:
    return sku.upper().startswith("JER") or sku.upper().startswith("HF-APP")