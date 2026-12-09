"""Guardrails: North UI must not serve mock reference data."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from urllib.parse import urljoin
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.forge.north_live import DELETED_MOCK_IMG_PREFIXES, MOCK_MARKERS, PLACEHOLDER_IMG
from app.mfg.models import MfgProduct, MfgRole, MfgUserRole
from app.models import User
from app.security import create_access_token, hash_password

FORGE_ROUTES = [
    "/forge",
    "/forge/settings",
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


def _staff_auth() -> dict[str, str]:
    db = SessionLocal()
    try:
        address = f"north-live-{uuid4().hex[:8]}@example.com"
        user = User(
            email=address,
            username=address.split("@")[0][:32],
            hashed_password=hash_password("test-pass-123"),
            role="staff",
            full_name="North Live Test",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        mfg_role = db.scalar(select(MfgRole).where(MfgRole.code == "mfg.viewer"))
        if mfg_role is not None:
            db.add(MfgUserRole(user_id=user.id, role_id=mfg_role.id))
            db.commit()
        token = create_access_token(user.id, {"role": user.role, "cv": user.credential_version})
        return {"Authorization": f"Bearer {token}"}
    finally:
        db.close()


def _product_skus(limit: int = 3) -> list[str]:
    db = SessionLocal()
    try:
        rows = db.scalars(
            select(MfgProduct.code).where(MfgProduct.status != "archived").order_by(MfgProduct.code).limit(limit)
        ).all()
        out = [c for c in rows if c]
        if not out:
            out = ["UPC-CFG"]
        return out
    finally:
        db.close()


def _all_routes() -> list[str]:
    routes = list(FORGE_ROUTES)
    for sku in _product_skus(3):
        for suffix in PRODUCT_TAB_SUFFIXES:
            routes.append(f"/forge/products/{sku}{suffix}")
    return routes


@pytest.fixture(scope="module")
def staff_headers() -> dict[str, str]:
    return _staff_auth()


@pytest.fixture(scope="module")
def forge_routes() -> list[str]:
    return _all_routes()


def test_forge_routes_no_500(client: TestClient, staff_headers: dict[str, str], forge_routes: list[str]):
    for path in forge_routes:
        resp = client.get(path, headers=staff_headers, follow_redirects=True)
        assert resp.status_code == 200, f"{path} -> {resp.status_code}"


def test_forge_html_has_no_mock_markers(
    client: TestClient, staff_headers: dict[str, str], forge_routes: list[str]
):
    for path in forge_routes:
        html = client.get(path, headers=staff_headers, follow_redirects=True).text
        for marker in MOCK_MARKERS:
            assert marker not in html, f"{path} contains mock marker {marker!r}"
        assert "TODO" not in html, path
        assert not DELETED_IMG_RE.search(html), f"{path} references deleted mockup image path"


def test_forge_html_images_resolve(
    client: TestClient, staff_headers: dict[str, str], forge_routes: list[str]
):
    for path in forge_routes:
        html = client.get(path, headers=staff_headers, follow_redirects=True).text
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
            resp = client.get(req_path, headers=staff_headers)
            assert resp.status_code == 200, f"{path} img {src} -> {resp.status_code}"