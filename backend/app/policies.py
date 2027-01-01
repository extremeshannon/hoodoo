"""Public privacy policy and app support pages, required by Apple for the HHIO and Hoodoo phone apps.

One policy text (templates/policies/_privacy_body.html) serves both brands. HHIO shows it at /privacy on its own domain
(app/hhio/site.py). Hoodoo shows it here at /privacy and /support, which stay open while the store is in maintenance.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import HTMLResponse
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

UPDATED = "January 1, 2027"
HOODOO_EMAIL = "shannon@hoodooak.com"

_env = Environment(loader=FileSystemLoader(str(Path(__file__).resolve().parent / "templates" / "policies")),
                   autoescape=select_autoescape(["html"]))
router = APIRouter(include_in_schema=False)


def privacy_body(email: str) -> Markup:
    return Markup(_env.get_template("_privacy_body.html").render(UPDATED=UPDATED, EMAIL=email))


def _page(page: str, title: str) -> HTMLResponse:
    html = _env.get_template("hoodoo_base.html").render(PAGE=page, TITLE=title, UPDATED=UPDATED, EMAIL=HOODOO_EMAIL)
    return HTMLResponse(html, headers={"Cache-Control": "public, max-age=300"})


@router.get("/privacy")
def privacy():
    return _page("privacy", "Privacy policy")


@router.get("/support")
def support():
    return _page("support", "Support")
