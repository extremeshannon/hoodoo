"""JSON API for the Hoodoo Forge mobile app (loft staff on the go).

Same data and rules as the loft pages (app/loft/pages.py): reading needs mfg.view, every write needs mfg.admin.
Unlike the pages, this API takes ONLY a bearer token (POST /api/auth/token), never the browser session cookie,
so a web page can't ride a signed-in staff browser into these write endpoints.
"""
from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import text

from app.database import get_db
from app.deps import oauth2_scheme
from app.forge.router import _bearer_user
from app.loft import billing as bl
from app.loft import paylink
from app.loft import service as sv
from app.models import User
from app.mfg.deps import permission_codes, user_can

router = APIRouter(prefix="/loft", tags=["loft-mobile"])


def _need(code: str):
    def dep(db: Annotated[Session, Depends(get_db)], token: Annotated[str | None, Depends(oauth2_scheme)]) -> User:
        user = _bearer_user(db, token)
        if user is None:
            raise HTTPException(status_code=401, detail="Sign in again", headers={"WWW-Authenticate": "Bearer"})
        if user.role not in ("staff", "admin") or not user_can(permission_codes(db, user.id), code):
            raise HTTPException(status_code=403, detail="Your account can't do that in the loft")
        return user
    return dep


Reader = Annotated[User, Depends(_need("mfg.view"))]
Editor = Annotated[User, Depends(_need("mfg.admin"))]
DB = Annotated[Session, Depends(get_db)]


def _ready(db: Session) -> None:
    if not sv.available(db):
        raise HTTPException(status_code=503, detail="The loft records haven't been set up in this database")


def _name(user: User) -> str:
    return user.full_name or user.username or user.email.split("@")[0]


def _bad(e: Exception) -> HTTPException:
    return HTTPException(status_code=400, detail=str(e))


def out(x):
    return jsonable_encoder(x)


def _rig_brief(r: dict) -> dict:
    keys = ("id", "label", "owner", "owner_id", "is_dz_rig", "container", "container_sn", "reserve_name", "reserve_sn", "main_name", "aad_name",
            "reserve_packed", "reserve_due", "reserve_days", "reserve_rigger", "last_pack_job", "state", "out_of_service", "aad_battery_change_due",
            "is_active", "aad_installed", "gear_type", "aad_cutter_dom")
    return {k: r.get(k) for k in keys}


def _wo_brief(w: dict) -> dict:
    keys = ("id", "no", "status", "st", "prio", "priority", "customer", "customer_id", "rig_id", "rig_label", "service_labels", "services",
            "due_date", "overdue", "due_soon", "rigger_id", "rigger_name", "price_cents", "notes", "insp_status", "created_at", "completed_at",
            "invoice_id", "invoice_number", "billed")
    return {k: w.get(k) for k in keys}


# ------------------------------------------------------------------ who am I
@router.get("/me")
def me(db: DB, user: Reader):
    codes = permission_codes(db, user.id)
    return {"name": _name(user), "initials": sv.initials(_name(user)), "email": user.email, "role": user.role,
            "can_edit": user_can(codes, "mfg.admin")}


@router.get("/lookups")
def lookups(db: DB, user: Reader):
    _ready(db)
    return out({
        "services": [{"key": k, "label": l} for k, l in sv.SERVICES],
        "priorities": [{"key": k, "label": l, "tone": t} for k, l, t in sv.PRIORITIES],
        "statuses": [{"key": k, "label": l, "tone": t} for k, l, t in sv.STATUSES],
        "rates": [{"key": k, "label": l, "cents": c} for k, l, c in sv.RATES],
        "catalog": [{"key": c["code"], "label": c["name"], "cents": c["part_cents"] + c["service_cents"], "part_cents": c["part_cents"],
                     "service_cents": c["service_cents"], "service": c["service"], "category": c["category"],
                     "lines": [{"kind": x["kind"], "description": x["description"], "unit_cents": x["unit_cents"]} for x in bl.item_lines(c)]}
                    for c in bl.catalog(db)],
        "pay_methods": [{"key": k, "label": l} for k, l in bl.PAY_METHODS],
        "conditions": sv.CONDITIONS,
        "riggers": [{"id": g["id"], "name": g["name"], "cert": sv.cert_of(g)} for g in sv.riggers(db)],
        "customers": [{"id": c["id"], "name": c["name"], "email": c.get("email")} for c in sv.customers(db)],
    })


# ------------------------------------------------------------------ dashboard
@router.get("/dashboard")
def dashboard(db: DB, user: Reader):
    _ready(db)
    d = sv.dashboard(db)
    from app.hhio import service as hs
    return out({
        "n_rigs": d["n_rigs"], "status_counts": dict(d["st"]), "ok_pct": d["ok_pct"], "n_open_wo": d["n_open_wo"],
        "n_customers": d["n_customers"], "battery_due": d["battery_due"],
        "schedule": [{"label": l, "n": n} for l, n in d["sched"]],
        "upcoming": [_rig_brief(r) for r in d["upcoming"]],
        "recent_wo": [_wo_brief(w) for w in d["recent_wo"]],
        "inbox_count": hs.counts(db),
    })


# ------------------------------------------------------------------ rigs
@router.get("/rigs")
def rigs(db: DB, user: Reader, q: str = "", status: str = "", include_inactive: bool = False):
    _ready(db)
    rows = sv.rigs(db, active_only=not include_inactive)
    if status:
        rows = [r for r in rows if r["state"]["key"] == status]
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in " ".join(str(r.get(k) or "") for k in
                ("label", "owner", "container_sn", "reserve_name", "reserve_sn", "main_name", "harness_sn", "owner_email")).lower()]
    rows.sort(key=lambda r: (r["reserve_days"] is None, r["reserve_days"] if r["reserve_days"] is not None else 0))
    return out([_rig_brief(r) for r in rows])


@router.get("/rigs/{rig_id}")
def rig(rig_id: int, db: DB, user: Reader):
    _ready(db)
    r = sv.rig(db, rig_id)
    if not r:
        raise HTTPException(status_code=404, detail="Rig not found")
    full = {k: v for k, v in r.items() if k not in ("state",)}
    return out({"rig": {**full, "state": r["state"]}, "logbook": sv.logbook(db, rig_id=rig_id, limit=100),
                "work_orders": [_wo_brief(w) for w in sv.work_orders(db, rig_id=rig_id)],
                "compliance": _compliance(db, r)})


def _compliance(db, r: dict) -> dict | None:
    """AD/SB + service-life findings for the Hoodoo Forge app (same data as /loft/compliance/rig/{id})."""
    from app.loft.compliance import engine as cmp
    if not cmp.available(db):
        return None
    res = cmp.check_rig(db, r)
    return {"level": res["level"], "label": cmp.LABEL[res["level"]], "counts": res["counts"], "summary": res["summary"],
            "auto_out_of_service": cmp.auto_oos(db), "next_repack": res["next_repack"],
            "components": [{k: c.get(k) for k in ("slot", "slot_name", "mfr", "model", "mfr_raw", "model_raw", "sn", "dom", "cutter_dom")}
                           for c in res["components"]],
            "items": [{k: i.get(k) for k in ("slot", "kind", "ref", "level", "title", "message", "state", "due", "why", "action",
                                              "source_url", "verified")} for i in res["items"]]}


@router.get("/compliance")
def compliance_overview(db: DB, user: Reader):
    """Latest AD/SB + service-life status of every active rig (stored by the nightly / on-save check)."""
    _ready(db)
    from app.loft.compliance import engine as cmp
    if not cmp.available(db):
        return out({"available": False, "rigs": []})
    res = cmp.results(db)
    rows = []
    for r in sv.rigs(db, active_only=True):
        c = res.get(r["id"])
        rows.append({"id": r["id"], "label": r["label"], "owner": r["owner"], "out_of_service": r.get("out_of_service"),
                     "out_of_service_reason": r.get("out_of_service_reason"), "level": c["level"] if c else None,
                     "label_level": cmp.LABEL[c["level"]] if c else "Not checked", "n_ground": c["n_ground"] if c else 0,
                     "n_action": c["n_action"] if c else 0, "n_warn": c["n_warn"] if c else 0, "summary": c["summary"] if c else ""})
    order = {"ground": 0, "action": 1, "warn": 2, "info": 3, "ok": 4, None: 5}
    rows.sort(key=lambda x: (order[x["level"]], x["label"]))
    return out({"available": True, "auto_out_of_service": cmp.auto_oos(db), "rigs": rows})


# ------------------------------------------------------------------ work orders
@router.get("/work-orders")
def work_orders(db: DB, user: Reader, status: str = "", q: str = ""):
    _ready(db)
    rows = sv.work_orders(db, status=status)
    if q:
        ql = q.lower()
        rows = [w for w in rows if ql in " ".join(str(w.get(k) or "") for k in ("no", "customer", "rig_label", "service_labels", "rigger_name", "harness_sn")).lower()]
    return out([_wo_brief(w) for w in rows])


@router.get("/work-orders/{wid}")
def work_order(wid: int, db: DB, user: Reader):
    _ready(db)
    w = sv.work_order(db, wid)
    if not w:
        raise HTTPException(status_code=404, detail="Work order not found")
    r = sv.rig(db, w["rig_id"]) if w["rig_id"] else None
    insp = sv._one(db, "SELECT id, kind, status, signed_at, rigger_name, record_id FROM loft.inspections WHERE work_order_id = :w ORDER BY id DESC LIMIT 1",
                   {"w": wid})
    from app.loft import wo_extras as wx
    return out({"work_order": _wo_brief(w), "rig": _rig_brief(r) if r else None, "inspection": insp,
                "lines": [_line(x) for x in bl.lines(db, wid)], "events": bl.events(db, wid)[:30],
                "locked_by_invoice": bl.invoice_lock(db, w),
                "photos": [{"id": p["id"], "url": f"/api/loft/wo-photos/{p['id']}", "caption": p["caption"], "by": p["by_name"],
                            "at": p["created_at"]} for p in wx.photos(db, wid)],
                "updates": [{"id": u["id"], "body": u["body"], "by": u["by_name"], "at": u["created_at"], "pushed": u["pushed"],
                             "emailed": u["emailed"]} for u in wx.updates(db, wid)],
                "quick_updates": wx.QUICK})


def _by(user: User) -> str:
    return user.full_name or user.email or "Staff"


@router.post("/work-orders/{wid}/photos")
async def wo_photo_add(wid: int, db: DB, user: Editor, photo: UploadFile = File(...), caption: str = Form("")):
    """A photo of the job from the Forge app (staff only; customers don't see these)."""
    from app.loft import wo_extras as wx
    if not sv.work_order(db, wid):
        raise HTTPException(status_code=404, detail="Work order not found")
    try:
        pid = wx.add_photo(db, wid, await photo.read(), photo.filename or "", caption, _by(user))
    except ValueError as e:
        raise _bad(e)
    return {"ok": True, "id": pid, "url": f"/api/loft/wo-photos/{pid}"}


@router.get("/wo-photos/{pid}")
def wo_photo_get(pid: int, db: DB, user: Reader):
    from app.loft import wo_extras as wx
    p = wx.photo_file(db, pid)
    if not p:
        raise HTTPException(status_code=404)
    return FileResponse(p, headers={"Cache-Control": "private, max-age=86400"})


@router.delete("/wo-photos/{pid}")
def wo_photo_delete(pid: int, db: DB, user: Editor):
    from app.loft import wo_extras as wx
    if wx.delete_photo(db, pid, _by(user)) is None:
        raise HTTPException(status_code=404)
    return {"ok": True}


class UpdateBody(BaseModel):
    body: str = Field(min_length=1, max_length=500)
    email: bool = True


@router.post("/work-orders/{wid}/updates")
def wo_update(wid: int, b: UpdateBody, db: DB, user: Editor):
    """A note to the customer ("Reserve packed, ready for pickup"): My Loft + HHIO app, phone push, and email when asked."""
    from app.loft import wo_extras as wx
    try:
        r = wx.add_update(db, wid, b.body, _by(user), email=b.email)
    except ValueError as e:
        raise _bad(e)
    return {"ok": True, **r, "message": wx.summary(r)}


def _line(x: dict) -> dict:
    return {"code": x["code"], "kind": x.get("kind", "service"), "description": x["description"], "qty": float(x["qty"]), "unit_cents": x["unit_cents"], "amount_cents": x["amount_cents"]}


class NewWorkOrder(BaseModel):
    customer_id: int | None = None
    rig_id: int | None = None
    services: list[str] = Field(default_factory=list)
    rates: list[str] = Field(default_factory=list)
    priority: str = "med"
    due_date: date | None = None
    rigger_id: int | None = None
    notes: str = ""
    price: float | None = None


@router.post("/work-orders")
def create_work_order(body: NewWorkOrder, db: DB, user: Editor):
    _ready(db)
    try:
        lines = bl.lines_from_rates(body.rates, db)
        if not lines and body.price is not None:
            lines = bl.parse_lines(["custom"], ["Loft work"], ["1"], [str(body.price)], db=db)
        services = bl.services_from(lines, body.services, db)
        wid = sv.create_work_order(db, customer_id=body.customer_id, rig_id=body.rig_id, services=services, priority=body.priority,
                                   due=body.due_date, rigger_id=body.rigger_id, notes=body.notes, price_cents=None, user_name=_name(user))
        bl.set_lines_on_new(db, wid, lines, _name(user))
    except ValueError as e:
        raise _bad(e)
    return {"id": wid, "no": sv.wo_no(wid)}


class LineIn(BaseModel):
    code: str = "custom"
    kind: str = "service"
    description: str = Field(default="", max_length=300)
    qty: float = 1
    unit_cents: int | None = None


class EditWorkOrder(BaseModel):
    customer_id: int | None = None
    rig_id: int | None = None
    services: list[str] = Field(default_factory=list)
    priority: str = "med"
    due_date: date | None = None
    rigger_id: int | None = None
    notes: str = ""
    lines: list[LineIn] = Field(default_factory=list)


@router.put("/work-orders/{wid}")
def edit_work_order(wid: int, body: EditWorkOrder, db: DB, user: Editor):
    """Edit mode: replaces the work order's details and line items (blocked once it's on a sent invoice)."""
    _ready(db)
    try:
        lines = bl.parse_lines([x.code for x in body.lines], [x.description for x in body.lines], [str(x.qty) for x in body.lines],
                               ["" if x.unit_cents is None else str(x.unit_cents / 100) for x in body.lines], [x.kind for x in body.lines], db=db)
        bl.update_work_order(db, wid, customer_id=body.customer_id, rig_id=body.rig_id, services=body.services, priority=body.priority,
                             due=body.due_date, rigger_id=body.rigger_id, notes=body.notes, new_lines=lines, by=_name(user))
    except ValueError as e:
        db.rollback()
        raise _bad(e)
    return out({"ok": True, "lines": [_line(x) for x in bl.lines(db, wid)]})


class StatusBody(BaseModel):
    status: str


@router.post("/work-orders/{wid}/status")
def work_order_status(wid: int, body: StatusBody, db: DB, user: Editor):
    if not sv.work_order(db, wid):
        raise HTTPException(status_code=404, detail="Work order not found")
    try:
        sv.set_wo_status(db, wid, body.status)
    except ValueError as e:
        raise _bad(e)
    return {"ok": True}


# ------------------------------------------------------------------ inspection & packing sign-off
def _steps(i: dict) -> list[dict]:
    return [{"key": k, "label": l} for k, l in sv.CHECKLIST
            if not (i["kind"] != "reserve" and k == "reserve_pack") and not (i["kind"] == "reserve" and k == "main_pack")]


@router.post("/work-orders/{wid}/inspection")
def open_inspection(wid: int, db: DB, user: Editor):
    """Open (or start) the inspection for a work order. Starting one moves the work order to In Progress."""
    _ready(db)
    w = sv.work_order(db, wid)
    if not w:
        raise HTTPException(status_code=404, detail="Work order not found")
    if not w["rig_id"]:
        raise HTTPException(status_code=400, detail="Link a rig to this work order before inspecting (on the website).")
    i = sv.inspection_for(db, wid)
    r = sv.rig(db, w["rig_id"])
    from app.loft import checklists as ck
    if r and ck.ensure_started(db, i, r):
        i = sv.inspection_for(db, wid)
    return out({"inspection": i, "steps": _steps(i), "rig": _rig_brief(r) if r else None, "work_order": _wo_brief(sv.work_order(db, wid)),
                "checklist": ck.payload(db, i, r) if r else None})


class InspectionBody(BaseModel):
    checklist: dict[str, bool] = Field(default_factory=dict)
    main: dict[str, str] = Field(default_factory=dict)
    reserve: dict[str, str] = Field(default_factory=dict)
    harness: dict[str, str] = Field(default_factory=dict)
    aad: dict[str, str] = Field(default_factory=dict)
    findings: str = ""
    rigger_id: int | None = None


_KEYS = {"main": ["model", "sn", "dom", "condition", "trim", "porosity"],
         "reserve": ["model", "sn", "dom", "condition", "porosity", "action", "seal"],
         "harness": ["condition", "webbing", "stitching", "hardware", "three_ring", "closing_loop"],
         "aad": ["model", "sn", "battery_due", "self_test"]}


def _data(b: InspectionBody) -> dict:
    pick = lambda d, keys: {k: str(d.get(k) or "").strip()[:200] for k in keys}  # noqa: E731
    return {"checklist": {k: True for k, v in b.checklist.items() if v and k in dict(sv.CHECKLIST)},
            "main": pick(b.main, _KEYS["main"]), "reserve": pick(b.reserve, _KEYS["reserve"]),
            "harness": pick(b.harness, _KEYS["harness"]), "aad": pick(b.aad, _KEYS["aad"]),
            "findings": b.findings[:4000], "rigger_id": b.rigger_id}


@router.put("/inspections/{iid}")
def save_inspection(iid: int, body: InspectionBody, db: DB, user: Editor):
    try:
        sv.save_inspection(db, iid, _data(body))
    except ValueError as e:
        raise _bad(e)
    return {"ok": True}


@router.post("/inspections/{iid}/sign")
def sign_inspection(iid: int, body: InspectionBody, db: DB, user: Editor):
    """Save, then sign: writes the locked loft record and completes the work order."""
    try:
        sv.save_inspection(db, iid, _data(body))
        rec = sv.complete_inspection(db, iid, _name(user))
    except ValueError as e:
        db.rollback()
        raise _bad(e)
    return {"ok": True, "record_id": rec}


# ------------------------------------------------------------------ approved MDC reserve checklists (RG-005 / RG-006 / RG-013)
class ChecklistBody(BaseModel):
    results: dict[str, dict] = Field(default_factory=dict)  # {item_id: {"r": "ok"|"na"|"fail", "v": value, "n": note}}
    aad_installed: bool = False
    findings: str = ""
    rigger_id: int | None = None


class SwitchBody(BaseModel):
    doc: str


def _run(db: Session, iid: int):
    i = db.execute(text("SELECT * FROM loft.inspections WHERE id = :id"), {"id": iid}).mappings().first()
    if not i:
        raise HTTPException(status_code=404, detail="Inspection not found")
    i = dict(i)
    return i, sv.rig(db, i["rig_id"])


@router.get("/inspections/{iid}/checklist")
def checklist_get(iid: int, db: DB, user: Reader):
    from app.loft import checklists as ck
    i, r = _run(db, iid)
    return out(ck.payload(db, i, r) or {})


@router.post("/inspections/{iid}/checklist/doc")
def checklist_switch(iid: int, body: SwitchBody, db: DB, user: Editor):
    from app.loft import checklists as ck
    try:
        ck.start(db, iid, body.doc)
    except ValueError as e:
        raise _bad(e)
    i, r = _run(db, iid)
    return out(ck.payload(db, i, r))


@router.put("/inspections/{iid}/checklist")
def checklist_save(iid: int, body: ChecklistBody, db: DB, user: Editor):
    from app.loft import checklists as ck
    i, r = _run(db, iid)
    try:
        ck.save(db, i, r, results=body.results, aad_installed=body.aad_installed, findings=body.findings, rigger_id=body.rigger_id)
    except ValueError as e:
        raise _bad(e)
    i, r = _run(db, iid)
    return out(ck.payload(db, i, r))


@router.post("/inspections/{iid}/checklist/sign")
def checklist_sign(iid: int, body: ChecklistBody, db: DB, user: Editor):
    """Save, then sign: every item that applies must be OK or N/A; writes the locked loft record and completes the WO."""
    from app.loft import checklists as ck
    i, r = _run(db, iid)
    try:
        ck.save(db, i, r, results=body.results, aad_installed=body.aad_installed, findings=body.findings, rigger_id=body.rigger_id)
        rec = ck.sign(db, iid, _name(user))
    except ValueError as e:
        db.rollback()
        raise _bad(e)
    return {"ok": True, "record_id": rec}


# ------------------------------------------------------------------ website inbox (heres-hopin-it-opens.com)
@router.get("/inbox")
def inbox(db: DB, user: Reader):
    _ready(db)
    from app.hhio import service as hs
    box = hs.inbox(db)
    pend = [{k: p.get(k) for k in ("id", "name", "email", "phone", "login_email", "login_name", "login_created", "n_rigs")} for p in box["pending"]]
    return out({"requests": box["requests"], "messages": box["messages"], "pending": pend, "spam": box["spam"],
                "n_new": box["n_new"], "n_unread": box["n_unread"]})


@router.post("/inbox/spam/{kind}/{item_id}/{action}")
def inbox_spam(kind: str, item_id: int, action: str, db: DB, user: Editor):
    """Move a website message or gear request to Spam ("spam") or back to the inbox ("not-spam")."""
    from app.hhio import service as hs
    if action not in ("spam", "not-spam"):
        raise HTTPException(status_code=404)
    try:
        hs.set_spam(db, kind, item_id, action == "spam", _name(user))
    except ValueError:
        raise HTTPException(status_code=404)
    return {"ok": True}


@router.post("/inbox/requests/{qid}/{action}")
def inbox_request(qid: int, action: str, db: DB, user: Editor):
    from app.hhio import service as hs
    try:
        if action == "accept":
            wid = hs.accept_request(db, qid, _name(user))
            return {"ok": True, "work_order_id": wid, "no": sv.wo_no(wid)}
        if action == "decline":
            hs.decline_request(db, qid, _name(user))
            return {"ok": True}
    except ValueError as e:
        db.rollback()
        raise _bad(e)
    raise HTTPException(status_code=404)


@router.post("/inbox/messages/{mid}/read")
def inbox_read(mid: int, db: DB, user: Editor):
    from app.hhio import service as hs
    hs.mark_read(db, mid)
    return {"ok": True}


@router.post("/inbox/accounts/{cid}/{action}")
def inbox_account(cid: int, action: str, db: DB, user: Editor):
    from app.hhio import service as hs
    if action not in ("confirm", "reject"):
        raise HTTPException(status_code=404)
    hs.confirm_link(db, cid, action == "confirm")
    return {"ok": True}


# ------------------------------------------------------------------ customers & logbook
@router.get("/customers")
def customers(db: DB, user: Reader, q: str = "", include_inactive: bool = False):
    _ready(db)
    cs = sv.customers(db, include_inactive=include_inactive)
    if q:
        ql = q.lower()
        cs = [c for c in cs if ql in " ".join(str(c.get(k) or "") for k in ("name", "email", "phone", "cno")).lower()]
    keys = ("id", "name", "email", "phone", "is_active", "cno", "n_rigs", "n_open", "next_due", "state", "initials", "portal_status")
    return out([{k: c.get(k) for k in keys} for c in cs])


@router.get("/customers/{cid}")
def customer(cid: int, db: DB, user: Reader):
    _ready(db)
    c = sv.customer(db, cid)
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found")
    keys = ("id", "name", "email", "phone", "address", "notes", "is_active", "cno", "portal_status", "n_rigs", "n_inactive_rigs")
    rigs = sv.rigs(db, owner_id=cid, active_only=bool(c["is_active"]))
    return out({"customer": {k: c.get(k) for k in keys}, "rigs": [_rig_brief(r) for r in rigs],
                "work_orders": [_wo_brief(w) for w in sv.work_orders(db, customer_id=cid)],
                "records": [{k: r.get(k) for k in ("id", "pack_date", "due_date", "kind", "record_type", "rig_label", "by_name", "service_performed")}
                            for r in sv.records(db, owner_id=cid, limit=50)]})


@router.get("/logbook")
def logbook(db: DB, user: Reader, q: str = "", kind: str = "", limit: int = 200):
    _ready(db)
    items = sv.logbook(db, limit=min(max(limit, 1), 1000))
    if kind:
        items = [i for i in items if i["rtype"] == kind]
    if q:
        ql = q.lower()
        items = [i for i in items if ql in f"{i['rig']} {i['owner']} {i['summary']} {i['by']}".lower()]
    return out(items[:limit])


# ------------------------------------------------------------------ active / inactive
class ActiveBody(BaseModel):
    active: bool
    rigs_too: bool = False  # customers only: also change their rigs (the app must ask first)


@router.post("/customers/{cid}/active")
def customer_active(cid: int, body: ActiveBody, db: DB, user: Editor):
    try:
        n = sv.set_customer_active(db, cid, body.active, rigs_too=body.rigs_too)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return {"ok": True, "rigs_changed": n}


@router.post("/rigs/{rig_id}/active")
def rig_active(rig_id: int, body: ActiveBody, db: DB, user: Editor):
    try:
        sv.set_rig_active(db, rig_id, body.active)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return {"ok": True}


# ------------------------------------------------------------------ invoices & Loft Financials
def _inv_brief(i: dict) -> dict:
    keys = ("id", "invoice_number", "customer_id", "customer", "status", "st", "overdue", "issued_on", "due_date", "subtotal_cents", "tax_cents",
            "amount_cents", "paid_cents", "balance_cents", "sent_at", "sent_to", "n_wo", "description")
    return {k: i.get(k) for k in keys}


@router.get("/financials")
def financials(db: DB, user: Reader):
    _ready(db)
    f = bl.financials(db)
    return out({k: f[k] for k in ("outstanding", "n_unpaid", "overdue", "n_overdue", "billed_month", "collected_month", "ready_total", "n_ready", "n_drafts")}
               | {"ready": [{"customer_id": g["customer_id"], "customer": g["customer"], "total_cents": g["total_cents"],
                             "work_orders": [{"id": w["id"], "no": w["no"], "rig_label": w["rig_label"], "total_cents": w["total_cents"]} for w in g["wos"]]}
                            for g in f["ready"]]})


@router.get("/invoices")
def list_invoices(db: DB, user: Reader, status: str = "", customer_id: int | None = None):
    _ready(db)
    return out([_inv_brief(i) for i in bl.invoices(db, status=status, customer_id=customer_id)])


@router.get("/invoices/{iid}")
def get_invoice(iid: int, db: DB, user: Reader):
    inv = bl.invoice(db, iid)
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return out(_inv_brief(inv) | {"notes": inv.get("notes"), "terms": inv.get("terms"), "tax_label": inv.get("tax_label"),
               "groups": [{"work_order_id": g["work_order_id"], "no": g["no"], "rig_label": g.get("rig_label"),
                           "lines": [{"description": l["description"], "qty": l["qty_s"], "unit_cents": l["unit_cents"], "amount_cents": l["amount_cents"]} for l in g["lines"]]}
                          for g in inv["groups"]],
               "payments": inv["payments"], "events": inv["events"][:30], "pay_url": paylink.pay_url(inv),
               "pay_online": paylink.payable(db, inv)})


class NewInvoice(BaseModel):
    customer_id: int
    work_order_ids: list[int]
    notes: str = Field(default="", max_length=2000)


@router.post("/invoices")
def create_invoice(body: NewInvoice, db: DB, user: Editor):
    try:
        iid = bl.create_invoice(db, body.customer_id, body.work_order_ids, _name(user), body.notes)
    except ValueError as e:
        db.rollback()
        raise _bad(e)
    inv = bl.invoice(db, iid)
    return {"id": iid, "invoice_number": inv["invoice_number"]}


class SendBody(BaseModel):
    to: str | None = None


@router.post("/invoices/{iid}/send")
def send_invoice(iid: int, body: SendBody, db: DB, user: Editor):
    try:
        ok, msg = bl.send_invoice(db, iid, _name(user), to=body.to)
    except ValueError as e:
        db.rollback()
        raise _bad(e)
    return {"emailed": ok, "message": msg}


class PaymentBody(BaseModel):
    amount_cents: int
    method: str = "other"
    received_on: date | None = None
    reference: str = Field(default="", max_length=120)
    notes: str = Field(default="", max_length=2000)


@router.post("/invoices/{iid}/payments")
def add_payment(iid: int, body: PaymentBody, db: DB, user: Editor):
    try:
        bl.record_payment(db, iid, amount_cents=body.amount_cents, method=body.method, received_on=body.received_on or sv.today(),
                          reference=body.reference, notes=body.notes, by=_name(user))
    except ValueError as e:
        db.rollback()
        raise _bad(e)
    return out(_inv_brief(bl.invoice(db, iid)))


class VoidBody(BaseModel):
    reason: str = Field(default="", max_length=300)


@router.post("/invoices/{iid}/void")
def void_invoice(iid: int, body: VoidBody, db: DB, user: Editor):
    try:
        bl.void_invoice(db, iid, _name(user), body.reason)
    except ValueError as e:
        db.rollback()
        raise _bad(e)
    return {"ok": True}
