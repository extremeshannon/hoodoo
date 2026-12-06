"""Point the test process at the disposable database before the app is imported."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

_storage = Path(tempfile.gettempdir()) / "hoodoo-mfg-pytest"
_storage.mkdir(parents=True, exist_ok=True)

os.environ["DATABASE_URL"] = os.environ.get(
    "HOODOO_TEST_DATABASE_URL", "postgresql+psycopg://hoodoo:hoodoo@127.0.0.1:5437/hoodoo"
)
os.environ["MFG_STORAGE_ROOT"] = str(_storage)
os.environ["MFG_OWNER_EMAIL"] = ""
os.environ["BOOTSTRAP_STAFF_EMAIL"] = ""
os.environ["BOOTSTRAP_STAFF_PASSWORD"] = ""
os.environ["HOODOO_ADMIN_USER"] = ""
os.environ["HOODOO_ADMIN_PASSWORD"] = ""
os.environ["JWT_SECRET"] = "test-only-secret-not-production"
os.environ.setdefault("REPO_ROOT", "/home/ubuntu/projects/hoodoo")
os.environ["CORS_ORIGINS"] = "http://127.0.0.1:8010"

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="session")
def client():
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def isolate_client_session(client):
    """Each test starts signed out. Login cookies must not leak into the next test."""
    client.cookies.clear()
    yield
    client.cookies.clear()
