from __future__ import annotations

import time
from contextlib import asynccontextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from sqlalchemy.orm import Session
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.middleware.sessions import SessionMiddleware

from app.bootstrap import bootstrap_staff_if_configured
from app.database import Base, SessionLocal, engine, ensure_legacy_schema, get_db
from app.deps import get_current_user_optional, session_user
from app.health_page import health_response
from app.models import User
from app.mfg.bootstrap import bootstrap_mfg_owner
from app.config import get_settings
from app.routers import (
    accounts,
    admin,
    admin_config,
    auth,
    cart,
    catalog,
    dyesub,
    garment_3d,
    orders,
    payments,
    production,
    screenprint,
    embroidery,
    mfg,
    mfg_branding,
    mfg_commerce,
    mfg_configurator,
    mfg_costing,
    mfg_dropbox,
    mfg_equipment,
    mfg_fulfillment,
    mfg_inventory,
    mfg_production,
    mfg_reports,
    mfg_scan,
    mfg_setup,
    mfg_shop,
    mfg_library,
    mfg_patterns,
    mfg_products,
    mfg_registry,
    mfg_sizing,
    mfg_sales,
    store_configurator,
    shipping,
    shop_quote,
    storefront as storefront_router,
)
from app.forge.command import router as forge_command_router
from app.storefront_accounts import router as storefront_accounts_router
from app.forge.north_api_stubs import router as forge_north_api_stubs_router
from app.forge.north_actions import router as forge_north_actions_router
from app.forge.north_pages import router as forge_north_page_router
from app.forge.router import page_router as forge_page_router
from app.forge.router import router as forge_router
from app.forge.errors import ForgeReject, forge_error_response
from app.site_guide import router as site_guide_router
from app import policies
from app.seed import seed_if_empty
from app.staff_pages import forge_host, is_customer_auth_path, is_staff_only_path, login_redirect_url


def resolve_repo_root(settings) -> Path:
    if settings.repo_root:
        return Path(settings.repo_root).resolve()
    pkg = Path(__file__).resolve().parent  # .../backend/app
    repo_from_backend = pkg.parent.parent  # .../HooDoo (dev)
    if (repo_from_backend / "data" / "catalog.json").is_file():
        return repo_from_backend
    flat = pkg.parent  # e.g. /app when package is /app/app
    if (flat / "data" / "catalog.json").is_file():
        return flat
    return repo_from_backend


def run_db_migrations() -> None:
    """Apply Alembic migrations when alembic.ini is present (Docker / backend checkout).

    If the database already has tables from an older deploy without ``alembic_version``,
    stamp once: ``alembic stamp 72bb3bf2d7cb`` (then use ``upgrade`` normally).

    When ``alembic.ini`` is missing, fall back to SQLAlchemy ``create_all`` plus legacy DDL.
    """
    ini = Path(__file__).resolve().parent.parent / "alembic.ini"
    if ini.is_file():
        command.upgrade(Config(str(ini)), "head")
        ensure_legacy_schema(engine)
        return
    Base.metadata.create_all(bind=engine)
    ensure_legacy_schema(engine)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    run_db_migrations()
    db = SessionLocal()
    try:
        root = resolve_repo_root(settings)
        catalog_path = Path(settings.catalog_seed_path)
        if not catalog_path.is_absolute():
            catalog_path = root / catalog_path
        seed_if_empty(db, catalog_path)
        bootstrap_staff_if_configured(db, settings)
        bootstrap_mfg_owner(db, settings)
    finally:
        db.close()
    from app import forgeid
    forgeid.start_event_loop()
    yield


app = FastAPI(title="Hoodoo Alaska API", lifespan=lifespan)
app.add_exception_handler(ForgeReject, forge_error_response)


def _forgeid_down(_request, _exc):
    from fastapi.responses import JSONResponse
    return JSONResponse({"detail": "Sign-in service is down for a moment. Please try again shortly."}, status_code=503)


def _forgeid_conflict(_request, _exc):
    from fastapi.responses import JSONResponse
    return JSONResponse({"detail": "That email or username is already used by another account."}, status_code=409)


from app import forgeid as _forgeid  # noqa: E402

app.add_exception_handler(_forgeid.Unavailable, _forgeid_down)
app.add_exception_handler(_forgeid.Conflict, _forgeid_conflict)

_settings = get_settings()


def _deny_shop_page(path: str, query: str, detail: str):
    if path.startswith("/3d/") or path.startswith("/data/") or path.startswith("/js/"):
        return JSONResponse({"detail": detail}, status_code=401)
    if path == "/goa" or path.startswith("/goa/"):
        from urllib.parse import quote as _q
        nxt = path + ("?" + query if query else "")
        return RedirectResponse("/goa/login?next=" + _q(nxt, safe="/"), status_code=302)
    return RedirectResponse(login_redirect_url(path, query), status_code=302)


def _session_role(session: dict) -> str | None:
    with SessionLocal() as db:
        user = session_user(db, session)
        return user.role if user is not None else None


# Static code assets (js/css/fonts/icons) re-check the session on every request, and a single
# page pulls 10-20 of them. Cache the role decision for a few seconds for those paths only;
# pages and API calls always do the full lookup so revocation takes effect immediately there.
_ASSET_ROLE_TTL = 10.0
# Only application code assets qualify: never user files, downloads, models or data.
_ASSET_SUFFIXES = (".js", ".css", ".svg", ".ico", ".woff", ".woff2")
_ASSET_PREFIXES = ("/forge/", "/manufacturing/", "/js/")
_asset_role_cache: dict[tuple[str, int], tuple[float, str | None]] = {}


def _cached_asset_role(session: dict) -> str | None:
    key = (str(session.get("uid")), int(session.get("cv", 0) or 0))
    now = time.monotonic()
    hit = _asset_role_cache.get(key)
    if hit is not None and now - hit[0] < _ASSET_ROLE_TTL:
        return hit[1]
    role = _session_role(session)
    if role is None:  # never cache a denial: signing in again must work immediately
        _asset_role_cache.pop(key, None)
        return None
    if len(_asset_role_cache) > 512:
        _asset_role_cache.clear()
    _asset_role_cache[key] = (now, role)
    return role


_GOA_ONLY_OK = ("/goa", "/api/goa/", "/loft/static/", "/forge/north/static/")


def _goa_recheck(session: dict) -> bool:
    from app.goa import staff_auth
    with SessionLocal() as db:
        try:
            return staff_auth.recheck(db, session.get("uid"))
        except Exception:  # never lock staff out on an unexpected error here; the role check still applies
            db.rollback()
            return True


@app.middleware("http")
async def goa_only_sessions(request, call_next):
    """Staff who signed in to Get Out Aviation with a SkyForge account may use the GOA pages only, and lose access
    as soon as SkyForge no longer gives them the admin or chief pilot role (checked every few minutes)."""
    session = request.scope.get("session") or {}
    if session.get("goa_only") and session.get("uid"):
        path = request.url.path
        if not (path == "/goa" or path.startswith(_GOA_ONLY_OK)):
            if path.startswith("/api/"):
                return JSONResponse({"detail": "Not found"}, status_code=404)
            return RedirectResponse("/goa", status_code=302)
        if not (path.startswith("/goa/static/") or path.startswith(("/loft/static/", "/forge/north/static/"))):
            if not await run_in_threadpool(_goa_recheck, session):
                session.clear()
                return RedirectResponse("/goa/login?ended=1", status_code=302)
    return await call_next(request)


@app.middleware("http")
async def staff_only_shop_pages(request, call_next):
    path = request.url.path
    session = request.scope.get("session") or {}
    staff_path = is_staff_only_path(path, request.headers.get("host"))
    customer_path = is_customer_auth_path(path)
    role = None
    if (staff_path or customer_path or path == "/api/guide/chat") and session.get("uid"):
        is_asset = request.method == "GET" and path.startswith(_ASSET_PREFIXES) and path.lower().endswith(_ASSET_SUFFIXES)
        role = await run_in_threadpool(_cached_asset_role if is_asset else _session_role, session)
        if role is None:
            session.clear()
        else:
            session["role"] = role
    if staff_path and role not in ("staff", "admin"):
        return _deny_shop_page(path, request.url.query, "Staff access required")
    if customer_path and role is None:
        return _deny_shop_page(path, request.url.query, "Sign in required")
    return await call_next(request)


@app.middleware("http")
async def storefront_maintenance(request, call_next):
    """Forge > Settings > Storefront. Public visitors see the opening-soon page; signed-in staff see the store."""
    from app import storefront_mode as mode

    path = request.url.path
    host = request.headers.get("host")
    if forge_host(host):
        return await call_next(request)
    store_page = request.method in ("GET", "HEAD") and mode.is_store_page(path, resolve_repo_root(get_settings()))
    blocked = mode.is_blocked_post(request.method, path)
    if not (store_page or blocked):
        return await call_next(request)
    state = await run_in_threadpool(mode.cached)
    if not state.get("maintenance"):
        return await call_next(request)
    session = request.scope.get("session") or {}
    role = await run_in_threadpool(_session_role, session) if session.get("uid") else None
    if role in ("staff", "admin"):
        return await call_next(request)
    if blocked:
        from app.deps import user_from_bearer_or_session

        auth = request.headers.get("authorization", "")
        token = auth[7:] if auth.lower().startswith("bearer ") else None
        if token:
            def _bearer_role():
                with SessionLocal() as db:
                    u = user_from_bearer_or_session(db, token, {})
                    return u.role if u else None

            if await run_in_threadpool(_bearer_role) in ("staff", "admin"):
                return await call_next(request)
        return JSONResponse({"detail": "The Hoodoo AK store isn't open yet. Call 907.202.5634 or email shannon@hoodooak.com."}, status_code=503)
    return HTMLResponse(mode.page_html(state.get("message", mode.DEFAULT_MESSAGE)), status_code=503,
                        headers={"Retry-After": "86400", "X-Robots-Tag": "noindex", "Cache-Control": "no-store"})


@app.middleware("http")
async def no_cache_configurator(request, call_next):
    response = await call_next(request)
    path = request.url.path
    if (
        path in ("/suit", "/suit.html", "/suit.css", "/dyesub", "/dyesub.html", "/dyesub.css", "/screenprint", "/screenprint.html", "/screenprint.css", "/embroidery", "/embroidery.html", "/embroidery.css")
        or path.startswith("/js/suit-configurator.js")
        or path.startswith("/js/sizing-avatar.js")
        or path.startswith("/js/dyesub")
        or path.startswith("/js/screenprint")
        or path.startswith("/js/embroidery")
        or path.startswith("/js/config-preview.js")
        or path.startswith(("/js/shop-guide", "/js/shop-tiles", "/js/guide-3d", "/css/shop-guide"))
        or path.startswith("/3d/sizing/")
        or path.startswith("/3d/screenprint/")
        or path.startswith("/3d/clo/manifest.json")
        or path.startswith("/data/materials.json")
        or path.startswith("/admin/")
        or path.startswith("/api/health")
        or path.startswith("/manufacturing")
        or path.startswith("/forge")
        or path == "/loft" or path.startswith("/loft/")
        or path.startswith("/js/admin-configurator.js")
        or path in ("/configurator.html", "/configurator.js", "/configurator.css", "/shop-configure.html", "/js/store-published-configurator.js", "/cart.html", "/cart.js")
    ):
        response.headers["Cache-Control"] = "no-cache, must-revalidate"
    return response

app.include_router(policies.router)
app.include_router(catalog.router, prefix="/api")
app.include_router(cart.router, prefix="/api")
app.include_router(auth.router, prefix="/api")
app.include_router(orders.router, prefix="/api")
app.include_router(payments.router, prefix="/api")
app.include_router(garment_3d.router, prefix="/api")
app.include_router(shop_quote.router, prefix="/api")
app.include_router(shipping.router, prefix="/api")
app.include_router(production.router, prefix="/api")
app.include_router(dyesub.router, prefix="/api")
app.include_router(screenprint.router, prefix="/api")
app.include_router(embroidery.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
app.include_router(accounts.router, prefix="/api")
app.include_router(mfg.router, prefix="/api")
app.include_router(mfg_branding.router, prefix="/api")
app.include_router(mfg_products.router, prefix="/api")
app.include_router(mfg_registry.router, prefix="/api")
app.include_router(mfg_sizing.router, prefix="/api")
app.include_router(store_configurator.router, prefix="/api")
app.include_router(mfg_patterns.router, prefix="/api")
app.include_router(mfg_library.router, prefix="/api")
app.include_router(mfg_inventory.router, prefix="/api")
app.include_router(mfg_production.router, prefix="/api")
app.include_router(mfg_reports.router, prefix="/api")
app.include_router(mfg_scan.router, prefix="/api")
app.include_router(mfg_setup.router, prefix="/api")
app.include_router(mfg_shop.router, prefix="/api")
app.include_router(mfg_sales.router, prefix="/api")
app.include_router(mfg_equipment.router, prefix="/api")
app.include_router(mfg_fulfillment.router, prefix="/api")
app.include_router(mfg_costing.router, prefix="/api")
app.include_router(mfg_commerce.router, prefix="/api")
app.include_router(mfg_configurator.router, prefix="/api")
app.include_router(mfg_dropbox.router, prefix="/api")
app.include_router(mfg.page_router)
app.include_router(forge_router, prefix="/api")
app.include_router(forge_command_router, prefix="/api")
app.include_router(forge_north_api_stubs_router)
from app.loft.pages import router as loft_router, legacy_router as loft_legacy_router  # noqa: E402
from app.qrstock.pages import router as qrstock_router  # noqa: E402

from app.embroidery.pages import router as embroidery_thread_router  # noqa: E402
app.include_router(embroidery_thread_router)  # Forge > Embroidery (thread colors, needle map)
from app.storefront_guide import router as guide_router  # noqa: E402
from app.storefront_guide_pages import router as guide_pages_router  # noqa: E402

app.include_router(guide_router)  # /shop-guide.html: the step-by-step shop
app.include_router(guide_pages_router)  # Forge > Products > Shop Guide
app.include_router(qrstock_router)  # before the loft/forge pages: /{side}/qr, /q/{CODE}
from app.store_mail.carts import router as store_mail_cart_router  # noqa: E402
from app.store_mail.pages import router as store_mail_pages_router  # noqa: E402

app.include_router(store_mail_cart_router)  # /api/store/cart/saved, /api/store/emails/optout
app.include_router(store_mail_pages_router)  # Forge > Orders > Store Emails (before /forge/orders/{order_no})
from app.helpcenter.pages import forge_help_router, goa_help_router, loft_help_router  # noqa: E402
app.include_router(forge_help_router)  # Help Center per side: /forge/help, /loft/help, /goa/help
app.include_router(loft_help_router)
app.include_router(goa_help_router)
from app.goa.pages import router as goa_router, api_router as goa_api_router  # noqa: E402
from app.goa.site import router as goa_site_router  # noqa: E402
app.include_router(goa_site_router)
app.include_router(goa_router)
app.include_router(goa_api_router)
app.include_router(loft_router)
from app.loft.email_pages import router as loft_email_router  # noqa: E402
app.include_router(loft_email_router)  # Loft > Customer Emails (app/hhio/emails.py)
app.include_router(loft_legacy_router)
from app.loft.api import router as loft_api_router  # noqa: E402
app.include_router(loft_api_router, prefix="/api")
from app.loft.compliance.pages import router as loft_compliance_router  # noqa: E402
app.include_router(loft_compliance_router)
from app.loft.mdc.pages import router as loft_mdc_router  # noqa: E402
app.include_router(loft_mdc_router)
from app.devcenter.pages import forge_router as dev_forge_router, loft_router as dev_loft_router  # noqa: E402
app.include_router(dev_forge_router)
app.include_router(dev_loft_router)
from app.hhio.mobile import router as hhio_mobile_router  # noqa: E402
app.include_router(hhio_mobile_router, prefix="/api")
from app.hhio.site import HHIOHostMiddleware, router as hhio_router  # noqa: E402
app.include_router(hhio_router)
from app.forge.purchasing_pages import router as purchasing_router  # noqa: E402
app.include_router(purchasing_router)  # before the North pages: theirs has a catch-all for /forge/purchasing/{section}
app.include_router(forge_north_actions_router)
app.include_router(forge_north_page_router)
app.include_router(forge_page_router)
app.include_router(admin_config.router)
app.include_router(site_guide_router, prefix="/api")
app.include_router(storefront_router.router)
app.include_router(storefront_accounts_router)
from app.storefront_preview import router as storefront_preview_router  # noqa: E402

app.include_router(storefront_preview_router)
from app.routers.push_api import router as push_api_router  # noqa: E402

app.include_router(push_api_router)


@app.get("/api/health", response_model=None)
def health(
    request: Request,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_current_user_optional),
):
    return health_response(request, db, user)


class _PublicSiteFiles(StaticFiles):
    """The public site folder also holds the back end (app/, alembic/). Serve only site files."""

    _BLOCKED_DIRS = {"app", "alembic", "__pycache__", "backend", "tests", "ops", "tools", "docs"}
    _BLOCKED_EXT = (".py", ".pyc", ".pyo", ".ini", ".toml", ".cfg", ".env", ".sh", ".sql", ".lock", ".log", ".bak")

    async def get_response(self, path, scope):
        parts = [p for p in path.replace("\\", "/").split("/") if p and p != "."]
        low = [p.lower() for p in parts]
        if (
            ".." in parts
            or (low and low[0] in self._BLOCKED_DIRS)
            or "__pycache__" in low
            or any(p.startswith(".") for p in parts)
            or (low and low[-1].endswith(self._BLOCKED_EXT))
            or (low and low[-1] in {"build_commit", "requirements.txt", "dockerfile"})
        ):
            from starlette.responses import PlainTextResponse

            return PlainTextResponse("Not Found", status_code=404)
        return await super().get_response(path, scope)


def _attach_static():
    settings = get_settings()
    root = resolve_repo_root(settings)
    if not root.is_dir() or not (root / "index.html").is_file():
        return
    three_d = root / "3d"
    if three_d.is_dir():
        app.mount("/3d", StaticFiles(directory=str(three_d)), name="garment_3d_files")

    # Auth pages: explicit routes so /login (no .html) always serves the current file (avoids stale SPA-style caches).
    def _html(name: str) -> FileResponse:
        path = root / name
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Not found")
        return FileResponse(path, headers={"Cache-Control": "no-cache"})

    # Sign-in for customers and staff uses the storefront account page (portal-login.html).
    @app.get("/login")
    def serve_login():
        return _html("portal-login.html")

    @app.get("/register")
    def serve_register():
        return _html("portal-login.html")

    @app.get("/forgot-password")
    def serve_forgot_password():
        return _html("portal-login.html")

    @app.get("/reset-password")
    def serve_reset_password():
        return _html("reset-password.html")

    @app.get("/quote")
    def serve_quote():
        return RedirectResponse("/request-quote.html", status_code=301)

    @app.get("/pricing")
    def serve_pricing():
        return RedirectResponse("/mfg-pricing.html", status_code=301)

    @app.get("/suit")
    def serve_suit():
        return _html("suit.html")

    @app.get("/suit.html")
    def serve_suit_html():
        return _html("suit.html")

    @app.get("/dyesub")
    def serve_dyesub():
        return _html("dyesub.html")

    @app.get("/dyesub.html")
    def serve_dyesub_html():
        return _html("dyesub.html")

    @app.get("/screenprint")
    def serve_screenprint():
        return _html("screenprint.html")

    @app.get("/screenprint.html")
    def serve_screenprint_html():
        return _html("screenprint.html")

    @app.get("/embroidery")
    def serve_embroidery():
        return _html("embroidery.html")

    @app.get("/embroidery.html")
    def serve_embroidery_html():
        return _html("embroidery.html")

    @app.get("/shop-configure")
    def serve_shop_configure():
        return _html("shop-configure.html")

    @app.get("/shop-configure.html")
    def serve_shop_configure_html():
        return _html("shop-configure.html")

    # Explicit home page so we never use StaticFiles(html=True), which serves index.html
    # for *any* missing path (e.g. /api/health) if that mount handles the request first.
    @app.get("/")
    @app.get("/index.html")
    def serve_index(request: Request):
        if forge_host(request.headers.get("host")):
            from app.backends import BACKENDS, COOKIE
            side = BACKENDS.get(request.cookies.get(COOKIE) or "") or BACKENDS["forge"]
            return RedirectResponse(side["home"], status_code=302)
        return FileResponse(root / "index.html")

    app.mount("/", _PublicSiteFiles(directory=str(root), html=False), name="site")


_attach_static()

# Last-added middleware runs first, so Session wraps staff_only and can populate scope["session"].
class _SecureCookiesBehindHttps:
    """Add Secure to every cookie when nginx says the visitor came over HTTPS.

    Local runs and tests (plain http, no X-Forwarded-Proto) keep working.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        proto = dict(scope.get("headers") or []).get(b"x-forwarded-proto", b"").split(b",")[0].strip().lower()
        if proto != b"https":
            return await self.app(scope, receive, send)

        async def send_secure(message):
            if message["type"] == "http.response.start":
                headers = []
                for k, v in message.get("headers", []):
                    if k.lower() == b"set-cookie" and b"secure" not in v.lower():
                        v = v + b"; Secure"
                    headers.append((k, v))
                message["headers"] = headers
            await send(message)

        return await self.app(scope, receive, send_secure)


app.add_middleware(
    SessionMiddleware,
    secret_key=_settings.jwt_secret,
    session_cookie="hoodoo_admin_session",
    same_site="lax",
    https_only=False,  # Secure is added per request by _SecureCookiesBehindHttps
    max_age=60 * 60 * 24 * 7,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
@app.middleware("http")
async def remember_backend_side(request: Request, call_next):
    """Remember whether staff last used Forge or Loft, so forge.hoodooak.com/ opens that side."""
    response = await call_next(request)
    if request.method == "GET" and response.status_code == 200:
        from app.backends import COOKIE, side_for_path
        side = side_for_path(request.url.path)
        if side and "/static/" not in request.url.path and request.cookies.get(COOKIE) != side:
            response.set_cookie(COOKIE, side, max_age=60 * 60 * 24 * 365, httponly=True, samesite="lax", secure=True)
    return response


# Added last so it runs first: heres-hopin-it-opens.com requests are served from /hhio (app/hhio/site.py).
app.add_middleware(HHIOHostMiddleware)

# Outermost: runs after every other middleware has set its cookies.
app.add_middleware(_SecureCookiesBehindHttps)
