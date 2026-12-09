"""North UI HTML routes (Package 001+)."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.forge import north_adapters_p001 as p001
from app.forge.north_legacy import legacy_template
from app.forge.north_ui import render_page
from app.forge.router import reader
from app.mfg.models import MfgProduct
from app.models import User

router = APIRouter(tags=["forge-north-pages"])
STATIC_ROOT = Path(__file__).resolve().parents[1] / "static" / "forge" / "north"

_LEGACY_JS = ["/js/api.js", "/forge/shell.js"]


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
    ctx = p001.products_page(db)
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
    return render_page(request, "workspace", active="products", ctx=ctx, user=user)


def _looks_uuid(value: str) -> bool:
    try:
        UUID(value)
        return True
    except ValueError:
        return False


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
    return render_page(request, "configurator", active="products", ctx=ctx, user=user)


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