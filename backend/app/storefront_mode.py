"""Storefront maintenance mode (Forge > Settings > Storefront).

While maintenance is on, www.hoodooak.com shows a "coming soon" page to the public and refuses public sign-ups,
orders, uploads and inquiries. Staff who sign in on the storefront (/login) see the full store to review it.
Forge (forge.hoodooak.com) is never affected. With no saved setting the store stays in maintenance: it is not
public until an owner turns maintenance off.
"""

from __future__ import annotations

import html
import time
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.storefront_models import StoreSetting

KEY = "storefront_mode"
DEFAULT_MESSAGE = "We're building our new online store. It opens soon. For orders and quotes now, call 907.202.5634 or email shannon@hoodooak.com."

# Always reachable so staff can sign in and reset passwords.
OPEN_PAGES = {"portal-login.html", "reset-password.html"}
OPEN_PATHS = {"/login", "/forgot-password", "/reset-password"}
BLOCKED_POSTS = ("/api/store/inquiries", "/api/store/uploads", "/api/store/account/register", "/api/orders")
PAGE_ALIASES = {"/", "/register", "/quote", "/pricing", "/suit", "/dyesub", "/screenprint", "/embroidery", "/shop-configure", "/shop-guide.html"}

_cache: tuple[float, dict[str, Any]] = (0.0, {})
_pages: set[str] | None = None


def current(db: Session) -> dict[str, Any]:
    row = db.get(StoreSetting, KEY)
    value = dict(row.value) if row else {}
    return {"maintenance": bool(value.get("maintenance", True)), "message": (value.get("message") or DEFAULT_MESSAGE).strip(),
            "updated_at": row.updated_at.isoformat() if row else None}


def cached() -> dict[str, Any]:
    global _cache
    now = time.monotonic()
    if now - _cache[0] > 5 or not _cache[1]:
        try:
            from app.database import SessionLocal

            with SessionLocal() as db:
                _cache = (now, current(db))
        except Exception:  # noqa: BLE001 - if the table is unreadable, stay closed
            _cache = (now, {"maintenance": True, "message": DEFAULT_MESSAGE})
    return _cache[1]


def clear_cache() -> None:
    global _cache
    _cache = (0.0, {})


def save(db: Session, maintenance: bool, message: str, user_id) -> dict[str, Any]:
    row = db.get(StoreSetting, KEY) or StoreSetting(key=KEY)
    row.value = {"maintenance": maintenance, "message": (message or "").strip()[:600]}
    row.updated_by = user_id
    db.add(row)
    db.commit()
    clear_cache()
    return current(db)


def storefront_pages(repo_root: Path) -> set[str]:
    global _pages
    if _pages is None:
        _pages = {p.name for p in repo_root.glob("*.html")} - OPEN_PAGES
    return _pages


def is_store_page(path: str, repo_root: Path) -> bool:
    if path in OPEN_PATHS:
        return False
    if path in PAGE_ALIASES or path == "/index.html":
        return True
    name = path.lstrip("/")
    return "/" not in name and name in storefront_pages(repo_root)


BLOCKED_POST_PREFIXES = ("/api/orders/",)  # /api/orders/{id}/pay and /pay/verify


def is_blocked_post(method: str, path: str) -> bool:
    return method == "POST" and (path.rstrip("/") in BLOCKED_POSTS or path.startswith(BLOCKED_POST_PREFIXES))


def page_html(message: str) -> str:
    msg = html.escape(message)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><title>Hoodoo AK | Opening soon</title><link rel="icon" href="/img/logo.png">
<link rel="stylesheet" href="/css/site.css"><link rel="stylesheet" href="/css/store.css">
<style>body{{min-height:100vh;display:grid;place-items:center;margin:0;background:#090C0F}}.mm{{max-width:620px;padding:32px 22px;text-align:center}}
.mm img{{width:180px;height:auto}}.mm h1{{font:900 italic clamp(34px,7vw,56px)/1 var(--head,sans-serif);text-transform:uppercase;color:#fff;margin:22px 0 10px}}
.mm h1 span{{color:#32B0D5}}.mm p{{color:#c9d4df;font-size:18px;line-height:1.5}}.mm .c{{margin-top:22px;display:flex;gap:12px;justify-content:center;flex-wrap:wrap}}
.mm .c a{{color:#70B9DD}}.mm small{{display:block;margin-top:28px;color:#7f8d9b}}.mm small a{{color:#9fb0c3}}</style></head>
<body><main class="mm"><img src="/img/logo.png" alt="Hoodoo AK"><h1>Opening <span>soon</span></h1><p>{msg}</p>
<div class="c"><a href="tel:+19072025634">907.202.5634</a><a href="mailto:shannon@hoodooak.com">shannon@hoodooak.com</a></div>
<small>Hoodoo Alaska · Wasilla, Alaska · <a href="/login">Staff sign in</a></small></main></body></html>"""
