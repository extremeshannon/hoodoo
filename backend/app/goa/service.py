"""Get Out Aviation aircraft records (schema goa): fleet, logbooks, ADs, STC/337, squawks, inspections,
work orders, components, grounding / return to service, documents and the append-only history.

Shannon's rules, carried over from SkyForge:
  * a logbook entry IS the sign-off: a chief pilot or admin enters it and picks the mechanic from the list
    (mechanics have no login, nobody types a signature). Saved entries are locked; corrections amend them.
  * any pilot or mechanic can ground an aircraft; only a chief pilot or admin returns it to service.
  * a grounded aircraft has status 'maintenance' (SkyForge keeps it off the manifest).
Only aircraft with jump_plane on are shown to SkyForge (see tools/goa-link).
"""
from __future__ import annotations

import hashlib
import mimetypes
import os
import re
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

AK = ZoneInfo("America/Anchorage")
FILES_ROOT = Path(os.getenv("GOA_FILES_ROOT", "/var/lib/hoodoo/mfg/goa"))
MAX_UPLOAD = 40 * 1024 * 1024
UPLOAD_EXT = {".pdf", ".jpg", ".jpeg", ".png", ".webp", ".heic", ".gif", ".tif", ".tiff", ".doc", ".docx", ".xls", ".xlsx", ".txt", ".csv"}
PHOTO_EXT = {".jpg", ".jpeg", ".png", ".webp"}

STATUSES = [("active", "Active"), ("maintenance", "Grounded / In Maintenance"), ("inactive", "Inactive")]
BOOKS = [("airframe", "Airframe"), ("engine", "Engine"), ("prop", "Propeller"), ("engine_left", "Left Engine"), ("engine_right", "Right Engine")]
ENTRY_TYPES = [("maintenance", "Maintenance"), ("inspection", "Inspection"), ("annual", "Annual"), ("100hr", "100-Hour"),
               ("ad", "AD Compliance"), ("repair", "Repair"), ("alteration", "Alteration"), ("rts", "Return to Service"),
               ("amendment", "Amendment"), ("other", "Other")]
PRIORITIES = [("low", "Low"), ("normal", "Medium"), ("high", "High"), ("critical", "Critical / Grounding")]
SQ_STATUSES = [("open", "Open"), ("in_progress", "In Progress"), ("deferred", "Deferred"), ("closed", "Resolved")]
SYSTEMS = ["Airframe", "Engine", "Propeller", "Avionics / Communications", "Electrical", "Fuel System", "Landing Gear",
           "Flight Controls", "Instruments", "Cabin / Interior", "Jump Door / Step", "Other"]
SOURCES = [("pilot", "Pilot"), ("mechanic", "Mechanic"), ("inspection", "Inspection"), ("ops", "Ops / Staff"), ("other", "Other")]
WO_TYPES = [("corrective", "Corrective"), ("inspection", "Inspection"), ("preventive", "Preventive"),
            ("ad_sb", "AD / SB Compliance"), ("modification", "Modification"), ("other", "Other")]
WO_STATUSES = [("draft", "Draft"), ("open", "Open"), ("in_progress", "In Progress"), ("awaiting_parts", "Awaiting Parts"),
               ("completed", "Completed"), ("cancelled", "Cancelled")]
OPEN_WO = ("draft", "open", "in_progress", "awaiting_parts")
PART_STATUSES = [("needed", "Needed"), ("ordered", "Ordered"), ("in_stock", "In Stock"), ("installed", "Installed"), ("not_required", "Not Required")]
AD_CATEGORIES = [("airframe", "Airframe"), ("engine", "Engine"), ("prop", "Propeller"), ("appliance", "Appliance")]
AD_COMPLIANCE = [("complied", "Complied"), ("recurring", "Recurring"), ("not_applicable", "Not Applicable"), ("open", "Open")]
COMP_KINDS = [("engine", "Engine"), ("prop", "Propeller"), ("component", "Component")]
COMP_STATUSES = [("in_service", "In Service"), ("removed", "Removed"), ("overhaul", "At Overhaul"), ("scrapped", "Scrapped")]
COMP_EVENTS = [("installed", "Installed"), ("removed", "Removed"), ("overhauled", "Overhauled"), ("inspected", "Inspected"), ("note", "Note")]
DOC_CATEGORIES = [("registration", "Registration"), ("airworthiness", "Airworthiness"), ("insurance", "Insurance"),
                  ("operating", "Operating Limitations / POH"), ("weight_balance", "Weight & Balance"),
                  ("maintenance", "Maintenance"), ("inspection", "Inspection"), ("other", "Other")]
CERT_TYPES = ["A&P", "A&P/IA", "Repairman", "Repair Station", "Pilot (preventive)", "Other"]
STANDARD_INSPECTIONS = [("Annual Inspection", "14 CFR 91.409(a)", None, 12), ("100-Hour Inspection", "14 CFR 91.409(b)", 100, None),
                        ("ELT Inspection", "14 CFR 91.207(d)", None, 12), ("ELT Battery", "14 CFR 91.207(c)", None, None),
                        ("Transponder Check", "14 CFR 91.413", None, 24), ("Pitot-Static / Altimeter", "14 CFR 91.411", None, 24),
                        ("Oil Change", "", 50, 4)]


# ------------------------------------------------------------------ basics
def today() -> date:
    return datetime.now(AK).date()


def _rows(db: Session, sql: str, p: dict | None = None) -> list[dict]:
    return [dict(r) for r in db.execute(text(sql), p or {}).mappings().all()]


def _one(db: Session, sql: str, p: dict | None = None) -> dict | None:
    r = db.execute(text(sql), p or {}).mappings().first()
    return dict(r) if r else None


def _val(db: Session, sql: str, p: dict | None = None):
    return db.execute(text(sql), p or {}).scalar()


def available(db: Session) -> bool:
    return bool(_val(db, "SELECT to_regclass('goa.aircraft')"))


class GoaError(ValueError):
    """A problem with what was entered; shown to the user as a red message."""


def s(v, n: int | None = None) -> str | None:
    v = (str(v) if v is not None else "").strip()
    return (v[:n] if n else v) or None


def num(v, label: str = "Number") -> Decimal | None:
    v = (str(v) if v is not None else "").strip().replace(",", "")
    if not v:
        return None
    try:
        return Decimal(v)
    except InvalidOperation:
        raise GoaError(f"{label}: '{v}' isn't a number")


def integer(v, label: str = "Number") -> int | None:
    n = num(v, label)
    return int(n) if n is not None else None


def day(v, label: str = "Date") -> date | None:
    v = (str(v) if v is not None else "").strip()
    if not v:
        return None
    try:
        return date.fromisoformat(v)
    except ValueError:
        raise GoaError(f"{label}: '{v}' isn't a date")


def flag(v) -> bool:
    return str(v or "").lower() in ("1", "on", "true", "yes")


def label(options: list, key) -> str:
    return dict(options).get(key, (key or "").replace("_", " ").title() if key else "")


def initials(name: str | None) -> str:
    parts = [p for p in (name or "").replace(".", " ").split() if p]
    return ((parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")) if parts else "?").upper()


def wo_no(i) -> str:
    return f"WO-{1000 + int(i)}"


def sq_no(i) -> str:
    return f"SQ-{int(i):04d}"


def fh(v) -> str:
    """Hours, one decimal."""
    return "—" if v is None else f"{float(v):,.1f}"


def audit(db: Session, aircraft_id, entity_type: str, entity_id, action: str, details: str = "", user: str = "", via: str = "goa") -> None:
    db.execute(text("""
        INSERT INTO goa.audit (aircraft_id, tail_number, entity_type, entity_id, action, details, user_name, via)
        VALUES (:a, (SELECT tail_number FROM goa.aircraft WHERE id = :a), :et, :eid, :act, :d, :u, :via)
    """), {"a": aircraft_id, "et": entity_type, "eid": entity_id, "act": action[:60], "d": (details or "")[:500],
           "u": (user or "")[:120], "via": via})


def history(db: Session, aircraft_id: int | None = None, limit: int = 60) -> list[dict]:
    w = "WHERE aircraft_id = :a" if aircraft_id else ""
    return _rows(db, f"SELECT * FROM goa.audit {w} ORDER BY id DESC LIMIT :n", {"a": aircraft_id, "n": limit})


# ------------------------------------------------------------------ files
def _safe(part: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", part or "").strip("._")[:80] or "file"


async def store_upload(upload, folder: str, allowed=UPLOAD_EXT) -> dict | None:
    """Save an uploaded file under FILES_ROOT/<folder>/. Returns rel path, name, size, mime and sha256."""
    if upload is None or not getattr(upload, "filename", ""):
        return None
    name = Path(upload.filename).name
    ext = Path(name).suffix.lower()
    if ext not in allowed:
        raise GoaError(f"{name}: {ext or 'this'} files can't be uploaded here")
    data = await upload.read()
    if len(data) > MAX_UPLOAD:
        raise GoaError(f"{name} is larger than 40 MB")
    if not data:
        raise GoaError(f"{name} is empty")
    rel = f"{folder}/{uuid.uuid4().hex[:8]}_{_safe(Path(name).stem)}{ext}"
    dest = FILES_ROOT / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return {"rel": rel, "name": name, "size": len(data), "sha": hashlib.sha256(data).hexdigest(),
            "mime": upload.content_type or mimetypes.guess_type(name)[0] or "application/octet-stream"}


def file_path(rel: str) -> Path | None:
    p = (FILES_ROOT / rel).resolve()
    if not str(p).startswith(str(FILES_ROOT.resolve()) + os.sep) or not p.is_file():
        return None
    return p


def is_image(rel: str | None) -> bool:
    return bool(rel) and Path(rel).suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".gif"}


# ------------------------------------------------------------------ due status
def due_state(next_date: date | None, next_hours, current_hours, warn_days: int = 30, warn_hours=10) -> str:
    """overdue | due | ok | none"""
    t = today()
    states = []
    if next_date:
        states.append("overdue" if next_date < t else "due" if next_date <= t + timedelta(days=warn_days or 0) else "ok")
    if next_hours is not None and current_hours is not None:
        left = float(next_hours) - float(current_hours)
        states.append("overdue" if left < 0 else "due" if left <= float(warn_hours or 0) else "ok")
    for st in ("overdue", "due", "ok"):
        if st in states:
            return st
    return "none"


TONE = {"overdue": "bad", "due": "warn", "ok": "ok", "none": "", "grounded": "bad", "maintenance": "bad", "active": "ok", "inactive": "",
        "open": "warn", "in_progress": "info", "deferred": "", "closed": "ok", "critical": "bad", "high": "warn", "normal": "", "low": "",
        "completed": "ok", "cancelled": "", "draft": "", "awaiting_parts": "warn"}
DUE_LABEL = {"overdue": "Overdue", "due": "Due Soon", "ok": "OK", "none": "Not Tracked"}


def hours_for(ac: dict, basis: str = "hobbs"):
    return ac.get("current_tach") if basis == "tach" else ac.get("current_hobbs")


# ------------------------------------------------------------------ aircraft
AIRCRAFT_FIELDS = {
    "tail_number": ("s", 20), "make": ("s", 100), "model": ("s", 100), "year": ("i", None), "serial_number": ("s", 100),
    "status": ("s", 30), "current_hobbs": ("n", None), "current_tach": ("n", None), "hobbs_as_of_date": ("d", None),
    "tach_as_of_date": ("d", None), "notes": ("s", None), "display_order": ("i", None),
    "has_floats": ("b", None), "is_multi_engine": ("b", None), "jump_plane": ("b", None),
}
for _p in ("engine", "prop", "left_engine", "right_engine", "left_prop", "right_prop"):
    AIRCRAFT_FIELDS.update({f"{_p}_make": ("s", 64), f"{_p}_model": ("s", 64), f"{_p}_serial": ("s", 64), f"{_p}_tt": ("n", None)})
    AIRCRAFT_FIELDS[f"{_p}_{'tsmoh' if 'engine' in _p else 'tso'}"] = ("n", None)
SPEC_FIELDS = {
    "home_airport": ("s", 80), "category": ("s", 40), "primary_use": ("s", 60), "jump_door": ("s", 40),
    "mtow_lbs": ("n", None), "empty_weight_lbs": ("n", None), "empty_arm_in": ("n", None), "fuel_type": ("s", 30),
    "fuel_capacity_gal": ("n", None), "usable_fuel_gal": ("n", None), "fuel_arm_in": ("n", None), "fuel_burn_gph": ("n", None),
    "engine_hp": ("i", None), "tbo_hours": ("n", None), "cruise_ktas": ("i", None), "climb_fpm": ("i", None),
    "service_ceiling_ft": ("i", None), "range_nm": ("i", None), "wingspan": ("s", 30), "length": ("s", 30), "height": ("s", 30),
    "notes": ("s", None),
}


def _parse(fields: dict, form, prefix: str = "") -> dict:
    out = {}
    for k, (kind, n) in fields.items():
        v = form.get(prefix + k)
        lab = k.replace("_", " ").capitalize()
        out[k] = {"s": lambda: s(v, n), "n": lambda: num(v, lab), "i": lambda: integer(v, lab), "d": lambda: day(v, lab),
                  "b": lambda: flag(v)}[kind]()
    return out


def fleet(db: Session, jump_only: bool = False) -> list[dict]:
    rows = _rows(db, f"""
        SELECT a.*, sp.photo_path, sp.home_airport,
          (SELECT COUNT(*) FROM goa.squawks q WHERE q.aircraft_id = a.id AND q.status <> 'closed') AS open_squawks,
          (SELECT COUNT(*) FROM goa.squawks q WHERE q.aircraft_id = a.id AND q.status <> 'closed' AND q.priority = 'critical') AS critical_squawks,
          (SELECT COUNT(*) FROM goa.work_orders w WHERE w.aircraft_id = a.id AND w.status IN {OPEN_WO}) AS open_wos,
          (SELECT g.id FROM goa.groundings g WHERE g.aircraft_id = a.id AND g.rts_at IS NULL ORDER BY g.id DESC LIMIT 1) AS grounding_id
        FROM goa.aircraft a LEFT JOIN goa.aircraft_specs sp ON sp.aircraft_id = a.id
        {"WHERE a.jump_plane" if jump_only else ""}
        ORDER BY (a.status = 'inactive'), a.display_order NULLS LAST, a.tail_number""")
    due = due_items(db)
    for a in rows:
        mine = [d for d in due if d["aircraft_id"] == a["id"]]
        a["overdue"] = sum(1 for d in mine if d["state"] == "overdue")
        a["due_soon"] = sum(1 for d in mine if d["state"] == "due")
        a["next_due"] = mine[0] if mine else None
    return rows


def aircraft(db: Session, aid: int) -> dict | None:
    a = _one(db, "SELECT * FROM goa.aircraft WHERE id = :a", {"a": aid})
    if not a:
        return None
    a["specs"] = _one(db, "SELECT * FROM goa.aircraft_specs WHERE aircraft_id = :a", {"a": aid}) or {}
    a["grounding"] = _one(db, "SELECT * FROM goa.groundings WHERE aircraft_id = :a AND rts_at IS NULL ORDER BY id DESC LIMIT 1", {"a": aid})
    return a


def save_aircraft(db: Session, aid: int | None, form, user: str) -> int:
    f = _parse(AIRCRAFT_FIELDS, form)
    f["tail_number"] = (f["tail_number"] or "").upper().replace(" ", "")
    if not f["tail_number"]:
        raise GoaError("Tail number is required")
    if f["status"] not in dict(STATUSES):
        f["status"] = "active"
    sp = _parse(SPEC_FIELDS, form, "spec_")
    dup = _val(db, "SELECT id FROM goa.aircraft WHERE upper(tail_number) = :t AND id <> COALESCE(:a, 0)", {"t": f["tail_number"], "a": aid})
    if dup:
        raise GoaError(f"{f['tail_number']} is already on file")
    cols = list(f)
    if aid:
        old = aircraft(db, aid)
        if old and old["grounding"] and f["status"] != "maintenance":
            f["status"] = "maintenance"  # only return to service un-grounds it
        db.execute(text(f"UPDATE goa.aircraft SET {', '.join(f'{c} = :{c}' for c in cols)}, updated_at = now() WHERE id = :id"), {**f, "id": aid})
        changed = [c for c in cols if old and str(old.get(c) if old.get(c) is not None else "") != str(f[c] if f[c] is not None else "")]
        audit(db, aid, "aircraft", aid, "updated", ", ".join(changed)[:400] or "no changes", user)
    else:
        aid = _val(db, f"INSERT INTO goa.aircraft ({', '.join(cols)}) VALUES ({', '.join(':' + c for c in cols)}) RETURNING id", f)
        audit(db, aid, "aircraft", aid, "added", f["tail_number"], user)
    db.execute(text(f"""
        INSERT INTO goa.aircraft_specs (aircraft_id, {', '.join(sp)}, updated_by_name, updated_at)
        VALUES (:aid, {', '.join(':' + c for c in sp)}, :u, now())
        ON CONFLICT (aircraft_id) DO UPDATE SET {', '.join(f'{c} = EXCLUDED.{c}' for c in sp)}, updated_by_name = :u, updated_at = now()
    """), {**sp, "aid": aid, "u": user})
    return aid


def set_hours(db: Session, aid: int, hobbs, tach, as_of: date | None, user: str) -> None:
    db.execute(text("""UPDATE goa.aircraft SET current_hobbs = COALESCE(:h, current_hobbs), current_tach = COALESCE(:t, current_tach),
        hobbs_as_of_date = CASE WHEN :h IS NULL THEN hobbs_as_of_date ELSE :d END,
        tach_as_of_date = CASE WHEN :t IS NULL THEN tach_as_of_date ELSE :d END, updated_at = now() WHERE id = :a"""),
               {"h": hobbs, "t": tach, "d": as_of or today(), "a": aid})
    audit(db, aid, "aircraft", aid, "hours", f"hobbs {hobbs if hobbs is not None else '-'} tach {tach if tach is not None else '-'}", user)


def set_photo(db: Session, aid: int, rel: str, user: str) -> None:
    db.execute(text("""INSERT INTO goa.aircraft_specs (aircraft_id, photo_path, updated_by_name) VALUES (:a, :p, :u)
        ON CONFLICT (aircraft_id) DO UPDATE SET photo_path = :p, updated_by_name = :u, updated_at = now()"""), {"a": aid, "p": rel, "u": user})
    audit(db, aid, "aircraft", aid, "photo", rel, user)


def set_jump_plane(db: Session, aid: int, on: bool, user: str) -> None:
    db.execute(text("UPDATE goa.aircraft SET jump_plane = :j, updated_at = now() WHERE id = :a"), {"j": on, "a": aid})
    audit(db, aid, "aircraft", aid, "jump plane " + ("on" if on else "off"), "shown in SkyForge" if on else "hidden from SkyForge", user)


# ------------------------------------------------------------------ mechanics
def mechanics(db: Session, active_only: bool = True) -> list[dict]:
    return _rows(db, f"SELECT * FROM goa.mechanics {'WHERE active' if active_only else ''} ORDER BY active DESC, name")


def mechanic(db: Session, mid) -> dict | None:
    return _one(db, "SELECT * FROM goa.mechanics WHERE id = :m", {"m": mid}) if mid else None


def save_mechanic(db: Session, mid: int | None, form, user: str) -> int:
    p = {"name": s(form.get("name"), 120), "company": s(form.get("company"), 120), "cert_type": s(form.get("cert_type"), 20) or "A&P",
         "cert_number": s(form.get("cert_number"), 40), "has_ia": flag(form.get("has_ia")), "phone": s(form.get("phone"), 40),
         "email": s(form.get("email"), 160), "active": flag(form.get("active")) if mid else True, "notes": s(form.get("notes"), 255)}
    if not p["name"]:
        raise GoaError("Mechanic name is required")
    if mid:
        db.execute(text("""UPDATE goa.mechanics SET name=:name, company=:company, cert_type=:cert_type, cert_number=:cert_number,
            has_ia=:has_ia, phone=:phone, email=:email, active=:active, notes=:notes WHERE id=:id"""), {**p, "id": mid})
    else:
        mid = _val(db, """INSERT INTO goa.mechanics (name, company, cert_type, cert_number, has_ia, phone, email, active, notes)
            VALUES (:name, :company, :cert_type, :cert_number, :has_ia, :phone, :email, :active, :notes) RETURNING id""", p)
    audit(db, None, "mechanic", mid, "saved", p["name"], user)
    return mid


def _mech_pick(db: Session, form, required: bool = True) -> dict | None:
    m = mechanic(db, integer(form.get("mechanic_id")))
    if required and not m:
        raise GoaError("Pick the mechanic who did the work (Mechanics list)")
    return m


def cert_of(m: dict | None) -> str:
    if not m:
        return ""
    c = f"{m.get('cert_type') or ''} {m.get('cert_number') or ''}".strip()
    return c + (" IA" if m.get("has_ia") and "IA" not in c else "")


# ------------------------------------------------------------------ logbooks
def logbook(db: Session, aid: int, book: str = "", q: str = "", pilots_only: bool = False, limit: int = 300) -> list[dict]:
    w, p = ["e.aircraft_id = :a"], {"a": aid, "n": limit}
    if book:
        w.append("e.book_type = :b"); p["b"] = book
    if q:
        w.append("(e.description ILIKE :q OR e.mechanic_name ILIKE :q)"); p["q"] = f"%{q}%"
    if pilots_only:
        w.append("e.visible_to_pilots")
    return _rows(db, f"""SELECT e.*, (SELECT COUNT(*) FROM goa.logbook_files f WHERE f.entry_id = e.id) AS files,
        (SELECT COUNT(*) FROM goa.logbook_entries x WHERE x.amends_entry_id = e.id) AS amendments
        FROM goa.logbook_entries e WHERE {' AND '.join(w)} ORDER BY e.entry_date DESC, e.id DESC LIMIT :n""", p)


def entry(db: Session, eid: int) -> dict | None:
    e = _one(db, "SELECT * FROM goa.logbook_entries WHERE id = :e", {"e": eid})
    if e:
        e["files"] = _rows(db, "SELECT * FROM goa.logbook_files WHERE entry_id = :e ORDER BY seq_letter, id", {"e": eid})
        e["amended_by"] = _rows(db, "SELECT id, entry_date, description FROM goa.logbook_entries WHERE amends_entry_id = :e ORDER BY id", {"e": eid})
    return e


async def add_entry(db: Session, aid: int, form, uploads: list, user: str, *, work_order_id: int | None = None) -> int:
    ac = aircraft(db, aid)
    if not ac:
        raise GoaError("Aircraft not found")
    book = form.get("book_type") or "airframe"
    if book not in dict(BOOKS):
        raise GoaError("Pick a logbook")
    desc = s(form.get("description"))
    if not desc:
        raise GoaError("Describe the work in the entry")
    m = _mech_pick(db, form)
    amends = integer(form.get("amends_entry_id"))
    p = {"a": aid, "b": book, "d": day(form.get("entry_date"), "Entry date") or today(), "tach": num(form.get("tach_time"), "Tach"),
         "hobbs": num(form.get("hobbs_time"), "Hobbs"), "mid": m["id"], "mn": m["name"], "mr": cert_of(m), "desc": desc,
         "et": s(form.get("entry_type"), 20) or ("amendment" if amends else "maintenance"), "vis": flag(form.get("visible_to_pilots")),
         "wo": work_order_id, "am": amends, "u": user}
    eid = _val(db, """INSERT INTO goa.logbook_entries (aircraft_id, book_type, entry_date, tach_time, hobbs_time, mechanic_id, mechanic_name,
        mechanic_rating, description, entry_type, visible_to_pilots, work_order_id, amends_entry_id, created_by_name, locked_at, locked_by_name)
        VALUES (:a, :b, :d, :tach, :hobbs, :mid, :mn, :mr, :desc, :et, :vis, :wo, :am, :u, now(), :u) RETURNING id""", p)
    await attach_entry_files(db, ac, eid, book, uploads)
    audit(db, aid, "logbook", eid, "signed entry", f"{label(BOOKS, book)} · {m['name']} · {desc[:200]}", user)
    return eid


async def attach_entry_files(db: Session, ac: dict, eid: int, book: str, uploads: list) -> int:
    n = _val(db, "SELECT COUNT(*) FROM goa.logbook_files WHERE entry_id = :e", {"e": eid}) or 0
    added = 0
    for up in uploads or []:
        f = await store_upload(up, f"aircraft/{_safe(ac['tail_number'])}/logbooks/{book}")
        if not f:
            continue
        seq = chr(ord("A") + min(n + added, 25))
        db.execute(text("""INSERT INTO goa.logbook_files (entry_id, aircraft_id, book_type, file_rel_path, original_name, mime_type,
            file_size_bytes, sha256, seq_letter) VALUES (:e, :a, :b, :r, :o, :m, :sz, :sha, :seq)"""),
                   {"e": eid, "a": ac["id"], "b": book, "r": f["rel"], "o": f["name"], "m": f["mime"], "sz": f["size"], "sha": f["sha"], "seq": seq})
        added += 1
    return added


def set_entry_visibility(db: Session, eid: int, on: bool, user: str) -> None:
    e = entry(db, eid)
    db.execute(text("UPDATE goa.logbook_entries SET visible_to_pilots = :v WHERE id = :e"), {"v": on, "e": eid})
    audit(db, e and e["aircraft_id"], "logbook", eid, "pilot visibility " + ("on" if on else "off"), "", user)


# ------------------------------------------------------------------ squawks
def squawks(db: Session, aid: int | None = None, status: str = "open", limit: int = 300) -> list[dict]:
    w, p = ["TRUE"], {"n": limit}
    if aid:
        w.append("q.aircraft_id = :a"); p["a"] = aid
    if status == "open":
        w.append("q.status <> 'closed'")
    elif status:
        w.append("q.status = :st"); p["st"] = status
    return _rows(db, f"""SELECT q.*, a.tail_number FROM goa.squawks q JOIN goa.aircraft a ON a.id = q.aircraft_id
        WHERE {' AND '.join(w)} ORDER BY (q.status = 'closed'), CASE q.priority WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'normal' THEN 2 ELSE 3 END,
        q.squawk_date DESC, q.id DESC LIMIT :n""", p)


def squawk(db: Session, sid: int) -> dict | None:
    return _one(db, "SELECT q.*, a.tail_number FROM goa.squawks q JOIN goa.aircraft a ON a.id = q.aircraft_id WHERE q.id = :s", {"s": sid})


def add_squawk(db: Session, aid: int, form, user: str, source: str = "ops", via: str = "goa") -> int:
    if not aircraft(db, aid):
        raise GoaError("Aircraft not found")
    title = s(form.get("title"), 255)
    if not title:
        raise GoaError("Give the squawk a short title")
    pr = form.get("priority") if form.get("priority") in dict(PRIORITIES) else "normal"
    sid = _val(db, """INSERT INTO goa.squawks (aircraft_id, squawk_date, title, priority, system, description, hobbs_at, source, reporter_name, reported_via)
        VALUES (:a, :d, :t, :p, :sys, :desc, :h, :src, :u, :via) RETURNING id""",
               {"a": aid, "d": day(form.get("squawk_date"), "Date") or today(), "t": title, "p": pr, "sys": s(form.get("system"), 80),
                "desc": s(form.get("description")), "h": num(form.get("hobbs_at"), "Hobbs"), "src": s(form.get("source"), 20) or source,
                "u": user, "via": via})
    audit(db, aid, "squawk", sid, "reported", f"{sq_no(sid)} {title}", user, via)
    return sid


def update_squawk(db: Session, sid: int, form, user: str) -> None:
    q = squawk(db, sid)
    if not q:
        raise GoaError("Squawk not found")
    st = form.get("status") if form.get("status") in dict(SQ_STATUSES) else q["status"]
    pr = form.get("priority") if form.get("priority") in dict(PRIORITIES) else q["priority"]
    res = s(form.get("resolution")) or q["resolution"]
    if st == "closed" and not res:
        raise GoaError("Say how the squawk was resolved before closing it")
    db.execute(text("""UPDATE goa.squawks SET status = :st, priority = :pr, system = COALESCE(:sys, system), initial_action = COALESCE(:ia, initial_action),
        resolution = :res, closed_date = CASE WHEN :st = 'closed' THEN COALESCE(closed_date, :t) ELSE NULL END, updated_at = now() WHERE id = :s"""),
               {"st": st, "pr": pr, "sys": s(form.get("system"), 80), "ia": s(form.get("initial_action")), "res": res, "t": today(), "s": sid})
    audit(db, q["aircraft_id"], "squawk", sid, "status " + st, res or "", user)


# ------------------------------------------------------------------ grounding / return to service
def ground(db: Session, aid: int, form, user: str, via: str = "goa") -> int:
    ac = aircraft(db, aid)
    if not ac:
        raise GoaError("Aircraft not found")
    if ac["grounding"]:
        raise GoaError(f"{ac['tail_number']} is already grounded")
    reason = s(form.get("reason"), 200)
    if not reason:
        raise GoaError("Give a reason for grounding")
    sq = integer(form.get("squawk_id"))
    wo = None
    if flag(form.get("create_wo")):
        wo = _val(db, """INSERT INTO goa.work_orders (aircraft_id, title, description, priority, status, maintenance_hold, squawk_id, created_by_name)
            VALUES (:a, :t, :d, 'critical', 'open', true, :sq, :u) RETURNING id""",
                  {"a": aid, "t": reason[:160], "d": s(form.get("details")), "sq": sq, "u": user})
        if sq:
            db.execute(text("UPDATE goa.squawks SET work_order_id = :w, status = CASE WHEN status = 'open' THEN 'in_progress' ELSE status END WHERE id = :s"), {"w": wo, "s": sq})
    gid = _val(db, """INSERT INTO goa.groundings (aircraft_id, reason, details, squawk_id, work_order_id, prev_status, grounded_by_name, grounded_via)
        VALUES (:a, :r, :d, :sq, :wo, :ps, :u, :via) RETURNING id""",
               {"a": aid, "r": reason, "d": s(form.get("details")), "sq": sq, "wo": wo, "ps": ac["status"] if ac["status"] != "maintenance" else "active",
                "u": user, "via": via})
    db.execute(text("UPDATE goa.aircraft SET status = 'maintenance', updated_at = now() WHERE id = :a"), {"a": aid})
    audit(db, aid, "grounding", gid, "grounded", reason, user, via)
    return gid


async def return_to_service(db: Session, aid: int, form, uploads: list, user: str) -> int:
    ac = aircraft(db, aid)
    if not ac or not ac["grounding"]:
        raise GoaError("This aircraft isn't grounded")
    g = ac["grounding"]
    m = _mech_pick(db, form)
    notes = s(form.get("rts_notes"))
    if not notes:
        raise GoaError("Describe the corrective action and the return-to-service statement")
    if not flag(form.get("confirm")):
        raise GoaError("Tick the box to confirm the aircraft is airworthy and the work is recorded")
    eform = {"book_type": "airframe", "entry_date": form.get("entry_date") or today().isoformat(), "mechanic_id": m["id"],
             "hobbs_time": form.get("hobbs_time"), "tach_time": form.get("tach_time"), "entry_type": "rts",
             "description": f"{notes}\n\nReturned to service after grounding: {g['reason']}", "visible_to_pilots": "1"}
    eid = await add_entry(db, aid, eform, uploads, user, work_order_id=g["work_order_id"])
    db.execute(text("""UPDATE goa.groundings SET rts_at = now(), rts_by_name = :u, mechanic_id = :m, rts_name = :mn, rts_cert = :mc,
        rts_notes = :n, logbook_entry_id = :e WHERE id = :g"""), {"u": user, "m": m["id"], "mn": m["name"], "mc": cert_of(m), "n": notes, "e": eid, "g": g["id"]})
    db.execute(text("UPDATE goa.aircraft SET status = :st, updated_at = now() WHERE id = :a"), {"st": g["prev_status"] or "active", "a": aid})
    if g["squawk_id"]:
        db.execute(text("UPDATE goa.squawks SET status = 'closed', resolution = COALESCE(resolution, :n), closed_date = :t, updated_at = now() WHERE id = :s AND status <> 'closed'"),
                   {"n": notes, "t": today(), "s": g["squawk_id"]})
    if g["work_order_id"]:
        db.execute(text("""UPDATE goa.work_orders SET status = 'completed', completed_at = COALESCE(completed_at, now()), work_performed = COALESCE(work_performed, :n),
            signed_name = :mn, signed_cert = :mc, signed_at = now(), signed_by_name = :u, logbook_entry_id = COALESCE(logbook_entry_id, :e), maintenance_hold = false
            WHERE id = :w AND status IN ('draft','open','in_progress','awaiting_parts')"""),
                   {"n": notes, "mn": m["name"], "mc": cert_of(m), "u": user, "e": eid, "w": g["work_order_id"]})
    audit(db, aid, "grounding", g["id"], "returned to service", f"{m['name']} · {notes[:200]}", user)
    return eid


def groundings(db: Session, aid: int) -> list[dict]:
    return _rows(db, "SELECT * FROM goa.groundings WHERE aircraft_id = :a ORDER BY grounded_at DESC", {"a": aid})


# ------------------------------------------------------------------ ADs / SBs
def ads(db: Session, aid: int) -> list[dict]:
    ac = aircraft(db, aid)
    rows = _rows(db, "SELECT * FROM goa.ads WHERE aircraft_id = :a ORDER BY category, ad_number", {"a": aid})
    for r in rows:
        if r["compliance"] == "not_applicable":
            r["state"] = "none"
        else:
            r["state"] = due_state(r["next_due_date"], r["next_due_hours"], hours_for(ac, "hobbs"))
            if r["status_override"] in ("due", "overdue") and r["state"] in ("ok", "none"):
                r["state"] = r["status_override"]
    return rows


def save_ad(db: Session, aid: int, adid: int | None, form, user: str) -> int:
    p = {"a": aid, "doc_type": "SB" if form.get("doc_type") == "SB" else "AD",
         "category": form.get("category") if form.get("category") in dict(AD_CATEGORIES) else "airframe",
         "ad_number": s(form.get("ad_number"), 100), "title": s(form.get("title"), 255), "applicability": s(form.get("applicability"), 200),
         "effective_date": day(form.get("effective_date"), "Effective date"), "notes": s(form.get("notes")),
         "compliance": form.get("compliance") if form.get("compliance") in dict(AD_COMPLIANCE) else None,
         "compliance_method": s(form.get("compliance_method")), "is_recurring": flag(form.get("is_recurring")),
         "interval_hours": num(form.get("interval_hours"), "Interval hours"), "interval_months": integer(form.get("interval_months"), "Interval months"),
         "next_due_date": day(form.get("next_due_date"), "Next due date"), "next_due_hours": num(form.get("next_due_hours"), "Next due hours"),
         "maintenance_hold": flag(form.get("maintenance_hold"))}
    if not p["ad_number"]:
        raise GoaError("AD / SB number is required")
    cols = [c for c in p if c != "a"]
    if adid:
        db.execute(text(f"UPDATE goa.ads SET {', '.join(f'{c} = :{c}' for c in cols)}, updated_at = now() WHERE id = :id AND aircraft_id = :a"), {**p, "id": adid})
    else:
        adid = _val(db, f"INSERT INTO goa.ads (aircraft_id, {', '.join(cols)}) VALUES (:a, {', '.join(':' + c for c in cols)}) RETURNING id", p)
    audit(db, aid, "ad", adid, "saved", f"{p['doc_type']} {p['ad_number']}", user)
    return adid


async def comply_ad(db: Session, aid: int, adid: int, form, uploads: list, user: str) -> int:
    ad = _one(db, "SELECT * FROM goa.ads WHERE id = :d AND aircraft_id = :a", {"d": adid, "a": aid})
    if not ad:
        raise GoaError("AD not found")
    ac = aircraft(db, aid)
    done = day(form.get("entry_date"), "Date") or today()
    hobbs = num(form.get("hobbs_time"), "Hobbs") or ac.get("current_hobbs")
    method = s(form.get("compliance_method")) or ad["compliance_method"] or "Complied with"
    book = {"engine": "engine", "prop": "prop"}.get(ad["category"], "airframe")
    eid = await add_entry(db, aid, {**{k: form.get(k) for k in ("mechanic_id", "tach_time")}, "book_type": book, "entry_date": done.isoformat(),
                                    "hobbs_time": str(hobbs or ""), "entry_type": "ad",
                                    "description": f"{ad['doc_type']} {ad['ad_number']} {ad['title'] or ''}: {method}".strip()}, uploads, user)
    m = mechanic(db, integer(form.get("mechanic_id")))
    nd = done + timedelta(days=round((ad["interval_months"] or 0) * 30.44)) if ad["is_recurring"] and ad["interval_months"] else None
    nh = (Decimal(str(hobbs)) + ad["interval_hours"]) if ad["is_recurring"] and ad["interval_hours"] and hobbs is not None else None
    if ad["is_recurring"] and not (ad["interval_months"] or ad["interval_hours"]):
        # No interval on file: leave the next-due values for whoever keeps the AD list to set.
        nd, nh = day(form.get("next_due_date"), "Next due date") or ad["next_due_date"], num(form.get("next_due_hours"), "Next due hours") or ad["next_due_hours"]
    db.execute(text("""UPDATE goa.ads SET last_complied_date = :d, last_complied_hobbs = :h, last_complied_tach = :t, complied_by = :m,
        compliance = CASE WHEN is_recurring THEN 'recurring' ELSE 'complied' END, compliance_method = :cm, next_due_date = :nd, next_due_hours = :nh,
        status_override = 'ok', last_logbook_entry_id = :e, updated_at = now() WHERE id = :id"""),
               {"d": done, "h": hobbs, "t": num(form.get("tach_time"), "Tach"), "m": m and m["name"], "cm": method, "nd": nd, "nh": nh, "e": eid, "id": adid})
    audit(db, aid, "ad", adid, "complied", f"{ad['ad_number']} · logbook #{eid}", user)
    return eid


# ------------------------------------------------------------------ STC / 337
def stcs(db: Session, aid: int) -> list[dict]:
    rows = _rows(db, "SELECT * FROM goa.stc_entries WHERE aircraft_id = :a ORDER BY record_type, COALESCE(approval_date, entry_date) DESC NULLS LAST, id", {"a": aid})
    files = _rows(db, "SELECT f.* FROM goa.stc_files f JOIN goa.stc_entries e ON e.id = f.entry_id WHERE e.aircraft_id = :a ORDER BY f.sort_order, f.id", {"a": aid})
    for r in rows:
        r["files"] = [f for f in files if f["entry_id"] == r["id"]]
    return rows


async def add_stc(db: Session, aid: int, form, uploads: list, user: str) -> int:
    ac = aircraft(db, aid)
    rt = "form337" if form.get("record_type") == "form337" else "stc"
    p = {"a": aid, "rt": rt, "ed": day(form.get("entry_date"), "Date"), "t": s(form.get("title"), 255), "d": s(form.get("description")),
         "sn": s(form.get("stc_number"), 100), "fn": s(form.get("form337_number"), 100), "ad": day(form.get("approval_date"), "Approval date"),
         "fa": s(form.get("field_approval"), 255)}
    if not (p["t"] or p["sn"] or p["fn"]):
        raise GoaError("Give the STC number, 337 number or a title")
    sid = _val(db, """INSERT INTO goa.stc_entries (aircraft_id, record_type, entry_date, title, description, stc_number, form337_number, approval_date, field_approval)
        VALUES (:a, :rt, :ed, :t, :d, :sn, :fn, :ad, :fa) RETURNING id""", p)
    for i, up in enumerate(uploads or []):
        f = await store_upload(up, f"aircraft/{_safe(ac['tail_number'])}/stc")
        if f:
            db.execute(text("""INSERT INTO goa.stc_files (entry_id, file_rel_path, original_filename, mime_type, file_size, sha256, sort_order)
                VALUES (:e, :r, :o, :m, :sz, :sha, :i)"""), {"e": sid, "r": f["rel"], "o": f["name"], "m": f["mime"], "sz": f["size"], "sha": f["sha"], "i": i})
    audit(db, aid, "stc", sid, "added", p["sn"] or p["fn"] or p["t"], user)
    return sid


# ------------------------------------------------------------------ inspections
def inspections(db: Session, aid: int | None = None) -> list[dict]:
    rows = _rows(db, f"""SELECT i.*, a.tail_number, a.current_hobbs, a.current_tach FROM goa.inspections i JOIN goa.aircraft a ON a.id = i.aircraft_id
        WHERE i.active {'AND i.aircraft_id = :a' if aid else ''} ORDER BY a.tail_number, i.next_due_date NULLS LAST, i.name""", {"a": aid})
    for r in rows:
        r["current"] = r["current_tach"] if r["time_basis"] == "tach" else r["current_hobbs"]
        r["state"] = due_state(r["next_due_date"], r["next_due_hours"], r["current"], r["warn_days"], r["warn_hours"])
        r["hours_left"] = (float(r["next_due_hours"]) - float(r["current"])) if r["next_due_hours"] is not None and r["current"] is not None else None
    return rows


def _next_due(last_date, last_hours, ih, im):
    nd = (last_date + timedelta(days=round(im * 30.44))) if last_date and im else None
    if nd and im == 12:  # annual-type: end of the month a year later
        nd = (date(last_date.year + 1, last_date.month % 12 + 1, 1) - timedelta(days=1)) if last_date.month < 12 else date(last_date.year + 1, 12, 31)
    nh = (Decimal(str(last_hours)) + Decimal(str(ih))) if last_hours is not None and ih else None
    return nd, nh


def save_inspection(db: Session, aid: int, iid: int | None, form, user: str) -> int:
    p = {"a": aid, "name": s(form.get("name"), 120), "reg_ref": s(form.get("reg_ref"), 60),
         "interval_hours": num(form.get("interval_hours"), "Interval hours"), "interval_months": integer(form.get("interval_months"), "Interval months"),
         "time_basis": "tach" if form.get("time_basis") == "tach" else "hobbs",
         "last_done_date": day(form.get("last_done_date"), "Last done"), "last_done_hours": num(form.get("last_done_hours"), "Last done hours"),
         "warn_days": integer(form.get("warn_days")) or 30, "warn_hours": num(form.get("warn_hours")) or 10, "notes": s(form.get("notes"))}
    if not p["name"]:
        raise GoaError("Inspection name is required")
    nd, nh = _next_due(p["last_done_date"], p["last_done_hours"], p["interval_hours"], p["interval_months"])
    p["next_due_date"] = day(form.get("next_due_date")) or nd
    p["next_due_hours"] = num(form.get("next_due_hours")) or nh
    cols = [c for c in p if c != "a"]
    if iid:
        db.execute(text(f"UPDATE goa.inspections SET {', '.join(f'{c} = :{c}' for c in cols)}, updated_at = now() WHERE id = :id AND aircraft_id = :a"), {**p, "id": iid})
    else:
        iid = _val(db, f"INSERT INTO goa.inspections (aircraft_id, {', '.join(cols)}) VALUES (:a, {', '.join(':' + c for c in cols)}) RETURNING id", p)
    audit(db, aid, "inspection", iid, "saved", p["name"], user)
    return iid


def add_standard_inspections(db: Session, aid: int, user: str) -> int:
    have = {r["name"] for r in _rows(db, "SELECT name FROM goa.inspections WHERE aircraft_id = :a", {"a": aid})}
    n = 0
    for name, ref, ih, im in STANDARD_INSPECTIONS:
        if name not in have:
            db.execute(text("INSERT INTO goa.inspections (aircraft_id, name, reg_ref, interval_hours, interval_months) VALUES (:a, :n, :r, :ih, :im)"),
                       {"a": aid, "n": name, "r": ref or None, "ih": ih, "im": im})
            n += 1
    audit(db, aid, "inspection", None, "standard list added", f"{n} inspections", user)
    return n


async def sign_inspection(db: Session, aid: int, iid: int, form, uploads: list, user: str) -> int:
    i = _one(db, "SELECT * FROM goa.inspections WHERE id = :i AND aircraft_id = :a", {"i": iid, "a": aid})
    if not i:
        raise GoaError("Inspection not found")
    ac = aircraft(db, aid)
    done = day(form.get("entry_date"), "Date") or today()
    hrs = num(form.get("hours"), "Hours") or hours_for(ac, i["time_basis"])
    desc = s(form.get("description")) or f"{i['name']} completed{(' per ' + i['reg_ref']) if i['reg_ref'] else ''}."
    eform = {"mechanic_id": form.get("mechanic_id"), "book_type": "airframe", "entry_date": done.isoformat(),
             ("tach_time" if i["time_basis"] == "tach" else "hobbs_time"): str(hrs or ""),
             "entry_type": "annual" if "annual" in i["name"].lower() else "100hr" if "100" in i["name"] else "inspection",
             "description": desc, "visible_to_pilots": "1"}
    eid = await add_entry(db, aid, eform, uploads, user)
    m = mechanic(db, integer(form.get("mechanic_id")))
    nd, nh = _next_due(done, hrs, i["interval_hours"], i["interval_months"])
    db.execute(text("""UPDATE goa.inspections SET last_done_date = :d, last_done_hours = :h, next_due_date = :nd, next_due_hours = :nh,
        last_mechanic_name = :mn, last_mechanic_cert = :mc, last_logbook_entry_id = :e, updated_at = now() WHERE id = :i"""),
               {"d": done, "h": hrs, "nd": nd, "nh": nh, "mn": m["name"], "mc": cert_of(m), "e": eid, "i": iid})
    audit(db, aid, "inspection", iid, "signed off", f"{i['name']} · logbook #{eid}", user)
    return eid


# ------------------------------------------------------------------ work orders
def work_orders(db: Session, aid: int | None = None, status: str = "open") -> list[dict]:
    w, p = ["TRUE"], {"a": aid}
    if aid:
        w.append("w.aircraft_id = :a")
    if status == "open":
        w.append(f"w.status IN {OPEN_WO}")
    elif status:
        w.append("w.status = :st"); p["st"] = status
    return _rows(db, f"""SELECT w.*, a.tail_number, m.name AS mechanic_name FROM goa.work_orders w JOIN goa.aircraft a ON a.id = w.aircraft_id
        LEFT JOIN goa.mechanics m ON m.id = w.mechanic_id WHERE {' AND '.join(w)}
        ORDER BY (w.status IN ('completed','cancelled')), CASE w.priority WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'normal' THEN 2 ELSE 3 END,
        w.due_date NULLS LAST, w.id DESC LIMIT 300""", p)


def work_order(db: Session, wid: int) -> dict | None:
    w = _one(db, """SELECT w.*, a.tail_number, m.name AS mechanic_name FROM goa.work_orders w JOIN goa.aircraft a ON a.id = w.aircraft_id
        LEFT JOIN goa.mechanics m ON m.id = w.mechanic_id WHERE w.id = :w""", {"w": wid})
    if w:
        w["parts"] = _rows(db, "SELECT * FROM goa.wo_parts WHERE work_order_id = :w ORDER BY id", {"w": wid})
        w["labor"] = _rows(db, "SELECT l.*, m.name AS mechanic_name FROM goa.wo_labor l LEFT JOIN goa.mechanics m ON m.id = l.mechanic_id WHERE work_order_id = :w ORDER BY work_date, id", {"w": wid})
        w["squawks"] = _rows(db, "SELECT * FROM goa.squawks WHERE work_order_id = :w OR id = :s ORDER BY id", {"w": wid, "s": w["squawk_id"]})
    return w


def save_work_order(db: Session, aid: int, wid: int | None, form, user: str) -> int:
    p = {"a": aid, "wo_type": form.get("wo_type") if form.get("wo_type") in dict(WO_TYPES) else "corrective",
         "title": s(form.get("title"), 160), "description": s(form.get("description")),
         "priority": form.get("priority") if form.get("priority") in dict(PRIORITIES) else "normal",
         "status": form.get("status") if form.get("status") in dict(WO_STATUSES) and form.get("status") != "completed" else "open",
         "mechanic_id": integer(form.get("mechanic_id")), "due_date": day(form.get("due_date"), "Due date"),
         "scheduled_start": day(form.get("scheduled_start"), "Start"), "scheduled_end": day(form.get("scheduled_end"), "End"),
         "est_hours": num(form.get("est_hours"), "Estimated hours"), "maintenance_hold": flag(form.get("maintenance_hold")),
         "squawk_id": integer(form.get("squawk_id")), "inspection_id": integer(form.get("inspection_id")), "ad_id": integer(form.get("ad_id")),
         "hobbs_at": num(form.get("hobbs_at"), "Hobbs")}
    if not p["title"]:
        raise GoaError("Work order title is required")
    cols = [c for c in p if c != "a"]
    if wid:
        old = work_order(db, wid)
        if old and old["status"] == "completed":
            raise GoaError("A completed work order can't be edited")
        db.execute(text(f"UPDATE goa.work_orders SET {', '.join(f'{c} = :{c}' for c in cols)}, updated_at = now() WHERE id = :id AND aircraft_id = :a"), {**p, "id": wid})
        audit(db, aid, "work_order", wid, "updated", f"{wo_no(wid)} {p['status']}", user)
    else:
        wid = _val(db, f"INSERT INTO goa.work_orders (aircraft_id, {', '.join(cols)}, created_by_name) VALUES (:a, {', '.join(':' + c for c in cols)}, :u) RETURNING id", {**p, "u": user})
        audit(db, aid, "work_order", wid, "opened", f"{wo_no(wid)} {p['title']}", user)
    if p["squawk_id"]:
        db.execute(text("UPDATE goa.squawks SET work_order_id = :w, status = CASE WHEN status = 'open' THEN 'in_progress' ELSE status END WHERE id = :s AND aircraft_id = :a"),
                   {"w": wid, "s": p["squawk_id"], "a": aid})
    return wid


def add_wo_part(db: Session, wid: int, form, user: str) -> None:
    w = work_order(db, wid)
    desc = s(form.get("description"), 200)
    if not w or not desc:
        raise GoaError("Describe the part")
    db.execute(text("INSERT INTO goa.wo_parts (work_order_id, part_number, description, qty, unit_cost, status) VALUES (:w, :pn, :d, :q, :c, :st)"),
               {"w": wid, "pn": s(form.get("part_number"), 80), "d": desc, "q": num(form.get("qty"), "Qty") or 1, "c": num(form.get("unit_cost"), "Unit cost"),
                "st": form.get("status") if form.get("status") in dict(PART_STATUSES) else "needed"})
    audit(db, w["aircraft_id"], "work_order", wid, "part added", desc, user)


def set_wo_part(db: Session, pid: int, status: str, user: str) -> int:
    r = _one(db, "SELECT p.*, w.aircraft_id FROM goa.wo_parts p JOIN goa.work_orders w ON w.id = p.work_order_id WHERE p.id = :p", {"p": pid})
    if not r or status not in dict(PART_STATUSES):
        raise GoaError("Part not found")
    db.execute(text("UPDATE goa.wo_parts SET status = :s WHERE id = :p"), {"s": status, "p": pid})
    audit(db, r["aircraft_id"], "work_order", r["work_order_id"], "part " + status, r["description"], user)
    return r["work_order_id"]


def add_wo_labor(db: Session, wid: int, form, user: str) -> None:
    w = work_order(db, wid)
    h = num(form.get("hours"), "Hours")
    if not w or not h:
        raise GoaError("Enter the hours worked")
    db.execute(text("INSERT INTO goa.wo_labor (work_order_id, mechanic_id, work_date, hours, notes) VALUES (:w, :m, :d, :h, :n)"),
               {"w": wid, "m": integer(form.get("mechanic_id")), "d": day(form.get("work_date")) or today(), "h": h, "n": s(form.get("notes"), 255)})
    audit(db, w["aircraft_id"], "work_order", wid, "labor", f"{h} h", user)


async def complete_work_order(db: Session, wid: int, form, uploads: list, user: str) -> int:
    w = work_order(db, wid)
    if not w or w["status"] in ("completed", "cancelled"):
        raise GoaError("This work order is already closed")
    perf = s(form.get("work_performed"))
    if not perf:
        raise GoaError("Describe the work performed (it becomes the logbook entry)")
    book = form.get("book_type") or "airframe"
    eid = await add_entry(db, w["aircraft_id"], {"mechanic_id": form.get("mechanic_id"), "book_type": book, "entry_date": form.get("entry_date"),
                                                 "hobbs_time": form.get("hobbs_time"), "tach_time": form.get("tach_time"),
                                                 "entry_type": "inspection" if w["wo_type"] == "inspection" else "ad" if w["wo_type"] == "ad_sb" else "maintenance",
                                                 "description": f"{perf}\n\n({wo_no(wid)} {w['title']})", "visible_to_pilots": form.get("visible_to_pilots")},
                          uploads, user, work_order_id=wid)
    m = mechanic(db, integer(form.get("mechanic_id")))
    db.execute(text("""UPDATE goa.work_orders SET status = 'completed', work_performed = :p, signed_name = :mn, signed_cert = :mc, signed_at = now(),
        signed_by_name = :u, logbook_entry_id = :e, completed_at = now(), maintenance_hold = false, updated_at = now() WHERE id = :w"""),
               {"p": perf, "mn": m["name"], "mc": cert_of(m), "u": user, "e": eid, "w": wid})
    if flag(form.get("close_squawks")):
        db.execute(text("""UPDATE goa.squawks SET status = 'closed', resolution = COALESCE(resolution, :p), closed_date = :t, updated_at = now()
            WHERE (work_order_id = :w OR id = :s) AND status <> 'closed'"""), {"p": perf[:2000], "t": today(), "w": wid, "s": w["squawk_id"]})
    audit(db, w["aircraft_id"], "work_order", wid, "completed", f"{wo_no(wid)} · logbook #{eid}", user)
    return eid


def cancel_work_order(db: Session, wid: int, user: str) -> None:
    w = work_order(db, wid)
    if not w or w["status"] in ("completed", "cancelled"):
        raise GoaError("This work order is already closed")
    db.execute(text("UPDATE goa.work_orders SET status = 'cancelled', maintenance_hold = false, updated_at = now() WHERE id = :w"), {"w": wid})
    audit(db, w["aircraft_id"], "work_order", wid, "cancelled", wo_no(wid), user)


# ------------------------------------------------------------------ components
def components(db: Session, aid: int | None = None) -> list[dict]:
    rows = _rows(db, f"""SELECT c.*, a.tail_number, a.current_hobbs, a.current_tach FROM goa.components c LEFT JOIN goa.aircraft a ON a.id = c.aircraft_id
        {'WHERE c.aircraft_id = :a' if aid else ''} ORDER BY a.tail_number NULLS LAST, CASE c.kind WHEN 'engine' THEN 0 WHEN 'prop' THEN 1 ELSE 2 END, c.name""", {"a": aid})
    for c in rows:
        cur = c["current_tach"] if c["time_basis"] == "tach" else c["current_hobbs"]
        flown = (float(cur) - float(c["baseline_aircraft_hours"])) if cur is not None and c["baseline_aircraft_hours"] is not None and c["status"] == "in_service" else 0.0
        c["tsn"] = (float(c["baseline_tsn"]) + flown) if c["baseline_tsn"] is not None else None
        c["tso"] = (float(c["baseline_tso"]) + flown) if c["baseline_tso"] is not None else None
        lim = c["tbo_hours"] or c["limit_hours"]
        since = c["tso"] if c["tbo_hours"] and c["tso"] is not None else c["tsn"]
        c["hours_left"] = (float(lim) - since) if lim and since is not None else None
        months_due = None
        if c["limit_months"] and (c["last_overhaul_date"] or c["installed_date"]):
            base = c["last_overhaul_date"] or c["installed_date"]
            months_due = base + timedelta(days=round(c["limit_months"] * 30.44))
        c["due_date"] = months_due
        c["state"] = due_state(months_due, (since + c["hours_left"]) if c["hours_left"] is not None else None, since, 60, 25) \
            if (c["life_limited"] or lim or months_due) and c["status"] == "in_service" else "none"
    return rows


def component(db: Session, cid: int) -> dict | None:
    c = next((x for x in components(db) if x["id"] == cid), None)
    if c:
        c["events"] = _rows(db, "SELECT * FROM goa.component_events WHERE component_id = :c ORDER BY event_date DESC, id DESC", {"c": cid})
    return c


def save_component(db: Session, cid: int | None, form, user: str) -> int:
    p = {"aircraft_id": integer(form.get("aircraft_id")), "kind": form.get("kind") if form.get("kind") in dict(COMP_KINDS) else "component",
         "position": s(form.get("position"), 30), "name": s(form.get("name"), 120), "make": s(form.get("make"), 80), "model": s(form.get("model"), 80),
         "part_number": s(form.get("part_number"), 60), "serial_number": s(form.get("serial_number"), 60), "life_limited": flag(form.get("life_limited")),
         "tbo_hours": num(form.get("tbo_hours"), "TBO"), "limit_hours": num(form.get("limit_hours"), "Hour limit"),
         "limit_cycles": integer(form.get("limit_cycles"), "Cycle limit"), "limit_months": integer(form.get("limit_months"), "Month limit"),
         "time_basis": "tach" if form.get("time_basis") == "tach" else "hobbs", "installed_date": day(form.get("installed_date"), "Installed"),
         "baseline_date": day(form.get("baseline_date"), "Baseline date") or today(),
         "baseline_aircraft_hours": num(form.get("baseline_aircraft_hours"), "Aircraft hours at baseline"),
         "baseline_tsn": num(form.get("baseline_tsn"), "TSN"), "baseline_tso": num(form.get("baseline_tso"), "TSO"),
         "last_overhaul_date": day(form.get("last_overhaul_date"), "Last overhaul"),
         "status": form.get("status") if form.get("status") in dict(COMP_STATUSES) else "in_service", "notes": s(form.get("notes"))}
    if not p["name"]:
        raise GoaError("Component name is required")
    cols = list(p)
    if cid:
        db.execute(text(f"UPDATE goa.components SET {', '.join(f'{c} = :{c}' for c in cols)}, updated_at = now() WHERE id = :id"), {**p, "id": cid})
        audit(db, p["aircraft_id"], "component", cid, "updated", p["name"], user)
    else:
        cid = _val(db, f"INSERT INTO goa.components ({', '.join(cols)}) VALUES ({', '.join(':' + c for c in cols)}) RETURNING id", p)
        db.execute(text("INSERT INTO goa.component_events (component_id, aircraft_id, event, event_date, aircraft_hours, tsn, tso, created_by_name) VALUES (:c, :a, 'added', :d, :h, :tsn, :tso, :u)"),
                   {"c": cid, "a": p["aircraft_id"], "d": p["baseline_date"], "h": p["baseline_aircraft_hours"], "tsn": p["baseline_tsn"], "tso": p["baseline_tso"], "u": user})
        audit(db, p["aircraft_id"], "component", cid, "added", p["name"], user)
    return cid


def component_event(db: Session, cid: int, form, user: str) -> None:
    c = component(db, cid)
    ev = form.get("event")
    if not c or ev not in dict(COMP_EVENTS):
        raise GoaError("Pick what happened")
    d = day(form.get("event_date"), "Date") or today()
    hrs = num(form.get("aircraft_hours"), "Aircraft hours")
    db.execute(text("""INSERT INTO goa.component_events (component_id, aircraft_id, event, event_date, aircraft_hours, tsn, tso, performed_by, notes, created_by_name)
        VALUES (:c, :a, :e, :d, :h, :tsn, :tso, :pb, :n, :u)"""),
               {"c": cid, "a": c["aircraft_id"], "e": ev, "d": d, "h": hrs, "tsn": c["tsn"], "tso": c["tso"], "pb": s(form.get("performed_by"), 160),
                "n": s(form.get("notes")), "u": user})
    if ev == "overhauled":
        db.execute(text("UPDATE goa.components SET baseline_tso = 0, baseline_tsn = :tsn, baseline_aircraft_hours = COALESCE(:h, baseline_aircraft_hours), baseline_date = :d, last_overhaul_date = :d, updated_at = now() WHERE id = :c"),
                   {"tsn": c["tsn"], "h": hrs, "d": d, "c": cid})
    elif ev == "removed":
        db.execute(text("UPDATE goa.components SET status = 'removed', baseline_tsn = :tsn, baseline_tso = :tso, updated_at = now() WHERE id = :c"), {"tsn": c["tsn"], "tso": c["tso"], "c": cid})
    elif ev == "installed":
        db.execute(text("UPDATE goa.components SET status = 'in_service', aircraft_id = COALESCE(:a, aircraft_id), installed_date = :d, baseline_date = :d, baseline_aircraft_hours = :h, updated_at = now() WHERE id = :c"),
                   {"a": integer(form.get("aircraft_id")), "d": d, "h": hrs, "c": cid})
    audit(db, c["aircraft_id"], "component", cid, ev, c["name"], user)


# ------------------------------------------------------------------ documents
def documents(db: Session, aid: int) -> list[dict]:
    rows = _rows(db, "SELECT * FROM goa.documents WHERE aircraft_id = :a ORDER BY category, title", {"a": aid})
    for r in rows:
        r["state"] = due_state(r["expires_on"], None, None, 30) if r["expires_on"] else "none"
    return rows


async def add_document(db: Session, aid: int, form, upload, user: str) -> int:
    ac = aircraft(db, aid)
    cat = form.get("category") if form.get("category") in dict(DOC_CATEGORIES) else "other"
    title = s(form.get("title"), 160)
    if not title:
        raise GoaError("Document title is required")
    f = await store_upload(upload, f"aircraft/{_safe(ac['tail_number'])}/documents")
    did = _val(db, """INSERT INTO goa.documents (aircraft_id, category, title, description, file_path, file_name, size_bytes, issued_on, expires_on, uploaded_by_name)
        VALUES (:a, :c, :t, :d, :fp, :fn, :sz, :io, :eo, :u) RETURNING id""",
               {"a": aid, "c": cat, "t": title, "d": s(form.get("description"), 255), "fp": f and f["rel"], "fn": f and f["name"], "sz": f and f["size"],
                "io": day(form.get("issued_on"), "Issued"), "eo": day(form.get("expires_on"), "Expires"), "u": user})
    audit(db, aid, "document", did, "added", title, user)
    return did


# ------------------------------------------------------------------ fleet-wide due list (compliance)
def due_items(db: Session) -> list[dict]:
    """Everything with a due date or hours across the fleet, worst first."""
    out = []
    acs = {a["id"]: a for a in _rows(db, "SELECT * FROM goa.aircraft WHERE status <> 'inactive'")}
    for i in inspections(db):
        if i["aircraft_id"] in acs and i["state"] != "none":
            out.append({"aircraft_id": i["aircraft_id"], "tail": i["tail_number"], "kind": "Inspection", "name": i["name"], "state": i["state"],
                        "due_date": i["next_due_date"], "due_hours": i["next_due_hours"], "hours_left": i["hours_left"],
                        "href": f"/goa/aircraft/{i['aircraft_id']}?tab=inspections"})
    for aid, ac in acs.items():
        for a in ads(db, aid):
            if a["state"] in ("due", "overdue") or a["next_due_date"] or a["next_due_hours"]:
                if a["state"] == "none":
                    continue
                out.append({"aircraft_id": aid, "tail": ac["tail_number"], "kind": a["doc_type"], "name": f"{a['ad_number']} {a['title'] or ''}".strip(),
                            "state": a["state"], "due_date": a["next_due_date"], "due_hours": a["next_due_hours"],
                            "hours_left": (float(a["next_due_hours"]) - float(ac["current_hobbs"])) if a["next_due_hours"] is not None and ac["current_hobbs"] is not None else None,
                            "href": f"/goa/aircraft/{aid}?tab=ads"})
        for d in documents(db, aid):
            if d["state"] != "none":
                out.append({"aircraft_id": aid, "tail": ac["tail_number"], "kind": "Document", "name": d["title"], "state": d["state"],
                            "due_date": d["expires_on"], "due_hours": None, "hours_left": None, "href": f"/goa/aircraft/{aid}?tab=documents"})
    for c in components(db):
        if c["aircraft_id"] in acs and c["state"] != "none":
            out.append({"aircraft_id": c["aircraft_id"], "tail": c["tail_number"], "kind": label(COMP_KINDS, c["kind"]), "name": c["name"], "state": c["state"],
                        "due_date": c["due_date"], "due_hours": None, "hours_left": c["hours_left"], "href": f"/goa/components/{c['id']}"})
    rank = {"overdue": 0, "due": 1, "ok": 2}
    out.sort(key=lambda d: (rank.get(d["state"], 3), d["due_date"] or date.max, d["hours_left"] if d["hours_left"] is not None else 1e9))
    return out


def counts(db: Session) -> dict:
    return _one(db, f"""SELECT
        (SELECT COUNT(*) FROM goa.aircraft WHERE status <> 'inactive') AS aircraft,
        (SELECT COUNT(*) FROM goa.aircraft WHERE status = 'maintenance') AS grounded,
        (SELECT COUNT(*) FROM goa.aircraft WHERE jump_plane AND status <> 'inactive') AS jump,
        (SELECT COUNT(*) FROM goa.squawks WHERE status <> 'closed') AS squawks,
        (SELECT COUNT(*) FROM goa.work_orders WHERE status IN {OPEN_WO}) AS wos""") or {}
