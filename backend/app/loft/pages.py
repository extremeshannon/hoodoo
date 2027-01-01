"""Parachute Loft division of Hoodoo Forge (Here's Hopin It Opens LLC): staff pages and form posts.

Pages are plain server-rendered HTML in the loft's own branded shell (templates/loft). Reading needs the
Forge view permission (mfg.view); every form post needs mfg.admin and is same-origin checked (post/redirect/get).
"""
from __future__ import annotations

import csv
import io
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, StreamingResponse
from pathlib import Path
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db
from app.forge.north_actions import FLASH_KEY, actor
from app.forge.north_ui import _env, icon
from app.forge.router import reader
from app.loft import line_sets as ls
from app.loft import billing as bl
from app.loft import service as sv
from app.loft import store
from app.models import User

router = APIRouter(prefix="/loft", include_in_schema=False)

# The loft used to live at /forge/loft. Old links and bookmarks land on the same page at /loft
# (308 keeps POSTs working).
legacy_router = APIRouter(include_in_schema=False)


@legacy_router.api_route("/forge/loft", methods=["GET", "HEAD", "POST"])
@legacy_router.api_route("/forge/loft/{rest:path}", methods=["GET", "HEAD", "POST"])
def loft_moved(request: Request, rest: str = ""):
    url = "/loft" + ("/" + rest if rest else "")
    if request.url.query:
        url += "?" + request.url.query
    return RedirectResponse(url, status_code=308)
editor = actor("mfg.admin")

NAV = [
    ("dashboard", "Loft Dashboard", "house", "/loft"),
    ("work_orders", "Work Orders", "clipboard-list", "/loft/work-orders"),
    ("financials", "Invoices & Financials", "dollar-sign", "/loft/financials"),
    ("catalog", "Parts & Services", "tag", "/loft/catalog"),
    ("repacks", "Reserve Repacks", "calendar", "/loft/repacks"),
    ("customers", "Customers & Equipment", "users", "/loft/customers"),
    ("logbook", "Rigging Logbook", "book-open", "/loft/logbook"),
    ("line_sets", "Line Sets", "layers", "/loft/line-sets"),
    ("riggers", "Riggers & Certs", "badge-check", "/loft/riggers"),
    ("qr", "QR & Stock", "qr-code", "/loft/qr"),
    ("website", "Website Inbox", "globe", "/loft/website"),
    ("emails", "Customer Emails", "mail", "/loft/emails"),
    ("compliance", "AD/SB & Service Life", "shield-check", "/loft/compliance"),
    ("mdc", "Maintenance Dev Center", "clipboard-pen", "/loft/mdc"),
    ("help", "Help", "circle-help", "/loft/help"),
    ("devcenter", "Dev Center", "list-checks", "/loft/dev-center"),  # admin only (see render)
]


def _user(user: User) -> dict:
    name = user.full_name or user.username or user.email.split("@")[0]
    return {"name": name, "initials": sv.initials(name), "role": user.role.title()}


def render(request: Request, tpl: str, active: str, user: User, **ctx) -> HTMLResponse:
    flash = None
    try:
        flash = request.session.pop(FLASH_KEY, None)
    except AssertionError:
        pass
    body = _env.get_template(f"loft/{tpl}.html").render(
        request=request, icon=icon, ak=lambda dt: dt.astimezone(sv.AK) if dt else None,
        NAV=[n for n in NAV if n[0] != "devcenter" or user.role == "admin"], active=active, U=_user(user), FLASH=flash, today=sv.today(), **ctx)
    return HTMLResponse(body, headers={"Cache-Control": "no-store"})


def back(request: Request, url: str, msg: str, kind: str = "ok") -> RedirectResponse:
    request.session[FLASH_KEY] = [kind, msg[:300]]
    return RedirectResponse(url if url.startswith("/loft") else "/loft", status_code=303)


def _ready(db: Session) -> None:
    if not sv.available(db):
        raise HTTPException(status_code=503, detail="The loft records haven't been set up in this database")


def _int(v) -> int | None:
    try:
        return int(v) if str(v or "").strip() else None
    except ValueError:
        return None


def _date(v) -> date | None:
    try:
        return date.fromisoformat(v) if v else None
    except ValueError:
        raise ValueError(f"'{v}' isn't a date")


def _csv(name: str, header: list, rows: list) -> StreamingResponse:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows(rows)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{name}-{sv.today()}.csv"'})


Reader = Annotated[User, Depends(reader)]
Editor = Annotated[User, Depends(editor)]
DB = Annotated[Session, Depends(get_db)]


STATIC = Path(__file__).resolve().parents[1] / "static" / "forge" / "loft"


@router.get("/static/{name}")
def loft_static(name: str):
    target = (STATIC / name).resolve()
    if target.parent != STATIC.resolve() or not target.is_file():
        raise HTTPException(status_code=404)
    return FileResponse(target, headers={"Cache-Control": "public, max-age=86400"})


# ------------------------------------------------------------------ dashboard
@router.get("")
def loft_dashboard(request: Request, db: DB, user: Reader):
    _ready(db)
    return render(request, "dashboard", "dashboard", user, title="Parachute Loft Dashboard", d=sv.dashboard(db))


# ------------------------------------------------------------------ reserve repacks
@router.get("/repacks")
def repacks(request: Request, db: DB, user: Reader, status: str = "", q: str = "", export: str = "", record: int = 0,
            show_inactive: int = 0):
    _ready(db)
    rs = sv.rigs(db)  # active rigs: the counts and schedule never include inactive ones
    from collections import Counter
    cnt = Counter(r["state"]["key"] for r in rs)
    inactive = sv.rigs(db, inactive_only=True)
    rows = [r for r in rs + (inactive if show_inactive else []) if not status or r["state"]["key"] == status]
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in " ".join(str(r.get(k) or "") for k in ("label", "owner", "reserve_name", "reserve_sn", "reserve_rigger")).lower()]
    rows.sort(key=lambda r: (r["reserve_days"] is None, r["reserve_days"] if r["reserve_days"] is not None else 0))
    if export == "csv":
        return _csv("reserve-repacks", ["Rig", "Owner", "Reserve", "Serial", "Last Repack", "Next Due", "Status", "Rigger"],
                    [[r["label"], r["owner"], r["reserve_name"], r.get("reserve_sn") or "", r["reserve_packed"] or "", r["reserve_due"] or "",
                      r["state"]["label"], r["reserve_rigger"] or ""] for r in rows])
    known = [r for r in rs if r["reserve_days"] is not None]
    win = lambda a, b: sum(1 for r in known if a <= r["reserve_days"] <= b)  # noqa: E731
    n = len(rs)
    return render(request, "repacks", "repacks", user, title="Reserve Repack Tracking", rows=rows, n=n, cnt=cnt, status=status, q=q,
                  show_inactive=show_inactive, n_inactive=len(inactive),
                  pct=round((cnt["ok"] + cnt["due7"] + cnt["due30"]) / n * 100, 1) if n else None,
                  sched=[("Today", win(0, 0)), ("Next 7 Days", win(0, 7)), ("Next 30 Days", win(0, 30)), ("Next 60 Days", win(0, 60))],
                  riggers=sv.riggers(db), all_rigs=rs, record=record)


@router.post("/records/new")
async def record_new(request: Request, db: DB, user: Editor):
    f = dict(await request.form())
    back_url = f.get("back") or "/loft/repacks"
    try:
        g = next((r for r in sv.riggers(db) if str(r["id"]) == f.get("rigger_id")), None)
        rec = sv.add_record(db, rig_id=_int(f.get("rig_id")) or 0, kind=f.get("kind", "reserve"), pack_date=_date(f.get("pack_date")) or sv.today(),
                            by_name=(g["name"] if g else f.get("by_name", "")), by_cert=(sv.cert_of(g) if g else f.get("by_cert", "")),
                            service=f.get("service", ""), notes=f.get("notes", ""), user_name=_user(user)["name"])
    except ValueError as e:
        return back(request, back_url, str(e), "err")
    return back(request, back_url, f"Record #{rec} saved and locked.")


# ------------------------------------------------------------------ customers & equipment
@router.get("/customers")
def customers(request: Request, db: DB, user: Reader, id: int = 0, q: str = "", tab: str = "equipment", new: int = 0,
              show_inactive: int = 0):
    _ready(db)
    cs = sv.customers(db, include_inactive=bool(show_inactive))
    if q:
        ql = q.lower()
        cs = [c for c in cs if ql in " ".join(str(c.get(k) or "") for k in ("name", "email", "phone", "cno")).lower()]
    sel = sv.customer(db, id) if id else (None if new else (cs[0] if cs else None))
    ctx = {}
    if sel:
        # An inactive customer's page always shows their (usually inactive) rigs; otherwise inactive rigs need the filter.
        own = sv.rigs(db, owner_id=sel["id"], active_only=not (show_inactive or not sel["is_active"]))
        ctx = {"own": own, "hist": sv.records(db, owner_id=sel["id"], limit=50), "wos": sv.work_orders(db, customer_id=sel["id"]),
               "c_ok": sum(1 for r in own if r["state"]["key"] == "ok"), "c_soon": sum(1 for r in own if r["state"]["key"] in ("due7", "due30")),
               "c_over": sum(1 for r in own if r["state"]["key"] == "overdue")}
        from app.loft import billing as bl
        from app.shared_customers import hoodoo_side
        ctx |= {"hoodoo": hoodoo_side(db, sel["id"]), "loft_invs": bl.invoices(db, customer_id=sel["id"]), "money": bl.money}
    all_rigs = sv.rigs(db)
    n_inactive = db.execute(text("SELECT COUNT(*) FROM loft.customers WHERE NOT is_active")).scalar() or 0
    return render(request, "customers", "customers", user, title="Customers & Equipment Records", cs=cs, sel=sel, q=q, tab=tab, new=new,
                  show_inactive=show_inactive, n_inactive_customers=n_inactive,
                  n_active=sum(1 for c in cs if c["is_active"]), n_equipment=len(all_rigs),
                  n_ok=sum(1 for r in all_rigs if r["state"]["key"] in ("ok", "due7", "due30")),
                  n_due90=sum(1 for r in all_rigs if r["reserve_days"] is not None and r["reserve_days"] <= 90),
                  n_over=sum(1 for r in all_rigs if r["state"]["key"] == "overdue"),
                  n_oos=sum(1 for r in all_rigs if r.get("out_of_service")), **ctx)


@router.post("/customers/save")
async def customer_save(request: Request, db: DB, user: Editor):
    f = dict(await request.form())
    cid = _int(f.get("id"))
    try:
        cid = sv.save_customer(db, cid, f.get("name", ""), f.get("email", ""), f.get("phone", ""), f.get("address", ""), f.get("notes", ""))
    except ValueError as e:
        return back(request, f"/loft/customers?{'id=%d' % cid if cid else 'new=1'}", str(e), "err")
    return back(request, f"/loft/customers?id={cid}", "Customer saved.")


@router.post("/customers/{cid}/active")
async def customer_active(request: Request, cid: int, db: DB, user: Editor):
    """Mark a customer Active/Inactive. Their rigs follow only when the 'also rigs' box was ticked."""
    f = dict(await request.form())
    active = f.get("active") == "1"
    try:
        n = sv.set_customer_active(db, cid, active, rigs_too=f.get("rigs") == "1")
    except ValueError as e:
        return back(request, f"/loft/customers?id={cid}", str(e), "err")
    msg = "Customer reactivated." if active else "Customer marked inactive. Their history is kept."
    if n:
        msg += f" {n} rig{'s' if n != 1 else ''} {'reactivated' if active else 'marked inactive'} too."
    return back(request, f"/loft/customers?id={cid}" + ("" if active else "&show_inactive=1"), msg)


# ------------------------------------------------------------------ rigs
def _gear_types():
    from app.loft.checklists import GEAR_TYPES
    return GEAR_TYPES


@router.get("/rigs/new")
def rig_new(request: Request, db: DB, user: Reader, owner: int = 0):
    _ready(db)
    return render(request, "rig_edit", "customers", user, title="Add Equipment", r={"owner_id": owner or None},
                  customers=sv.customers(db, keep_id=owner or None), fields=sv.RIG_FIELDS, gear_types=_gear_types())


@router.get("/rigs/{rig_id}")
def rig_profile(request: Request, rig_id: int, db: DB, user: Reader, edit: int = 0):
    _ready(db)
    r = sv.rig(db, rig_id)
    if not r:
        raise HTTPException(status_code=404)
    if edit:
        return render(request, "rig_edit", "customers", user, title=f"Edit {r['label']}", r=r,
                      customers=sv.customers(db, keep_id=r.get("owner_id")), fields=sv.RIG_FIELDS, gear_types=_gear_types())
    from app.loft.compliance import engine as cmp
    cres = cmp.results(db).get(rig_id) if cmp.available(db) else None
    from app.loft import trim_charts as tc
    return render(request, "rig", "customers", user, title=r["label"], r=r, log=sv.logbook(db, rig_id=rig_id, limit=100), TRIM=tc.for_rig(r),
                  wos=sv.work_orders(db, rig_id=rig_id), riggers=sv.riggers(db), CMP=cres, CMP_TONE=cmp.TONE, CMP_LABEL=cmp.LABEL)


@router.post("/rigs/save")
async def rig_save(request: Request, db: DB, user: Editor):
    f = dict(await request.form())
    rid = _int(f.get("id"))
    try:
        rid = sv.save_rig(db, rid, f, _int(f.get("owner_id")), f.get("is_dz_rig") == "1")
    except ValueError as e:
        return back(request, f"/loft/rigs/{rid}?edit=1" if rid else "/loft/rigs/new", str(e), "err")
    from app.loft.compliance import engine as cmp
    cmp.safe_run(db, rid)  # AD/SB + service-life check on every save
    return back(request, f"/loft/rigs/{rid}", "Equipment saved. AD/SB and service-life check updated.")


@router.post("/rigs/{rig_id}/active")
async def rig_active(request: Request, rig_id: int, db: DB, user: Editor):
    f = dict(await request.form())
    active = f.get("active") == "1"
    try:
        r = sv.set_rig_active(db, rig_id, active)
    except ValueError as e:
        return back(request, f"/loft/rigs/{rig_id}", str(e), "err")
    return back(request, f"/loft/rigs/{rig_id}",
                f"{r['label']} reactivated." if active else f"{r['label']} marked inactive. Its records are kept; it's off the repack schedule.")


# ------------------------------------------------------------------ work orders
@router.get("/work-orders")
def work_orders(request: Request, db: DB, user: Reader, status: str = "", q: str = "", new: int = 0, rig: int = 0):
    _ready(db)
    allw = sv.work_orders(db)
    rows = sv.work_orders(db, status=status) if status else allw
    if q:
        ql = q.lower()
        rows = [w for w in rows if ql in " ".join(str(w.get(k) or "") for k in ("no", "customer", "rig_label", "service_labels", "rigger_name", "harness_sn")).lower()]
    done = sum(1 for w in allw if w["status"] == "completed")
    return render(request, "work_orders", "work_orders", user, title="Rigging Work Orders", rows=rows, status=status, q=q, new=new, pre_rig=rig,
                  n=len(allw), n_done=done, pct=round(done / len(allw) * 100, 1) if allw else None,
                  n_prog=sum(1 for w in allw if w["status"] == "in_progress"), n_open=sum(1 for w in allw if w["status"] == "open"),
                  n_due=sum(1 for w in allw if w["due_soon"]), n_over=sum(1 for w in allw if w["overdue"]),
                  rigs=sv.rigs(db), customers=sv.customers(db), riggers=sv.riggers(db), services=sv.SERVICES, priorities=sv.PRIORITIES,
                  rates=[(c["code"], c["name"], c["part_cents"] + c["service_cents"]) for c in bl.catalog(db)])


def _rate_notes(keys: list, notes: str) -> str:
    names = dict((k, l) for k, l, _ in sv.RATES)
    picked = [names[k] for k in keys if k in names]
    return ("Rates: " + "; ".join(picked) + ("\n" + notes.strip() if notes.strip() else "")) if picked else notes


@router.post("/work-orders/new")
async def wo_new(request: Request, db: DB, user: Editor):
    form = await request.form()
    f = dict(form)
    try:
        lines = bl.lines_from_rates(form.getlist("rates"), db)
        price = f.get("price", "").replace("$", "").replace(",", "").strip()
        if not lines and price:
            lines = bl.parse_lines(["custom"], ["Loft work"], ["1"], [price], db=db)
        elif lines and price and int(round(float(price) * 100)) != sum(x["unit_cents"] for x in lines):
            raise ValueError("The price doesn't match the price-list lines. Leave Price as filled in, then change lines in Edit.")
        services = bl.services_from(lines, form.getlist("services"), db)
        wid = sv.create_work_order(db, customer_id=_int(f.get("customer_id")), rig_id=_int(f.get("rig_id")), services=services,
                                   priority=f.get("priority", "med"), due=_date(f.get("due_date")), rigger_id=_int(f.get("rigger_id")),
                                   notes=f.get("notes", ""), price_cents=None, user_name=_user(user)["name"])
        bl.set_lines_on_new(db, wid, lines, _user(user)["name"])
    except ValueError as e:
        return back(request, "/loft/work-orders?new=1", str(e), "err")
    return back(request, f"/loft/work-orders/{wid}", f"{sv.wo_no(wid)} created.")


@router.get("/work-orders/{wid}")
def wo_detail(request: Request, wid: int, db: DB, user: Reader):
    _ready(db)
    w = sv.work_order(db, wid)
    if not w:
        raise HTTPException(status_code=404)
    insp = None
    if w["rig_id"]:
        from sqlalchemy import text
        insp = db.execute(text("SELECT * FROM loft.inspections WHERE work_order_id = :w ORDER BY id DESC LIMIT 1"), {"w": wid}).mappings().first()
    from app.hhio import intake as ik
    from app.loft import wo_extras as wx
    return render(request, "work_order", "work_orders", user, title=w["no"], w=w, r=sv.rig(db, w["rig_id"]) if w["rig_id"] else None,
                  insp=insp, intake=ik.for_work_order(db, wid), statuses=sv.STATUSES, lines=bl.lines(db, wid), events=bl.events(db, wid), lock=bl.invoice_lock(db, w),
                  money=bl.money, edit=False, photos=wx.photos(db, wid), updates=wx.updates(db, wid), quick=wx.QUICK)


@router.get("/wo-photos/{pid}")
def wo_photo(pid: int, db: DB, user: Reader):
    from app.loft import wo_extras as wx
    p = wx.photo_file(db, pid)
    if not p:
        raise HTTPException(status_code=404)
    return FileResponse(p, headers={"Cache-Control": "private, max-age=86400"})


@router.post("/work-orders/{wid}/photos")
async def wo_photo_add(request: Request, wid: int, db: DB, user: Editor):
    from app.loft import wo_extras as wx
    form = await request.form()
    up = form.get("photo")
    try:
        if not getattr(up, "filename", None):
            raise ValueError("Pick a photo first.")
        wx.add_photo(db, wid, await up.read(), up.filename, str(form.get("caption") or ""), _user(user)["name"])
    except ValueError as e:
        db.rollback()
        return back(request, f"/loft/work-orders/{wid}", str(e), "err")
    return back(request, f"/loft/work-orders/{wid}", "Photo added.")


@router.post("/wo-photos/{pid}/delete")
def wo_photo_delete(request: Request, pid: int, db: DB, user: Editor):
    from app.loft import wo_extras as wx
    wid = wx.delete_photo(db, pid, _user(user)["name"])
    return back(request, f"/loft/work-orders/{wid}" if wid else "/loft/work-orders", "Photo removed.")


@router.post("/work-orders/{wid}/update")
async def wo_customer_update(request: Request, wid: int, db: DB, user: Editor):
    from app.loft import wo_extras as wx
    f = dict(await request.form())
    try:
        r = wx.add_update(db, wid, str(f.get("body") or ""), _user(user)["name"], email=f.get("email") == "1")
    except ValueError as e:
        db.rollback()
        return back(request, f"/loft/work-orders/{wid}", str(e), "err")
    return back(request, f"/loft/work-orders/{wid}", wx.summary(r))


@router.get("/rigs/{rig_id}/tag")
def rig_tag(request: Request, rig_id: int, db: DB, user: Reader):
    """Printable QR tag for a rig: the Forge app's Scan opens the rig, a phone camera opens this rig on the website."""
    _ready(db)
    r = sv.rig(db, rig_id)
    if not r:
        raise HTTPException(status_code=404)
    from app.qrstock import qr
    url = f"https://forge.hoodooak.com/loft/rigs/{rig_id}"
    return HTMLResponse(_env.get_template("loft/rig_tag.html").render(r=r, qr=qr.svg(url, error="q"), url=url))


@router.get("/work-orders/{wid}/edit")
def wo_edit(request: Request, wid: int, db: DB, user: Reader):
    _ready(db)
    w = sv.work_order(db, wid)
    if not w:
        raise HTTPException(status_code=404)
    lock = bl.invoice_lock(db, w)
    if lock:
        return back(request, f"/loft/work-orders/{wid}", f"{w['no']} is on invoice {lock['invoice_number']}, which has been sent. Void that invoice to change it.", "err")
    rigs = sv.rigs(db)
    if w["rig_id"] and not any(r["id"] == w["rig_id"] for r in rigs):
        cur = sv.rig(db, w["rig_id"])
        if cur:
            rigs = [cur] + rigs
    return render(request, "work_order_edit", "work_orders", user, title=f"Edit {w['no']}", w=w, lines=bl.lines(db, wid),
                  rigs=rigs, customers=sv.customers(db, keep_id=w["customer_id"]), riggers=sv.riggers(db), services=sv.SERVICES,
                  priorities=sv.PRIORITIES, catalog=bl.catalog(db), free=bl.FREE, money=bl.money)


@router.post("/work-orders/{wid}/edit")
async def wo_edit_post(request: Request, wid: int, db: DB, user: Editor):
    form = await request.form()
    f = dict(form)
    try:
        lines = bl.parse_lines(form.getlist("l_code"), form.getlist("l_desc"), form.getlist("l_qty"), form.getlist("l_price"),
                               form.getlist("l_kind"), db=db)
        bl.update_work_order(db, wid, customer_id=_int(f.get("customer_id")), rig_id=_int(f.get("rig_id")), services=form.getlist("services"),
                             priority=f.get("priority", "med"), due=_date(f.get("due_date")), rigger_id=_int(f.get("rigger_id")),
                             notes=f.get("notes", ""), new_lines=lines, by=_user(user)["name"])
    except ValueError as e:
        db.rollback()
        return back(request, f"/loft/work-orders/{wid}/edit", str(e), "err")
    return back(request, f"/loft/work-orders/{wid}", f"{sv.wo_no(wid)} saved.")


@router.post("/work-orders/{wid}/status")
async def wo_status(request: Request, wid: int, db: DB, user: Editor):
    f = dict(await request.form())
    try:
        sv.set_wo_status(db, wid, f.get("status", ""))
    except ValueError as e:
        return back(request, f"/loft/work-orders/{wid}", str(e), "err")
    return back(request, f"/loft/work-orders/{wid}", "Status updated.")


# ------------------------------------------------------------------ inspection & packing workflow
@router.get("/work-orders/{wid}/inspect")
def inspect(request: Request, wid: int, db: DB, user: Reader, tab: str = "checklist"):
    _ready(db)
    w = sv.work_order(db, wid)
    if not w:
        raise HTTPException(status_code=404)
    if not w["rig_id"]:
        return back(request, f"/loft/work-orders/{wid}", "Link a rig to this work order before inspecting.", "err")
    i = sv.inspection_for(db, wid)
    r = sv.rig(db, w["rig_id"])
    if i["kind"] == "reserve":
        from app.loft import checklists as ck
        docs = ck.available_docs(db)
        if ck.ensure_started(db, i, r):
            i = sv.inspection_for(db, wid)
        d = ck.approved_doc(db, i["mdc_doc"], i["mdc_revision"]) if i.get("mdc_doc") else None
        if d:
            secs, aad_on = ck.build(db, d, r, i)
            cres = None
            from app.loft.compliance import engine as cmp
            if cmp.available(db):
                cres = cmp.results(db).get(r["id"])
            rg = next((g for g in sv.riggers(db, active_only=False) if g["id"] == i["rigger_id"]), None)
            return render(request, "inspect_mdc", "work_orders", user, title="Reserve Packing Checklist", w=w, r=r, i=i, d=d,
                          secs=secs, aad_on=aad_on, aad_req=ck.aad_required(r), t=ck.tally(secs), docs=docs, RESULTS=ck.RESULTS,
                          problems=ck.problems(db, secs, aad_on, r), riggers=sv.riggers(db), rigger=rg, CMP=cres,
                          CMP_TONE=cmp.TONE, CMP_LABEL=cmp.LABEL, vigil=ck.is_vigil(r))
    cl = i["checklist"] or {}
    steps = [(k, l) for k, l in sv.CHECKLIST if not (i["kind"] != "reserve" and k == "reserve_pack") and not (i["kind"] == "reserve" and k == "main_pack")]
    done = sum(1 for k, _ in steps if cl.get(k))
    return render(request, "inspect", "work_orders", user, title="Inspection & Packing Workflow", w=w, r=r, i=i, steps=steps, done=done,
                  riggers=sv.riggers(db), conditions=sv.CONDITIONS, tab=tab)


@router.post("/inspections/{iid}/save")
async def inspection_save(request: Request, iid: int, db: DB, user: Editor):
    form = await request.form()
    f = dict(form)
    wid = _int(f.get("wid")) or 0
    if f.get("mdc") == "1":
        return _mdc_save(request, iid, wid, form, db, user)
    pick = lambda pre, keys: {k: (f.get(f"{pre}_{k}") or "").strip() for k in keys}  # noqa: E731
    data = {"checklist": {k: True for k in form.getlist("check")},
            "main": pick("main", ["model", "sn", "dom", "condition", "trim", "porosity"]),
            "reserve": pick("res", ["model", "sn", "dom", "condition", "porosity", "action", "seal"]),
            "harness": pick("h", ["condition", "webbing", "stitching", "hardware", "three_ring", "closing_loop"]),
            "aad": pick("aad", ["model", "sn", "battery_due", "self_test"]),
            "findings": f.get("findings", ""), "rigger_id": _int(f.get("rigger_id"))}
    try:
        sv.save_inspection(db, iid, data)
        if f.get("complete") == "1":
            rec = sv.complete_inspection(db, iid, _user(user)["name"])
            return back(request, f"/loft/work-orders/{wid}", f"Inspection signed. Loft record #{rec} saved and the work order is complete.")
    except ValueError as e:
        return back(request, f"/loft/work-orders/{wid}/inspect", str(e), "err")
    return back(request, f"/loft/work-orders/{wid}/inspect", "Draft saved.")


def _mdc_save(request: Request, iid: int, wid: int, form, db: Session, user) -> RedirectResponse:
    """Save (or sign) an operational MDC reserve checklist run."""
    from app.loft import checklists as ck
    url = f"/loft/work-orders/{wid}/inspect"
    i = sv.inspection_for(db, wid)
    if not i or i["id"] != iid:
        return back(request, url, "Inspection not found.", "err")
    try:
        if form.get("switch_doc"):
            if i["status"] == "complete":
                raise ValueError("This checklist is signed and locked")
            ck.start(db, iid, form.get("switch_doc"))
            return back(request, url, "Checklist changed.")
        r = sv.rig(db, i["rig_id"])
        ck.save(db, i, r, form=form, aad_installed=form.get("aad_installed") == "1", findings=form.get("findings") or "",
                rigger_id=_int(form.get("rigger_id")))
        if form.get("complete") != "1":
            return back(request, url, "Checklist saved.")
        rec = ck.sign(db, iid, _user(user)["name"])
    except ValueError as e:
        db.rollback()
        return back(request, url, str(e), "err")
    return back(request, f"/loft/work-orders/{wid}", f"Checklist signed. Loft record #{rec} saved, the rig record is updated and the work order is complete.")


# ------------------------------------------------------------------ logbook & riggers
@router.get("/logbook")
def logbook(request: Request, db: DB, user: Reader, rig: int = 0, kind: str = "", q: str = "", export: str = ""):
    _ready(db)
    items = sv.logbook(db, rig_id=rig or None, limit=1000)
    if kind:
        items = [i for i in items if i["rtype"] == kind]
    if q:
        ql = q.lower()
        items = [i for i in items if ql in f"{i['rig']} {i['owner']} {i['summary']} {i['by']}".lower()]
    if export == "csv":
        return _csv("rigging-logbook", ["Date", "Rig", "Owner", "Type", "Work", "Details", "By", "Certificate", "Next Due"],
                    [[i["date"] or "", i["rig"], i["owner"], i["kind"], i["summary"], i["detail"], i["by"], i["cert"], i["due"] or ""] for i in items])
    return render(request, "logbook", "logbook", user, title="Rigging Logbook", items=items[:400], total=len(items), rig=rig, kind=kind, q=q,
                  rig_opts=[(r["id"], r["label"]) for r in sv.rigs(db)])


@router.get("/riggers")
def riggers(request: Request, db: DB, user: Reader):
    _ready(db)
    rows = sv.riggers(db, active_only=False)
    from sqlalchemy import text
    counts = {r[0]: r[1] for r in db.execute(text("SELECT by_name, COUNT(*) FROM loft.records GROUP BY 1")).all()}
    for g in rows:
        g["n_records"] = counts.get(g["name"], 0)
    return render(request, "riggers", "riggers", user, title="Riggers & Certifications", rows=rows, ratings=RIGGER_RATINGS)


RIGGER_RATINGS = ("Master Rigger", "Senior Rigger", "Main Parachute")


@router.post("/riggers/save")
async def rigger_save(request: Request, db: DB, user: Editor):
    f = dict(await request.form())
    from sqlalchemy import text
    name = (f.get("name") or "").strip()
    if not name:
        return back(request, "/loft/riggers", "A name is required.", "err")
    rating = (f.get("rating") or "").strip() or None
    if rating and rating not in RIGGER_RATINGS:
        return back(request, "/loft/riggers", "Pick a rating from the list.", "err")
    p = {"n": name, "c": f.get("cert_no", "").strip() or None, "r": rating, "e": f.get("email", "").strip() or None,
         "a": f.get("is_active") == "1", "s": (f.get("seal_symbol") or "").strip()[:40] or None}
    if _int(f.get("id")):
        db.execute(text("UPDATE loft.riggers SET name=:n, cert_no=:c, rating=:r, email=:e, is_active=:a, seal_symbol=:s WHERE id=:id"), {**p, "id": _int(f.get("id"))})
    else:
        db.execute(text("INSERT INTO loft.riggers (dropzone_id, name, cert_no, rating, email, is_active, seal_symbol, created_at) VALUES (1, :n, :c, :r, :e, true, :s, now())"), p)
    db.commit()
    return back(request, "/loft/riggers", "Rigger saved.")


# ------------------------------------------------------------------ line sets
@router.get("/line-sets")
def line_set_builder(request: Request, db: DB, user: Reader):
    _ready(db)
    return render(request, "line_sets", "line_sets", user, title="Line Set Builder",
                  manufacturers=ls.list_canopy_manufacturers(canopy_kinds=["reserve", "main"], dropzone_id=1))


@router.get("/line-sets/api/models")
def ls_models(user: Reader, manufacturer_id: int = Query(...)):
    return {"ok": True, "models": ls.list_canopy_models(manufacturer_id=manufacturer_id, canopy_kinds=["reserve", "main"])}


@router.get("/line-sets/api/line-types")
def ls_line_types(user: Reader, model_id: int = Query(...)):
    return {"ok": True, "line_types": ls.list_allowed_line_types_for_model(model_id=model_id)}


@router.get("/line-sets/api/sizes")
def ls_sizes(user: Reader, model_id: int = Query(...), line_type_id: int | None = Query(None)):
    if line_type_id:
        return {"ok": True, "sizes": ls.list_builder_size_options(model_id=model_id, line_type_id=line_type_id)}
    return {"ok": True, "sizes": [{"value": s, "label": f"{s} sq ft"} for s in ls.list_canopy_sizes(model_id=model_id)]}


@router.get("/line-sets/sheet")
def ls_sheet(request: Request, db: DB, user: Reader, model_id: int = Query(...), line_type_id: int = Query(...), size_sqft: int = Query(...)):
    _ready(db)
    sheet = ls.get_line_set_sheet(model_id=model_id, line_type_id=line_type_id, size_sqft=size_sqft, dropzone_id=1)
    return render(request, "line_sheet", "line_sets", user, title="Line Cut Sheet", sheet=sheet, size_sqft=size_sqft)


@router.get("/line-sets/trim-charts")
def trim_chart_index(request: Request, db: DB, user: Reader):
    from app.loft import trim_charts as tc
    return render(request, "trim_charts", "line_sets", user, title="Trim Charts",
                  groups=tc.grouped(), file_for=tc.file_for)


@router.get("/line-sets/trim-charts/{slug}")
def trim_chart_page(request: Request, slug: str, db: DB, user: Reader, size: str = ""):
    from app.loft import trim_charts as tc
    c = tc.get(slug)
    if not c:
        raise HTTPException(status_code=404)
    size = size if size in c["sizes"] else ""
    rigs = []
    if sv.available(db):
        for row in db.execute(text("SELECT id FROM loft.rigs WHERE coalesce(main_model,'') <> '' ORDER BY id")).fetchall():
            r = sv.rig(db, row[0])
            m = tc.for_rig(r) if r else None
            if m and m["chart"]["slug"] == slug and not r.get("inactive"):
                rigs.append({"id": r["id"], "label": r["label"], "size": m["size"]})
    flags = {(f["cell"][0], f["cell"][1]): f["text"] for f in c.get("flags", []) if f.get("cell")}
    return render(request, "trim_chart", "line_sets", user, title=c["title"] + " trim chart", c=c, size=size,
                  rigs=rigs, flags=flags, file_for=tc.file_for)


# ------------------------------------------------------------------ website inbox (heres-hopin-it-opens.com)
@router.get("/website")
def website(request: Request, db: DB, user: Reader):
    _ready(db)
    from app.hhio import service as hs
    return render(request, "website", "website", user, title="Website Inbox", box=hs.inbox(db))


@router.post("/website/requests/{qid}/{action}")
async def website_request(request: Request, qid: int, action: str, db: DB, user: Editor):
    from app.hhio import service as hs
    try:
        if action == "accept":
            wid = hs.accept_request(db, qid, _user(user)["name"])
            return back(request, f"/loft/work-orders/{wid}", f"Request #{qid} booked as {sv.wo_no(wid)}. Add the rig and a due date if needed.")
        if action == "decline":
            hs.decline_request(db, qid, _user(user)["name"])
            return back(request, "/loft/website", f"Request #{qid} closed.")
    except ValueError as e:
        db.rollback()
        return back(request, "/loft/website", str(e), "err")
    raise HTTPException(status_code=404)


@router.get("/intakes/{iid}/{kind}")
def intake_photo(iid: int, kind: str, db: DB, user: Reader):
    from app.hhio import intake as ik
    q = ik._one(db, "SELECT * FROM loft.intakes WHERE id = :id", {"id": iid}) if kind in ("rig", "card") and ik.available(db) else None
    p = ik.photo_path(q[f"{kind}_photo"]) if q else None
    if not p:
        raise HTTPException(status_code=404)
    return FileResponse(p, headers={"Cache-Control": "private, max-age=3600"})


@router.get("/intake-qr")
def intake_qr(request: Request, user: Reader, size: str = "letter"):
    from app.qrstock import qr
    url = "https://www.heres-hopin-it-opens.com/intake?src=manifest"
    return HTMLResponse(_env.get_template("loft/intake_qr.html").render(qr=qr.svg(url, error="q"), url=url, half=size == "half"))


@router.get("/intake-qr.png")
def intake_qr_png(user: Reader):
    from fastapi.responses import Response
    from app.qrstock import qr
    return Response(qr.png("https://www.heres-hopin-it-opens.com/intake?src=manifest", scale=20), media_type="image/png",
                    headers={"Content-Disposition": 'attachment; filename="hhio-intake-qr.png"'})


@router.post("/website/spam/{kind}/{item_id}/{action}")
async def website_spam(request: Request, kind: str, item_id: int, action: str, db: DB, user: Editor):
    from app.hhio import service as hs
    if action not in ("spam", "not-spam"):
        raise HTTPException(status_code=404)
    if kind == "intake" and action == "not-spam":  # a real rig drop-off: make its customer, rig and work order now
        from app.hhio import intake as ik
        from app.hhio import mail as hm
        try:
            res = ik.process(db, item_id)
        except ValueError as e:
            db.rollback()
            return back(request, "/loft/website#spam", str(e), "err")
        if hm.enabled():
            from app.hhio import emails as em
            em.send_quiet(db, "intake_received", to=res["email"], ctx=ik.intake_ctx(res), customer_id=res["customer_id"],
                          rig_id=res.get("rig_id"), wo_id=res["wid"], by=_user(user)["name"], detail={"wo": res["wo"]})
        return back(request, f"/loft/work-orders/{res['wid']}", f"Intake released: {res['wo']} created and the customer was emailed.")
    try:
        hs.set_spam(db, kind, item_id, action == "spam", _user(user)["name"])
    except ValueError:
        raise HTTPException(status_code=404)
    return back(request, "/loft/website#spam" if action == "not-spam" else "/loft/website",
                "Moved back to the inbox." if action == "not-spam" else "Moved to Spam.")


@router.post("/website/messages/{mid}/read")
async def website_read(request: Request, mid: int, db: DB, user: Editor):
    from app.hhio import service as hs
    hs.mark_read(db, mid)
    return back(request, "/loft/website#messages", "Marked as read.")


@router.post("/website/accounts/{cid}/{action}")
async def website_account(request: Request, cid: int, action: str, db: DB, user: Editor):
    from app.hhio import service as hs
    if action not in ("confirm", "reject"):
        raise HTTPException(status_code=404)
    hs.confirm_link(db, cid, action == "confirm")
    return back(request, "/loft/website#accounts",
                "Account connected: the customer now sees their gear online." if action == "confirm" else "Not connected. The login keeps its own new customer record.")


# ------------------------------------------------------------------ invoices & Loft Financials
def _bl_ready(db: Session) -> None:
    _ready(db)
    if not bl.available(db):
        raise HTTPException(status_code=503, detail="Invoicing hasn't been set up in this database yet")


@router.get("/financials")
def financials(request: Request, db: DB, user: Reader, tab: str = "overview", status: str = ""):
    _bl_ready(db)
    fin = bl.financials(db)
    from app.mfg import money as shared

    company = shared.divisions(shared.Books(db), shared.year_start(), sv.today(), lambda v: f"-${-v:,.2f}" if v < 0 else f"${v:,.2f}")
    return render(request, "financials", "financials", user, title="Invoices & Financials", tab=tab, status=status, fin=fin, company=company, customers=sv.customers(db),
                  invs=bl.invoices(db, status=status) if tab == "invoices" else [], st=bl.settings(db), money=bl.money,
                  inv_statuses=bl.INV_STATUSES, methods=dict(bl.PAY_METHODS))


@router.post("/financials/settings")
async def financials_settings(request: Request, db: DB, user: Editor):
    f = dict(await request.form())
    try:
        bl.save_settings(db, f)
    except ValueError as e:
        return back(request, "/loft/financials?tab=settings", str(e), "err")
    return back(request, "/loft/financials?tab=settings", "Invoice settings saved. They apply to new and draft invoices.")


@router.get("/financials/export.csv")
def financials_export(db: DB, user: Reader):
    _bl_ready(db)
    rows = [[i["invoice_number"], i["issued_on"], i["customer"], i["status"], i["subtotal_cents"] / 100, i["tax_cents"] / 100,
             i["amount_cents"] / 100, i["paid_cents"] / 100, i["balance_cents"] / 100, i["due_date"], i["sent_to"] or ""] for i in bl.invoices(db)]
    return _csv("loft-invoices", ["Invoice", "Date", "Customer", "Status", "Subtotal", "Tax", "Total", "Paid", "Balance", "Due", "Emailed to"], rows)


@router.get("/invoices/new")
def invoice_new(request: Request, db: DB, user: Reader, customer: int = 0):
    _bl_ready(db)
    groups = bl.ready_to_invoice(db, customer_id=customer or None)
    return render(request, "invoice_new", "financials", user, title="New Invoice", groups=groups, customer=customer, money=bl.money)


@router.post("/invoices/new")
async def invoice_new_post(request: Request, db: DB, user: Editor):
    form = await request.form()
    ids = [i for i in (_int(x) for x in form.getlist("wo")) if i]
    try:
        cust = _int(dict(form).get("customer_id"))
        if not cust:
            raise ValueError("Pick the customer's work orders")
        iid = bl.create_invoice(db, cust, ids, _user(user)["name"], dict(form).get("notes", ""))
    except ValueError as e:
        db.rollback()
        return back(request, "/loft/invoices/new", str(e), "err")
    return back(request, f"/loft/invoices/{iid}", "Draft invoice made. Check it, then Send.")


@router.get("/invoices/{iid}")
def invoice_view(request: Request, iid: int, db: DB, user: Reader):
    _bl_ready(db)
    inv = bl.invoice(db, iid)
    if not inv:
        raise HTTPException(status_code=404)
    more = []
    if inv["status"] == "draft" and inv["customer_id"]:
        more = [w for g in bl.ready_to_invoice(db, customer_id=inv["customer_id"]) for w in g["wos"]]
    from app import payments_stripe as ps
    from app.loft import paylink
    return render(request, "invoice", "financials", user, title=inv["invoice_number"], inv=inv, more=more, money=bl.money,
                  methods=bl.PAY_METHODS, method_names=dict(bl.PAY_METHODS), pay_url=paylink.pay_url(inv),
                  pay_online=paylink.payable(db, inv), pay_mode=(ps.active(db) or {}).get("mode"))


@router.get("/invoices/{iid}/pdf")
def invoice_pdf(iid: int, db: DB, user: Reader):
    _bl_ready(db)
    inv = bl.invoice(db, iid)
    if not inv:
        raise HTTPException(status_code=404)
    data = bl.pdf_bytes(inv)
    if not data:
        raise HTTPException(status_code=503, detail="PDF maker isn't installed on the server yet")
    from fastapi.responses import Response
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{inv["invoice_number"]}.pdf"'})


@router.post("/invoices/{iid}/edit")
async def invoice_edit(request: Request, iid: int, db: DB, user: Editor):
    form = await request.form()
    f = dict(form)
    try:
        xs = [(d, q, p) for d, q, p in zip(form.getlist("x_desc"), form.getlist("x_qty"), form.getlist("x_price")) if d.strip() or p.strip()]
        extra = bl.parse_lines(["custom"] * len(xs), [x[0] for x in xs], [x[1] for x in xs], [x[2] for x in xs], db=db)
        bl.update_draft(db, iid, notes=f.get("notes", ""), due=_date(f.get("due_date")), remove_wo=[i for i in (_int(x) for x in form.getlist("remove")) if i],
                        extra=extra, by=_user(user)["name"])
        add = [i for i in (_int(x) for x in form.getlist("add")) if i]
        if add:
            bl.add_work_orders(db, iid, add, _user(user)["name"])
    except ValueError as e:
        db.rollback()
        return back(request, f"/loft/invoices/{iid}", str(e), "err")
    return back(request, f"/loft/invoices/{iid}", "Draft saved.")


@router.post("/invoices/{iid}/send")
async def invoice_send(request: Request, iid: int, db: DB, user: Editor):
    f = dict(await request.form())
    try:
        ok, msg = bl.send_invoice(db, iid, _user(user)["name"], to=f.get("to") or None)
    except ValueError as e:
        db.rollback()
        return back(request, f"/loft/invoices/{iid}", str(e), "err")
    return back(request, f"/loft/invoices/{iid}", msg, "ok" if ok else "err")


@router.post("/invoices/{iid}/void")
async def invoice_void(request: Request, iid: int, db: DB, user: Editor):
    f = dict(await request.form())
    try:
        bl.void_invoice(db, iid, _user(user)["name"], f.get("reason", ""))
    except ValueError as e:
        db.rollback()
        return back(request, f"/loft/invoices/{iid}", str(e), "err")
    return back(request, f"/loft/invoices/{iid}", "Invoice voided. Its work orders can be billed again.")


@router.post("/invoices/{iid}/payments")
async def invoice_payment(request: Request, iid: int, db: DB, user: Editor):
    f = dict(await request.form())
    try:
        amt = f.get("amount", "").replace("$", "").replace(",", "").strip()
        bl.record_payment(db, iid, amount_cents=int(round(float(amt) * 100)) if amt else 0, method=f.get("method", "other"),
                          received_on=_date(f.get("received_on")) or sv.today(), reference=f.get("reference", ""), notes=f.get("notes", ""),
                          by=_user(user)["name"])
    except ValueError as e:
        db.rollback()
        return back(request, f"/loft/invoices/{iid}", "Enter the amount as a number" if "could not convert" in str(e) else str(e), "err")
    return back(request, f"/loft/invoices/{iid}", "Payment recorded.")


@router.post("/payments/{pid}/void")
async def payment_void(request: Request, pid: int, db: DB, user: Editor):
    try:
        iid = bl.void_payment(db, pid, _user(user)["name"])
    except ValueError as e:
        return back(request, "/loft/financials?tab=payments", str(e), "err")
    return back(request, f"/loft/invoices/{iid}", "Payment voided.")


# ------------------------------------------------------------------ Parts & Services catalog
@router.get("/catalog")
def catalog_page(request: Request, db: DB, user: Reader, edit: int = 0, new: int = 0, show: str = ""):
    _bl_ready(db)
    if not bl.has_catalog(db):
        raise HTTPException(status_code=503, detail="The catalog hasn't been set up in this database yet")
    items = bl.catalog(db, active_only=show != "all")
    cats: dict = {}
    for it in items:
        cats.setdefault(it["category"], []).append(it)
    cur = next((i for i in bl.catalog(db, active_only=False) if i["id"] == edit), None) if edit else None
    return render(request, "catalog", "catalog", user, title="Parts & Services", cats=cats, cur=cur, new=new, show=show,
                  services=sv.SERVICES, money=bl.money, categories=sorted(cats), store_code=store.product_code,
                  blank={"name": "", "category": "Parts", "service": "other", "part_cents": 0, "service_cents": 0, "cost_cents": None,
                         "part_no": None, "manufacturer": None, "part_taxable": True, "service_taxable": False, "is_active": True, "notes": None,
                         "in_store": False, "on_price_list": True, "summary": None})


def _item_form(f: dict) -> dict:
    return {"name": f.get("name"), "category": f.get("category_new") or f.get("category"), "service": f.get("service"),
            "part_cents": bl._cents(f.get("part_price")) or 0, "service_cents": bl._cents(f.get("service_price")) or 0,
            "cost_cents": bl._cents(f.get("cost")), "part_no": f.get("part_no"), "manufacturer": f.get("manufacturer"),
            "part_taxable": f.get("part_taxable") == "1", "service_taxable": f.get("service_taxable") == "1",
            "is_active": f.get("is_active", "1") == "1", "notes": f.get("notes"), "in_store": f.get("in_store") == "1",
            "on_price_list": f.get("on_price_list") == "1", "summary": f.get("summary")}


@router.post("/catalog/save")
async def catalog_save(request: Request, db: DB, user: Editor):
    f = dict(await request.form())
    iid = _int(f.get("id"))
    try:
        iid = bl.save_item(db, iid, _item_form(f))
        code = store.sync_item(db, iid, user.id)
        db.commit()
    except ValueError as e:
        db.rollback()
        return back(request, f"/loft/catalog?{'edit=%d' % iid if iid else 'new=1'}", str(e), "err")
    it = next((i for i in bl.catalog(db, active_only=False) if i["id"] == iid), {})
    if code:
        return back(request, f"/loft/catalog?edit={iid}", f"Saved. In the Hoodoo AK store as {code}.")
    if it.get("in_store") and not it.get("part_cents"):
        return back(request, f"/loft/catalog?edit={iid}", "Saved. It isn't in the store: give it a part price first.", "err")
    return back(request, "/loft/catalog", "Saved.")


@router.post("/catalog/import")
async def catalog_import(request: Request, db: DB, user: Editor):
    form = await request.form()
    up = form.get("file")
    if not up or not getattr(up, "filename", ""):
        return back(request, "/loft/catalog", "Choose a .csv file to import", "err")
    raw = (await up.read())[:2_000_000]
    try:
        rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig", errors="replace"))))
        added, updated = bl.import_rows(db, rows)
        for it in bl.catalog(db, active_only=False):
            if it["in_store"] or it["store_product_id"]:
                store.sync_item(db, it["id"], user.id)
        db.commit()
    except (ValueError, csv.Error) as e:
        db.rollback()
        return back(request, "/loft/catalog", f"Import stopped: {e}", "err")
    return back(request, "/loft/catalog", f"Imported: {added} added, {updated} updated.")


@router.get("/catalog/export.csv")
def catalog_export(db: DB, user: Reader):
    _bl_ready(db)
    rows = [[i["name"], i["category"], i["part_cents"] / 100, i["service_cents"] / 100, "" if i["cost_cents"] is None else i["cost_cents"] / 100,
             i["part_no"] or "", i["manufacturer"] or "", "yes" if i["part_taxable"] else "no", "yes" if i["is_active"] else "no",
             "yes" if i["in_store"] else "no", "yes" if i["on_price_list"] else "no", i["summary"] or "", i["notes"] or ""]
            for i in bl.catalog(db, active_only=False)]
    return _csv("loft-parts-services", ["Name", "Category", "Part price", "Service charge", "Cost", "Part number", "Manufacturer", "Taxable", "Active",
                                        "In store", "On price list", "Summary", "Notes"], rows)
