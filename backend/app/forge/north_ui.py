"""North mockup Jinja shell (Package 001+). Templates live under templates/forge/north/."""

from __future__ import annotations

from contextvars import ContextVar
from pathlib import Path
from typing import Any

from fastapi import Request
from fastapi.responses import HTMLResponse

from app.models import User
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from app.forge import north_context
from app.forge import north_live as live

FORGE_ROOT = Path(__file__).resolve().parents[1] / "templates" / "forge"
STATIC_PREFIX = "/forge/north/static"
NORTH = FORGE_ROOT / "north"

_env = Environment(
    loader=FileSystemLoader(str(FORGE_ROOT)),
    autoescape=select_autoescape(["html", "xml"]),
)


def icon(name: str, cls: str = "") -> Markup:
    return Markup(
        f'<svg class="i {cls}" aria-hidden="true"><use href="{STATIC_PREFIX}/icons/sprite.svg#{name}"/></svg>'
    )


def portal_icon(name: str, cls: str = "") -> Markup:
    return Markup(
        f'<svg class="i {cls}" aria-hidden="true"><use href="/portal/static/icons/sprite.svg#{name}"/></svg>'
    )


_NORTH_IMG_DIR = Path(__file__).resolve().parents[1] / "static" / "forge" / "north" / "img"


def media_src(path: str | None) -> str:
    """Image URL for a template.

    Real media is passed as a full path (e.g. /api/mfg/file-versions/<id>/content). A bare name
    is a leftover reference-mockup crop; those files were deleted, so a bare name only resolves
    when the file is actually shipped. Anything else falls back to the neutral placeholder.
    """
    if not path:
        return live.PLACEHOLDER_IMG
    if path.startswith("/"):
        return path
    if (_NORTH_IMG_DIR / f"{path}.jpg").is_file():
        return f"{live.STATIC_PREFIX}/img/{path}.jpg"
    return live.PLACEHOLDER_IMG


def clock_now() -> dict[str, str]:
    """Server-rendered Alaska time for header clocks (forge.js keeps it ticking after load)."""
    from datetime import datetime

    now = datetime.now(live.AKST)
    return {
        "date": now.strftime("%a, %b %d, %Y"),
        "date_short": now.strftime("%a, %b %-d, %Y"),
        "time": now.strftime("%-I:%M %p") + " AKST",
    }


def _setup_env() -> None:
    _env.globals["clock_now"] = clock_now
    _env.filters["zip"] = lambda a, *b: list(zip(a, *b))  # noqa: B023
    _env.globals["icon"] = icon
    from app.backends import BACKEND_LIST, BACKENDS
    _env.globals["BACKENDS"] = BACKENDS
    _env.globals["BACKEND_LIST"] = BACKEND_LIST
    _env.globals["media_src"] = media_src


_setup_env()


class NorthD:
    """Template namespace `D` (reference data shapes)."""

    def __init__(self, mapping: dict[str, Any]):
        self._mapping = mapping

    def __getattr__(self, name: str) -> Any:
        try:
            return self._mapping[name]
        except KeyError as exc:
            raise AttributeError(name) from exc


_current_d: ContextVar[NorthD | None] = ContextVar("_current_d", default=None)


class _NorthDProxy:
    """Global `D` for imported macros; resolves per-request via contextvar."""

    def __getattr__(self, name: str) -> Any:
        d = _current_d.get()
        if d is None:
            raise AttributeError(name)
        return getattr(d, name)


_env.globals["D"] = _NorthDProxy()


def render_page(
    request: Request,
    tpl: str,
    *,
    active: str,
    ctx: dict[str, Any],
    user: User | None = None,
) -> HTMLResponse:
    bundle = north_context.template_context(request, active=active, page_ctx=ctx, user=user)
    try:
        bundle["FLASH"] = request.session.pop("north_flash", None)
    except AssertionError:  # no session middleware (unit render)
        bundle["FLASH"] = None
    d = NorthD(bundle)
    template = _env.get_template(f"north/pages/{tpl}.html")
    token = _current_d.set(d)
    try:
        body = template.render(
            active=active, request=request, icon=icon, media_src=media_src, D=d, **bundle
        )
    finally:
        _current_d.reset(token)
    return HTMLResponse(body, headers={"Cache-Control": "no-store"})


def render_legacy_shell(
    request: Request,
    *,
    active: str,
    title: str,
    page_css: list[str] | None = None,
    page_js: list[str] | None = None,
    body_html: str,
    user: User | None = None,
) -> HTMLResponse:
    bundle = north_context.template_context(request, active=active, page_ctx={}, user=user)
    d = NorthD(bundle)
    tpl = _env.get_template("north/legacy_shell.html")
    token = _current_d.set(d)
    try:
        body = tpl.render(
            active=active,
            title=title,
            page_css=page_css or [],
            page_js=page_js or [],
            body_html=body_html,
            icon=icon,
            media_src=media_src,
            D=d,
            **bundle,
        )
    finally:
        _current_d.reset(token)
    return HTMLResponse(body, headers={"Cache-Control": "no-store"})


def render_portal(request: Request, *, ctx: dict[str, Any]) -> HTMLResponse:
    tpl = _env.get_template("north/portal.html")
    _env.globals["icon"] = portal_icon
    body = tpl.render(request=request, icon=portal_icon, **ctx)
    _env.globals["icon"] = icon
    return HTMLResponse(body, headers={"Cache-Control": "no-store"})