"""Guardrails: North UI must not serve mock reference data."""

from __future__ import annotations

import re
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.forge.north_live import DELETED_MOCK_IMG_PREFIXES, MOCK_MARKERS
from app.mfg.models import MfgRole, MfgUserRole
from app.models import User
from app.security import create_access_token, hash_password

FORGE_ROUTES = [
    "/forge",
    "/forge/products",
    "/forge/materials",
    "/forge/orders",
    "/forge/orders/new",
    "/forge/approvals",
    "/forge/production",
    "/forge/inventory",
    "/forge/purchasing",
    "/forge/customers",
    "/forge/equipment",
    "/forge/quality",
    "/forge/documents",
    "/forge/financials",
    "/forge/monitor",
    "/forge/command",
    "/forge/reports",
    "/forge/settings",
]

DELETED_IMG_RE = re.compile(
    r"/forge/north/static/img/(?:" + "|".join(re.escape(p) for p in DELETED_MOCK_IMG_PREFIXES) + r")"
)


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


@pytest.fixture(scope="module")
def staff_headers() -> dict[str, str]:
    return _staff_auth()


def test_forge_routes_no_500(client: TestClient, staff_headers: dict[str, str]):
    for path in FORGE_ROUTES:
        resp = client.get(path, headers=staff_headers)
        assert resp.status_code == 200, f"{path} -> {resp.status_code}"


def test_forge_html_has_no_mock_markers(client: TestClient, staff_headers: dict[str, str]):
    for path in FORGE_ROUTES:
        html = client.get(path, headers=staff_headers).text
        for marker in MOCK_MARKERS:
            assert marker not in html, f"{path} contains mock marker {marker!r}"
        assert "TODO" not in html, path
        assert not DELETED_IMG_RE.search(html), f"{path} references deleted mockup image path"