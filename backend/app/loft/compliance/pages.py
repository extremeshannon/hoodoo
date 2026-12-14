"""Loft compliance pages (/loft/compliance): dashboard, per-rig findings, AD/SB library (with manual add), life rules,
name mapping and the update-check inbox. Reading needs mfg.view; posts need mfg.admin; verifying a library entry and the
auto-out-of-service switch need an admin account."""
from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db
from app.forge.north_actions import actor
from app.forge.router import reader
from app.loft import service as sv
from app.loft.compliance import engine as en
from app.loft.compliance import watch as wt
from app.loft.pages import back, render
from app.models import User

router = APIRouter(prefix="/loft/compliance", include_in_schema=False)
editor = actor("mfg.admin")
Reader = Annotated[User, Depends(reader)]
Editor = Annotated[User, Depends(editor)]
DB = Annotated[Session, Depends(get_db)]
BASE = "/loft/compliance"
DOC_FIELDS = ["issuer", "doc_type", "number", "title", "issue_date", "effective_date", "revision", "category", "regulatory_status",
              "source_url", "file_path", "status", "mandatory", "slot", "mfr", "models", "dom_from", "dom_to", "cutter_dom_from",
              "cutter_dom_to", "sn_prefix", "sn_from", "sn_to", "sn_list", "also_slot", "also_mfr", "certainty", "deadline_kind",
              "deadline_date", "action", "notes", "superseded_by"]
DATE_F = {"issue_date", "effective_date", "dom_from", "dom_to", "cutter_dom_from", "cutter_dom_to", "deadline_date"}
INT_F = {"sn_from", "sn_to"}


def _name(u: User) -> str:
    return u.full_name or u.username or (u.email or "").split("@")[0]


def _ready(db: Session) -> None:
    if not en.available(db):
        raise HTTPException(status_code=503, detail="The compliance tables haven't been set up yet")


def page(request: Request, tpl: str, user: User, title: str, db: Session, **ctx):
    return render(request, f"compliance/{tpl}", "compliance", user, title=title, TONE=en.TONE, LABEL=en.LABEL, SLOTS=en.SLOTS,
                  SLOT_NAME=en.SLOT_NAME, can_edit=user.role in ("staff", "admin"), is_admin=user.role == "admin",
                  AUTO=en.auto_oos(db), N_NEW=len(wt.hits(db)), **ctx)


def _date(v) -> date | None:
    v = (v or "").strip()
    return date.fromisoformat(v) if v else None


# ------------------------------------------------------------------ dashboard
@router.get("")
def dashboard(request: Request, db: DB, user: Reader, show: str = ""):
    _ready(db)
    res = en.results(db)
    rigs = sv.rigs(db, active_only=True)
    for r in rigs:
        r["cmp"] = res.get(r["id"])
    order = {"ground": 0, "action": 1, "warn": 2, "info": 3, "ok": 4, None: 5}
    rigs.sort(key=lambda r: (order.get((r["cmp"] or {}).get("level")), r["label"]))
    if show:
        rigs = [r for r in rigs if (r["cmp"] or {}).get("level") == show]
    counts = {k: sum(1 for x in res.values() if x["level"] == k) for k in en.LEVELS}
    would = [r for r in sv.rigs(db, active_only=True) if (res.get(r["id"]) or {}).get("level") == "ground"]
    last = db.execute(text("SELECT max(checked_at) FROM loft.cmp_results")).scalar()
    return page(request, "dashboard", user, "AD/SB & Service Life", db, rigs=rigs, counts=counts, show=show, would=would,
                last=last, n_unmatched=len(en.unmatched(db)), n_docs=len(en.docs(db)),
                n_verified=len(en.docs(db, "Verified")), n_review=len(en.docs(db, "Needs review")), LOG=en.log(db, 15))


@router.post("/run")
def run_now(request: Request, db: DB, user: Editor):
    _ready(db)
    r = en.run(db)
    msg = f"Checked {r['checked']} rigs. {len(r['ground'])} with out-of-service findings."
    if r.get("changed"):
        msg += " Changed: " + ", ".join(f"{c['label']} ({'out of service' if c['change'] == 'out_of_service' else 'back in service'})" for c in r["changed"])
    return back(request, BASE, msg)


@router.post("/auto-oos")
async def toggle_auto(request: Request, db: DB, user: Editor):
    f = dict(await request.form())
    if user.role != "admin":
        return back(request, BASE, "Only the owner's admin account can change this.", "err")
    on = f.get("on") == "1"
    en.set_auto_oos(db, on, _name(user))
    r = en.run(db)
    return back(request, BASE, f"Automatic out of service is {'ON' if on else 'OFF'}."
                + (f" {len(r['changed'])} rig(s) changed." if r.get("changed") else ""))


# ------------------------------------------------------------------ one rig
@router.get("/rig/{rig_id}")
def rig_page(request: Request, rig_id: int, db: DB, user: Reader):
    _ready(db)
    r = sv.rig(db, rig_id)
    if not r:
        raise HTTPException(status_code=404)
    res = en.check_rig(db, r)
    return page(request, "rig", user, f"Compliance · {r['label']}", db, r=r, res=res, H=en.history(db, rig_id),
                DISPOSITIONS=en.DISPOSITIONS, riggers=sv.riggers(db))


@router.post("/rig/{rig_id}/disposition")
async def rig_disposition(request: Request, rig_id: int, db: DB, user: Editor):
    f = dict(await request.form())
    r = sv.rig(db, rig_id)
    if not r or f.get("disposition") not in en.DISPOSITIONS or not en.doc(db, f.get("ref", "")) or f.get("slot") not in en.SLOT_NAME:
        return back(request, f"{BASE}/rig/{rig_id}", "Choose a disposition.", "err")
    if f["disposition"] == "Not applicable" and not (f.get("note") or "").strip():
        return back(request, f"{BASE}/rig/{rig_id}#{f['ref']}", "Say why it's not applicable (e.g. serial not affected per vigil.aero).", "err")
    try:
        on = _date(f.get("done_on"))
    except ValueError:
        return back(request, f"{BASE}/rig/{rig_id}", "Bad date.", "err")
    en.add_disposition(db, rig_id, f["slot"], f.get("sn", ""), f["ref"], f["disposition"], (f.get("note") or "").strip()[:2000],
                       on, (f.get("rigger") or "").strip()[:160], _name(user))
    en.run(db, rig_id)
    return back(request, f"{BASE}/rig/{rig_id}", f"{f['ref']}: {f['disposition']} recorded.")


@router.post("/rig/{rig_id}/event")
async def rig_event(request: Request, rig_id: int, db: DB, user: Editor):
    f = dict(await request.form())
    r = sv.rig(db, rig_id)
    kinds = ("maintenance", "battery_replaced", "cutter_replaced", "life_extended")
    try:
        on, nd = _date(f.get("done_on")), _date(f.get("next_due"))
    except ValueError:
        return back(request, f"{BASE}/rig/{rig_id}", "Bad date.", "err")
    if not r or f.get("kind") not in kinds or not on:
        return back(request, f"{BASE}/rig/{rig_id}", "Pick what was done and when.", "err")
    if f["kind"] in ("battery_replaced", "life_extended") and not nd:
        return back(request, f"{BASE}/rig/{rig_id}", "Enter the new due / end date from the service card or manufacturer's letter.", "err")
    slot = f.get("slot") if f.get("slot") in ("harness", "reserve", "main", "aad") else "aad"
    if f["kind"] in ("battery_replaced", "cutter_replaced", "maintenance"):
        slot = "aad"
    en.add_event(db, rig_id, slot, r.get(f"{slot}_sn") or r.get("container_sn" if slot == "harness" else "") or "", f["kind"], on, nd,
                 (f.get("note") or "").strip()[:2000], _name(user))
    en.run(db, rig_id)
    return back(request, f"{BASE}/rig/{rig_id}", "Service event recorded.")


# ------------------------------------------------------------------ library
@router.get("/library")
def library(request: Request, db: DB, user: Reader, status: str = "", q: str = ""):
    _ready(db)
    return page(request, "library", user, "AD/SB Library", db, docs=en.docs(db, status, q), status=status, q=q,
                STATUSES=en.DOC_STATUSES, all_n=len(en.docs(db)))


@router.get("/library/new")
def library_new(request: Request, db: DB, user: Reader, hit: int = 0):
    _ready(db)
    d = {"status": "Needs review", "certainty": "possible", "deadline_kind": "next_repack", "models": []}
    if hit:
        h = next((x for x in wt.hits(db, "") if x["id"] == hit), None)
        if h:
            d.update({"title": h["title"], "source_url": h["url"], "issue_date": h["published"]})
    return page(request, "doc_edit", user, "Add AD / SB", db, d=d, new=True, hit=hit, **_doc_ctx(db))


@router.get("/library/{ref}")
def library_doc(request: Request, ref: str, db: DB, user: Reader, edit: int = 0):
    _ready(db)
    d = en.doc(db, ref)
    if not d:
        raise HTTPException(status_code=404)
    if edit:
        return page(request, "doc_edit", user, f"Edit {ref}", db, d=d, new=False, hit=0, **_doc_ctx(db))
    res = en.results(db)
    affected = []
    for rid, x in res.items():
        for i in x["items"]:
            if i.get("ref") == ref:
                affected.append({"rig_id": rid, "item": i})
    labels = {r["id"]: r["label"] for r in sv.rigs(db, active_only=True)}
    for a in affected:
        a["label"] = labels.get(a["rig_id"], f"Rig {a['rig_id']}")
    return page(request, "doc", user, f"{ref} · {d['title']}", db, d=d, H=en.doc_history(db, ref), affected=affected,
                DEADLINES=en.DEADLINES)


def _doc_ctx(db: Session) -> dict:
    return {"STATUSES": en.DOC_STATUSES, "DEADLINES": en.DEADLINES, "MODELS": en.known_models(db), "MFRS": en.Names(db).mfrs}


@router.post("/library/save")
async def library_save(request: Request, db: DB, user: Editor):
    f = await request.form()
    ref = (f.get("ref") or "").strip()
    new = not ref
    vals = {}
    try:
        for k in DOC_FIELDS:
            if k == "models":
                vals[k] = [m.strip() for m in (f.get("models") or "").split(",") if m.strip()]
            elif k == "mandatory":
                vals[k] = f.get("mandatory") == "1"
            elif k in DATE_F:
                vals[k] = _date(f.get(k))
            elif k in INT_F:
                v = (f.get(k) or "").strip()
                vals[k] = int(v) if v else None
            else:
                v = (f.get(k) or "").strip()
                vals[k] = v or None
    except ValueError as e:
        return back(request, f"{BASE}/library/{ref}?edit=1" if ref else f"{BASE}/library/new", f"Check the dates and numbers: {e}", "err")
    if not vals["title"]:
        return back(request, f"{BASE}/library/new", "A title is required.", "err")
    if vals["status"] not in en.DOC_STATUSES:
        vals["status"] = "Needs review"
    old = en.doc(db, ref) if ref else None
    if vals["status"] == "Verified" and user.role != "admin" and (not old or old["status"] != "Verified"):
        vals["status"] = old["status"] if old else "Needs review"
    vals["certainty"] = vals["certainty"] if vals["certainty"] in ("definite", "possible") else "possible"
    vals["deadline_kind"] = vals["deadline_kind"] if vals["deadline_kind"] in en.DEADLINES else "next_repack"
    if new:
        ref = en.next_ref(db)
        cols = ", ".join(DOC_FIELDS)
        db.execute(text(f"""INSERT INTO loft.cmp_docs (ref, {cols}, origin, created_by) VALUES (:ref, {', '.join(':' + k for k in DOC_FIELDS)},
                            :origin, :by)"""), {**vals, "ref": ref, "origin": "watch" if f.get("hit") else "manual", "by": _name(user)})
        en.log_doc(db, ref, "added", f"Added ({vals['status']})", _name(user))
        hit = (f.get("hit") or "").strip()
        if hit.isdigit():
            db.execute(text("""UPDATE loft.cmp_watch_hits SET status = 'Added to library', doc_ref = :r, handled_by = :u, handled_at = now()
                               WHERE id = :i"""), {"r": ref, "u": _name(user), "i": int(hit)})
    else:
        if not old:
            return back(request, f"{BASE}/library", "Unknown entry.", "err")
        changed = [k for k in DOC_FIELDS if (old.get(k) or None) != (vals[k] or None) and not (k == "models" and (old[k] or []) == vals[k])]
        sets = ", ".join(f"{k} = :{k}" for k in DOC_FIELDS)
        db.execute(text(f"UPDATE loft.cmp_docs SET {sets}, updated_at = now() WHERE ref = :ref"), {**vals, "ref": ref})
        if vals["status"] == "Verified" and old["status"] != "Verified":
            db.execute(text("UPDATE loft.cmp_docs SET verified_by = :u, verified_at = now() WHERE ref = :r"), {"u": _name(user), "r": ref})
        en.log_doc(db, ref, "edited", "Changed: " + (", ".join(changed) or "nothing"), _name(user))
    db.commit()
    en.run(db)
    return back(request, f"{BASE}/library/{ref}", f"{ref} saved. All rigs re-checked.")


# ------------------------------------------------------------------ life rules, names, update check
@router.get("/rules")
def rules(request: Request, db: DB, user: Reader):
    _ready(db)
    return page(request, "rules", user, "Service-Life Rules", db, rules=en.rules_list(db))


@router.get("/names")
def names(request: Request, db: DB, user: Reader):
    _ready(db)
    return page(request, "names", user, "Maker & Model Names", db, rows=en.unmatched(db), MODELS=en.known_models(db),
                MFRS=en.Names(db).mfrs)


@router.post("/names/map")
async def names_map(request: Request, db: DB, user: Editor):
    f = dict(await request.form())
    mfr = (f.get("mfr") or "").strip()
    if not mfr:
        return back(request, f"{BASE}/names", "Pick the maker.", "err")
    if (f.get("mfr_raw") or "").strip():
        en.add_alias(db, "mfr", f["mfr_raw"], mfr, None, _name(user))
    model = (f.get("model") or "").strip()
    if model and (f.get("model_raw") or "").strip():
        en.add_alias(db, "model", f["model_raw"], mfr, model, _name(user))
    en.run(db)
    return back(request, f"{BASE}/names", "Name mapped. All rigs re-checked.")


@router.get("/updates")
def updates(request: Request, db: DB, user: Reader, status: str = "New"):
    _ready(db)
    return page(request, "updates", user, "AD/SB Update Check", db, hits=wt.hits(db, status), status=status, sources=wt.sources(db))


@router.post("/updates/check")
def updates_check(request: Request, db: DB, user: Editor):
    _ready(db)
    r = wt.check(db)
    return back(request, f"{BASE}/updates", f"Checked {r['sources']} sources: {r['new']} new." + (f" {len(r['errors'])} source(s) failed." if r["errors"] else ""),
                "err" if r["errors"] and not r["new"] else "ok")


@router.post("/updates/{hid}/dismiss")
def updates_dismiss(request: Request, hid: int, db: DB, user: Editor):
    db.execute(text("UPDATE loft.cmp_watch_hits SET status = 'Dismissed', handled_by = :u, handled_at = now() WHERE id = :i"),
               {"u": _name(user), "i": hid})
    db.commit()
    return back(request, f"{BASE}/updates", "Dismissed (kept in the list under 'Dismissed').")
