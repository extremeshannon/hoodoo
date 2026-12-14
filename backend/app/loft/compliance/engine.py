"""Loft compliance engine: AD/SB applicability and component service life for every rig.

For each rig the four components (harness/container, reserve, main, AAD) are read from loft.rigs, their maker and model
names are matched to one canonical list (aliases), and then:

  * every library document (loft.cmp_docs) whose applicability matches is listed with its compliance state, and
  * every service-life rule (loft.cmp_life_rules) for that maker/model is computed (unit life, battery, cutter, maintenance).

Levels per finding: ground > action > warn > info > ok.
  ground  = a Verified, mandatory finding that is definitely past due (expired life, overdue battery/maintenance, an open
            definite AD/SB past its deadline). When the owner's setting ``compliance_auto_oos`` is on, any ground finding
            takes the rig out of service; when all are cleared, a rig the system took out is put back automatically.
            A rig taken out of service by a person is never released by the system.
  action  = something a rigger must do or record (disposition needed, due at this repack, missing data that a rule needs).
  warn    = coming due soon, or a match on a document that still "Needs review".
  info    = advisory / recommended items.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone
from typing import Iterable

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.loft.compliance import seed_data as SD

LEVELS = ["ok", "info", "warn", "action", "ground"]
RANK = {k: i for i, k in enumerate(LEVELS)}
TONE = {"ground": "bad", "action": "warn", "warn": "warn", "info": "info", "ok": "ok"}
LABEL = {"ground": "Out of service", "action": "Action needed", "warn": "Coming due", "info": "Info", "ok": "OK"}
SLOTS = [("harness", "Harness / container"), ("reserve", "Reserve canopy"), ("main", "Main canopy"), ("aad", "AAD")]
SLOT_NAME = dict(SLOTS)
OOS_PREFIX = "[Compliance] "
DISPOSITIONS = ["Complied", "Not applicable", "Reopened"]
DOC_STATUSES = ["Verified", "Needs review", "Superseded", "Withdrawn"]
DEADLINES = {"before_next_jump": "Before next jump", "next_repack": "At next reserve repack", "date": "By date", "none": "No deadline"}


def _rows(db: Session, sql: str, p: dict | None = None) -> list[dict]:
    return [dict(r._mapping) for r in db.execute(text(sql), p or {})]


def available(db: Session) -> bool:
    return bool(db.execute(text("SELECT to_regclass('loft.cmp_docs')")).scalar())


def today() -> date:
    from app.loft.service import today as t
    return t()


def add_months(d: date, m: int) -> date:
    y, mo = divmod(d.month - 1 + m, 12)
    yy, mm = d.year + y, mo + 1
    import calendar
    return date(yy, mm, min(d.day, calendar.monthrange(yy, mm)[1]))


def _d(v) -> date | None:
    if not v:
        return None
    if isinstance(v, date):
        return v
    return date.fromisoformat(str(v)[:10])


# ------------------------------------------------------------------ settings
def auto_oos(db: Session) -> bool:
    return (db.execute(text("SELECT value FROM loft.settings WHERE key = 'compliance_auto_oos'")).scalar() or "off") == "on"


def set_auto_oos(db: Session, on: bool, user_name: str) -> None:
    db.execute(text("""INSERT INTO loft.settings (key, value, updated_at) VALUES ('compliance_auto_oos', :v, now())
                       ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()"""), {"v": "on" if on else "off"})
    db.execute(text("INSERT INTO loft.cmp_log (action, detail) VALUES ('setting', :d)"),
               {"d": f"Auto out of service turned {'ON' if on else 'OFF'} by {user_name}"})
    db.commit()


# ------------------------------------------------------------------ seeding (idempotent; never overwrites edits)
def seed(db: Session) -> dict:
    from app.loft.mdc import store as mdc
    n = {"aliases": 0, "rules": 0, "docs": 0, "sources": 0}
    for mfr, raws in SD.MFR_ALIASES.items():
        for raw in raws:
            n["aliases"] += db.execute(text("""INSERT INTO loft.cmp_aliases (kind, slot, raw, mfr, created_by) VALUES ('mfr', '*', :r, :m, 'seed')
                ON CONFLICT DO NOTHING"""), {"r": _key(raw), "m": mfr}).rowcount
    for (mfr, model), raws in SD.MODEL_ALIASES.items():
        for raw in raws:
            n["aliases"] += db.execute(text("""INSERT INTO loft.cmp_aliases (kind, slot, raw, mfr, model, created_by)
                VALUES ('model', '*', :r, :m, :mo, 'seed') ON CONFLICT DO NOTHING"""), {"r": _key(raw), "m": mfr, "mo": model}).rowcount
    for r in SD.LIFE_RULES:
        n["rules"] += db.execute(text("""INSERT INTO loft.cmp_life_rules (ref, slot, mfr, models, kind, months, ages, window_months, from_field,
              dom_from, dom_to, mandatory, warn_months, warn_from_months, before_next_repack, text, source, source_url, status)
            VALUES (:ref, :slot, :mfr, :models, :kind, :months, :ages, :window, :from_, :df, :dt, :mand, :wm, :wfm, :bnr, :text, :source, :url, :status)
            ON CONFLICT (ref) DO NOTHING"""),
            {"ref": r["ref"], "slot": r["slot"], "mfr": r["mfr"], "models": r["models"], "kind": r["kind"], "months": r.get("months"),
             "ages": r.get("ages"), "window": r.get("window_months"), "from_": r.get("from", "dom"), "df": r.get("dom_from"),
             "dt": r.get("dom_to"), "mand": r.get("mandatory", True), "wm": r.get("warn_months"), "wfm": r.get("warn_from_months"),
             "bnr": r.get("before_next_repack", False), "text": r["text"], "source": r["source"], "url": r["source_url"],
             "status": r["status"]}).rowcount
    for e in mdc.adsb()["entries"]:
        rule = SD.RULES.get(e["ref"], {})
        p = {"ref": e["ref"], "issuer": e["manufacturer"], "type": e["type"], "number": e["number"], "title": e["title"],
             "issue": _d(e.get("issue_date")) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", e.get("issue_date") or "") else None,
             "eff": _d(e.get("effective_date")) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", e.get("effective_date") or "") else None,
             "rev": e.get("revision"), "cat": e.get("category"), "reg": e.get("regulatory_status"), "url": e.get("source_url"),
             "status": rule.get("status") or ("Superseded" if e.get("superseded_by") else "Needs review"),
             "mand": bool(rule.get("mandatory")), "slot": rule.get("slot"), "mfr": rule.get("mfr"), "models": rule.get("models", []),
             "df": rule.get("dom_from"), "dt": rule.get("dom_to"), "cdf": rule.get("cutter_dom_from"), "cdt": rule.get("cutter_dom_to"),
             "snp": rule.get("sn_prefix"), "snf": rule.get("sn_from"), "snt": rule.get("sn_to"), "snl": rule.get("sn_list"),
             "aslot": (rule.get("also") or {}).get("slot"), "amfr": (rule.get("also") or {}).get("mfr"),
             "cert": rule.get("certainty", "possible"), "dk": rule.get("deadline", "next_repack"), "dd": rule.get("deadline_date"),
             "action": rule.get("action") or (None if e.get("required_action", "").startswith("Not yet") else e.get("required_action")),
             "lr": rule.get("life_rule"), "notes": e.get("notes") or None, "sup": e.get("superseded_by") or None,
             "vby": "Claude (read from source document)" if rule.get("status") == "Verified" else None}
        p["vat"] = datetime.now(timezone.utc) if p["vby"] else None
        n["docs"] += db.execute(text("""INSERT INTO loft.cmp_docs (ref, issuer, doc_type, number, title, issue_date, effective_date, revision,
              category, regulatory_status, source_url, status, mandatory, slot, mfr, models, dom_from, dom_to, cutter_dom_from, cutter_dom_to,
              sn_prefix, sn_from, sn_to, sn_list, also_slot, also_mfr, certainty, deadline_kind, deadline_date, action, life_rule, notes,
              superseded_by, origin, created_by, verified_by, verified_at)
            VALUES (:ref, :issuer, :type, :number, :title, :issue, :eff, :rev, :cat, :reg, :url, :status, :mand, :slot, :mfr, :models, :df, :dt,
              :cdf, :cdt, :snp, :snf, :snt, :snl, :aslot, :amfr, :cert, :dk, :dd, :action, :lr, :notes, :sup, 'seed', 'Claude',
              :vby, :vat)
            ON CONFLICT (ref) DO NOTHING"""), p).rowcount
    # PIA moved its bulletin list under /resources/; repoint an old row.
    db.execute(text("""UPDATE loft.cmp_sources SET url = 'https://www.pia.com/resources/service-bulletins/', last_error = NULL,
                       last_checked = NULL, known = '[]' WHERE url = 'https://www.pia.com/service-bulletins/'
                       AND NOT EXISTS (SELECT 1 FROM loft.cmp_sources WHERE url = 'https://www.pia.com/resources/service-bulletins/')"""))
    for s in SD.SOURCES:
        n["sources"] += db.execute(text("INSERT INTO loft.cmp_sources (name, kind, url) VALUES (:n, :k, :u) ON CONFLICT (url) DO NOTHING"),
                                   {"n": s["name"], "k": s["kind"], "u": s["url"]}).rowcount
    db.commit()
    return n


# ------------------------------------------------------------------ names
def _key(s) -> str:
    return re.sub(r"[^a-z0-9+/.]+", " ", str(s or "").lower()).strip()


class Names:
    def __init__(self, db: Session):
        self.mfr: dict[str, str] = {}
        self.model: dict[tuple[str, str], str] = {}
        for a in _rows(db, "SELECT kind, raw, mfr, model FROM loft.cmp_aliases"):
            if a["kind"] == "mfr":
                self.mfr[a["raw"]] = a["mfr"]
            else:
                self.model[(a["mfr"], a["raw"])] = a["model"]
        self.mfrs = sorted(set(self.mfr.values()))

    def resolve(self, mfr_raw, model_raw) -> dict:
        mk, mo = _key(mfr_raw), _key(model_raw)
        mfr = self.mfr.get(mk)
        if not mfr and mo:  # e.g. maker blank or "AAD", model "Vigil Cuatro": try the model text's first words
            for n in range(len(mo.split()), 0, -1):
                cand = self.mfr.get(" ".join(mo.split()[:n]))
                if cand:
                    mfr = cand
                    break
        model = None
        if mfr:
            model = self.model.get((mfr, mo))
            if model is None and mo:
                # strip a leading maker word ("PD Optimum", "Vigil Cuatro" are covered by aliases; this catches the rest)
                for raw, m in self.mfr.items():
                    if m == mfr and raw and mo.startswith(raw + " "):
                        model = self.model.get((mfr, mo[len(raw) + 1:]))
                        if model:
                            break
            if model is None and mo:
                # sized names: "NAV 220", "Optimum 160", "PDR126"
                base = re.sub(r"[\s-]*\d+$", "", mo).strip()
                model = self.model.get((mfr, base)) if base and base != mo else None
        return {"mfr": mfr, "model": model, "mfr_raw": (mfr_raw or "").strip(), "model_raw": (model_raw or "").strip(),
                "mfr_ok": bool(mfr), "model_ok": bool(model)}


def components(r: dict, names: Names) -> list[dict]:
    raw = {
        "harness": (r.get("harness_mfr") or r.get("manufacturer"), r.get("harness_model") or r.get("model"),
                    r.get("harness_sn") or r.get("serial_number"), r.get("harness_dom")),
        "reserve": (r.get("reserve_mfr"), r.get("reserve_model") or r.get("canopy_reserve"), r.get("reserve_sn"),
                    r.get("reserve_canopy_dom") or r.get("reserve_dom")),
        "main": (r.get("main_mfr"), r.get("main_model") or r.get("canopy_main"), r.get("main_sn"), r.get("main_dom")),
        "aad": (r.get("aad_mfr"), r.get("aad_model") or r.get("aad"), r.get("aad_sn"), r.get("aad_dom")),
    }
    out = []
    for slot, (mfr, model, sn, dom) in raw.items():
        if not any((mfr, model, sn, dom)):
            continue
        if slot == "aad" and r.get("aad_installed") is False:  # owner toggle: no AAD in this rig
            continue
        c = names.resolve(mfr, model)
        c.update({"slot": slot, "slot_name": SLOT_NAME[slot], "sn": (sn or "").strip(), "dom": _d(dom)})
        if slot == "aad":
            c["cutter_dom"] = _d(r.get("aad_cutter_dom"))
            c["battery_due_field"] = _d(r.get("aad_battery_change_due"))
        out.append(c)
    return out


# ------------------------------------------------------------------ checking
def _sn_num(sn: str, prefix: str | None) -> int | None:
    s = (sn or "").upper().replace(" ", "").replace("-", "")
    if prefix:
        p = prefix.upper().replace("-", "")
        if s.startswith(p):
            s = s[len(p):]
    m = re.fullmatch(r"0*(\d+)", s)
    return int(m.group(1)) if m else None


def _match_doc(doc: dict, comp: dict, comps: list[dict]) -> tuple[bool, str]:
    """(applies, why). Only definite field mismatches exclude; unknown data makes it 'possible'."""
    if doc["slot"] and doc["slot"] != comp["slot"]:
        return False, ""
    if not doc["mfr"]:
        return False, ""
    if doc["mfr"] != "*" and doc["mfr"] != comp["mfr"]:
        return False, ""
    why, unsure = [], []
    if doc["models"]:
        if comp["model"] in doc["models"]:
            why.append(comp["model"])
        elif comp["model"] and "not stated" not in comp["model"]:
            return False, ""
        else:
            unsure.append("model not known")
    for f_from, f_to, val, label in (("dom_from", "dom_to", comp.get("dom"), "date of manufacture"),
                                     ("cutter_dom_from", "cutter_dom_to", comp.get("cutter_dom"), "cutter date of manufacture")):
        lo, hi = doc.get(f_from), doc.get(f_to)
        if lo or hi:
            if val is None:
                unsure.append(f"{label} not recorded")
            elif (lo and val < lo) or (hi and val > hi):
                return False, ""
            else:
                why.append(f"{label} {val:%m/%Y} in range")
    if doc.get("sn_from") is not None or doc.get("sn_list"):
        n = _sn_num(comp["sn"], doc.get("sn_prefix"))
        if doc.get("sn_list"):
            lst = set(doc["sn_list"].split())
            if not comp["sn"]:
                unsure.append("serial not recorded")
            elif comp["sn"].strip() in lst or (n is not None and str(n) in lst):
                why.append(f"serial {comp['sn']} listed")
            else:
                return False, ""
        else:
            if n is None:
                unsure.append("serial not recorded" if not comp["sn"] else f"serial '{comp['sn']}' not readable")
            elif not (doc["sn_from"] <= n <= doc["sn_to"]):
                return False, ""
            else:
                why.append(f"serial {comp['sn']} in range")
    if doc.get("also_slot"):
        other = next((c for c in comps if c["slot"] == doc["also_slot"]), None)
        if not other or other["mfr"] != doc["also_mfr"]:
            return False, ""
        why.append(f"with {doc['also_mfr']}")
    return True, ("; ".join(why) + ("; " if why and unsure else "") + ("unsure: " + ", ".join(unsure) if unsure else "")) or "maker match"


def _latest_dispositions(db: Session, rig_id: int) -> dict:
    out = {}
    for r in _rows(db, """SELECT * FROM loft.cmp_compliance WHERE rig_id = :r ORDER BY created_at DESC, id DESC""", {"r": rig_id}):
        out.setdefault((r["slot"], r["doc_ref"], r["component_sn"]), r)
    return out


def _events(db: Session, rig_id: int) -> list[dict]:
    return _rows(db, "SELECT * FROM loft.cmp_events WHERE rig_id = :r ORDER BY done_on DESC, id DESC", {"r": rig_id})


def _rule_applies(rule: dict, comp: dict) -> bool:
    if rule["slot"] != comp["slot"] or rule["mfr"] != comp["mfr"]:
        return False
    if rule["models"] and comp["model"] not in rule["models"]:
        return False
    if rule["dom_from"] or rule["dom_to"]:
        if comp.get("dom") is None:
            return False
        if (rule["dom_from"] and comp["dom"] < rule["dom_from"]) or (rule["dom_to"] and comp["dom"] > rule["dom_to"]):
            return False
    return True


def _item(**k) -> dict:
    k.setdefault("level", "info")
    return k


def check_rig(db: Session, r: dict, names: Names | None = None, docs: list[dict] | None = None,
              rules: list[dict] | None = None) -> dict:
    names = names or Names(db)
    docs = docs if docs is not None else _rows(db, "SELECT * FROM loft.cmp_docs WHERE status IN ('Verified','Needs review') ORDER BY ref")
    rules = rules if rules is not None else _rows(db, "SELECT * FROM loft.cmp_life_rules ORDER BY ref")
    t = today()
    next_repack = _d(r.get("reserve_due"))
    comps = components(r, names)
    disp = _latest_dispositions(db, r["id"])
    evs = _events(db, r["id"])
    items: list[dict] = []
    for c in comps:
        slot = c["slot"]
        if not c["mfr_ok"] and (c["mfr_raw"] or c["model_raw"]):
            items.append(_item(slot=slot, kind="data", level="warn", title="Maker not recognised",
                               message=f"'{c['mfr_raw'] or c['model_raw']}' isn't on the maker list, so no AD/SB or life rule can be matched. Map it under Names."))
        elif c["mfr_ok"] and not c["model_ok"] and c["model_raw"]:
            items.append(_item(slot=slot, kind="data", level="info", title="Model not recognised",
                               message=f"'{c['model_raw']}' isn't on the {c['mfr']} model list; model-specific bulletins are checked as 'possible'."))
        # ---- service life rules
        crules = [x for x in rules if _rule_applies(x, c)]
        if slot == "aad" and c["mfr_ok"] and c["dom"] is None and any(x for x in rules if x["slot"] == "aad" and x["mfr"] == c["mfr"]):
            items.append(_item(slot=slot, kind="data", level="action", title="AAD date of manufacture missing",
                               message="Enter the AAD's date of manufacture (data card / unit label) so its service life, battery and maintenance can be checked."))
        if slot == "aad" and c["mfr"] == "Vigil" and c["dom"] and not any(x["kind"] == "battery" for x in crules):
            items.append(_item(slot=slot, kind="data", level="action", title="Vigil model needed for the battery rule",
                               message="Set the Vigil model (II, 2+ or Cuatro) so the right battery deadline applies."))
        for x in crules:
            verified = x["status"] == "Verified"
            base = dict(slot=slot, kind=x["kind"], ref=x["ref"], source=x["source"], source_url=x["source_url"], rule_text=x["text"],
                        verified=verified)
            if x["kind"] in ("life", "battery"):
                start = c.get("dom")
                due = add_months(start, x["months"]) if start else None
                note = ""
                if x["kind"] == "life":
                    # A manufacturer service-life extension (e.g. MarS factory inspection) moves the end date.
                    ev = next((e for e in evs if e["slot"] == slot and e["kind"] == "life_extended" and e["next_due"]), None)
                    if ev and due:
                        due, note = ev["next_due"], f" (extended by the manufacturer {ev['done_on']:%b %Y})"
                if x["kind"] == "battery":
                    ev = next((e for e in evs if e["slot"] == slot and e["kind"] == "battery_replaced" and e["next_due"]), None)
                    if ev:
                        due, note = ev["next_due"], f" (battery replaced {ev['done_on']:%b %Y})"
                    elif c.get("battery_due_field"):
                        due, note = c["battery_due_field"], " (from the rig's battery-due field)"
                if not due:
                    continue
                label = "Service life ends" if x["kind"] == "life" else "Battery replacement due"
                warn_at = add_months(due, -(x["warn_months"] or 0)) if x["warn_months"] else (
                    add_months(start, x["warn_from_months"]) if x["warn_from_months"] and start else due)
                if t > due:
                    lvl = "ground" if (x["mandatory"] and verified) else "warn"
                    msg = f"{label} {due:%b %-d, %Y}{note}: OVERDUE."
                elif t >= warn_at:
                    lvl, msg = "warn", f"{label} {due:%b %-d, %Y}{note}."
                else:
                    lvl, msg = "ok", f"{label} {due:%b %-d, %Y}{note}."
                if x["kind"] == "life" and lvl in ("ok", "warn") and next_repack and due < next_repack and t <= due:
                    lvl, msg = "action", f"{label} {due:%b %-d, %Y}, before the next repack due {next_repack:%b %-d, %Y}."
                items.append(_item(**base, level=lvl, title=label, due=due.isoformat(), message=msg))
            elif x["kind"] == "cutter_life":
                cd = c.get("cutter_dom")
                if not cd:
                    unit_dom = c.get("dom")
                    items.append(_item(**base, level="action", title="Cutter date of manufacture missing",
                                       message="Record the cutter's DOM (on the cutter / service card). Its life is 20 yr 6 mo from the cutter's own DOM"
                                               + (f"; if it's the original cutter the earliest end would be about {add_months(unit_dom, 240):%b %Y}." if unit_dom else ".")))
                    continue
                due = add_months(cd, x["months"])
                if t > due:
                    lvl, msg = ("ground" if verified else "warn"), f"Cutter life ended {due:%b %-d, %Y}: replace the cutter."
                elif x["before_next_repack"] and next_repack and due <= next_repack:
                    lvl, msg = "action", f"Cutter life ends {due:%b %-d, %Y}, before the next repack due {next_repack:%b %-d, %Y}: replace it at this repack."
                elif t >= add_months(due, -(x["warn_months"] or 6)):
                    lvl, msg = "warn", f"Cutter life ends {due:%b %-d, %Y}."
                else:
                    lvl, msg = "ok", f"Cutter life ends {due:%b %-d, %Y}."
                items.append(_item(**base, level=lvl, title="Cutter service life", due=due.isoformat(), message=msg))
            elif x["kind"] == "advisory":
                # Manufacturer statement or recommendation (no hard limit the system can count): shown as information.
                items.append(_item(**base, level="info", title="Manufacturer service-life guidance", message=x["text"]))
            elif x["kind"] == "maintenance" and c.get("dom"):
                for age in x["ages"] or []:
                    target = add_months(c["dom"], age)
                    w = x["window_months"] or 0
                    lo, hi = add_months(target, -w), add_months(target, w)
                    done = next((e for e in evs if e["slot"] == slot and e["kind"] == "maintenance" and e["done_on"] >= lo), None)
                    title = f"{age // 12}-year maintenance" + ("" if x["mandatory"] else " (recommended)")
                    if done:
                        items.append(_item(**base, level="ok", title=title, due=target.isoformat(), message=f"Done {done['done_on']:%b %-d, %Y}."))
                    elif t > hi:
                        lvl = ("ground" if verified else "warn") if x["mandatory"] else "info"
                        items.append(_item(**base, level=lvl, title=title, due=hi.isoformat(),
                                           message=f"Window {lo:%b %Y} - {hi:%b %Y} has passed with no maintenance recorded."))
                    elif t >= lo:
                        items.append(_item(**base, level="action" if x["mandatory"] else "info", title=title, due=hi.isoformat(),
                                           message=f"Due now: window {lo:%b %Y} - {hi:%b %Y}."))
                    elif t >= add_months(lo, -6):
                        items.append(_item(**base, level="warn" if x["mandatory"] else "info", title=title, due=lo.isoformat(),
                                           message=f"Coming up: window {lo:%b %Y} - {hi:%b %Y}."))
        # ---- AD/SB library
        for doc in docs:
            ok, why = _match_doc(doc, c, comps)
            if not ok:
                continue
            verified = doc["status"] == "Verified"
            dsp = disp.get((slot, doc["ref"], c["sn"]))
            base = dict(slot=slot, kind="adsb", ref=doc["ref"], title=f"{doc['number'] or doc['ref']}: {doc['title']}", why=why,
                        source_url=doc["source_url"], verified=verified, mandatory=doc["mandatory"], certainty=doc["certainty"],
                        action=doc["action"], doc_type=doc["doc_type"], issuer=doc["issuer"])
            if dsp and dsp["disposition"] in ("Complied", "Not applicable"):
                items.append(_item(**base, level="ok", state=dsp["disposition"],
                                   message=f"{dsp['disposition']} {dsp['done_on'] or dsp['created_at'].date()} by {dsp['rigger'] or dsp['user_name']}"
                                           + (f": {dsp['note']}" if dsp["note"] else "")))
                continue
            if doc["life_rule"]:
                items.append(_item(**base, level="info", state="Tracked by life rule", message=f"Checked by rule {doc['life_rule']}."))
                continue
            if not doc["mandatory"]:
                items.append(_item(**base, level="info", state="Advisory", message="Advisory / recommended."))
                continue
            due, overdue = None, False
            if doc["deadline_kind"] == "before_next_jump":
                overdue = True
            elif doc["deadline_kind"] == "next_repack":
                due = next_repack
                overdue = bool(due and t > due)
            elif doc["deadline_kind"] == "date" and doc["deadline_date"]:
                due = doc["deadline_date"]
                overdue = t > due
            sure = doc["certainty"] == "definite" and "unsure" not in why
            if not verified:
                lvl, st = "warn", "Open (library entry needs review)"
            elif sure and overdue:
                lvl, st = "ground", "Open, past due"
            elif sure:
                lvl, st = "action", "Open"
            else:
                lvl, st = "action", "Check applicability"
            msg = {"before_next_jump": "Must be done before the next jump.",
                   "next_repack": f"Due at the next reserve repack{f' ({due:%b %-d, %Y})' if due else ''}.",
                   "date": f"Compliance date {due:%b %-d, %Y}." if due else "",
                   "none": ""}.get(doc["deadline_kind"], "")
            if not sure:
                msg = "Record Complied or Not applicable after checking the part. " + msg
            items.append(_item(**base, level=lvl, state=st, due=due.isoformat() if due else None, message=msg))
    items.sort(key=lambda i: (-RANK[i["level"]], [s for s, _ in SLOTS].index(i["slot"]) if i["slot"] in SLOT_NAME else 9))
    worst = max((i["level"] for i in items), key=lambda l: RANK[l], default="ok")
    counts = {l: sum(1 for i in items if i["level"] == l) for l in LEVELS}
    reasons = [f"{SLOT_NAME.get(i['slot'], i['slot'])}: {i['title']}" for i in items if i["level"] == "ground"]
    return {"rig_id": r["id"], "level": worst, "counts": counts, "items": items, "components": comps,
            "summary": "; ".join(reasons)[:900] if reasons else (f"{counts['action']} action(s) needed" if counts["action"] else ""),
            "next_repack": next_repack.isoformat() if next_repack else None}


def _rig_rows(db: Session, rig_id: int | None = None) -> list[dict]:
    from app.loft import service as sv
    if rig_id:
        r = sv.rig(db, rig_id)
        return [r] if r else []
    return sv.rigs(db, active_only=True)


def _save_result(db: Session, res: dict) -> None:
    items = [{k: v for k, v in i.items()} for i in res["items"]]
    db.execute(text("""INSERT INTO loft.cmp_results (rig_id, level, n_ground, n_action, n_warn, summary, items, checked_at)
        VALUES (:r, :l, :g, :a, :w, :s, CAST(:i AS jsonb), now())
        ON CONFLICT (rig_id) DO UPDATE SET level = EXCLUDED.level, n_ground = EXCLUDED.n_ground, n_action = EXCLUDED.n_action,
          n_warn = EXCLUDED.n_warn, summary = EXCLUDED.summary, items = EXCLUDED.items, checked_at = now()"""),
        {"r": res["rig_id"], "l": res["level"], "g": res["counts"]["ground"], "a": res["counts"]["action"], "w": res["counts"]["warn"],
         "s": res["summary"], "i": json.dumps(items, default=str)})


def _apply_oos(db: Session, r: dict, res: dict, ground: bool = True) -> str | None:
    """Take the rig out of service / put it back. Returns what changed, or None.
    With ground=False (owner setting off) a rig this system grounded earlier is still released once it is clear."""
    grounded = res["level"] == "ground"
    if not ground and grounded:
        return None
    cur_reason = r.get("out_of_service_reason") or ""
    mine = cur_reason.startswith(OOS_PREFIX)
    reason = OOS_PREFIX + res["summary"]
    if grounded and not r.get("out_of_service"):
        db.execute(text("""UPDATE loft.rigs SET out_of_service = true, out_of_service_reason = :why, out_of_service_at = now(),
                           out_of_service_by_user_id = NULL, updated_at = now() WHERE id = :id"""), {"why": reason, "id": r["id"]})
        db.execute(text("INSERT INTO loft.cmp_log (rig_id, action, detail) VALUES (:r, 'auto_oos', :d)"), {"r": r["id"], "d": reason})
        return "out_of_service"
    if grounded and mine and cur_reason != reason:
        db.execute(text("UPDATE loft.rigs SET out_of_service_reason = :why, updated_at = now() WHERE id = :id"), {"why": reason, "id": r["id"]})
        return None
    if not grounded and r.get("out_of_service") and mine:
        db.execute(text("""UPDATE loft.rigs SET out_of_service = false, out_of_service_reason = NULL, out_of_service_at = NULL,
                           updated_at = now() WHERE id = :id"""), {"id": r["id"]})
        db.execute(text("INSERT INTO loft.cmp_log (rig_id, action, detail) VALUES (:r, 'auto_release', :d)"),
                   {"r": r["id"], "d": "All out-of-service compliance findings cleared"})
        return "released"
    return None


def run(db: Session, rig_id: int | None = None, apply: bool | None = None) -> dict:
    """Check one rig or every active rig, store the results, and (if the owner's setting is on) apply out of service."""
    if not available(db):
        return {"checked": 0}
    apply = auto_oos(db) if apply is None else apply
    names = Names(db)
    docs = _rows(db, "SELECT * FROM loft.cmp_docs WHERE status IN ('Verified','Needs review') ORDER BY ref")
    rules = _rows(db, "SELECT * FROM loft.cmp_life_rules ORDER BY ref")
    out = {"checked": 0, "ground": [], "changed": []}
    for r in _rig_rows(db, rig_id):
        if not r.get("is_active", True):
            continue
        res = check_rig(db, r, names, docs, rules)
        _save_result(db, res)
        out["checked"] += 1
        if res["level"] == "ground":
            out["ground"].append({"id": r["id"], "label": r["label"], "why": res["summary"]})
        ch = _apply_oos(db, r, res, ground=apply)
        if ch:
            out["changed"].append({"id": r["id"], "label": r["label"], "change": ch})
    db.commit()
    return out


def safe_run(db: Session, rig_id: int) -> None:
    """Used right after a rig is saved; a failure here must never break the save."""
    try:
        run(db, rig_id)
    except Exception:  # noqa: BLE001
        db.rollback()


# ------------------------------------------------------------------ queries for pages
def results(db: Session) -> dict[int, dict]:
    return {r["rig_id"]: r for r in _rows(db, "SELECT * FROM loft.cmp_results")}


def docs(db: Session, status: str = "", q: str = "") -> list[dict]:
    rows = _rows(db, "SELECT * FROM loft.cmp_docs ORDER BY ref")
    if status:
        rows = [d for d in rows if d["status"] == status]
    if q:
        ql = q.lower()
        rows = [d for d in rows if ql in " ".join(str(d.get(k) or "") for k in ("ref", "issuer", "number", "title", "mfr", "action")).lower()]
    return rows


def doc(db: Session, ref: str) -> dict | None:
    r = _rows(db, "SELECT * FROM loft.cmp_docs WHERE ref = :r", {"r": ref})
    return r[0] if r else None


def next_ref(db: Session) -> str:
    n = [int(x[0][5:]) for x in db.execute(text("SELECT ref FROM loft.cmp_docs WHERE ref ~ '^ADSB-[0-9]+$'"))]
    return f"ADSB-{max(n, default=0) + 1:04d}"


def doc_history(db: Session, ref: str) -> list[dict]:
    return _rows(db, "SELECT * FROM loft.cmp_doc_history WHERE ref = :r ORDER BY created_at DESC", {"r": ref})


def log_doc(db: Session, ref: str, action: str, detail: str, user_name: str) -> None:
    db.execute(text("INSERT INTO loft.cmp_doc_history (ref, action, detail, user_name) VALUES (:r, :a, :d, :u)"),
               {"r": ref, "a": action, "d": detail, "u": user_name})


def rules_list(db: Session) -> list[dict]:
    return _rows(db, "SELECT * FROM loft.cmp_life_rules ORDER BY slot, mfr, ref")


def unmatched(db: Session) -> list[dict]:
    """Maker/model spellings on active rigs that don't resolve, with how many rigs use them."""
    names = Names(db)
    seen: dict[tuple, dict] = {}
    for r in _rig_rows(db):
        for c in components(r, names):
            if (c["mfr_raw"] or c["model_raw"]) and not (c["mfr_ok"] and (c["model_ok"] or not c["model_raw"])):
                k = (c["slot"], c["mfr_raw"], c["model_raw"])
                e = seen.setdefault(k, {"slot": c["slot"], "mfr_raw": c["mfr_raw"], "model_raw": c["model_raw"], "mfr": c["mfr"],
                                        "rigs": []})
                e["rigs"].append({"id": r["id"], "label": r["label"]})
    return sorted(seen.values(), key=lambda e: (e["slot"], e["mfr_raw"].lower(), e["model_raw"].lower()))


def add_alias(db: Session, kind: str, raw: str, mfr: str, model: str | None, user_name: str) -> None:
    db.execute(text("""INSERT INTO loft.cmp_aliases (kind, slot, raw, mfr, model, created_by) VALUES (:k, '*', :r, :m, :mo, :u)
                       ON CONFLICT (kind, slot, raw, mfr) DO UPDATE SET model = EXCLUDED.model"""),
               {"k": kind, "r": _key(raw), "m": mfr, "mo": model, "u": user_name})
    db.commit()


def known_models(db: Session) -> dict[str, list[str]]:
    out: dict[str, set] = {}
    for a in _rows(db, "SELECT DISTINCT mfr, model FROM loft.cmp_aliases WHERE kind = 'model'"):
        out.setdefault(a["mfr"], set()).add(a["model"])
    for d in _rows(db, "SELECT mfr, models FROM loft.cmp_docs WHERE mfr IS NOT NULL"):
        out.setdefault(d["mfr"], set()).update(d["models"] or [])
    return {k: sorted(v) for k, v in sorted(out.items())}


def log(db: Session, limit: int = 100) -> list[dict]:
    return _rows(db, f"""SELECT l.*, r.rig_label FROM loft.cmp_log l LEFT JOIN loft.rigs r ON r.id = l.rig_id
                         ORDER BY l.created_at DESC LIMIT {int(limit)}""")


def add_disposition(db: Session, rig_id: int, slot: str, sn: str, ref: str, disposition: str, note: str, done_on: date | None,
                    rigger: str, user_name: str) -> None:
    db.execute(text("""INSERT INTO loft.cmp_compliance (rig_id, slot, component_sn, doc_ref, disposition, note, done_on, rigger, user_name)
                       VALUES (:r, :s, :sn, :ref, :d, :n, :on, :rg, :u)"""),
               {"r": rig_id, "s": slot, "sn": sn or "", "ref": ref, "d": disposition, "n": note or None, "on": done_on,
                "rg": rigger or None, "u": user_name})
    db.commit()


def add_event(db: Session, rig_id: int, slot: str, sn: str, kind: str, done_on: date, next_due: date | None, note: str,
              user_name: str) -> None:
    db.execute(text("""INSERT INTO loft.cmp_events (rig_id, slot, component_sn, kind, done_on, next_due, note, user_name)
                       VALUES (:r, :s, :sn, :k, :on, :nd, :n, :u)"""),
               {"r": rig_id, "s": slot, "sn": sn or "", "k": kind, "on": done_on, "nd": next_due, "n": note or None, "u": user_name})
    if kind == "battery_replaced" and next_due:
        db.execute(text("UPDATE loft.rigs SET aad_battery_change_due = :d, updated_at = now() WHERE id = :id"), {"d": next_due, "id": rig_id})
    if kind == "cutter_replaced":
        db.execute(text("UPDATE loft.rigs SET aad_cutter_dom = :d, updated_at = now() WHERE id = :id"), {"d": next_due or done_on, "id": rig_id})
    db.commit()


def history(db: Session, rig_id: int) -> dict:
    return {"dispositions": _rows(db, "SELECT * FROM loft.cmp_compliance WHERE rig_id = :r ORDER BY created_at DESC", {"r": rig_id}),
            "events": _events(db, rig_id),
            "log": _rows(db, "SELECT * FROM loft.cmp_log WHERE rig_id = :r ORDER BY created_at DESC LIMIT 30", {"r": rig_id})}


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def as_items(rows: Iterable[dict]) -> list[dict]:
    return list(rows)
