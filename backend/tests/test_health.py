"""The health page is for administrators."""

from __future__ import annotations

from uuid import uuid4

from app.database import SessionLocal
from app.models import User
from app.security import create_access_token, hash_password


def _account(role: str) -> str:
    db = SessionLocal()
    try:
        email = f"{role}-{uuid4().hex[:8]}@example.com"
        user = User(
            email=email,
            username=email.split("@")[0][:32],
            hashed_password=hash_password("test-pass-123"),
            role=role,
            full_name="Health",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return create_access_token(user.id, {"role": user.role}), email
    finally:
        db.close()


def test_health_is_admin_only(client):
    hidden = client.get("/api/health")
    assert hidden.status_code == 401
    assert "hoodoo" not in hidden.text.lower() or "admin access required" in hidden.text.lower()

    browser = client.get("/api/health", headers={"Accept": "text/html"}, follow_redirects=False)
    assert browser.status_code == 302
    assert browser.headers["location"].endswith("/login?next=/api/health")

    staff_token, _staff_email = _account("staff")
    staff = client.get("/api/health", headers={"Authorization": "Bearer " + staff_token, "Accept": "text/html"})
    assert staff.status_code == 403
    assert "Admin access required" in staff.text

    token, email = _account("admin")
    page = client.get("/api/health", headers={"Authorization": "Bearer " + token, "Accept": "text/html"})
    assert page.status_code == 200, page.text
    assert "Site health" in page.text
    assert "Operational" in page.text
    assert email in page.text
    assert "postgresql" not in page.text.lower()

    data = client.get("/api/health", headers={"Authorization": "Bearer " + token})
    assert data.status_code == 200
    assert data.json()["status"] == "operational"
    assert data.json()["database"] == "connected"
