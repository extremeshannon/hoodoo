"""Get Out Aviation staff pages: /goa (fleet), /goa/aircraft/{id} (records), squawks, work orders, components,
mechanics and compliance. Reading needs goa.view; each form post needs its own goa.* permission (see the
migration a0c7f1e2d3b4) and is same-origin checked. mfg.admin implies every goa permission.
"""
from __future__ import annotations

import csv
import io
from typing import Annotated, Callable

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, FileResponse, HTMLResponse, RedirectResponse, StreamingResponse
from sqlalchemy.orm import Session

from app.backends import BACKENDS
from app.database import get_db
from app.deps import oauth2_scheme
from app.forge.north_actions import FLASH_KEY, actor
from app.forge.north_ui import _env, icon
from app.forge.router import _staff
from app.goa import service as sv
from app.mfg.deps import permission_codes, user_can
from app.models import User

router = APIRouter(include_in_schema=False)
api_router = APIRouter(include_in_schema=False)
DB = Annotated[Session, Depends(get_db)]


def _reader(request: Request, db: DB, token: Annotated[str | None, Depends(oauth2_scheme)]) -> User:
    return _staff(db, request, token, "goa.view")


Reader = Annotated[User, Depends(_reader)]
Reporter = Annotated[User, Depends(actor("goa.report"))]
Grounder = Annotated[User, Depends(actor("goa.ground"))]
Maint = Annotated[User, Depends(actor("goa.maint"))]
Signer = Annotated[User, Depends(actor("goa.sign"))]
Admin = Annotated[User, Depends(actor("goa.admin"))]

NAV = [
    ("fleet", "Fleet", "house", "/goa"),
    ("squawks", "Squawks", "triangle-alert", "/goa/squawks"),
    ("work_orders", "Work Orders", "clipboard-list", "/goa/work-orders"),
    ("compliance", "Due & Compliance", "shield-check", "/goa/compliance"),
    ("components", "Engines, Props & Parts", "cog", "/goa/components"),
    ("mechanics", "Mechanics", "wrench", "/goa/mechanics"),
    ("invoices", "Lease Invoices", "file-text", "/goa/invoices"),
    ("inbox", "Website Inbox", "mail", "/goa/inbox"),
    ("qr", "QR & Stock", "qr-code", "/goa/qr"),
    ("help", "Help", "circle-help", "/goa/help"),
]
TABS = [("overview", "Overview"), ("logbook", "Logbooks"), ("squawks", "Squawks"), ("ads", "ADs & SBs"), ("inspections", "Inspections"),
        ("work_orders", "Work Orders"), ("components", "Engines & Components"), ("stc", "STC / 337"), ("documents", "Documents"), ("history", "History")]


def uname(user: User) -> str:
    return user.full_name or user.username or user.email.split("@")[0]


def can(db: Session, user: User) -> dict:
    codes = permission_codes(db, user.id)
    out = {k: user_can(codes, f"goa.{k}") for k in ("view", "report", "ground", "maint", "sign", "admin")}
    out["qr"] = user_can(codes, "mfg.view")  # QR & Stock is a Forge-wide page
    out["inbox"] = out["sign"]  # website requests: chief pilots and admins
    return out


def render(request: Request, db: Session, tpl: str, active: str, user: User, title: str, **ctx) -> HTMLResponse:
    flash = None
    try:
        flash = request.session.pop(FLASH_KEY, None)
    except AssertionError:
        pass
    name = uname(user)
    from app.goa.site import inbox_new
    perms = can(db, user)
    goa_only = bool(request.session.get("goa_only"))
    body = _env.get_template(f"goa/{tpl}.html").render(
        request=request, icon=icon, B=BACKENDS["goa"], NAV=NAV, active=active, title=title, sv=sv, CAN=perms, GOA_ONLY=goa_only,
        INBOX_NEW=inbox_new(db) if perms["inbox"] else 0,
        U={"name": name, "initials": sv.initials(name), "role": _role_label(db, user, goa_only)}, FLASH=flash, today=sv.today(), **ctx)
    return HTMLResponse(body, headers={"Cache-Control": "no-store"})


def _role_label(db: Session, user: User, goa_only: bool) -> str:
    if not goa_only:
        return user.role.title()
    from sqlalchemy import text as _t
    r = db.execute(_t("SELECT goa_role FROM goa.staff_links WHERE user_id = :u"), {"u": user.id}).scalar()
    return {"goa_admin": "GOA Admin", "goa_chief_pilot": "Chief Pilot"}.get(r or "", "Staff")


def back(request: Request, url: str, msg: str, kind: str = "ok") -> RedirectResponse:
    request.session[FLASH_KEY] = [kind, msg[:300]]
    return RedirectResponse(url if url.startswith("/goa") and not url.startswith("//") else "/goa", status_code=303)


def _ready(db: Session) -> None:
    if not sv.available(db):
        raise HTTPException(status_code=503, detail="Get Out Aviation records haven't been set up in this database")


async def run(request: Request, db: Session, url: str, fn: Callable, ok: str | Callable) -> RedirectResponse:
    """Run a change in one transaction; a GoaError (or a locked-entry refusal) becomes a red message on the same page."""
    try:
        res = fn()
        if hasattr(res, "__await__"):
            res = await res
        db.commit()
    except sv.GoaError as e:
        db.rollback()
        return back(request, url, str(e), "err")
    except Exception as e:  # noqa: BLE001 - a database refusal (e.g. the logbook lock) is shown, not a 500
        db.rollback()
        msg = str(getattr(e, "orig", e)).split("\n")[0]
        if "locked" not in msg and "append-only" not in msg:
            raise
        return back(request, url, msg, "err")
    return back(request, ok(res) if callable(ok) else ok, "Saved")


def _ac(db: Session, aid: int) -> dict:
    _ready(db)
    a = sv.aircraft(db, aid)
    if not a:
        raise HTTPException(status_code=404)
    return a


async def _form(request: Request):
    return await request.form()


def _files(form) -> list:
    return [f for f in form.getlist("files") if getattr(f, "filename", "")]


# ------------------------------------------------------------------ fleet
@router.get("/goa")
def fleet_home(request: Request, db: DB, user: Reader):
    _ready(db)
    return render(request, db, "fleet", "fleet", user, "Fleet", fleet=sv.fleet(db), counts=sv.counts(db), due=sv.due_items(db)[:12],
                  squawks=sv.squawks(db, status="open", limit=10))


@router.get("/goa/aircraft/new")
def aircraft_new(request: Request, db: DB, user: Reader):
    _ready(db)
    return render(request, db, "aircraft_form", "fleet", user, "Add Aircraft", a={"specs": {}, "status": "active"})


@router.post("/goa/aircraft/new")
async def aircraft_new_post(request: Request, db: DB, user: Admin):
    form = await _form(request)
    return await run(request, db, "/goa/aircraft/new", lambda: sv.save_aircraft(db, None, form, uname(user)), lambda aid: f"/goa/aircraft/{aid}")


@router.get("/goa/aircraft/{aid:int}")
def aircraft_page(request: Request, aid: int, db: DB, user: Reader, tab: str = "overview", book: str = "", q: str = "", edit: int = 0, show: str = "open"):
    a = _ac(db, aid)
    if tab not in dict(TABS):
        tab = "overview"
    ctx: dict = {"a": a, "tab": tab, "TABS": TABS, "mechanics": sv.mechanics(db)}
    if edit:
        return render(request, db, "aircraft_form", "fleet", user, f"Edit {a['tail_number']}", **ctx)
    if tab == "overview":
        ctx.update(squawks=sv.squawks(db, aid, "open"), due=[d for d in sv.due_items(db) if d["aircraft_id"] == aid][:10],
                   wos=sv.work_orders(db, aid, "open"), recent=sv.logbook(db, aid, limit=6), groundings=sv.groundings(db, aid)[:5])
    elif tab == "logbook":
        ctx.update(entries=sv.logbook(db, aid, book, q), book=book, q=q)
    elif tab == "squawks":
        ctx.update(squawks=sv.squawks(db, aid, "" if show == "all" else "open"), show=show)
    elif tab == "ads":
        ctx.update(ads=sv.ads(db, aid))
    elif tab == "inspections":
        ctx.update(inspections=sv.inspections(db, aid))
    elif tab == "work_orders":
        ctx.update(wos=sv.work_orders(db, aid, "" if show == "all" else "open"), show=show, squawks=sv.squawks(db, aid, "open"))
    elif tab == "components":
        ctx.update(components=sv.components(db, aid))
    elif tab == "stc":
        ctx.update(stcs=sv.stcs(db, aid))
    elif tab == "documents":
        ctx.update(docs=sv.documents(db, aid))
    elif tab == "history":
        ctx.update(hist=sv.history(db, aid, 200), groundings=sv.groundings(db, aid))
    return render(request, db, "aircraft", "fleet", user, a["tail_number"], **ctx)


@router.post("/goa/aircraft/{aid:int}/edit")
async def aircraft_edit(request: Request, aid: int, db: DB, user: Admin):
    _ac(db, aid)
    form = await _form(request)
    return await run(request, db, f"/goa/aircraft/{aid}?edit=1", lambda: sv.save_aircraft(db, aid, form, uname(user)), f"/goa/aircraft/{aid}")


@router.post("/goa/aircraft/{aid:int}/hours")
async def aircraft_hours(request: Request, aid: int, db: DB, user: Maint):
    _ac(db, aid)
    f = await _form(request)
    return await run(request, db, f"/goa/aircraft/{aid}", lambda: sv.set_hours(db, aid, sv.num(f.get("hobbs"), "Hobbs"), sv.num(f.get("tach"), "Tach"),
                                                                              sv.day(f.get("as_of")), uname(user)), f"/goa/aircraft/{aid}")


@router.post("/goa/aircraft/{aid:int}/jump")
async def aircraft_jump(request: Request, aid: int, db: DB, user: Admin):
    _ac(db, aid)
    f = await _form(request)
    return await run(request, db, f"/goa/aircraft/{aid}", lambda: sv.set_jump_plane(db, aid, sv.flag(f.get("on")), uname(user)), f"/goa/aircraft/{aid}")


@router.post("/goa/aircraft/{aid:int}/photo")
async def aircraft_photo(request: Request, aid: int, db: DB, user: Maint):
    a = _ac(db, aid)
    f = await _form(request)

    async def go():
        up = await sv.store_upload(f.get("photo"), f"aircraft/{sv._safe(a['tail_number'])}/photos", sv.PHOTO_EXT)
        if not up:
            raise sv.GoaError("Choose a photo")
        sv.set_photo(db, aid, up["rel"], uname(user))
    return await run(request, db, f"/goa/aircraft/{aid}", go, f"/goa/aircraft/{aid}")


def _photo(db: Session, aid: int, jump_only: bool):
    a = sv.aircraft(db, aid) if sv.available(db) else None
    if not a or (jump_only and not a["jump_plane"]):
        raise HTTPException(status_code=404)
    p = sv.file_path(a["specs"].get("photo_path") or "")
    if not p:
        raise HTTPException(status_code=404)
    return FileResponse(p, headers={"Cache-Control": "public, max-age=3600"})


@router.get("/goa/aircraft/{aid:int}/photo")
def aircraft_photo_get(aid: int, db: DB, user: Reader):
    return _photo(db, aid, False)


@api_router.get("/api/goa/aircraft/{aid:int}/photo")
def aircraft_photo_public(aid: int, db: DB):
    """Jump-plane photos for SkyForge pages (the photo only, nothing else)."""
    return _photo(db, aid, True)


@router.get("/goa/files/{rel:path}")
def goa_file(rel: str, db: DB, user: Reader):
    p = sv.file_path(rel)
    if not p:
        raise HTTPException(status_code=404)
    return FileResponse(p, headers={"Cache-Control": "private, max-age=600"})


# ------------------------------------------------------------------ logbooks
@router.get("/goa/aircraft/{aid:int}/logbook/new")
def logbook_new(request: Request, aid: int, db: DB, user: Reader, amends: int = 0, book: str = "airframe"):
    a = _ac(db, aid)
    am = sv.entry(db, amends) if amends else None
    return render(request, db, "logbook_new", "fleet", user, f"{a['tail_number']} · New Logbook Entry", a=a, mechanics=sv.mechanics(db),
                  am=am, book=(am or {}).get("book_type") or book)


@router.post("/goa/aircraft/{aid:int}/logbook/new")
async def logbook_new_post(request: Request, aid: int, db: DB, user: Signer):
    _ac(db, aid)
    f = await _form(request)
    return await run(request, db, f"/goa/aircraft/{aid}/logbook/new", lambda: sv.add_entry(db, aid, f, _files(f), uname(user)), lambda eid: f"/goa/logbook/{eid}")


@router.get("/goa/logbook/{eid:int}")
def logbook_entry(request: Request, eid: int, db: DB, user: Reader):
    _ready(db)
    e = sv.entry(db, eid)
    if not e:
        raise HTTPException(status_code=404)
    a = sv.aircraft(db, e["aircraft_id"])
    am = sv.entry(db, e["amends_entry_id"]) if e["amends_entry_id"] else None
    return render(request, db, "entry", "fleet", user, f"{a['tail_number']} · {sv.label(sv.BOOKS, e['book_type'])} Logbook", a=a, e=e, am=am)


@router.post("/goa/logbook/{eid:int}/files")
async def logbook_files(request: Request, eid: int, db: DB, user: Signer):
    e = sv.entry(db, eid)
    if not e:
        raise HTTPException(status_code=404)
    f = await _form(request)

    async def go():
        n = await sv.attach_entry_files(db, sv.aircraft(db, e["aircraft_id"]), eid, e["book_type"], _files(f))
        if not n:
            raise sv.GoaError("Choose the scans to add")
        sv.audit(db, e["aircraft_id"], "logbook", eid, "scans added", f"{n} file(s)", uname(user))
    return await run(request, db, f"/goa/logbook/{eid}", go, f"/goa/logbook/{eid}")


@router.post("/goa/logbook/{eid:int}/visibility")
async def logbook_visibility(request: Request, eid: int, db: DB, user: Maint):
    f = await _form(request)
    return await run(request, db, f"/goa/logbook/{eid}", lambda: sv.set_entry_visibility(db, eid, sv.flag(f.get("on")), uname(user)), f"/goa/logbook/{eid}")


# ------------------------------------------------------------------ squawks, grounding
@router.get("/goa/squawks")
def squawks_page(request: Request, db: DB, user: Reader, show: str = "open"):
    _ready(db)
    st = "" if show == "all" else show if show in dict(sv.SQ_STATUSES) else "open"
    return render(request, db, "squawks", "squawks", user, "Squawks", squawks=sv.squawks(db, None, st), show=show, fleet=sv.fleet(db))


@router.post("/goa/aircraft/{aid:int}/squawks")
async def squawk_add(request: Request, aid: int, db: DB, user: Reporter):
    _ac(db, aid)
    f = await _form(request)
    nxt = f.get("next") or f"/goa/aircraft/{aid}?tab=squawks"
    return await run(request, db, nxt, lambda: sv.add_squawk(db, aid, f, uname(user)), nxt)


@router.post("/goa/squawks/{sid:int}")
async def squawk_update(request: Request, sid: int, db: DB, user: Maint):
    q = sv.squawk(db, sid)
    if not q:
        raise HTTPException(status_code=404)
    f = await _form(request)
    nxt = f.get("next") or f"/goa/aircraft/{q['aircraft_id']}?tab=squawks"
    return await run(request, db, nxt, lambda: sv.update_squawk(db, sid, f, uname(user)), nxt)


@router.post("/goa/aircraft/{aid:int}/ground")
async def ground(request: Request, aid: int, db: DB, user: Grounder):
    _ac(db, aid)
    f = await _form(request)
    return await run(request, db, f"/goa/aircraft/{aid}", lambda: sv.ground(db, aid, f, uname(user)), f"/goa/aircraft/{aid}")


@router.post("/goa/aircraft/{aid:int}/rts")
async def rts(request: Request, aid: int, db: DB, user: Signer):
    _ac(db, aid)
    f = await _form(request)
    return await run(request, db, f"/goa/aircraft/{aid}", lambda: sv.return_to_service(db, aid, f, _files(f), uname(user)), f"/goa/aircraft/{aid}")


# ------------------------------------------------------------------ ADs, inspections, STC, documents
@router.post("/goa/aircraft/{aid:int}/ads")
async def ad_save(request: Request, aid: int, db: DB, user: Maint):
    _ac(db, aid)
    f = await _form(request)
    u = f"/goa/aircraft/{aid}?tab=ads"
    return await run(request, db, u, lambda: sv.save_ad(db, aid, sv.integer(f.get("ad_id")), f, uname(user)), u)


@router.post("/goa/aircraft/{aid:int}/ads/{adid:int}/comply")
async def ad_comply(request: Request, aid: int, adid: int, db: DB, user: Signer):
    _ac(db, aid)
    f = await _form(request)
    u = f"/goa/aircraft/{aid}?tab=ads"
    return await run(request, db, u, lambda: sv.comply_ad(db, aid, adid, f, _files(f), uname(user)), u)


@router.post("/goa/aircraft/{aid:int}/inspections")
async def insp_save(request: Request, aid: int, db: DB, user: Maint):
    _ac(db, aid)
    f = await _form(request)
    u = f"/goa/aircraft/{aid}?tab=inspections"
    if f.get("standard"):
        return await run(request, db, u, lambda: sv.add_standard_inspections(db, aid, uname(user)), u)
    return await run(request, db, u, lambda: sv.save_inspection(db, aid, sv.integer(f.get("inspection_id")), f, uname(user)), u)


@router.post("/goa/aircraft/{aid:int}/inspections/{iid:int}/sign")
async def insp_sign(request: Request, aid: int, iid: int, db: DB, user: Signer):
    _ac(db, aid)
    f = await _form(request)
    u = f"/goa/aircraft/{aid}?tab=inspections"
    return await run(request, db, u, lambda: sv.sign_inspection(db, aid, iid, f, _files(f), uname(user)), u)


@router.post("/goa/aircraft/{aid:int}/stc")
async def stc_add(request: Request, aid: int, db: DB, user: Maint):
    _ac(db, aid)
    f = await _form(request)
    u = f"/goa/aircraft/{aid}?tab=stc"
    return await run(request, db, u, lambda: sv.add_stc(db, aid, f, _files(f), uname(user)), u)


@router.post("/goa/aircraft/{aid:int}/documents")
async def doc_add(request: Request, aid: int, db: DB, user: Maint):
    _ac(db, aid)
    f = await _form(request)
    u = f"/goa/aircraft/{aid}?tab=documents"
    return await run(request, db, u, lambda: sv.add_document(db, aid, f, f.get("file"), uname(user)), u)


# ------------------------------------------------------------------ work orders
@router.get("/goa/work-orders")
def wos_page(request: Request, db: DB, user: Reader, show: str = "open"):
    _ready(db)
    return render(request, db, "work_orders", "work_orders", user, "Work Orders", wos=sv.work_orders(db, None, "" if show == "all" else "open"),
                  show=show, fleet=sv.fleet(db), mechanics=sv.mechanics(db))


@router.post("/goa/aircraft/{aid:int}/work-orders")
async def wo_new(request: Request, aid: int, db: DB, user: Maint):
    _ac(db, aid)
    f = await _form(request)
    u = f.get("next") or f"/goa/aircraft/{aid}?tab=work_orders"
    return await run(request, db, u, lambda: sv.save_work_order(db, aid, None, f, uname(user)), lambda wid: f"/goa/work-orders/{wid}")


@router.get("/goa/work-orders/{wid:int}")
def wo_page(request: Request, wid: int, db: DB, user: Reader, edit: int = 0):
    _ready(db)
    w = sv.work_order(db, wid)
    if not w:
        raise HTTPException(status_code=404)
    a = sv.aircraft(db, w["aircraft_id"])
    return render(request, db, "work_order", "work_orders", user, sv.wo_no(wid), w=w, a=a, edit=edit, mechanics=sv.mechanics(db),
                  squawks=sv.squawks(db, a["id"], "open"), inspections=sv.inspections(db, a["id"]), ads=sv.ads(db, a["id"]))


def _wo(db: Session, wid: int) -> dict:
    w = sv.work_order(db, wid)
    if not w:
        raise HTTPException(status_code=404)
    return w


@router.post("/goa/work-orders/{wid:int}")
async def wo_edit(request: Request, wid: int, db: DB, user: Maint):
    w = _wo(db, wid)
    f = await _form(request)
    return await run(request, db, f"/goa/work-orders/{wid}?edit=1", lambda: sv.save_work_order(db, w["aircraft_id"], wid, f, uname(user)), f"/goa/work-orders/{wid}")


@router.post("/goa/work-orders/{wid:int}/parts")
async def wo_part(request: Request, wid: int, db: DB, user: Maint):
    _wo(db, wid)
    f = await _form(request)
    return await run(request, db, f"/goa/work-orders/{wid}", lambda: sv.add_wo_part(db, wid, f, uname(user)), f"/goa/work-orders/{wid}")


@router.post("/goa/wo-parts/{pid:int}")
async def wo_part_status(request: Request, pid: int, db: DB, user: Maint):
    f = await _form(request)
    return await run(request, db, "/goa/work-orders", lambda: sv.set_wo_part(db, pid, f.get("status") or "", uname(user)), lambda wid: f"/goa/work-orders/{wid}")


@router.post("/goa/work-orders/{wid:int}/labor")
async def wo_labor(request: Request, wid: int, db: DB, user: Maint):
    _wo(db, wid)
    f = await _form(request)
    return await run(request, db, f"/goa/work-orders/{wid}", lambda: sv.add_wo_labor(db, wid, f, uname(user)), f"/goa/work-orders/{wid}")


@router.post("/goa/work-orders/{wid:int}/complete")
async def wo_complete(request: Request, wid: int, db: DB, user: Signer):
    _wo(db, wid)
    f = await _form(request)
    return await run(request, db, f"/goa/work-orders/{wid}", lambda: sv.complete_work_order(db, wid, f, _files(f), uname(user)), f"/goa/work-orders/{wid}")


@router.post("/goa/work-orders/{wid:int}/cancel")
async def wo_cancel(request: Request, wid: int, db: DB, user: Maint):
    _wo(db, wid)
    return await run(request, db, f"/goa/work-orders/{wid}", lambda: sv.cancel_work_order(db, wid, uname(user)), f"/goa/work-orders/{wid}")


# ------------------------------------------------------------------ components, mechanics, compliance
@router.get("/goa/components")
def comps_page(request: Request, db: DB, user: Reader):
    _ready(db)
    return render(request, db, "components", "components", user, "Engines, Props & Components", comps=sv.components(db), fleet=sv.fleet(db))


@router.post("/goa/components")
async def comp_new(request: Request, db: DB, user: Maint):
    f = await _form(request)
    return await run(request, db, "/goa/components", lambda: sv.save_component(db, None, f, uname(user)), lambda cid: f"/goa/components/{cid}")


@router.get("/goa/components/{cid:int}")
def comp_page(request: Request, cid: int, db: DB, user: Reader, edit: int = 0):
    _ready(db)
    c = sv.component(db, cid)
    if not c:
        raise HTTPException(status_code=404)
    return render(request, db, "component", "components", user, c["name"], c=c, edit=edit, fleet=sv.fleet(db))


@router.post("/goa/components/{cid:int}")
async def comp_edit(request: Request, cid: int, db: DB, user: Maint):
    f = await _form(request)
    return await run(request, db, f"/goa/components/{cid}?edit=1", lambda: sv.save_component(db, cid, f, uname(user)), f"/goa/components/{cid}")


@router.post("/goa/components/{cid:int}/events")
async def comp_event(request: Request, cid: int, db: DB, user: Maint):
    f = await _form(request)
    return await run(request, db, f"/goa/components/{cid}", lambda: sv.component_event(db, cid, f, uname(user)), f"/goa/components/{cid}")


@router.get("/goa/mechanics")
def mech_page(request: Request, db: DB, user: Reader, edit: int = 0):
    _ready(db)
    return render(request, db, "mechanics", "mechanics", user, "Mechanics", mechs=sv.mechanics(db, False), edit=edit)


@router.post("/goa/mechanics")
async def mech_save(request: Request, db: DB, user: Admin):
    f = await _form(request)
    return await run(request, db, "/goa/mechanics", lambda: sv.save_mechanic(db, sv.integer(f.get("id")), f, uname(user)), "/goa/mechanics")


@router.get("/goa/compliance")
def compliance(request: Request, db: DB, user: Reader, tail: str = ""):
    _ready(db)
    items = sv.due_items(db)
    if tail:
        items = [d for d in items if d["tail"] == tail]
    return render(request, db, "compliance", "compliance", user, "Due & Compliance", items=items, tail=tail, fleet=sv.fleet(db))


# ------------------------------------------------------------------ CSV exports
def _csv(name: str, header: list, rows: list) -> StreamingResponse:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows(rows)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{name}-{sv.today()}.csv"'})


@router.get("/goa/aircraft/{aid:int}/logbook.csv")
def logbook_csv(aid: int, db: DB, user: Reader, book: str = ""):
    a = _ac(db, aid)
    rows = sv.logbook(db, aid, book, limit=100000)
    return _csv(f"{a['tail_number']}-logbook", ["Date", "Book", "Type", "Hobbs", "Tach", "Mechanic", "Certificate", "Description", "Scans", "Entered by"],
                [[e["entry_date"], sv.label(sv.BOOKS, e["book_type"]), e["entry_type"] or "", e["hobbs_time"] or "", e["tach_time"] or "",
                  e["mechanic_name"] or "", e["mechanic_rating"] or "", e["description"], e["files"], e["created_by_name"] or ""] for e in rows])


@router.get("/goa/compliance.csv")
def compliance_csv(db: DB, user: Reader):
    _ready(db)
    return _csv("goa-due-list", ["Aircraft", "Type", "Item", "Status", "Due date", "Due hours", "Hours left"],
                [[d["tail"], d["kind"], d["name"], sv.DUE_LABEL[d["state"]], d["due_date"] or "", d["due_hours"] or "",
                  "" if d["hours_left"] is None else f"{d['hours_left']:.1f}"] for d in sv.due_items(db)])


@router.get("/goa/squawks.csv")
def squawks_csv(db: DB, user: Reader):
    _ready(db)
    return _csv("goa-squawks", ["Number", "Aircraft", "Date", "Title", "Priority", "Status", "System", "Reported by", "Via", "Resolution", "Closed"],
                [[sv.sq_no(q["id"]), q["tail_number"], q["squawk_date"], q["title"], q["priority"], q["status"], q["system"] or "",
                  q["reporter_name"] or "", q["reported_via"], q["resolution"] or "", q["closed_date"] or ""] for q in sv.squawks(db, None, "", 100000)])


# ------------------------------------------------------------------ Website Inbox (getoutaviation.com booking form)
def _inbox_reader(request: Request, db: DB, token: Annotated[str | None, Depends(oauth2_scheme)]) -> User:
    return _staff(db, request, token, "goa.sign")


InboxReader = Annotated[User, Depends(_inbox_reader)]


@router.get("/api/goa/staff/aircraft")
def staff_aircraft_api(user: Reader, db: DB):
    """Aircraft specs for the getoutaviation.com home page, only for signed-in GOA staff (goa.view)."""
    from app.goa.site import staff_aircraft
    return JSONResponse({"aircraft": staff_aircraft(db)}, headers={"Cache-Control": "private, no-store", "Vary": "Cookie"})


@router.get("/goa/inbox", response_class=HTMLResponse)
def inbox(request: Request, db: DB, user: InboxReader, show: str = ""):
    from app.goa import site
    spam = show == "spam"
    return render(request, db, "inbox", "inbox", user, "Website Inbox", rows=site.inbox_rows(db, spam), spam=spam,
                  n_spam=int(db.execute(__import__("sqlalchemy").text("SELECT COUNT(*) FROM goa.web_requests WHERE spam_reason IS NOT NULL")).scalar() or 0))


@router.post("/goa/inbox/{rid:int}")
async def inbox_update(request: Request, rid: int, db: DB, user: Signer):
    from sqlalchemy import text as _t
    f = await request.form()
    act = str(f.get("do") or "")
    if act in ("new", "replied", "booked", "closed"):
        db.execute(_t("UPDATE goa.web_requests SET status = :s, read_at = COALESCE(read_at, now()), handled_by_name = :n WHERE id = :i"),
                   {"s": act, "n": uname(user), "i": rid})
        msg = "Marked " + {"new": "new", "replied": "replied", "booked": "booked", "closed": "closed"}[act]
    elif act == "spam":
        db.execute(_t("UPDATE goa.web_requests SET spam_reason = 'Marked as spam by ' || :n WHERE id = :i"), {"n": uname(user), "i": rid})
        msg = "Moved to Spam"
    elif act == "not_spam":
        db.execute(_t("UPDATE goa.web_requests SET spam_reason = NULL WHERE id = :i"), {"i": rid})
        msg = "Moved back to the inbox"
    else:
        raise HTTPException(status_code=400)
    db.commit()
    return back(request, "/goa/inbox" + ("?show=spam" if act == "not_spam" else ""), msg)


# ------------------------------------------------------------------ lease invoices (to the dropzone)
from app.goa import leases as lv  # noqa: E402


def _inv_admin(db: Session, user: User) -> None:
    if not can(db, user)["admin"] or not lv.available(db):
        raise HTTPException(status_code=404)


@router.get("/goa/invoices")
def invoices_page(request: Request, db: DB, user: Reader, show: str = "open"):
    _inv_admin(db, user)
    return render(request, db, "invoices", "invoices", user, "Lease Invoices", rows=lv.invoices(db, show), show=show,
                  tot=lv.totals(db), ST=lv.STATUS)


@router.get("/goa/invoices/{iid:int}")
def invoice_page(request: Request, iid: int, db: DB, user: Reader, print: int = 0):
    _inv_admin(db, user)
    inv = lv.invoice(db, iid)
    if not inv:
        raise HTTPException(status_code=404)
    return render(request, db, "invoice", "invoices", user, f"Invoice {inv['number']}", inv=inv, ST=lv.STATUS, printing=bool(print))


@router.post("/goa/invoices/{iid:int}/issue")
async def invoice_issue(request: Request, iid: int, db: DB, user: Admin):
    f = await _form(request)
    return await run(request, db, f"/goa/invoices/{iid}", lambda: lv.issue(db, iid, f, uname(user)), f"/goa/invoices/{iid}")


@router.post("/goa/invoices/{iid:int}/payment")
async def invoice_payment(request: Request, iid: int, db: DB, user: Admin):
    f = await _form(request)
    return await run(request, db, f"/goa/invoices/{iid}", lambda: lv.record_payment(db, iid, f, uname(user)), f"/goa/invoices/{iid}")


@router.post("/goa/invoices/{iid:int}/void")
async def invoice_void(request: Request, iid: int, db: DB, user: Admin):
    return await run(request, db, f"/goa/invoices/{iid}", lambda: lv.void(db, iid, uname(user)), f"/goa/invoices/{iid}")


@router.post("/goa/invoices/{iid:int}/reopen")
async def invoice_reopen(request: Request, iid: int, db: DB, user: Admin):
    return await run(request, db, f"/goa/invoices/{iid}", lambda: lv.reopen(db, iid, uname(user)), f"/goa/invoices/{iid}")
