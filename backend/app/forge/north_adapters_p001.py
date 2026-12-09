"""Package 001: dashboard and products (live data only)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.forge import north_live as live
from app.forge import service
from app.mfg.models import MfgProduct, MfgProductVariant
from app.mfg.work_order_models import MfgWorkOrder
from app.models import User


def reference_constants() -> dict[str, Any]:
    return live.lookup_constants()


def notifications() -> list[dict[str, str]]:
    return []


def dashboard_page(db: Session, user: User) -> dict[str, Any]:
    home = service.home_summary(db, user)
    sections = home.get("sections") or {}
    orders = sections.get("orders") or {}
    shop_orders = int(orders.get("shop_orders") or 0)
    sales_orders = int(orders.get("sales_orders") or 0)
    open_orders = shop_orders + sales_orders

    wo_rows = db.scalars(
        select(MfgWorkOrder)
        .where(MfgWorkOrder.status.not_in(("completed", "cancelled", "shipped")))
        .order_by(MfgWorkOrder.number.desc())
        .limit(10)
    ).all()
    in_production = int(
        db.scalar(
            select(func.count())
            .select_from(MfgWorkOrder)
            .where(MfgWorkOrder.status.in_(("released", "in_progress", "in_production")))
        )
        or 0
    )
    ready = int(
        db.scalar(select(func.count()).select_from(MfgWorkOrder).where(MfgWorkOrder.status == "ready_to_ship"))
        or 0
    )

    kpis = [
        {
            "label": "Open Orders",
            "value": open_orders,
            "icon": "shopping-cart",
            "delta": "",
            "dir": "ok",
            "tone": "orange",
            "href": "/forge/orders",
        },
        {
            "label": "In Production",
            "value": in_production,
            "icon": "factory",
            "delta": "",
            "dir": "ok",
            "tone": "orange",
            "href": "/forge/production",
        },
        {
            "label": "Awaiting Materials",
            "value": 0,
            "icon": "layers",
            "delta": "",
            "dir": "ok",
            "tone": "orange",
            "href": "/forge/materials",
        },
        {
            "label": "Ready to Ship",
            "value": ready,
            "icon": "truck",
            "delta": "",
            "dir": "ok",
            "tone": "orange",
            "href": "/forge/orders",
        },
    ]

    queue: list[dict[str, Any]] = []
    products_by_id = {
        p.id: p
        for p in db.scalars(
            select(MfgProduct).where(MfgProduct.id.in_({w.product_id for w in wo_rows}))
        ).all()
    }
    for wo in wo_rows:
        prod = products_by_id.get(wo.product_id)
        queue.append(
            {
                "no": wo.number,
                "href": f"/forge/production/work-orders/{wo.number}",
                "img": live.PLACEHOLDER_IMG,
                "img_is_url": True,
                "product": prod.name if prod else live.MISSING,
                "sub": live.fmt_plain(getattr(wo, "origin", None)),
                "variant": live.MISSING,
                "qty": int(wo.quantity),
                "stage": "QC",
                "due": live.MISSING,
            }
        )

    monitor = live.monitor_context(db, user)
    attention: list[dict[str, Any]] = []
    raw_alerts = monitor["monitor"].get("alerts")
    alert_items = raw_alerts.get("items") if isinstance(raw_alerts, dict) else raw_alerts
    for alert in alert_items or []:
        if isinstance(alert, dict):
            attention.append(
                {
                    "icon": "triangle-alert",
                    "tone": "plain",
                    "title": live.fmt_plain(alert.get("title") or alert.get("message")),
                    "sub": live.fmt_plain(alert.get("detail")),
                    "tag": "Alert",
                    "tagc": "tag-orange",
                }
            )

    apps: list[tuple[str, str, str, str, str]] = []
    for item in monitor.get("applications") or []:
        if isinstance(item, dict):
            apps.append(
                (
                    "forge",
                    "forge",
                    live.fmt_plain(item.get("name")) or live.MISSING,
                    live.fmt_plain(item.get("state")) or live.MISSING,
                    live.fmt_plain(item.get("module") or item.get("detail")) or live.MISSING,
                )
            )

    stations: list[tuple[str, str, str, str]] = []
    for ws in monitor.get("workstations") or []:
        if isinstance(ws, dict):
            conn = live.fmt_plain(ws.get("connection_state")) or "unknown"
            st = "Online" if conn == "current" else conn.replace("_", " ").title()
            task_obj = ws.get("task") if isinstance(ws.get("task"), dict) else {}
            job = live.fmt_plain(task_obj.get("text")) or live.MISSING
            stations.append(("monitor", live.fmt_plain(ws.get("name")) or live.MISSING, st, job))

    const = live.lookup_constants()
    const["QUEUE_FILTERS"] = [("all", "All", len(queue))]
    const["APPS"] = apps
    const["STATIONS"] = stations
    return {
        "title": "Manufacturing Dashboard",
        "KPIS": kpis,
        "QUEUE": queue,
        "QUEUE_EMPTY": not queue,
        "ATTENTION": attention,
        "ATTENTION_EMPTY": not attention,
        "SYSTEM_GAUGES": [],
        "FOCUS_EMPTY": True,
        "monitor_note": live.fmt_plain(monitor["monitor"].get("connection", {}).get("state")),
        **const,
    }


def products_page(db: Session) -> dict[str, Any]:
    rows = db.scalars(
        select(MfgProduct).where(MfgProduct.status != "archived").order_by(MfgProduct.name)
    ).all()
    products = [live.product_row(db, r) for r in rows]
    total = len(products)
    variants = int(db.scalar(select(func.count()).select_from(MfgProductVariant)) or 0)
    cat_counts: dict[str, int] = {}
    for p in products:
        cat_counts[p["cat"]] = cat_counts.get(p["cat"], 0) + 1
    categories = len(cat_counts)
    stats = [
        ("box", "Total Products", str(total), None, "orange"),
        ("layers", "Variants", str(variants), None, "orange"),
        ("tag", "Categories", str(categories), None, "orange"),
        ("box", "Active", str(total), None, "green"),
    ]
    return {
        "title": "Products",
        "PRODUCTS": products,
        "PRODUCTS_EMPTY": not products,
        "PRODUCT_CAT_COUNTS": cat_counts,
        "PRODUCT_STATS": stats,
        **live.lookup_constants(),
    }


def _product_shell(db: Session, code: str) -> dict[str, Any] | None:
    product = live.product_by_code(db, code)
    if product is None:
        return None
    row = live.product_row(db, product)
    paw = {
        "sku": row["sku"],
        "name": row["name"],
        "status": row["status"],
        "rev": live.MISSING,
        "sub": row["sub"],
        "category": row["cat"],
        "updated": row["updated"],
        "description": live.fmt_plain(product.description),
        "production": [],
        "inventory": {
            "on_hand": live.MISSING,
            "allocated": live.MISSING,
            "available": live.MISSING,
            "reorder": live.MISSING,
            "readiness": 0,
        },
        "variants": [],
        "materials": [],
        "colorways": [],
        "key_materials": [],
        "file_tiles": [],
        "refs": [],
        "gallery": [row["hero"]] if row.get("hero") else [],
    }
    tabs = live.product_tabs(code)
    const = live.lookup_constants()
    const["PRODUCT_TABS"] = tabs
    return {"p": paw, "title": row["name"], **const}


def product_detail(db: Session, sku: str) -> dict[str, Any] | None:
    ctx = _product_shell(db, sku)
    if ctx is None:
        return None
    ctx["tab"] = "overview"
    return ctx


def variants_page(db: Session, sku: str) -> dict[str, Any] | None:
    product = live.product_by_code(db, sku)
    if product is None:
        return None
    ctx = _product_shell(db, sku)
    assert ctx is not None
    ctx["title"] = f"{product.name} — Variants & Sizing"
    ctx["tab"] = "variants"
    variants: list[dict[str, Any]] = []
    for v in db.scalars(select(MfgProductVariant).where(MfgProductVariant.product_id == product.id)).all():
        variants.append(
            {
                "img": live.PLACEHOLDER_IMG,
                "img_is_url": True,
                "name": live.fmt_plain(v.description or v.sku),
                "color": live.MISSING,
                "sku": v.sku,
                "size": live.MISSING,
                "sw": "#8A8D91",
                "cw": live.MISSING,
                "mat": live.MISSING,
                "inv": 0,
                "status": "Active" if v.active else "Inactive",
                "price": live.MISSING,
            }
        )
    ctx["VARIANTS"] = variants
    ctx["VARIANTS_EMPTY"] = not variants
    ctx["SIZING"] = []
    const = live.lookup_constants()
    const["VAR_TABS"] = live.product_tabs(sku)
    ctx.update(const)
    return ctx


def materials_page(db: Session, sku: str | None) -> dict[str, Any]:
    title = "Materials, Thread & Colors"
    if sku:
        product = live.product_by_code(db, sku)
        if product:
            title = f"{product.name} — Materials & Colors"
    return {
        "title": title,
        "MATERIALS": [],
        "MATERIALS_EMPTY": True,
        "MAT_DETAIL": [],
        "COLORS": [],
        "ASSIGNED": [],
        "MAT_CATS": [("layers", "All Materials", 0)],
        **live.lookup_constants(),
    }


def files_page(db: Session, sku: str) -> dict[str, Any] | None:
    ctx = _product_shell(db, sku)
    if ctx is None:
        return None
    product = live.product_by_code(db, sku)
    assert product is not None
    ctx["title"] = f"{product.name} — Files & Artwork"
    ctx["tab"] = "files"
    ctx["FOLDERS"] = []
    ctx["FILES_EMPTY"] = True
    ctx["FILE_INFO"] = [("Product", product.name)]
    ctx["FILE_SETS"] = []
    return ctx


def configurator_page(db: Session, sku: str) -> dict[str, Any] | None:
    product = live.product_by_code(db, sku)
    if product is None:
        return None
    has_model = bool(product.dropbox_path or product.specifications)
    empty = not has_model
    return {
        "title": f"{product.name} — 3D Configurator",
        "p": live.product_row(db, product),
        "CONFIG_EMPTY": empty,
        "CONFIG_MESSAGE": "No 3D model yet" if empty else "",
        "C": {
            "selects": {},
            "colors": [],
            "layers": [],
            "inventory": [],
            "thumbs": [],
        },
        **live.lookup_constants(),
    }


def product_subpage(db: Session, sku: str, section: str) -> dict[str, Any] | None:
    product = live.product_by_code(db, sku)
    if product is None:
        return None
    labels = {
        "production": "Production",
        "inventory": "Inventory",
        "orders": "Orders / Customers",
        "history": "History",
    }
    label = labels.get(section, section.title())
    return {
        "title": f"{product.name} — {label}",
        "p": live.product_row(db, product),
        "tab": section,
        "EMPTY_MESSAGE": f"No {label.lower()} records for this product yet.",
        **live.lookup_constants(),
        "PRODUCT_TABS": live.product_tabs(sku),
    }


def resolve_sku_for_configurator(sku: str) -> bool:
    return bool(sku.strip())