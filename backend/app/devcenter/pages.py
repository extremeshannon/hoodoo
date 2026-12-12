"""Dev Center pages: /forge/dev-center (Forge side) and /loft/dev-center (Loft side).

Admin accounts only. Everyone else (staff without admin, customers, jumpers, signed-out visitors) gets 404,
and the menu link is only drawn for admins. Every post is same-origin checked and redirects back (post/redirect/get).
The same templates (templates/forge/devcenter/) render inside each side's own shell and accent colour.
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from markupsafe import Markup, escape
from sqlalchemy.orm import Session

from app.forge.router import oauth2_scheme
from app.backends import BACKENDS
from app.database import get_db
from app.devcenter import store as st
from app.forge.north_actions import FLASH_KEY, _same_origin
from app.forge.north_ui import _env, render_page
from app.forge.router import _staff
from app.models import User

AK = ZoneInfo("America/Anchorage")
CSS = Path(__file__).resolve().parent / "devcenter.css"
DB = Annotated[Session, Depends(get_db)]
_URL = re.compile(r"(https?://[^\s<]+[^\s<.,;:!?)\]'\"])|(?<![\w/])(/(?:forge|loft|api)[^\s<]*[^\s<.,;:!?)\]'\"])")


def _text(v) -> Markup:
    """Plain text -> safe HTML with line breaks and clickable links."""
    if not v:
        return Markup("")
    out = []
    for line in str(v).splitlines():
        esc = str(escape(line))
        esc = _URL.sub(lambda m: f'<a href="{m.group(0)}" target="_blank" rel="noopener">{m.group(0)}</a>', esc)
        out.append(esc)
    return Markup("<br>".join(out))


def _when(dt) -> str:
    if not dt:
        return ""
    d = dt.astimezone(AK)
    now = datetime.now(AK)
    if d.date() == now.date():
        return d.strftime("Today %-I:%M %p")
    return d.strftime("%b %-d, %-I:%M %p")


_env.filters["dctext"] = _text
_env.filters["dcwhen"] = _when


def _admin(request: Request, db: Session, token: str | None) -> User:
    user = _staff(db, request, token, "mfg.view")
    if user.role != "admin":
        raise HTTPException(status_code=404, detail="Not found")
    return user


def admin_reader(request: Request, db: DB, token: Annotated[str | None, Depends(oauth2_scheme)]) -> User:
    return _admin(request, db, token)


def admin_actor(request: Request, db: DB, token: Annotated[str | None, Depends(oauth2_scheme)]) -> User:
    _same_origin(request)
    return _admin(request, db, token)


Reader = Annotated[User, Depends(admin_reader)]
Actor = Annotated[User, Depends(admin_actor)]


def _name(u: User) -> str:
    return (u.full_name or u.username or (u.email or "").split("@")[0]).strip()


def _render(side: str, request: Request, tpl: str, user: User, title: str, **ctx):
    ctx.update(DC_SIDE=side, DC_BASE=f"/{side}/dev-center", DC_B=BACKENDS.get(side, {}), STATUSES=st.STATUSES,
               TONE=st.TONE, HELP=st.HELP, DECISIONS=st.DECISIONS, title=title)
    if side == "loft":
        from app.loft.pages import render
        return render(request, f"devcenter_{tpl}", "devcenter", user, **ctx)
    return render_page(request, f"devcenter_{tpl}", active="devcenter", ctx=ctx, user=user)


def _back(request: Request, side: str, url: str, msg: str, kind: str = "ok") -> RedirectResponse:
    request.session[FLASH_KEY] = [kind, msg[:300]]
    base = f"/{side}/dev-center"
    return RedirectResponse(url if url.startswith(base) else base, status_code=303)


def make_router(side: str) -> APIRouter:
    base = f"/{side}/dev-center"
    r = APIRouter(prefix=base, include_in_schema=False)

    def _get(db: Session, item_id: int) -> dict:
        it = st.item(db, side, item_id)
        if not it:
            raise HTTPException(status_code=404)
        return it

    @r.get("/dc.css")
    def css():
        return FileResponse(CSS, media_type="text/css", headers={"Cache-Control": "public, max-age=300"})

    @r.get("")
    def index(request: Request, db: DB, user: Reader, s: str = "", q: str = ""):
        if not st.available(db):
            return _render(side, request, "list", user, "Dev Center", ROWS=[], ALL=[], C={}, F=s, Q=q, READY=False)
        rows = st.items(db, side)
        c = st.counts(rows)
        if s == "Removed":
            shown = [x for x in rows if x["status"] == "Removed"]
        elif s in st.STATUSES:
            shown = [x for x in rows if x["status"] == s]
        elif s == "all":
            shown = [x for x in rows if x["status"] != "Removed"]
        else:  # default: open work (hide Done)
            shown = [x for x in rows if x["status"] not in ("Removed", "Done")]
        if q.strip():
            ql = q.strip().lower()
            shown = [x for x in shown if ql in " ".join(str(x.get(f) or "") for f in ("ref", "title", "area", "summary", "next_text")).lower()]
        areas = sorted({x["area"] for x in rows if x["area"]})
        return _render(side, request, "list", user, "Dev Center", ROWS=shown, ALL=rows, C=c, F=s, Q=q, AREAS=areas, READY=True)

    @r.get("/{item_id:int}")
    def detail(request: Request, item_id: int, db: DB, user: Reader):
        it = _get(db, item_id)
        rows = st.items(db, side)
        return _render(side, request, "item", user, f"{it['ref']} · {it['title']}", IT=it, EV=st.events(db, item_id),
                       AREAS=sorted({x["area"] for x in rows if x["area"]}))

    @r.post("/new")
    def new(request: Request, db: DB, user: Actor, title: Annotated[str, Form()], area: Annotated[str, Form()] = "",
            summary: Annotated[str, Form()] = "", status: Annotated[str, Form()] = "Idea", priority: Annotated[int, Form()] = 2):
        if not title.strip():
            return _back(request, side, base, "Give the item a title.", "err")
        i = st.create(db, side, title=title, area=area, summary=summary, status=status, priority=priority if priority in (1, 2, 3) else 2,
                      user_id=user.id, user_name=_name(user))
        return _back(request, side, f"{base}/{i}", "Item added.")

    @r.post("/{item_id:int}/comment")
    def post_comment(request: Request, item_id: int, db: DB, user: Actor, body: Annotated[str, Form()] = "",
                     to_claude: Annotated[str, Form()] = ""):
        it = _get(db, item_id)
        if not body.strip():
            return _back(request, side, f"{base}/{item_id}", "Write a comment first.", "err")
        st.comment(db, it, body, user.id, _name(user), "Ready for Claude" if to_claude else None)
        return _back(request, side, f"{base}/{item_id}#log", "Comment saved" + (" and sent to Claude's queue." if to_claude else "."))

    @r.post("/{item_id:int}/status")
    def post_status(request: Request, item_id: int, db: DB, user: Actor, status: Annotated[str, Form()],
                    note: Annotated[str, Form()] = ""):
        it = _get(db, item_id)
        if status not in st.STATUSES:
            return _back(request, side, f"{base}/{item_id}", "Pick a status.", "err")
        kind = "removed" if status == "Removed" else ("restored" if it["status"] == "Removed" else "status")
        st.set_status(db, it, status, user.id, _name(user), note, kind)
        return _back(request, side, f"{base}/{item_id}", f"{it['ref']} is now {status}.")

    @r.post("/{item_id:int}/decide")
    def post_decide(request: Request, item_id: int, db: DB, user: Actor, decision: Annotated[str, Form()],
                    note: Annotated[str, Form()] = ""):
        it = _get(db, item_id)
        if decision not in st.DECISIONS:
            return _back(request, side, f"{base}/{item_id}", "Pick a decision.", "err")
        if decision == "Changes requested" and not note.strip():
            return _back(request, side, f"{base}/{item_id}", "Say what should change.", "err")
        moved = st.decide(db, it, decision, note, user.id, _name(user))
        return _back(request, side, f"{base}/{item_id}", f"{decision}." + (" Sent to Claude's queue." if moved else ""))

    @r.post("/{item_id:int}/edit")
    def post_edit(request: Request, item_id: int, db: DB, user: Actor, title: Annotated[str, Form()] = "",
                  area: Annotated[str, Form()] = "", summary: Annotated[str, Form()] = "", done_text: Annotated[str, Form()] = "",
                  next_text: Annotated[str, Form()] = "", links: Annotated[str, Form()] = "", priority: Annotated[int, Form()] = 2):
        it = _get(db, item_id)
        ch = st.edit(db, it, {"title": title, "area": area, "summary": summary, "done_text": done_text, "next_text": next_text,
                              "links": links, "priority": priority}, user.id, _name(user))
        return _back(request, side, f"{base}/{item_id}", "Saved." if ch else "Nothing changed.")

    return r


forge_router = make_router("forge")
loft_router = make_router("loft")
