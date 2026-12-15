"""QR & Stock pages for every back end: /{side}/qr/... (side = forge | loft | goa) and the label resolver /q/{CODE}.

Reading needs mfg.view. Using stock, asking for a restock and logging a machine note need mfg.view too (same-origin
checked); adding or editing machines, boxes and parts, and imports, need mfg.admin.
"""
from __future__ import annotations

import csv
import io
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response, StreamingResponse
from sqlalchemy.orm import Session

from app.backends import BACKENDS
from app.database import get_db
from app.forge.north_actions import FLASH_KEY, actor
from app.forge.north_ui import _env, icon
from app.forge.router import reader
from app.models import User
from app.qrstock import qr
from app.qrstock import service as sv

router = APIRouter(include_in_schema=False)

Reader = Annotated[User, Depends(reader)]
Worker = Annotated[User, Depends(actor("mfg.view"))]
Editor = Annotated[User, Depends(actor("mfg.admin"))]
DB = Annotated[Session, Depends(get_db)]

NAV = [
    ("home", "QR & Stock", "qr-code", ""),
    ("machines", "Machines", "cog", "/machines"),
    ("boxes", "Boxes & Bins", "boxes", "/boxes"),
    ("parts", "Parts & Materials", "package", "/parts"),
    ("restock", "Restock List", "shopping-cart", "/restock"),
    ("labels", "Print Labels", "printer", "/labels"),
    ("import", "Import / Export", "import", "/import"),
]


def _side(side: str) -> dict:
    if side not in sv.SIDES or side not in BACKENDS:
        raise HTTPException(status_code=404)
    return BACKENDS[side]


def _uname(user: User) -> str:
    return user.full_name or user.username or user.email.split("@")[0]


def _initials(name: str) -> str:
    parts = [p for p in name.replace(".", " ").split() if p]
    return ("".join(p[0] for p in parts[:2]) or "?").upper()


def render(request: Request, side: str, tpl: str, active: str, user: User, **ctx) -> HTMLResponse:
    flash = None
    try:
        flash = request.session.pop(FLASH_KEY, None)
    except AssertionError:
        pass
    name = _uname(user)
    body = _env.get_template(f"qrstock/{tpl}.html").render(
        request=request, icon=icon, side=side, B=BACKENDS[side], base=f"/{side}/qr", NAV=NAV, active=active,
        U={"name": name, "initials": _initials(name), "role": user.role.title(), "admin": user.role == "admin"},
        FLASH=flash, qr=qr.svg, qf=sv.qfmt, label_url=lambda c: sv.label_url(side, c), sv=sv, **ctx)
    return HTMLResponse(body, headers={"Cache-Control": "no-store"})


def back(request: Request, side: str, url: str, msg: str, kind: str = "ok") -> RedirectResponse:
    request.session[FLASH_KEY] = [kind, msg[:300]]
    base = f"/{side}/qr"
    return RedirectResponse(url if url.startswith(base) else base, status_code=303)


def _ready(db: Session) -> None:
    if not sv.available(db):
        raise HTTPException(status_code=503, detail="QR & Stock hasn't been set up in this database")


# ------------------------------------------------------------------ label resolver
def _resolve(code: str, db: Session):
    hit = sv.lookup(db, code) if sv.available(db) else None
    if not hit:
        return HTMLResponse("<!doctype html><meta name=viewport content='width=device-width'><title>Unknown code</title>"
                            "<p style='font:16px system-ui;padding:24px'>This QR code isn't on file.</p>", status_code=404)
    return RedirectResponse(sv.APP_BASE + sv.page_url(hit["kind"], hit["side"], hit["id"]), status_code=302)


@router.get("/q/{code}")
def q_code(code: str, db: DB):
    return _resolve(code, db)


@router.get("/hhio/q/{code}")
def q_code_hhio(code: str, db: DB):
    # heres-hopin-it-opens.com/q/CODE arrives here (HHIOHostMiddleware moves that domain under /hhio).
    return _resolve(code, db)


@router.get("/goa")
def goa_home():
    return RedirectResponse("/goa/qr", status_code=302)


# ------------------------------------------------------------------ overview
@router.get("/{side}/qr")
def home(request: Request, side: str, db: DB, user: Reader):
    _side(side)
    _ready(db)
    return render(request, side, "home", "home", user, title="QR & Stock", d=sv.dashboard(db, side))


@router.get("/{side}/qr/scan")
def scan(request: Request, side: str, db: DB, user: Reader, code: str = ""):
    _side(side)
    _ready(db)
    if code.strip():
        c = code.strip().rsplit("/q/", 1)[-1].strip("/ ")
        hit = sv.lookup(db, c)
        if hit and hit["side"] == side:
            return RedirectResponse(sv.page_url(hit["kind"], side, hit["id"]), status_code=303)
        if hit:
            return RedirectResponse(sv.page_url(hit["kind"], hit["side"], hit["id"]), status_code=303)
        return back(request, side, f"/{side}/qr/parts?q={c}", f"No QR code {c} on file. Searching parts instead.", "warn")
    return RedirectResponse(f"/{side}/qr", status_code=303)


@router.get("/{side}/qr/code/{code}.png")
def code_png(side: str, code: str, db: DB, user: Reader):
    _side(side)
    hit = sv.lookup(db, code)
    if not hit or hit["side"] != side:
        raise HTTPException(status_code=404)
    return Response(qr.png(sv.label_url(side, code.upper())), media_type="image/png",
                    headers={"Content-Disposition": f'inline; filename="{code.upper()}.png"'})


# ------------------------------------------------------------------ machines
@router.get("/{side}/qr/machines")
def machines(request: Request, side: str, db: DB, user: Reader, q: str = "", show_inactive: int = 0, new: int = 0):
    _side(side)
    _ready(db)
    return render(request, side, "machines", "machines", user, title="Machines", rows=sv.machines(db, side, q, bool(show_inactive)),
                  q=q, show_inactive=show_inactive, new=new, next_code=sv.next_code(db, side, "machine"))


@router.get("/{side}/qr/machines/{mid}")
def machine(request: Request, side: str, mid: int, db: DB, user: Reader, edit: int = 0):
    _side(side)
    _ready(db)
    m = sv.machine(db, side, mid)
    if not m:
        raise HTTPException(status_code=404)
    return render(request, side, "machine", "machines", user, title=m["name"], m=m, edit=edit)


@router.post("/{side}/qr/machines/save")
async def machine_save(request: Request, side: str, db: DB, user: Editor):
    _side(side)
    f = await request.form()
    try:
        mid = sv.machine_save(db, side, f, _uname(user))
    except ValueError as e:
        db.rollback()
        return back(request, side, f"/{side}/qr/machines", str(e), "bad")
    return back(request, side, f"/{side}/qr/machines/{mid}", "Machine saved")


@router.post("/{side}/qr/machines/{mid}/log")
async def machine_log(request: Request, side: str, mid: int, db: DB, user: Worker):
    _side(side)
    f = await request.form()
    if not sv.machine(db, side, mid):
        raise HTTPException(status_code=404)
    try:
        sv.machine_note(db, mid, f.get("kind", "note"), f.get("note", ""), _uname(user))
    except ValueError as e:
        return back(request, side, f"/{side}/qr/machines/{mid}", str(e), "bad")
    return back(request, side, f"/{side}/qr/machines/{mid}", "Logged")


# ------------------------------------------------------------------ boxes
@router.get("/{side}/qr/boxes")
def boxes(request: Request, side: str, db: DB, user: Reader, q: str = "", show_inactive: int = 0, new: int = 0):
    _side(side)
    _ready(db)
    return render(request, side, "boxes", "boxes", user, title="Boxes & Bins", rows=sv.bins(db, side, q, bool(show_inactive)), q=q,
                  show_inactive=show_inactive, new=new, next_code=sv.next_code(db, side, "bin"))


@router.get("/{side}/qr/boxes/{bid}")
def box(request: Request, side: str, bid: int, db: DB, user: Reader, edit: int = 0):
    _side(side)
    _ready(db)
    b = sv.bin_(db, side, bid)
    if not b:
        raise HTTPException(status_code=404)
    return render(request, side, "box", "boxes", user, title=f"{b['code']} · {b['name']}", b=b, edit=edit,
                  next_item=sv.next_code(db, side, "item"))


@router.post("/{side}/qr/boxes/save")
async def box_save(request: Request, side: str, db: DB, user: Editor):
    _side(side)
    f = await request.form()
    try:
        bid = sv.bin_save(db, side, f)
    except ValueError as e:
        db.rollback()
        return back(request, side, f"/{side}/qr/boxes", str(e), "bad")
    return back(request, side, f"/{side}/qr/boxes/{bid}", "Box saved")


# ------------------------------------------------------------------ parts
@router.get("/{side}/qr/parts")
def parts(request: Request, side: str, db: DB, user: Reader, q: str = "", cat: str = "", box: int = 0, low: int = 0,
          show_inactive: int = 0, new: int = 0):
    _side(side)
    _ready(db)
    return render(request, side, "parts", "parts", user, title="Parts & Materials",
                  rows=sv.items(db, side, q, cat, box, bool(low), bool(show_inactive)), q=q, cat=cat, box=box, low=low,
                  show_inactive=show_inactive, new=new, bins=sv.bins(db, side), next_code=sv.next_code(db, side, "item"))


@router.get("/{side}/qr/parts/{iid}")
def part(request: Request, side: str, iid: int, db: DB, user: Reader, edit: int = 0):
    _side(side)
    _ready(db)
    it = sv.item(db, side, iid)
    if not it:
        raise HTTPException(status_code=404)
    return render(request, side, "part", "parts", user, title=it["name"], it=it, edit=edit, bins=sv.bins(db, side))


@router.post("/{side}/qr/parts/save")
async def part_save(request: Request, side: str, db: DB, user: Editor):
    _side(side)
    f = await request.form()
    try:
        iid = sv.item_save(db, side, f, _uname(user))
    except ValueError as e:
        db.rollback()
        dest = f"/{side}/qr/boxes/{f.get('bin_id')}" if f.get("from_box") and str(f.get("bin_id") or "").isdigit() else f"/{side}/qr/parts"
        return back(request, side, dest, str(e), "bad")
    if f.get("from_box") and str(f.get("bin_id") or "").isdigit():
        return back(request, side, f"/{side}/qr/boxes/{f.get('bin_id')}", "Part added to the box")
    return back(request, side, f"/{side}/qr/parts/{iid}", "Part saved")


@router.post("/{side}/qr/parts/{iid}/move")
async def part_move(request: Request, side: str, iid: int, db: DB, user: Worker):
    _side(side)
    f = await request.form()
    try:
        r = sv.move(db, side, iid, f.get("reason", ""), f.get("amount"), f.get("note"), _uname(user))
    except ValueError as e:
        db.rollback()
        return back(request, side, f"/{side}/qr/parts/{iid}", str(e), "bad")
    it = sv.item(db, side, iid)
    msg = f"On hand now {sv.qfmt(r['qty'])} {it['unit']}"
    if it["min_qty"] is not None and r["qty"] <= it["min_qty"]:
        msg += ". That's at or under the minimum. Tap 'Request restock' to put it on the list."
    return back(request, side, f"/{side}/qr/parts/{iid}", msg)


@router.post("/{side}/qr/parts/{iid}/restock")
async def part_restock(request: Request, side: str, iid: int, db: DB, user: Worker):
    _side(side)
    f = await request.form()
    try:
        made = sv.restock_request(db, side, iid, f.get("qty"), f.get("note"), _uname(user))
    except ValueError as e:
        db.rollback()
        return back(request, side, f"/{side}/qr/parts/{iid}", str(e), "bad")
    return back(request, side, f"/{side}/qr/parts/{iid}", "Added to the restock list" if made else "It's already on the restock list")


# ------------------------------------------------------------------ restock
@router.get("/{side}/qr/restock")
def restock(request: Request, side: str, db: DB, user: Reader, status: str = "open", export: str = ""):
    _side(side)
    _ready(db)
    rows = sv.restock_list(db, side, status)
    if export:
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Status", "Code", "Part", "Part number", "Supplier", "Qty wanted", "On hand", "Unit", "Box", "Restock link"])
        for r in rows:
            w.writerow([r["status"], r["code"], r["name"], r["part_number"] or "", r["supplier"] or "", sv.qfmt(r["qty"]) if r["qty"] is not None else "",
                        sv.qfmt(r["on_hand"]), r["unit"], r["bin_code"] or "", r["restock_url"] or ""])
        return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                                 headers={"Content-Disposition": f'attachment; filename="restock-{side}.csv"'})
    return render(request, side, "restock", "restock", user, title="Restock List", rows=rows, status=status)


@router.post("/{side}/qr/restock/low")
async def restock_low(request: Request, side: str, db: DB, user: Worker):
    _side(side)
    n = sv.restock_low(db, side, _uname(user))
    return back(request, side, f"/{side}/qr/restock", f"Added {n} low part{'s' if n != 1 else ''} to the list" if n else "Nothing new is low")


@router.post("/{side}/qr/restock/{rid}/status")
async def restock_set(request: Request, side: str, rid: int, db: DB, user: Worker):
    _side(side)
    f = await request.form()
    try:
        sv.restock_status(db, side, rid, f.get("status", ""))
    except ValueError as e:
        return back(request, side, f"/{side}/qr/restock", str(e), "bad")
    return back(request, side, f"/{side}/qr/restock", f"Marked {f.get('status')}")


# ------------------------------------------------------------------ labels
SIZES = {
    # key: (label, width in, height in, layout)
    "box": ("Box label 2.5\" × 1.5\" (Plano 3700 end)", 2.5, 1.5, "wide"),
    "addr": ("Address label 2.625\" × 1\" (Avery 5160, 30/sheet)", 2.625, 1.0, "wide"),
    "sq1": ("Square 1\" × 1\" (compartment)", 1.0, 1.0, "square"),
    "sq15": ("Square 1.5\" × 1.5\"", 1.5, 1.5, "square"),
    "big": ("Machine label 4\" × 2\"", 4.0, 2.0, "wide"),
}


@router.get("/{side}/qr/labels")
def labels(request: Request, side: str, db: DB, user: Reader, kind: str = "", size: str = "", box: int = 0, ids: str = "",
           sheet: int = 0):
    _side(side)
    _ready(db)
    kind = kind if kind in ("machine", "bin", "item") else ""
    if not kind:
        return render(request, side, "labels", "labels", user, title="Print Labels", sizes=SIZES, bins=sv.bins(db, side))
    size = size if size in SIZES else {"machine": "big", "bin": "box", "item": "addr"}[kind]
    idl = [int(x) for x in ids.split(",") if x.strip().isdigit()] or None
    rows = sv.label_rows(db, side, kind, idl, box)
    return render(request, side, "label_sheet", "labels", user, title="Labels", rows=rows, kind=kind, size=size, S=SIZES[size],
                  sheet=sheet)


# ------------------------------------------------------------------ import / export
@router.get("/{side}/qr/import")
def import_page(request: Request, side: str, db: DB, user: Reader):
    _side(side)
    _ready(db)
    return render(request, side, "import", "import", user, title="Import / Export", cols=sv.IMPORT_COLUMNS)


@router.get("/{side}/qr/import/template.csv")
def import_template(side: str, user: Reader):
    _side(side)
    p = sv.PREFIX[side]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(sv.IMPORT_COLUMNS)
    w.writerow(["", "AN3-5A bolt", "Hardware", "AN3-5A", "", "10-32 x 5/8 grip, drilled shank", "", "ea", "40", "10", "50",
                "Aircraft Spruce", "https://www.aircraftspruce.com/", "0.45", f"{p}-B-001", "1", "", ""])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="parts-template-{side}.csv"'})


@router.get("/{side}/qr/export.csv")
def export_csv(side: str, db: DB, user: Reader):
    _side(side)
    _ready(db)
    head, rows = sv.export_rows(db, side)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(head)
    w.writerows(rows)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="parts-{side}.csv"'})


@router.post("/{side}/qr/import")
async def import_post(request: Request, side: str, db: DB, user: Editor):
    _side(side)
    f = await request.form()
    up = f.get("file")
    if not up or not getattr(up, "filename", ""):
        return back(request, side, f"/{side}/qr/import", "Choose a CSV file first", "bad")
    raw = await up.read()
    if len(raw) > 5_000_000:
        return back(request, side, f"/{side}/qr/import", "That file is too big (5 MB max)", "bad")
    try:
        r = sv.import_csv(db, side, raw, _uname(user))
    except ValueError as e:
        db.rollback()
        return back(request, side, f"/{side}/qr/import", str(e), "bad")
    msg = f"Added {r['added']}, updated {r['updated']}."
    if r["boxes"]:
        msg += f" New boxes: {', '.join(r['boxes'][:8])}."
    if r["errors"]:
        msg += " Skipped: " + "; ".join(r["errors"][:5])
    return back(request, side, f"/{side}/qr/parts", msg, "warn" if r["errors"] else "ok")
