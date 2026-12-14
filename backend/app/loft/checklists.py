"""Operational reserve-packing checklists, built from Maintenance Development Center (MDC) documents.

Only documents in OPERATIONAL can run on real work orders, and only at a revision the owner approved on the MDC
(the latest 'Approved' decision in mdc_approvals). When a document gets a new, not-yet-approved revision, riggers keep
using the last approved one from the MDC archive. Owner-proposed additions (mdc_additions) are never included: they
are not part of an approved revision until folded into the JSON.

Per-item results live on loft.inspections.mdc_results: {item_id: {"r": "ok"|"na"|"fail", "v": value, "n": note}}.
"""
from __future__ import annotations

import re
from datetime import date

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.loft.mdc import store as mdc

# Owner authorization 2026-12-14 ("Approved lets get these implemented"): these three only.
OPERATIONAL = {
    "HHIO-RG-005": "Sport reserve",
    "HHIO-RG-006": "UPT Sigma tandem reserve",
    "HHIO-RG-013": "Pilot emergency reserve",
}
RESULTS = [("ok", "Done / OK"), ("na", "N/A"), ("fail", "Not OK")]
AAD_REQUIRED_TYPES = {"tandem", "student"}
GEAR_TYPES = [("", "Sport / personal"), ("student", "Student"), ("rental", "Rental"), ("tandem", "Tandem"), ("pilot_rig", "Pilot emergency")]

# Intake items whose value is a rig field. Matched on the item text (the same wording is shared by all three docs).
_FIELD_RULES = [
    (r"^container/harness: manufacturer", "harness_mfr", "text"),
    (r"^container/harness: model", "harness_model", "text"),
    (r"^container/harness: serial", "harness_sn", "text"),
    (r"^container/harness: date of manufacture", "harness_dom", "date"),
    (r"^reserve: manufacturer", "reserve_mfr", "text"),
    (r"^reserve: model", "reserve_model", "text"),
    (r"^reserve: serial", "reserve_sn", "text"),
    (r"^reserve: date of manufacture", "reserve_canopy_dom", "date"),
    (r"^aad: manufacturer", "aad_mfr", "text"),
    (r"^aad: model", "aad_model", "text"),
    (r"^aad: serial", "aad_sn", "text"),
    (r"^aad: date of manufacture", "aad_dom", "date"),
    (r"^aad: battery", "aad_battery_change_due", "date"),
    (r"^aad: cutter", "aad_cutter_dom", "date"),
    (r"^vigil aad: find and record the cutter", "aad_cutter_dom", "date"),
]
DATE_FIELDS = {f for _, f, t in _FIELD_RULES if t == "date"}


def aad_required(r: dict) -> bool:
    return bool(r.get("is_tandem")) or (r.get("gear_type") or "") in AAD_REQUIRED_TYPES


def is_vigil(r: dict, vals: dict | None = None) -> bool:
    vals = vals or {}
    s = " ".join(str(x or "") for x in (vals.get("aad_mfr"), vals.get("aad_model"), r.get("aad_mfr"), r.get("aad_model"), r.get("aad")))
    return "vigil" in s.lower()


def suggest_doc(r: dict) -> str:
    gt = (r.get("gear_type") or "").lower()
    if gt == "tandem" or r.get("is_tandem"):
        return "HHIO-RG-006"
    mfr = (r.get("harness_mfr") or "").lower()
    if gt == "pilot_rig" or any(k in mfr for k in ("para-phernalia", "national", "strong")):
        return "HHIO-RG-013"
    return "HHIO-RG-005"


def _decisions(db: Session, doc_id: str) -> dict[str, str]:
    """Latest decision per revision for a document."""
    out: dict[str, str] = {}
    for a in sorted(mdc.approvals(db, doc_id), key=lambda a: a["created_at"]):
        out[a["doc_revision"]] = a["decision"]
    return out


def approved_doc(db: Session, doc_id: str, revision: str | None = None) -> dict | None:
    """The approved revision of an operational doc (latest approved, or a specific one for a run already started)."""
    if doc_id not in OPERATIONAL:
        return None
    cur = mdc.doc(doc_id)
    if not cur:
        return None
    dec = _decisions(db, doc_id)
    if revision is None:
        ok = sorted((r for r, d in dec.items() if d == "Approved"), key=lambda r: int(r) if r.isdigit() else 0)
        if not ok:
            return None
        revision = ok[-1]
    elif dec.get(revision) != "Approved":
        return None
    if cur["revision"] == revision:
        return cur
    return mdc.archived(doc_id).get(revision)


def available_docs(db: Session) -> list[dict]:
    out = []
    for did, label in OPERATIONAL.items():
        d = approved_doc(db, did)
        if d:
            out.append({"id": did, "label": label, "title": d["title"], "revision": d["revision"]})
    return out


def _kind(item: dict, sec: dict) -> dict:
    t = (item.get("text") or "").strip()
    tl = t.lower()
    k = {"field": None, "ftype": None, "aad": False, "vigil": False, "toggle": False, "cmp": False, "seal": False}
    for pat, f, ft in _FIELD_RULES:
        if re.search(pat, tl):
            k["field"], k["ftype"] = f, ft
            break
    if tl.startswith("aad installed"):
        k["toggle"] = True
    if tl.startswith("aad") or tl.startswith("vigil aad") or "aad" in (sec.get("title") or "").lower():
        k["aad"] = True
    if "vigil" in tl:
        k["vigil"] = True
    if "ad/sb" in tl or "service-life" in tl or "service life" in tl:
        k["cmp"] = True
    if "seal symbol" in tl:
        k["seal"] = True
    return k


def build(db: Session, d: dict, r: dict, insp: dict) -> list[dict]:
    """Sections with items annotated for this rig and run (what applies, current value, result)."""
    res = insp.get("mdc_results") or {}
    aad_on = insp.get("aad_installed")
    if aad_on is None:
        aad_on = bool(r.get("aad_installed"))
    if aad_required(r):
        aad_on = True
    vals = {k: (v.get("v") if isinstance(v, dict) else None) for k, v in res.items()}
    field_vals = {}
    secs = []
    for s in d.get("sections", []):
        items = []
        for it in s.get("items", []):
            if it.get("status", "active") != "active":
                continue
            k = _kind(it, s)
            applies = True
            why = ""
            if k["aad"] and not k["toggle"] and not aad_on:
                applies, why = False, "No AAD installed"
            if applies and k["vigil"] and not is_vigil(r, field_vals):
                applies, why = False, "Not a Vigil"
            cur = res.get(it["id"]) or {}
            v = cur.get("v")
            if k["field"] and v in (None, ""):
                rv = r.get(k["field"])
                v = rv.isoformat() if isinstance(rv, date) else (rv or "")
            if k["field"] and v:
                field_vals[k["field"]] = v
            items.append({**it, **k, "applies": applies, "why": why, "r": cur.get("r") or "", "n": cur.get("n") or "",
                          "v": v or "", "on_file": r.get(k["field"]) if k["field"] else None})
        if items:
            secs.append({"key": s.get("key"), "title": s.get("title"), "items": items})
    return secs, aad_on


def tally(secs: list[dict]) -> dict:
    app = [i for s in secs for i in s["items"] if i["applies"] and not i["toggle"]]
    return {"total": len(app), "done": sum(1 for i in app if i["r"]), "fail": [i for i in app if i["r"] == "fail"],
            "open": [i for i in app if not i["r"]]}


def start(db: Session, iid: int, doc_id: str) -> None:
    d = approved_doc(db, doc_id)
    if not d:
        raise ValueError("That checklist is not approved for use")
    cur = db.execute(text("SELECT status, mdc_doc FROM loft.inspections WHERE id = :id"), {"id": iid}).mappings().first()
    if not cur or cur["status"] == "complete":
        raise ValueError("This inspection is signed and locked")
    keep = cur["mdc_doc"] == doc_id
    db.execute(text("""UPDATE loft.inspections SET mdc_doc = :d, mdc_revision = :rev,
                       mdc_results = CASE WHEN :keep THEN mdc_results ELSE NULL END, updated_at = now() WHERE id = :id"""),
               {"d": doc_id, "rev": d["revision"], "keep": keep, "id": iid})
    db.commit()


def parse_form(form, secs: list[dict]) -> dict:
    out = {}
    for s in secs:
        for i in s["items"]:
            iid = i["id"]
            row = {"r": (form.get(f"r__{iid}") or "").strip(), "n": (form.get(f"n__{iid}") or "").strip()[:500]}
            if i["field"]:
                row["v"] = (form.get(f"v__{iid}") or "").strip()[:120]
            if row["r"] not in ("", "ok", "na", "fail"):
                row["r"] = ""
            if any(row.values()):
                out[iid] = row
    return out


def problems(db: Session, secs: list[dict], aad_on: bool, r: dict) -> list[str]:
    """Reasons the run can't be signed yet (empty list = ready)."""
    out = []
    t = tally(secs)
    if t["open"]:
        i = t["open"][0]
        out.append(f"{len(t['open'])} item(s) still open, first: {i['id'].rsplit('-', 2)[-2]}-{i['id'].rsplit('-', 1)[-1]} {i['text']}")
    if t["fail"]:
        i = t["fail"][0]
        out.append(f"{len(t['fail'])} item(s) marked Not OK, first: {i['text']}. Fix and re-check before signing.")
    for s in secs:
        for i in s["items"]:
            if not i["applies"] or not i["field"] or i["r"] != "ok":
                continue
            if not i["v"]:
                out.append(f"Enter a value for: {i['text']}")
            elif i["ftype"] == "date":
                try:
                    date.fromisoformat(i["v"])
                except ValueError:
                    out.append(f"Not a date: {i['text']}")
    if aad_on and is_vigil(r) and not any(i["field"] == "aad_cutter_dom" and i["applies"] and i["v"] for s in secs for i in s["items"]):
        out.append("Vigil AAD: record the cutter date of manufacture")
    return out


def write_back(db: Session, rig_id: int, secs: list[dict], aad_on: bool) -> None:
    """On signing, the verified intake values become the rig's record (and the AAD toggle with them)."""
    vals = {}
    for s in secs:
        for i in s["items"]:
            if i["applies"] and i["field"] and i["r"] == "ok" and i["v"]:
                vals[i["field"]] = date.fromisoformat(i["v"]) if i["field"] in DATE_FIELDS else i["v"]
    sets = ", ".join(f"{k} = :{k}" for k in vals)
    db.execute(text(f"UPDATE loft.rigs SET aad_installed = :aad{', ' + sets if sets else ''}, updated_at = now() WHERE id = :id"),
               {**vals, "aad": aad_on, "id": rig_id})


def clean_results(raw: dict, secs: list[dict]) -> dict:
    """Keep only known items and allowed values (used for app/API input)."""
    ids = {i["id"]: i for s in secs for i in s["items"]}
    out = {}
    for k, v in (raw or {}).items():
        if k not in ids or not isinstance(v, dict):
            continue
        row = {"r": str(v.get("r") or "").strip(), "n": str(v.get("n") or "").strip()[:500]}
        if row["r"] not in ("", "ok", "na", "fail"):
            row["r"] = ""
        if ids[k]["field"]:
            row["v"] = str(v.get("v") or "").strip()[:120]
        if any(row.values()):
            out[k] = row
    return out


def save(db: Session, i: dict, r: dict, *, results: dict | None = None, form=None, aad_installed: bool, findings: str,
         rigger_id: int | None) -> dict:
    """Save a run's results. Pass `form` (web) or `results` (app). Returns the approved doc it runs against."""
    import json
    if i["status"] == "complete":
        raise ValueError("This checklist is signed and locked")
    d = approved_doc(db, i["mdc_doc"], i["mdc_revision"]) if i.get("mdc_doc") else None
    if not d:
        raise ValueError("This checklist revision is no longer approved. Pick the checklist again.")
    aad_on = aad_required(r) or bool(aad_installed)
    secs, _ = build(db, d, r, {**i, "aad_installed": aad_on, "mdc_results": {}})
    res = parse_form(form, secs) if form is not None else clean_results(results or {}, secs)
    db.execute(text("""UPDATE loft.inspections SET mdc_results = CAST(:m AS jsonb), aad_installed = :a, findings = :f, rigger_id = :g,
                       updated_at = now() WHERE id = :id"""),
               {"m": json.dumps(res), "a": aad_on, "f": (findings or "").strip()[:4000] or None, "g": rigger_id, "id": i["id"]})
    db.commit()
    return d


def sign(db: Session, iid: int, user_name: str) -> int:
    """Sign a saved run: all checks must pass. Writes rig values back, the locked loft record, completes the WO."""
    from app.loft import service as sv
    i = db.execute(text("SELECT * FROM loft.inspections WHERE id = :id"), {"id": iid}).mappings().first()
    if not i:
        raise ValueError("Inspection not found")
    i = dict(i)
    r = sv.rig(db, i["rig_id"])
    d = approved_doc(db, i["mdc_doc"], i["mdc_revision"]) if i.get("mdc_doc") else None
    if not d:
        raise ValueError("This checklist revision is no longer approved. Pick the checklist again.")
    secs, aad_on = build(db, d, r, i)
    probs = problems(db, secs, aad_on, r)
    if probs:
        raise ValueError("Not signed: " + probs[0])
    write_back(db, i["rig_id"], secs, aad_on)
    rec = sv.complete_inspection(db, iid, user_name, mdc=f"{d['id']} rev {d['revision']}")
    from app.loft.compliance import engine as cmp
    cmp.safe_run(db, i["rig_id"])
    return rec


def payload(db: Session, i: dict, r: dict) -> dict | None:
    """JSON view of a run for the Hoodoo Forge app."""
    if i["kind"] != "reserve":
        return None
    docs = available_docs(db)
    d = approved_doc(db, i["mdc_doc"], i["mdc_revision"]) if i.get("mdc_doc") else None
    if not d:
        return {"docs": docs, "doc": None}
    secs, aad_on = build(db, d, r, i)
    keep = ("id", "text", "note", "field", "ftype", "toggle", "cmp", "seal", "applies", "why", "r", "v", "n", "on_file")
    out_secs = [{"key": s["key"], "title": s["title"],
                 "items": [{k: (x[k].isoformat() if isinstance(x[k], date) else x[k]) for k in keep} for x in s["items"]]} for s in secs]
    t = tally(secs)
    return {"docs": docs, "doc": {"id": d["id"], "revision": d["revision"], "title": d["title"]}, "aad_installed": aad_on,
            "aad_required": aad_required(r), "vigil": is_vigil(r), "sections": out_secs, "results": RESULTS,
            "total": t["total"], "done": t["done"], "problems": problems(db, secs, aad_on, r)}


def ensure_started(db: Session, i: dict, r: dict) -> bool:
    """Pick the suggested approved checklist for a new reserve run. True when one was started."""
    if i["kind"] != "reserve" or i.get("mdc_doc") or i["status"] == "complete":
        return False
    docs = available_docs(db)
    if not docs:
        return False
    want = suggest_doc(r)
    start(db, i["id"], want if any(x["id"] == want for x in docs) else docs[0]["id"])
    return True
