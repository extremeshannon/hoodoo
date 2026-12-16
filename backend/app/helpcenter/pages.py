"""Help Center pages: /forge/help, /loft/help, /goa/help.

Each side shows only its own help, inside its own shell, to the same people who can open that side
(Forge and Loft: staff with mfg.view; GOA: anyone GOA lets in). ?from=<page path> jumps to the help
section for that page (the "?" button in each side's top bar uses it). ?q= searches the side's help.
"""
from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.backends import BACKENDS
from app.database import get_db
from app.forge.router import reader
from app.helpcenter import search, section, section_for_path, sections
from app.models import User

CSS = Path(__file__).resolve().parent / "help.css"
DB = Annotated[Session, Depends(get_db)]


def _render(side: str, request: Request, db: Session, user: User, title: str, **ctx):
    ctx.update(H_SIDE=side, H_BASE=f"/{side}/help", H_B=BACKENDS.get(side, {}), H_SECTIONS=sections(side))
    if side == "goa":
        from app.goa.pages import render
        return render(request, db, "help", "help", user, title, **ctx)
    ctx["title"] = title
    if side == "loft":
        from app.loft.pages import render
        return render(request, "help", "help", user, **ctx)
    from app.forge.north_ui import render_page
    return render_page(request, "help", active="help", ctx=ctx, user=user)


def make_router(side: str) -> APIRouter:
    base = f"/{side}/help"
    r = APIRouter(prefix=base, include_in_schema=False)
    if side == "goa":
        from app.goa.pages import _reader as dep  # GOA's own sign-in rules
    else:
        dep = reader

    @r.get("/help.css")
    def css():
        return FileResponse(CSS, media_type="text/css", headers={"Cache-Control": "public, max-age=300"})

    @r.get("")
    def home(request: Request, db: DB, q: str = "", frm: str = Query("", alias="from"), user: User = Depends(dep)):
        if frm:
            key = section_for_path(side, frm.split("?")[0])
            if key:
                return RedirectResponse(f"{base}/{key}", status_code=303)
        hits = search(side, q) if q.strip() else None
        return _render(side, request, db, user, "Help", Q=q, HITS=hits, SEC=None)

    @r.get("/{key}")
    def show(request: Request, key: str, db: DB, user: User = Depends(dep)):
        s = section(side, key)
        if not s:
            raise HTTPException(status_code=404)
        return _render(side, request, db, user, f"Help · {s['title']}", Q="", HITS=None, SEC=s)

    return r


forge_help_router = make_router("forge")
loft_help_router = make_router("loft")
goa_help_router = make_router("goa")
