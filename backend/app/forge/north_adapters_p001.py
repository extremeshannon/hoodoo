"""Package 001: dashboard and products (live data only)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.forge import north_live as live
from app.forge import north_status, service
from app.mfg.models import MfgProduct, MfgProductVariant, MfgProductFile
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

    apps: list[tuple[str, str, str, str, str, str]] = []
    for item in monitor.get("applications") or []:
        if isinstance(item, dict):
            apps.append(
                (
                    "forge",
                    "forge",
                    live.fmt_plain(item.get("name")) or live.MISSING,
                    live.fmt_plain(item.get("state")) or live.MISSING,
                    live.fmt_plain(item.get("module") or item.get("detail")) or live.MISSING,
                    item["tone"],
                )
            )

    stations: list[tuple[str, str, str, str, str]] = []
    for ws in monitor.get("workstations") or []:
        if isinstance(ws, dict):
            conn = live.fmt_plain(ws.get("connection_state")) or "unknown"
            st = "Online" if conn == "current" else conn.replace("_", " ").title()
            task_obj = ws.get("task") if isinstance(ws.get("task"), dict) else {}
            job = live.fmt_plain(task_obj.get("text")) or live.MISSING
            stations.append(("monitor", live.fmt_plain(ws.get("name")) or live.MISSING, st, job, ws["tone"]))

    host = north_status.host_gauges(db)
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
        "SYSTEM_GAUGES": host["gauges"],
        "GAUGE_HOST": host["computer"],
        "GAUGE_STALE": host["stale"],
        "GAUGE_TIME": live.fmt_dt(host["as_of"]) if host["as_of"] else None,
        "APPS_HOST": north_status.APP_COMPUTER,
        "FOCUS_EMPTY": True,
        "monitor_note": live.fmt_plain(monitor["monitor"].get("connection", {}).get("state")),
        **const,
    }


def products_page(db: Session, *, show_in_work: bool = False) -> dict[str, Any]:
    """Every product that isn't archived. In Work rows are sent hidden unless show_in_work, so search can count them."""
    rows = db.scalars(
        select(MfgProduct).where(MfgProduct.status != "archived").order_by(MfgProduct.name)
    ).all()
    products = [live.product_row(db, r) for r in rows]
    products.sort(key=lambda p: p["in_work"])  # stable: names stay in order, In Work last
    total = len(products)
    in_work = sum(1 for p in products if p["in_work"])
    variants = int(db.scalar(select(func.count()).select_from(MfgProductVariant)) or 0)
    cat_counts: dict[str, int] = {}
    for p in products:
        cat_counts.setdefault(p["cat"], 0)
        if show_in_work or not p["in_work"]:
            cat_counts[p["cat"]] += 1
    categories = len(cat_counts)
    stats = [
        ("box", "Active Production", str(total - in_work), None, "green"),
        ("layers", "Variants", str(variants), None, "orange"),
        ("tag", "Categories", str(categories), None, "orange"),
        ("factory", "In Work", str(in_work), None, "orange"),
    ]
    return {
        "title": "Products",
        "PRODUCTS": products,
        "PRODUCTS_EMPTY": not products,
        "SHOW_IN_WORK": show_in_work,
        "IN_WORK_COUNT": in_work,
        "SHOWN_COUNT": total if show_in_work else total - in_work,
        "PRODUCT_CAT_COUNTS": cat_counts,
        "PRODUCT_STATS": stats,
        **live.lookup_constants(),
    }


def _product_shell(db: Session, code: str) -> dict[str, Any] | None:
    product = live.product_by_code(db, code)
    if product is None:
        return None
    row = live.product_row(db, product)
    files = live.product_files(db, product.id)
    roles: dict[str, int] = {}
    for f in files:
        roles[f["role_label"]] = roles.get(f["role_label"], 0) + 1
    variants = [
        (live.fmt_plain(v.description or v.sku), v.sku, live.MISSING, live.MISSING, "Active" if v.active else "Inactive")
        for v in db.scalars(
            select(MfgProductVariant).where(MfgProductVariant.product_id == product.id).order_by(MfgProductVariant.sku)
        ).all()
    ]
    paw = {
        "hero": row["hero"],
        "sku": row["sku"],
        "name": row["name"],
        "status": row["status"],
        "stage": row["stage"],
        "in_work": row["in_work"],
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
        "variants": variants,
        "materials": [],
        "colorways": [],
        "key_materials": [],
        "file_tiles": [("file-text", label, n, "") for label, n in sorted(roles.items())],
        "file_count": len(files),
        "refs": [],
        "gallery": row["gallery"],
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


def product_edit_page(db: Session, sku: str) -> dict[str, Any] | None:
    """Current stored values and the allowed choices for the Edit Product form."""
    from app.forge.north_forms import _label
    from app.mfg.models import MfgProductCategory
    from app.mfg.products import FULFILLMENT_TYPES, MANUFACTURING_STATUSES, PRODUCT_TYPES

    product = live.product_by_code(db, sku)
    if product is None:
        return None
    categories = db.scalars(select(MfgProductCategory).order_by(MfgProductCategory.name)).all()
    return {
        "title": f"{product.name} — Edit",
        "E": {
            "code": product.code,
            "name": product.name,
            "category_id": str(product.category_id),
            "status": product.status,
            "manufacturing_status": product.manufacturing_status,
            "product_type": product.product_type,
            "fulfillment_type": product.fulfillment_type,
            "description": product.description or "",
            "notes": product.notes or "",
            "categories": [(str(c.id), c.name) for c in categories if c.status == "active" or c.id == product.category_id],
            "statuses": [("active", "Active"), ("inactive", "Inactive")],
            "mfg_statuses": [(k, _label(k)) for k in sorted(MANUFACTURING_STATUSES)],
            "types": [(k, _label(k)) for k in sorted(PRODUCT_TYPES)],
            "fulfillment": [(k, _label(k)) for k in sorted(FULFILLMENT_TYPES)],
        },
        **live.lookup_constants(),
    }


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
    """Material library from stored MfgMaterial rows. Stock is not tracked per material yet."""
    from app.forge import service as forge_service

    title = "Materials, Thread & Colors"
    current = None
    if sku:
        product = live.product_by_code(db, sku)
        if product:
            title = f"{product.name} — Materials & Colors"
            row = live.product_row(db, product)
            current = {"sku": row["sku"], "name": row["name"], "cat": row["cat"], "img": row["hero"]}
    summary = forge_service.materials_summary(db)
    materials: list[dict[str, Any]] = []
    cats: dict[str, int] = {}
    for item in summary["items"]:
        cats[item["category"]] = cats.get(item["category"], 0) + 1
        variants = item.get("variants") or []
        first = variants[0] if variants else {}
        colors = [v["color"] for v in variants if v.get("color")]
        detail: list[tuple[str, str]] = [
            ("Code:", item["code"]),
            ("Category:", item["category"]),
            ("Status:", (item.get("status") or live.MISSING).title()),
            ("Variants:", str(len(variants))),
        ]
        if first:
            width = first.get("width")
            detail += [
                ("Width:", f"{width} {first.get('width_unit') or ''}".strip() if width else live.MISSING),
                ("Content:", first.get("content") or live.MISSING),
                ("Weight:", f"{first['weight']} {first.get('weight_unit') or ''}".strip() if first.get("weight") else live.MISSING),
                ("Supplier Part #:", first.get("supplier_part_number") or live.MISSING),
                ("Purchase Cost:", f"${first['purchase_cost']}" if first.get("purchase_cost") else live.MISSING),
            ]
        detail.append(("Inventory:", live.MISSING))
        materials.append(
            {
                "img": "",
                "name": item["name"],
                "sub": " · ".join(x for x in (item["category"], ", ".join(colors[:3])) if x),
                "code": item["code"],
                "cat": item["category"],
                "inv": live.MISSING,
                "detail": detail,
                "colors": colors,
                "description": live.fmt_plain(item.get("description")),
            }
        )
    mat_cats = [("layers", "All Materials", len(materials))] + [
        ("swatch-book", name, n) for name, n in sorted(cats.items())
    ]
    return {
        "title": title,
        "CURRENT_PRODUCT": current,
        "MATERIALS": materials,
        "MATERIALS_EMPTY": not materials,
        "MAT_CATS": mat_cats,
        **live.lookup_constants(),
        "PRODUCT_TABS": live.product_tabs(current["sku"]) if current else [],
    }


def files_page(db: Session, sku: str) -> dict[str, Any] | None:
    ctx = _product_shell(db, sku)
    if ctx is None:
        return None
    product = live.product_by_code(db, sku)
    assert product is not None
    files = live.product_files(db, product.id)
    groups: dict[str, int] = {}
    for f in files:
        groups[f["role_label"]] = groups.get(f["role_label"], 0) + 1
    ctx["title"] = f"{product.name} — Files & Artwork"
    ctx["tab"] = "files"
    ctx["FILES"] = files
    ctx["FILES_EMPTY"] = not files
    ctx["FOLDERS"] = sorted(groups.items())
    return ctx


def configurator_page(db: Session, sku: str) -> dict[str, Any] | None:
    product = live.product_by_code(db, sku)
    if product is None:
        return None
    row = live.product_row(db, product)
    # A 3D source is a linked CLO3D/GLB file, not just any Dropbox folder or spec sheet.
    has_model = bool(
        db.scalar(
            select(MfgProductFile.file_id)
            .where(MfgProductFile.product_id == product.id, MfgProductFile.role == "clo3d")
            .limit(1)
        )
    )
    empty = not has_model
    return {
        "title": f"{product.name} — 3D Configurator",
        "p": row,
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