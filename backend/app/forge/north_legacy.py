"""Wrap existing Forge HTML fragments in the North shell."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi import Request

from app.forge.north_ui import render_legacy_shell

TPL = Path(__file__).resolve().parents[1] / "templates" / "forge"
_BODY_RE = re.compile(r"<body[^>]*>(.*)</body>", re.IGNORECASE | re.DOTALL)


def body_fragment(html: str) -> str:
    match = _BODY_RE.search(html)
    return match.group(1).strip() if match else html


def legacy_template(
    request: Request,
    *,
    filename: str,
    active: str,
    title: str,
    page_css: list[str],
    page_js: list[str],
):
    raw = (TPL / filename).read_text(encoding="utf-8")
    return render_legacy_shell(
        request,
        active=active,
        title=title,
        page_css=page_css,
        page_js=page_js,
        body_html=body_fragment(raw),
    )