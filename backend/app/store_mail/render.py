"""Render a store email from its templates: (subject, plain text, HTML)."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined, Undefined, select_autoescape

from app.store_mail.registry import BY_KEY

TEMPLATE_DIR = Path(__file__).resolve().parents[1] / "templates" / "email"

BRAND = {
    "name": "Hoodoo AK", "tagline": "Alaska Built Gear",
    "bg": "#090C0F", "card": "#151C22", "line": "#22303C", "text": "#E8EEF4", "muted": "#9FB0C3", "accent": "#32B0D5",
    "address": "7362 W Parks Hwy PMB 213, Wasilla, AK 99623", "phone": "907.202.5634",
}

_html_env = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)), autoescape=select_autoescape(["html"]), undefined=Undefined,
                        trim_blocks=True, lstrip_blocks=True)
_text_env = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)), autoescape=False, undefined=Undefined,
                        lstrip_blocks=True, keep_trailing_newline=True)  # no trim_blocks: line breaks stay as written
_subject_env = Environment(autoescape=False, undefined=Undefined)


def context(key: str, ctx: dict[str, Any]) -> dict[str, Any]:
    from app.store_mail.send import site_url

    site = site_url()
    out = {"brand": BRAND, "site": site, "key": key, "name": "", "tag": "", "account_link": f"{site}/portal.html",
           "shop_link": f"{site}/shop.html", "contact_link": f"{site}/contact.html"}
    out.update(ctx or {})
    return out


def render(key: str, ctx: dict[str, Any]) -> tuple[str, str, str]:
    e = BY_KEY[key]
    c = context(key, ctx)
    subject = " ".join(_subject_env.from_string(e.subject).render(**c).split())
    c["subject"] = subject
    html = _html_env.get_template(f"store/{key}.html").render(**c)
    text = _text_env.get_template(f"store/{key}.txt").render(**c)
    text = "\n".join(line.rstrip() for line in text.strip().splitlines())
    text = re.sub(r"\n{3,}", "\n\n", text) + "\n"  # tag-only lines leave blank lines: keep at most one
    return subject, text, html


def sample(key: str) -> dict[str, Any]:
    return dict(BY_KEY[key].sample)


__all__ = ["render", "sample", "BRAND", "TEMPLATE_DIR", "StrictUndefined"]
