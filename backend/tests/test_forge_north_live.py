"""Guardrails: North UI must not serve mock reference data."""

from __future__ import annotations

import re
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urljoin
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.forge.north_live import DELETED_MOCK_IMG_PREFIXES, MOCK_MARKERS, MOCK_SOURCE_MARKERS, PLACEHOLDER_IMG
from app.mfg.models import MfgProduct, MfgProductCategory, MfgProductVariant, MfgRole, MfgUserRole
from app.models import User
from app.security import hash_password

FORGE_ROUTES = [
    "/forge",
    "/forge/settings",
    "/forge/config",
    "/forge/vault",
    "/forge/production/history",
    "/forge/production/work-orders",
    "/forge/products",
    "/forge/materials",
    "/forge/orders",
    "/forge/orders/new",
    "/forge/approvals",
    "/forge/approvals/review",
    "/forge/production",
    "/forge/production/shop-floor",
    "/forge/production/scheduling",
    "/forge/production/finished-goods",
    "/forge/inventory",
    "/forge/inventory/rolls",
    "/forge/inventory/movements",
    "/forge/purchasing",
    "/forge/customers",
    "/forge/equipment",
    "/forge/equipment/maintenance",
    "/forge/quality",
    "/forge/quality/defects",
    "/forge/documents",
    "/forge/documents/explorer",
    "/forge/documents/preview",
    "/forge/documents/templates",
    "/forge/documents/sops",
    "/forge/documents/design-library",
    "/forge/design",
    "/forge/financials",
    "/forge/financials/quotes",
    "/forge/financials/invoices",
    "/forge/financials/payments",
    "/forge/monitor",
    "/forge/monitor/applications",
    "/forge/monitor/agents",
    "/forge/monitor/jobs",
    "/forge/monitor/logs",
    "/forge/monitor/health",
    "/forge/command",
    "/forge/reports",
    "/forge/reports/library",
    "/forge/reports/builder",
    "/forge/reports/financial",
    "/forge/reports/inventory",
    "/forge/reports/production",
]

PRODUCT_TAB_SUFFIXES = (
    "",
    "/variants",
    "/configurator",
    "/files",
    "/materials",
    "/production",
    "/inventory",
    "/orders",
    "/history",
)

DELETED_IMG_RE = re.compile(
    r"/forge/north/static/img/(?:" + "|".join(re.escape(p) for p in DELETED_MOCK_IMG_PREFIXES) + r")"
)


class _ImgSrcParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.srcs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "img":
            return
        for key, val in attrs:
            if key.lower() == "src" and val:
                self.srcs.append(val)


NORTH_IMG_DIR = Path(__file__).resolve().parents[1] / "app" / "static" / "forge" / "north" / "img"
_PASSWORD = "test-pass-123"
_FORGE_HOST = {"host": "forge.hoodooak.com"}


def _staff_user(role: str = "mfg_reader") -> str:
    db = SessionLocal()
    try:
        address = f"north-live-{uuid4().hex[:8]}@example.com"
        user = User(
            email=address,
            username=address.split("@")[0][:32],
            hashed_password=hash_password(_PASSWORD),
            role="staff",
            full_name="North Live Test",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        # mfg_reader is the role real staff get. The old code looked up "mfg.viewer", which does not
        # exist, so the test user had no Forge access and every page 404'd while the test still passed.
        mfg_role = db.scalar(select(MfgRole).where(MfgRole.code == role))
        assert mfg_role is not None, f"{role} role missing; migrations did not run"
        db.add(MfgUserRole(user_id=user.id, role_id=mfg_role.id))
        db.commit()
        return address
    finally:
        db.close()


def _sign_in(client: TestClient, email: str) -> None:
    """Staff pages use the session cookie, not a bearer token. Sign in the way the browser does."""
    resp = client.post("/api/auth/token", data={"username": email, "password": _PASSWORD})
    assert resp.status_code == 200, resp.text
    probe = client.get("/forge", headers=_FORGE_HOST, follow_redirects=False)
    assert probe.status_code == 200, f"sign-in did not reach /forge: {probe.status_code} {probe.headers.get('location')}"


class _Crash:
    """Stand-in response for a page that raised, so one crash doesn't hide the rest."""

    def __init__(self, exc: Exception) -> None:
        self.status_code = 500
        self.text = ""
        self.headers = {"location": f"{type(exc).__name__}: {str(exc)[:160]}"}


def _get(client: TestClient, path: str):
    """Fetch a page with redirects off, so a bounce to /login is a failure and never a false pass."""
    try:
        return client.get(path, headers=_FORGE_HOST, follow_redirects=False)
    except Exception as exc:  # the shared TestClient re-raises server errors
        return _Crash(exc)


def _seed_business(db, product, suffix: str) -> list[str]:
    """One of each record a populated shop has, so pages are also checked with data, not only empty."""
    from decimal import Decimal

    from app.mfg.business_models import MfgCustomer, MfgInventoryItem, MfgPurchaseOrder, MfgPurchaseOrderLine
    from app.mfg.equipment_models import MfgEquipment
    from app.mfg.models import MfgMaterial, MfgMaterialCategory, MfgMaterialVariant, MfgSupplier
    from app.mfg.sales_models import MfgQuote, MfgSalesOrder
    from app.mfg.work_order_models import MfgWorkOrder

    customer = MfgCustomer(kind="business", name=f"North Test Customer {suffix}")
    db.add(customer)
    cloth_cat = MfgMaterialCategory(code=f"ncl-{suffix.lower()}", name="Test fabric")
    db.add(cloth_cat)
    db.flush()
    material = MfgMaterial(category_id=cloth_cat.id, code=f"NCL-{suffix}", name="Test nylon", status="active")
    db.add(material)
    db.flush()
    db.add(MfgMaterialVariant(material_id=material.id, code="blk", color="Black"))
    unit_id = db.scalar(select(MfgInventoryItem.stock_unit_id).limit(1)) or 1
    item = MfgInventoryItem(code=f"NINV-{suffix}", name="Test webbing", item_class="material", stock_unit_id=unit_id)
    db.add(item)
    supplier = MfgSupplier(name=f"North Test Supplier {suffix}")
    db.add(supplier)
    db.add(MfgEquipment(code=f"NEQ-{suffix}", name="Test sewing machine", category="sewing", status="in_service"))
    db.flush()
    po = MfgPurchaseOrder(number=f"NPO-{suffix}", supplier_id=supplier.id, status="draft")
    db.add(po)
    db.flush()
    db.add(MfgPurchaseOrderLine(purchase_order_id=po.id, item_id=item.id, description="Test webbing", quantity=Decimal("10"), unit_id=unit_id, unit_price=Decimal("2.50")))
    from app.mfg.business_models import MfgInventoryLedger, MfgInventoryLot

    lot = MfgInventoryLot(item_id=item.id, lot_number=f"NLOT-{suffix}", original_qty=Decimal("25"))
    db.add(lot)
    db.flush()
    db.add(
        MfgInventoryLedger(
            item_id=item.id, txn_type="purchase_receipt", on_hand_delta=Decimal("25"), unit_id=unit_id, input_qty=Decimal("25"),
            conversion_factor=Decimal("1"), lot_id=lot.id, idempotency_key=f"north-{suffix}", reason="Test receipt",
        )
    )
    db.add(MfgWorkOrder(number=f"NWO-{suffix}", origin="manual", product_id=product.id, quantity=Decimal("4"), status="in_progress"))
    db.add(MfgQuote(number=f"NQ-{suffix}", customer_id=customer.id, status="draft"))
    db.add(MfgSalesOrder(number=f"NSO-{suffix}", customer_id=customer.id, status="open"))
    from app.mfg.sales_models import MfgInvoice

    db.add(MfgInvoice(number=f"NINVC-{suffix}", customer_id=customer.id, kind="standard", status="issued", total=Decimal("120.00"), subtotal=Decimal("120.00")))
    db.flush()
    cid = customer.id
    # Detail pages for every seeded record: these only render when real rows exist.
    return [
        f"/forge/customers/{cid}",
        f"/forge/customers/{cid}/branding",
        f"/forge/customers/{cid}/communications",
        f"/forge/customers/{cid}/portal",
        f"/forge/equipment/NEQ-{suffix}",
        f"/forge/equipment/NEQ-{suffix}/history",
        f"/forge/production/work-orders/NWO-{suffix}",
        f"/forge/quality/inspections/NWO-{suffix}",
        f"/forge/orders/NSO-{suffix}",
        f"/forge/financials/quotes/NQ-{suffix}",
        f"/forge/financials/invoices/NINVC-{suffix}",
        f"/forge/inventory/items/NINV-{suffix}",
    ]


def _seed_products() -> list[str]:
    """Three products like the real catalogue: one with a variant, one bare, one apparel.

    Product pages must work for every shape, so the test makes its own instead of relying on
    whatever happens to be in the database (an empty DB used to skip product pages entirely).
    """
    suffix = uuid4().hex[:6].upper()
    db = SessionLocal()
    try:
        category = MfgProductCategory(code=f"north-{suffix.lower()}", name="North test category")
        db.add(category)
        db.flush()
        codes = []
        for i, name in enumerate(("Freefly jumpsuit", "Flag bag", "Heavyweight tee")):
            code = f"NL-{suffix}-{i}"
            product = MfgProduct(
                category_id=category.id,
                code=code,
                name=name,
                product_type="manufactured",
                fulfillment_type="made_to_order",
            )
            db.add(product)
            db.flush()
            if i == 0:
                db.add(MfgProductVariant(product_id=product.id, sku=f"{code}-M-BLK", description="Medium / Black"))
                first = product
            codes.append(code)
        detail = _seed_business(db, first, suffix)
        db.commit()
        return codes, detail
    finally:
        db.close()


def _all_routes() -> list[str]:
    routes = list(FORGE_ROUTES)
    skus, detail = _seed_products()
    for sku in skus:
        for suffix in PRODUCT_TAB_SUFFIXES:
            routes.append(f"/forge/products/{sku}{suffix}")
    routes += detail
    return routes


@pytest.fixture(scope="module")
def staff_email() -> str:
    return _staff_user()


@pytest.fixture
def signed_in(client: TestClient, staff_email: str) -> TestClient:
    _sign_in(client, staff_email)
    return client


@pytest.fixture(scope="module")
def forge_routes() -> list[str]:
    return _all_routes()


def test_forge_routes_all_200(signed_in: TestClient, forge_routes: list[str]):
    failures = []
    for path in forge_routes:
        resp = _get(signed_in, path)
        if resp.status_code in (301, 302, 303, 307, 308) and (resp.headers.get("location") or "").startswith("/forge"):
            resp = _get(signed_in, resp.headers["location"])
        if resp.status_code != 200:
            failures.append(f"{path} -> {resp.status_code} {resp.headers.get('location') or ''}".strip())
    assert not failures, "\n".join(failures)


def test_forge_html_has_no_mock_markers(signed_in: TestClient, forge_routes: list[str]):
    failures = []
    for path in forge_routes:
        resp = _get(signed_in, path)
        if resp.status_code != 200:
            continue  # reported by test_forge_routes_all_200
        html = resp.text
        failures += [f"{path}: mock marker {m!r}" for m in MOCK_MARKERS if m in html]
        if re.search(r">[^<]*\bTODO\b", html):
            failures.append(f"{path}: visible TODO")
        if "data-toast=" in html:
            failures.append(f"{path}: data-toast fake button")
        if DELETED_IMG_RE.search(html):
            failures.append(f"{path}: references a deleted mockup image")
        for name in set(re.findall(r"/forge/north/static/img/([\w.-]+)", html)):
            if not (NORTH_IMG_DIR / name).is_file():
                failures.append(f"{path}: missing image {name}")
    assert not failures, "\n".join(failures)


def test_forge_html_images_resolve(signed_in: TestClient, forge_routes: list[str]):
    client = signed_in
    staff_headers = _FORGE_HOST
    failures = []
    for path in forge_routes:
        resp = _get(client, path)
        if resp.status_code != 200:
            continue
        html = resp.text
        parser = _ImgSrcParser()
        parser.feed(html)
        for src in parser.srcs:
            if src.startswith("data:"):
                continue
            if PLACEHOLDER_IMG in src or "placeholder.svg" in src:
                continue
            req_path = src if src.startswith("/") else urljoin("/", src)
            if req_path.startswith("http"):
                continue
            img = client.get(req_path, headers=staff_headers)
            # A Dropbox-backed version can't be fetched in the disposable test env (no Dropbox app); the
            # page falls back to the placeholder in the browser. Anything else is a broken image.
            if img.status_code == 409 and "Dropbox is not connected" in img.text:
                continue
            if img.status_code != 200:
                failures.append(f"{path} img {src} -> {img.status_code}")
    assert not failures, "\n".join(sorted(set(failures)))

NORTH_SRC = Path(__file__).resolve().parents[1] / "app"
REMOVED_API_CALLS = ("/api/reports/run", "/api/financials/payments", "/api/monitor/jobs/")


def _north_sources():
    roots = [NORTH_SRC / "templates" / "forge" / "north", NORTH_SRC / "static" / "forge" / "north" / "js"]
    for root in roots:
        for path in sorted(root.rglob("*")):
            if path.suffix in {".html", ".js"}:
                yield path


def test_forge_north_sources_have_no_mock_data():
    """Static check over template and JS source, so pages the seeded data never reaches are covered too."""
    problems = []
    for path in _north_sources():
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(NORTH_SRC)
        for marker in MOCK_SOURCE_MARKERS:
            if marker in text:
                problems.append(f"{rel}: mock marker {marker!r}")
        for call in REMOVED_API_CALLS:
            if call in text:
                problems.append(f"{rel}: calls removed endpoint {call}")
        if path.suffix == ".html" and "hfToast(" in text:
            problems.append(f"{rel}: page-level toast (fake action feedback)")
        if path.suffix == ".html":
            for m in re.finditer(r"'[A-Z][A-Za-z &]* \(\d+\)'", text):
                problems.append(f"{rel}: hard-coded count {m.group(0)}")
            if 'href="#"' in text and path.name != "base.html":
                problems.append(f'{rel}: link to "#"')
            for m in re.finditer(r"<button\b([^>]*)>", text):
                attrs = m.group(1)
                if re.search(r'class="[^"]*(?<![\w-])btn(?![\w-])', attrs) and not re.search(r'data-|\bid=|type="submit"|onclick|form=', attrs):
                    problems.append(f"{rel}: button with no action: <button{attrs[:60]}>")
    assert not problems, "\n".join(problems)


def test_forge_north_icons_exist_in_sprite():
    sprite = (NORTH_SRC / "static" / "forge" / "north" / "icons" / "sprite.svg").read_text(encoding="utf-8")
    ids = set(re.findall(r'id="([a-z0-9-]+)"', sprite))
    used = set()
    for path in _north_sources():
        used |= set(re.findall(r"icon\('([a-z0-9-]+)'", path.read_text(encoding="utf-8")))
    for path in (NORTH_SRC / "forge").glob("north_*.py"):
        used |= set(re.findall(r'\(\s*"([a-z0-9-]+)",\s*(?:"|live\.|str\(|it\[|_qty|f")', path.read_text(encoding="utf-8"))) & (ids | {"receipt", "file-plus"})
    missing = sorted(used - ids)
    assert not missing, f"icons missing from sprite: {missing}"
