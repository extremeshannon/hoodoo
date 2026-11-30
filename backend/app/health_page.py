"""Admin site-health page. Public visitors are sent to sign in."""

from __future__ import annotations

import html
import time
from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import User
from app.staff_pages import login_redirect_url

STARTED = time.monotonic()
ANCHORAGE = ZoneInfo("America/Anchorage")


def health_response(request: Request, db: Session, user: User | None):
    session_role = str((request.session or {}).get("role") or "")
    token_role = user.role if user else ""
    is_admin = session_role == "admin" or token_role == "admin"
    signed_in = bool(session_role or token_role)
    if not is_admin:
        if _wants_html(request):
            if signed_in:
                return HTMLResponse(_denied_page(), status_code=403)
            return RedirectResponse(login_redirect_url("/api/health"), status_code=302)
        status_code = 403 if signed_in else 401
        return JSONResponse({"detail": "Admin access required"}, status_code=status_code)

    report = _report(db)
    account = user.email if user else _session_email(db, request)
    if _wants_html(request):
        page = _page(report, account)
        return HTMLResponse(page, headers={"Cache-Control": "no-store"})
    return JSONResponse(report, headers={"Cache-Control": "no-store"})


def _wants_html(request: Request) -> bool:
    return "text/html" in request.headers.get("accept", "")


def _session_email(db: Session, request: Request) -> str:
    raw = str((request.session or {}).get("uid") or "")
    try:
        uid = UUID(raw)
    except (ValueError, TypeError):
        return ""
    account = db.get(User, uid)
    return account.email if account else ""


def _report(db: Session) -> dict:
    database = "connected"
    revision = ""
    try:
        db.execute(text("SELECT 1"))
        revision = str(db.execute(text("SELECT version_num FROM alembic_version")).scalar() or "")
    except Exception:
        db.rollback()
        database = "unavailable"
    now = datetime.now(ANCHORAGE)
    status = "operational" if database == "connected" else "degraded"
    return {
        "status": status,
        "database": database,
        "schema": revision,
        "checked_at": now.strftime("%b %-d, %Y, %-I:%M %p AK"),
        "uptime": _uptime(time.monotonic() - STARTED),
    }


def _uptime(seconds: float) -> str:
    whole = max(0, int(seconds))
    days, rest = divmod(whole, 86400)
    hours, rest = divmod(rest, 3600)
    minutes, secs = divmod(rest, 60)
    if days:
        return f"{days}d {hours}h {minutes}m"
    if hours:
        return f"{hours}h {minutes}m"
    if minutes:
        return f"{minutes}m {secs}s"
    return f"{secs}s"


def _page(report: dict, account: str) -> str:
    ok = report["status"] == "operational"
    tone = "ok" if ok else "bad"
    label = "Operational" if ok else "Degraded"
    summary = "The API and database are responding." if ok else "The API is up. The database did not respond."
    who = html.escape(account) if account else "Administrator"
    rows = (
        ("API", "Responding"),
        ("Database", "Connected" if report["database"] == "connected" else "Unavailable"),
        ("Schema", report["schema"] or "Unknown"),
        ("Checked", report["checked_at"]),
        ("Uptime", report["uptime"]),
    )
    body = "".join(
        "<div class='health-row'><dt>"
        + html.escape(name)
        + "</dt><dd>"
        + html.escape(value)
        + "</dd></div>"
        for name, value in rows
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <meta name="theme-color" content="#0a0b0d" />
  <title>Site health · Hoodoo Alaska</title>
  <link rel="icon" href="/favicon.svg" type="image/svg+xml" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=DM+Sans:ital,opsz,wght@0,9..40,400;0,9..40,500;0,9..40,600;0,9..40,700&family=Syne:wght@600;700;800&display=swap" rel="stylesheet" />
  <link rel="stylesheet" href="/styles.css" />
  <style>
    .health-wrap {{ max-width: 720px; margin: 0 auto; padding: 6.5rem 1.25rem 3rem; }}
    .health-card {{ background: var(--ink-soft); border: 1px solid var(--slate); border-radius: 16px; padding: 1.5rem 1.5rem 1.25rem; }}
    .health-kicker {{ color: var(--brand); font-size: 0.82rem; letter-spacing: 0.08em; text-transform: uppercase; margin: 0 0 0.4rem; }}
    .health-title {{ font-family: var(--font-display); font-size: 2.2rem; margin: 0; }}
    .health-badge {{ display: inline-flex; align-items: center; gap: 0.45rem; margin-top: 0.9rem; border-radius: 999px; padding: 0.3rem 0.75rem; font-weight: 700; }}
    .health-badge.ok {{ background: rgba(54, 180, 229, 0.16); color: var(--brand); }}
    .health-badge.bad {{ background: rgba(220, 90, 70, 0.16); color: #f0a598; }}
    .health-dot {{ width: 0.55rem; height: 0.55rem; border-radius: 50%; background: currentColor; }}
    .health-summary {{ color: var(--muted); margin: 0.85rem 0 1.1rem; }}
    .health-grid {{ margin: 0; }}
    .health-row {{ display: grid; grid-template-columns: 8rem 1fr; gap: 0.75rem; padding: 0.65rem 0; border-top: 1px solid var(--slate); }}
    .health-row dt {{ margin: 0; color: var(--muted); }}
    .health-row dd {{ margin: 0; font-family: var(--font-display); }}
    .health-foot {{ display: flex; justify-content: space-between; gap: 1rem; flex-wrap: wrap; margin-top: 1.1rem; color: var(--muted); font-size: 0.92rem; }}
    .health-foot a {{ color: var(--brand); }}
  </style>
</head>
<body class="page-app">
  <a class="skip-link" href="#health-main">Skip to health</a>
  <header class="site-header">
    <div class="header-inner">
      <a class="brand" href="/" aria-label="Hoodoo Alaska home">
        <img src="/assets/logo.png" alt="Hoodoo Alaska" width="741" height="628" class="brand-logo" />
      </a>
      <nav class="site-nav" aria-label="Primary">
        <ul class="nav-list">
          <li><a href="/">Home</a></li>
          <li><a href="/admin.html">Admin</a></li>
          <li><a href="/api/health" aria-current="page">Health</a></li>
        </ul>
      </nav>
    </div>
  </header>
  <main id="health-main" class="health-wrap">
    <article class="health-card">
      <p class="health-kicker">Hoodoo Alaska</p>
      <h1 class="health-title">Site health</h1>
      <p class="health-badge {tone}"><span class="health-dot" aria-hidden="true"></span>{label}</p>
      <p class="health-summary">{html.escape(summary)}</p>
      <dl class="health-grid">{body}</dl>
      <p class="health-foot"><span>Signed in as {who}</span><a href="/admin.html">Back to admin</a></p>
    </article>
  </main>
</body>
</html>
"""


def _denied_page() -> str:
    return """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Site health · Hoodoo Alaska</title>
  <link rel="stylesheet" href="/styles.css" />
</head>
<body class="page-app">
  <main class="health-wrap" style="max-width:640px;margin:6.5rem auto;padding:0 1.25rem;">
    <h1>Admin access required</h1>
    <p>Site health is visible to an administrator account. <a href="/">Return home</a></p>
  </main>
</body>
</html>
"""
