"""Point the test process at the disposable database before the app is imported."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

_storage = Path(tempfile.mkdtemp(prefix="hoodoo-mfg-pytest-"))

_DEFAULT_TEST_DB = "postgresql+psycopg://hoodoo:hoodoo@127.0.0.1:5437/hoodoo"
_test_db = os.environ.get("HOODOO_TEST_DATABASE_URL", _DEFAULT_TEST_DB)
_app_db = os.environ.get("DATABASE_URL", "")


def _same_db(a: str, b: str) -> bool:
    from urllib.parse import urlsplit

    ua, ub = urlsplit(a.replace("+psycopg", "")), urlsplit(b.replace("+psycopg", ""))
    return (ua.hostname, ua.port or 5432, ua.path) == (ub.hostname, ub.port or 5432, ub.path)


# The tests create staff logins with a known password, customers, invoices and payments. They must
# never run against a real database. Refuse the app's own database outright, and any database other
# than the local disposable default unless it is explicitly declared disposable.
if _app_db and _same_db(_test_db, _app_db):
    raise SystemExit(
        "Refusing to run tests: HOODOO_TEST_DATABASE_URL is this environment's DATABASE_URL. "
        "Point it at a throwaway Postgres."
    )
if _test_db != _DEFAULT_TEST_DB and os.environ.get("HOODOO_TEST_DB_DISPOSABLE") != "1":
    raise SystemExit(
        "Refusing to run tests against a non-default database. If it is a throwaway database, "
        "set HOODOO_TEST_DB_DISPOSABLE=1."
    )
os.environ["DATABASE_URL"] = _test_db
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


@pytest.fixture(scope="session", autouse=True)
def storefront_open(client):
    """Production starts with the storefront in maintenance; tests exercise the open store unless they switch it."""
    from app import storefront_mode
    from app.database import SessionLocal

    with SessionLocal() as db:
        storefront_mode.save(db, False, "", None)
    yield


@pytest.fixture(autouse=True)
def isolate_client_session(client):
    """Each test starts signed out. Login cookies must not leak into the next test."""
    client.cookies.clear()
    yield
    client.cookies.clear()
