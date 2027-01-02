"""North UI HTML routes (Package 001+)."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.forge import north_adapters_p001 as p001
from app.forge import north_adapters_p002 as p002
from app.forge import north_adapters_p003 as p003
from app.forge import north_adapters_p004 as p004
from app.forge import north_adapters_p005 as p005
from app.forge import north_adapters_p007 as p007
from app.forge import north_adapters_p008 as p008
from app.forge import north_adapters_p009 as p009
from app.forge import north_adapters_p010 as p010
from app.forge import north_adapters_p011 as p011
from app.forge.north_actions import actor
from app.forge.north_legacy import legacy_template
from app.forge.north_ui import render_page, render_portal
from app.forge.router import reader
from app.mfg.models import MfgProduct
from app.models import User

router = APIRouter(tags=["forge-north-pages"])
STATIC_ROOT = Path(__file__).resolve().parents[1] / "static" / "forge" / "north"

_LEGACY_JS = ["/js/api.js", "/forge/shell.js"]



def _with_forms(db: Session, ctx, kinds: str):
    """Adds the choices a page's write forms need (customers, products, methods...)."""
    if ctx is None:
        return None
    from app.forge import north_forms

    ctx.update(north_forms.options(db, *[k for k in kinds.split(",") if k]))
    if isinstance(ctx.get("w"), dict) and ctx["w"].get("status_raw"):
        ctx["WO_MOVES"] = north_forms.work_order_moves(ctx["w"]["status_raw"])
    return ctx


@router.get("/forge/north/static/{asset_path:path}")
def north_static(asset_path: str):
    target = (STATIC_ROOT / asset_path).resolve()
    root = STATIC_ROOT.resolve()
    if not str(target).startswith(str(root)) or not target.is_file():
        raise HTTPException(status_code=404)
    return FileResponse(target)


@router.get("/forge")
def forge_dashboard(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p001.dashboard_page(db, user)
    return render_page(request, "dashboard", active="dashboard", ctx=ctx, user=user)


@router.get("/forge/products")
def forge_products_list(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(reader),
    view: str | None = None,
    scope: str | None = None,
    in_work: str | None = None,
):
    if view or scope:
        return legacy_template(
            request,
            filename="products.html",
            active="products",
            title="Products",
            page_css=["/forge/products.css", "/forge/sizing-chart.css"],
            page_js=_LEGACY_JS + ["/forge/sizing-chart.js", "/forge/products.js"],
        )
    ctx = p001.products_page(db, show_in_work=in_work == "1")
    ctx = _with_forms(db, ctx, "products")
    return render_page(request, "products", active="products", ctx=ctx, user=user)


def _legacy_products(request: Request):
    return legacy_template(
        request,
        filename="products.html",
        active="products",
        title="Products",
        page_css=["/forge/products.css", "/forge/sizing-chart.css"],
        page_js=_LEGACY_JS + ["/forge/sizing-chart.js", "/forge/products.js"],
    )


@router.get("/forge/products/{product_id}")
def forge_product_route(
    request: Request,
    product_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(reader),
    view: str | None = None,
    tab: str | None = None,
):
    if view or tab or request.url.query:
        return _legacy_products(request)
    row = db.get(MfgProduct, product_id) if _looks_uuid(product_id) else None
    if row is not None:
        return _legacy_products(request)
    ctx = p001.product_detail(db, product_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Product not found")
    from app.forge.north_live import product_by_code
    from app.storefront import listing_form

    mp = product_by_code(db, product_id)
    ctx["STORE"] = listing_form(db, mp) if mp is not None else None
    return render_page(request, "workspace", active="products", ctx=ctx, user=user)


def _looks_uuid(value: str) -> bool:
    try:
        UUID(value)
        return True
    except ValueError:
        return False


@router.get("/forge/products/{product_id}/edit")
def forge_product_edit(
    request: Request,
    product_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(actor("mfg.products")),
):
    ctx = p001.product_edit_page(db, product_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return render_page(request, "product_edit", active="products", ctx=ctx, user=user)


@router.get("/forge/products/{product_id}/variants")
def forge_variants(request: Request, product_id: str, db: Session = Depends(get_db), user: User = Depends(reader)):
    if _looks_uuid(product_id):
        return _legacy_products(request)
    ctx = p001.variants_page(db, product_id)
    if ctx is None:
        raise HTTPException(status_code=404)
    return render_page(request, "variants", active="products", ctx=ctx, user=user)


@router.get("/forge/products/{product_id}/files")
def forge_files(request: Request, product_id: str, db: Session = Depends(get_db), user: User = Depends(reader)):
    if _looks_uuid(product_id):
        return _legacy_products(request)
    ctx = p001.files_page(db, product_id)
    if ctx is None:
        raise HTTPException(status_code=404)
    return render_page(request, "files", active="products", ctx=ctx, user=user)


@router.get("/forge/products/{product_id}/configurator")
def forge_configurator(request: Request, product_id: str, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p001.configurator_page(db, product_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return render_page(request, "configurator", active="products", ctx=ctx, user=user)


@router.get("/forge/products/{product_id}/production")
@router.get("/forge/products/{product_id}/inventory")
@router.get("/forge/products/{product_id}/orders")
@router.get("/forge/products/{product_id}/history")
def forge_product_section(
    request: Request,
    product_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(reader),
):
    section = request.url.path.rsplit("/", 1)[-1]
    ctx = p001.product_subpage(db, product_id, section)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return render_page(request, "placeholder", active="products", ctx=ctx, user=user)


@router.get("/forge/materials")
@router.get("/forge/products/{product_id}/materials")
def forge_materials(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(reader),
    product_id: str | None = None,
):
    ctx = p001.materials_page(db, product_id)
    return render_page(request, "materials", active="materials", ctx=ctx, user=user)


def _legacy_orders(request: Request):
    return legacy_template(
        request,
        filename="orders.html",
        active="orders",
        title="Orders",
        page_css=["/forge/shell.css"],
        page_js=_LEGACY_JS + ["/forge/orders.js"],
    )


@router.get("/forge/orders")
def forge_orders_list(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(reader),
    tab: str | None = None,
):
    if tab is not None:
        return _legacy_orders(request)
    ctx = p002.orders_list_page(db)
    return render_page(request, "orders", active="orders", ctx=ctx, user=user)


@router.get("/forge/pricing")
def forge_pricing(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    from app.storefront_pricing import editor

    return render_page(request, "pricing", active="pricing", ctx=editor(db), user=user)


@router.get("/forge/orders/web")
def forge_web_orders(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    from app.routers.storefront import WEB_ORDER_STATUSES, web_order_dict
    from app.models import Order
    from sqlalchemy.orm import selectinload

    rows = db.scalars(select(Order).options(selectinload(Order.user), selectinload(Order.lines)).order_by(Order.created_at.desc()).limit(300)).unique().all()
    ctx = {"WEB_ORDERS": [web_order_dict(o) for o in rows], "WEB_STATUSES": WEB_ORDER_STATUSES, "sub": "web"}
    return render_page(request, "web_orders", active="orders", ctx=ctx, user=user)


@router.get("/forge/orders/new")
def forge_order_new(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p002.order_new_page(db)
    return render_page(request, "order_new", active="orders", ctx=ctx, user=user)


@router.get("/forge/orders/{order_no}")
def forge_order_workspace(
    request: Request,
    order_no: str,
    db: Session = Depends(get_db),
    user: User = Depends(reader),
    tab: str | None = None,
):
    if tab is not None:
        return _legacy_orders(request)
    ctx = p002.order_workspace_page(db, order_no)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return render_page(request, "order_workspace", active="orders", ctx=ctx, user=user)


@router.get("/forge/approvals")
def forge_approvals(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p002.approvals_page(db)
    return render_page(request, "approvals", active="approvals", ctx=ctx, user=user)


@router.get("/portal/static/{asset_path:path}")
def portal_static(asset_path: str):
    target = (STATIC_ROOT / asset_path).resolve()
    root = STATIC_ROOT.resolve()
    if not str(target).startswith(str(root)) or not target.is_file():
        raise HTTPException(status_code=404)
    return FileResponse(target)


@router.get("/portal/{approval_id}")
def customer_approval_portal(request: Request, approval_id: str, db: Session = Depends(get_db), user: User = Depends(reader)):
    # Staff preview only until the customer approval flow is wired: it shows quote and customer details.
    ctx = p002.portal_page(db, approval_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Approval not found")
    return render_portal(request, ctx=ctx)


@router.get("/forge/portal/{approval_id}")
def forge_customer_portal(request: Request, approval_id: str, db: Session = Depends(get_db)):
    ctx = p002.portal_page(db, approval_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Approval not found")
    return render_portal(request, ctx=ctx)


def _legacy_production(request: Request):
    return legacy_template(
        request,
        filename="production.html",
        active="production",
        title="Production",
        page_css=["/forge/shell.css"],
        page_js=_LEGACY_JS + ["/forge/production.js"],
    )


@router.get("/forge/production")
def forge_production_board(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(reader),
    tab: str | None = None,
):
    if tab is not None:
        return _legacy_production(request)
    ctx = p003.production_board_page(db)
    ctx = _with_forms(db, ctx, "products,customers,production")
    return render_page(request, "production", active="production", ctx=ctx, user=user)


@router.get("/forge/production/shop-floor")
def forge_shop_floor(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p003.shop_floor_page(db)
    return render_page(request, "shop_floor", active="production", ctx=ctx, user=user)


@router.get("/forge/production/work-orders")
def forge_work_orders_index(db: Session = Depends(get_db)):
    from app.forge import north_live as live

    wo = live.first_work_order_no(db)
    if wo:
        return RedirectResponse(f"/forge/production/work-orders/{wo}", status_code=302)
    return RedirectResponse("/forge/production", status_code=302)


@router.get("/forge/production/work-orders/{wo_no}")
def forge_work_order(
    request: Request,
    wo_no: str,
    db: Session = Depends(get_db),
    user: User = Depends(reader),
):
    ctx = p003.work_order_page(db, wo_no)
    ctx = _with_forms(db, ctx, "")
    if ctx is None:
        raise HTTPException(status_code=404, detail="Work order not found")
    return render_page(request, "work_order", active="production", ctx=ctx, user=user)


@router.get("/forge/production/routing/{routing_id}")
def forge_routing(request: Request, routing_id: str, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p003.routing_page(db, routing_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Routing not found")
    return render_page(request, "routing", active="production", ctx=ctx, user=user)


@router.get("/forge/production/scheduling")
def forge_scheduling(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p003.scheduling_page(db)
    return render_page(request, "scheduling", active="production", ctx=ctx, user=user)


@router.get("/forge/production/finished-goods")
def forge_finished_goods(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p003.finished_goods_page(db)
    return render_page(request, "finished_goods", active="production", ctx=ctx, user=user)


@router.get("/forge/inventory")
def forge_inventory_dashboard(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p004.inventory_dashboard_page(db)
    return render_page(request, "inventory", active="inventory", ctx=ctx, user=user)


@router.get("/forge/inventory/items/{sku}")
def forge_inventory_item(request: Request, sku: str, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p004.inventory_item_page(db, sku)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Inventory item not found")
    return render_page(request, "inventory_item", active="inventory", ctx=ctx, user=user)


@router.get("/forge/inventory/rolls")
def forge_inventory_rolls(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p004.rolls_page(db)
    return render_page(request, "rolls", active="inventory", ctx=ctx, user=user)


@router.get("/forge/inventory/movements")
def forge_stock_movements(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p004.movements_page(db)
    return render_page(request, "movements", active="inventory", ctx=ctx, user=user)


@router.get("/forge/inventory/{section}")
def forge_inventory_placeholder(request: Request, section: str, user: User = Depends(reader)):
    ctx = {
        "title": section.replace("-", " ").title(),
        "sub": section,
        "section": section.replace("-", " ").title(),
        "pkg": "Package 004",
    }
    return render_page(request, "placeholder", active="inventory", ctx=ctx, user=user)


@router.get("/forge/purchasing")
def forge_purchase_orders(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p004.purchase_orders_page(db)
    return render_page(request, "purchase_orders", active="purchasing", ctx=ctx, user=user)


@router.get("/forge/customers")
def forge_customers_directory(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p005.customers_directory_page(db)
    ctx = _with_forms(db, ctx, "customers")
    return render_page(request, "customers", active="customers", ctx=ctx, user=user)


@router.get("/forge/customers/web-inquiries")
def forge_web_inquiries(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    from app.routers.storefront import STATUSES, inquiry_dict
    from app.storefront_models import StoreInquiry

    rows = db.scalars(select(StoreInquiry).order_by(StoreInquiry.created_at.desc()).limit(300)).all()
    items = [inquiry_dict(r) for r in rows]
    counts = {s: sum(1 for i in items if i["status"] == s) for s in STATUSES}
    ctx = {"INQUIRIES": items, "INQ_COUNTS": counts, "INQ_STATUSES": list(STATUSES), "sub": "inquiries"}
    return render_page(request, "web_inquiries", active="customers", ctx=ctx, user=user)


@router.get("/forge/customers/{customer_id}")
def forge_customer_workspace(
    request: Request, customer_id: str, db: Session = Depends(get_db), user: User = Depends(reader)
):
    ctx = p005.customer_workspace_page(db, customer_id)
    ctx = _with_forms(db, ctx, "customers,products")
    if ctx is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return render_page(request, "customer_workspace", active="customers", ctx=ctx, user=user)


@router.get("/forge/customers/{customer_id}/branding")
def forge_customer_branding(
    request: Request, customer_id: str, db: Session = Depends(get_db), user: User = Depends(reader)
):
    ctx = p005.customer_branding_page(db, customer_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return render_page(request, "branding", active="customers", ctx=ctx, user=user)


@router.get("/forge/customers/{customer_id}/communications")
def forge_customer_communications(
    request: Request, customer_id: str, db: Session = Depends(get_db), user: User = Depends(reader)
):
    ctx = p005.customer_communications_page(db, customer_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return render_page(request, "communications", active="customers", ctx=ctx, user=user)


@router.get("/forge/customers/{customer_id}/portal")
def forge_customer_portal_view(
    request: Request, customer_id: str, db: Session = Depends(get_db), user: User = Depends(reader)
):
    ctx = p005.customer_portal_view_page(db, customer_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return render_page(request, "customer_portal", active="customers", ctx=ctx, user=user)


@router.get("/forge/approvals/review")
def forge_product_approval(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p005.product_approval_page(db)
    return render_page(request, "product_approval", active="approvals", ctx=ctx, user=user)


@router.get("/forge/equipment/maintenance")
def forge_preventive_maintenance(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p007.preventive_maintenance_page(db)
    ctx = _with_forms(db, ctx, "equipment")
    return render_page(request, "maintenance", active="equipment", ctx=ctx, user=user)


@router.get("/forge/equipment/{eid}/media/{name}")
def forge_equipment_media(eid: str, name: str, thumb: int = 0, db: Session = Depends(get_db), user: User = Depends(reader)):
    from fastapi.responses import FileResponse

    from app.mfg.equipment_media import media_path
    from app.mfg.equipment_models import MfgEquipment

    eq = db.scalar(select(MfgEquipment).where(MfgEquipment.code == eid))
    path = media_path(eq, name, thumb=bool(thumb)) if eq else None
    if path is None:
        raise HTTPException(status_code=404, detail="File not found")
    media = "application/pdf" if path.suffix.lower() == ".pdf" else "image/jpeg"
    return FileResponse(path, media_type=media, headers={"Cache-Control": "private, max-age=3600"})


@router.get("/forge/equipment/{eid}/history")
def forge_equipment_history(request: Request, eid: str, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p007.equipment_history_page(db, eid)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Equipment not found")
    return render_page(request, "equipment_history", active="equipment", ctx=ctx, user=user)


@router.get("/forge/equipment/{eid}")
def forge_equipment_workspace(request: Request, eid: str, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p007.equipment_workspace_page(db, eid)
    ctx = _with_forms(db, ctx, "equipment_edit")
    if ctx is None:
        raise HTTPException(status_code=404, detail="Equipment not found")
    return render_page(request, "equipment_ws", active="equipment", ctx=ctx, user=user)


@router.get("/forge/equipment")
def forge_equipment_dashboard(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(reader),
    library: str | None = None,
):
    if library is not None:
        return legacy_template(
            request,
            filename="library.html",
            active="equipment",
            title="Library",
            page_css=["/forge/shell.css"],
            page_js=_LEGACY_JS + ["/forge/library.js"],
        )
    ctx = p007.equipment_dashboard_page(db)
    ctx = _with_forms(db, ctx, "equipment_edit")
    return render_page(request, "equipment", active="equipment", ctx=ctx, user=user)


@router.get("/forge/quality/inspections/{wo}")
def forge_quality_inspection(request: Request, wo: str, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p007.inspection_page(db, wo)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Work order not found")
    return render_page(request, "inspection", active="quality", ctx=ctx, user=user)


@router.get("/forge/quality/defects")
def forge_quality_defects(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p007.defects_page(db)
    ctx = _with_forms(db, ctx, "defects")
    return render_page(request, "defects", active="quality", ctx=ctx, user=user)


@router.get("/forge/quality")
def forge_quality_dashboard(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(reader),
    library: str | None = None,
):
    if library is not None:
        return legacy_template(
            request,
            filename="library.html",
            active="quality",
            title="Library",
            page_css=["/forge/shell.css"],
            page_js=_LEGACY_JS + ["/forge/library.js"],
        )
    ctx = p007.qc_dashboard_page(db)
    return render_page(request, "qc", active="quality", ctx=ctx, user=user)


@router.get("/forge/documents/explorer")
def forge_documents_explorer(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p008.doc_explorer_page(db)
    return render_page(request, "doc_explorer", active="documents", ctx=ctx, user=user)


@router.get("/forge/documents/preview")
def forge_documents_preview(request: Request, v: str | None = None, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p008.doc_preview_page(db, v)
    return render_page(request, "doc_preview", active="documents", ctx=ctx, user=user)


@router.get("/forge/documents/templates")
def forge_documents_templates(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p008.doc_templates_page(db)
    return render_page(request, "doc_templates", active="documents", ctx=ctx, user=user)


@router.get("/forge/documents/sops")
def forge_documents_sops(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p008.doc_sops_page(db)
    return render_page(request, "doc_sops", active="documents", ctx=ctx, user=user)


@router.get("/forge/documents/design-library")
def forge_documents_design(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p008.doc_design_page(db)
    return render_page(request, "doc_design", active="design", ctx=ctx, user=user)


@router.get("/forge/documents")
def forge_documents_dashboard(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(reader),
    library: str | None = None,
):
    if library is not None:
        return legacy_template(
            request,
            filename="library.html",
            active="documents",
            title="Library",
            page_css=["/forge/shell.css"],
            page_js=_LEGACY_JS + ["/forge/library.js"],
        )
    ctx = p008.doc_dashboard_page(db)
    return render_page(request, "doc_dashboard", active="documents", ctx=ctx, user=user)


@router.get("/forge/design")
def forge_design_redirect():
    return RedirectResponse("/forge/documents/design-library")


def _legacy_command_center(request: Request):
    return legacy_template(
        request,
        filename="command-center.html",
        active="command",
        title="Command",
        page_css=["/forge/shell.css", "/forge/command-center.css", "/forge/infrastructure.css"],
        page_js=_LEGACY_JS
        + [
            "/forge/infrastructure.js",
            "/forge/command-center-status.js",
            "/forge/command-center.js",
        ],
    )


def _legacy_monitor(request: Request):
    return legacy_template(
        request,
        filename="monitor.html",
        active="monitor",
        title="Monitor",
        page_css=["/forge/monitor/app.css"],
        page_js=_LEGACY_JS + ["/forge/monitor/app.js"],
    )


@router.get("/forge/monitor/workstations/{ws_id}")
def forge_monitor_workstation(
    request: Request, ws_id: str, db: Session = Depends(get_db), user: User = Depends(reader)
):
    ctx = p009.mon_workstation_page(db, user, ws_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Workstation not found")
    return render_page(request, "mon_workstation", active="monitor", ctx=ctx, user=user)


@router.get("/forge/monitor/applications")
def forge_monitor_applications(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p009.mon_apps_page(db, user)
    return render_page(request, "mon_apps", active="monitor", ctx=ctx, user=user)


@router.get("/forge/monitor/agents")
def forge_monitor_agents(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p009.mon_agents_page(db, user)
    return render_page(request, "mon_agents", active="monitor", ctx=ctx, user=user)


@router.get("/forge/monitor/jobs")
def forge_monitor_jobs(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p009.mon_jobs_page(db, user)
    return render_page(request, "mon_jobs", active="monitor", ctx=ctx, user=user)


@router.get("/forge/monitor/logs")
def forge_monitor_logs(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p009.mon_logs_page(db, user)
    return render_page(request, "mon_logs", active="monitor", ctx=ctx, user=user)


@router.get("/forge/monitor/health")
def forge_monitor_health(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p009.mon_health_page(db, user)
    return render_page(request, "mon_health", active="monitor", ctx=ctx, user=user)


@router.get("/forge/monitor")
def forge_monitor_dashboard(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(reader),
    legacy: str | None = None,
):
    if legacy is not None:
        return _legacy_monitor(request)
    ctx = p009.mon_dashboard_page(db, user)
    return render_page(request, "mon_dashboard", active="monitor", ctx=ctx, user=user)


@router.get("/forge/command")
def forge_north_command_center(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(reader),
    legacy: str | None = None,
):
    # The working Command Center (operational mode, dispatch, checkpoints) is the legacy page. The North
    # mockup version only had sample data, so it stays hidden until it is wired to the same services.
    _ = (db, user, legacy)
    return _legacy_command_center(request)


@router.get("/forge/financials/quotes/{qid}")
def forge_financial_quote(request: Request, qid: str, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p010.fin_quote_page(db, qid)
    ctx = _with_forms(db, ctx, "quotes,products")
    if ctx is None:
        raise HTTPException(status_code=404, detail="Quote not found")
    return render_page(request, "fin_quote", active="financials", ctx=ctx, user=user)


@router.get("/forge/financials/quotes")
def forge_financial_quotes(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p010.fin_quotes_page(db)
    ctx = _with_forms(db, ctx, "customers")
    return render_page(request, "fin_quotes", active="financials", ctx=ctx, user=user)


@router.get("/forge/financials/invoices/{iid}")
def forge_financial_invoice(request: Request, iid: str, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p010.fin_invoice_page(db, iid)
    ctx = _with_forms(db, ctx, "payments")
    if ctx is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return render_page(request, "fin_invoice", active="financials", ctx=ctx, user=user)


@router.get("/forge/financials/invoices")
def forge_financial_invoices(request: Request, side: str = "", db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p010.fin_invoices_page(db, side)
    ctx = _with_forms(db, ctx, "orders")
    return render_page(request, "fin_invoices", active="financials", ctx=ctx, user=user)


@router.get("/forge/financials/payments")
def forge_financial_payments(request: Request, side: str = "", db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p010.fin_payments_page(db, side)
    ctx = _with_forms(db, ctx, "customers,payments,invoices")
    return render_page(request, "fin_payments", active="financials", ctx=ctx, user=user)


@router.get("/forge/financials")
def forge_financial_dashboard(request: Request, side: str = "", db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p010.fin_dashboard_page(db, side)
    return render_page(request, "fin_dashboard", active="financials", ctx=ctx, user=user)


@router.get("/forge/reports/library")
def forge_reports_library(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p011.rpt_library_page(db)
    return render_page(request, "rpt_library", active="reports", ctx=ctx, user=user)


@router.get("/forge/reports/builder")
def forge_reports_builder(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(reader),
    start: str = "",
    end: str = "",
    customer_id: str = "",
):
    ctx = p011.rpt_builder_page(db, start, end, customer_id)
    ctx = _with_forms(db, ctx, "customers")
    return render_page(request, "rpt_builder", active="reports", ctx=ctx, user=user)


@router.get("/forge/reports/financial")
def forge_reports_financial(request: Request, side: str = "", db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p011.rpt_financial_page(db, side)
    return render_page(request, "rpt_financial", active="reports", ctx=ctx, user=user)


@router.get("/forge/reports/inventory")
def forge_reports_inventory(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p011.rpt_inventory_page(db)
    return render_page(request, "rpt_inventory", active="reports", ctx=ctx, user=user)


@router.get("/forge/reports/production")
def forge_reports_production(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p011.rpt_production_page(db)
    return render_page(request, "rpt_production", active="reports", ctx=ctx, user=user)


@router.get("/forge/reports")
def forge_reports_analytics(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    ctx = p011.rpt_analytics_page(db)
    return render_page(request, "rpt_analytics", active="reports", ctx=ctx, user=user)


@router.get("/forge/settings")
def forge_settings(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    from app import storefront_mode
    from app.mailer import mail_enabled
    from app.store_mail import send as sm

    cfg = sm.load_settings(db)
    ctx = {"STORE_MODE": storefront_mode.current(db), "DEFAULT_MESSAGE": storefront_mode.DEFAULT_MESSAGE,
           "MAIL_ON": mail_enabled(), "NOTIFY": sm.staff_address(cfg), "MAIL_MODE": cfg.get("mode"), "TEST_BOX": sm.test_mailbox()}
    return render_page(request, "settings", active="settings", ctx=ctx, user=user)


@router.get("/forge/purchasing/{section}")
def forge_purchasing_placeholder(request: Request, section: str, user: User = Depends(reader)):
    ctx = {
        "title": section.replace("-", " ").title(),
        "sub": section,
        "section": section.replace("-", " ").title(),
        "pkg": "Package 004",
    }
    return render_page(request, "placeholder", active="purchasing", ctx=ctx, user=user)


@router.get("/forge/production/history")
def forge_production_history(request: Request, user: User = Depends(reader)):
    ctx = {
        "title": "Production History",
        "sub": "history",
        "section": "Production History",
        "pkg": "Package 003 (history view coming soon)",
    }
    return render_page(request, "placeholder", active="production", ctx=ctx, user=user)