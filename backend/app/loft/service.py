"""Parachute loft (Here's Hopin It Opens) data: rigs, customers, pack records, work orders, inspections.

Everything lives in the `loft` schema of the Hoodoo database (copied from SkyForge on 2026-12-11). Raw SQL on
the request session; every write commits on its own. Dates are Alaska dates.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

AK = ZoneInfo("America/Anchorage")
RESERVE_DAYS = 180
INSPECTION_LIMIT = 25

SERVICES = [
    ("reserve", "Reserve Repack"), ("pack_job", "Main Pack Job"), ("inspection", "Inspection"),
    ("aad", "AAD Service"), ("repair", "Harness / Container Repair"), ("lines", "Line Replacement"),
    ("canopy", "Canopy Repair"), ("assemble", "Assembly"), ("other", "Other"),
]
# Shannon's loft price list (2026-12-11). Prefills a work order's price; the rigger can still change it.
RATES = [
    ("res_sport", "Reserve Inspection & Repack, Sport/Student", 10000), ("res_tandem", "Reserve Inspection & Repack, Tandem", 13000),
    ("asm_sport", "Reserve or Main Assemble, Sport", 3000), ("asm_tandem", "Reserve or Main Assemble, Tandem", 4000),
    ("insp_main", "Inspect Main", 3000), ("pack_sport", "Pack Main, Sport/Student", 1500), ("pack_tandem", "Pack Main, Tandem", 3000),
    ("untangle", "Untangle Main/Reserve", 1500), ("aad_open", "Open/Close Reserve Container + Install AAD", 5500),
    ("aad_swap", "Install/Remove AAD", 1000), ("lines_sport", "Install Line Set, Sport (+ line set cost)", 15000),
    ("lines_tandem", "Install Line Set, Tandem (+ line set cost)", 18000),
    ("wash", "Wash Container (excl. reserve & AAD work)", 10000), ("insp_hc", "Inspection, Harness/Container", 3000),
]
PRIORITIES = [("high", "High", "bad"), ("med", "Med", "warn"), ("low", "Low", "info")]
STATUSES = [("open", "Open", "open"), ("scheduled", "Scheduled", "info"), ("in_progress", "In Progress", "info"),
            ("completed", "Completed", "ok"), ("cancelled", "Cancelled", "muted")]
CHECKLIST = [
    ("container", "Container – General Condition"), ("harness", "Harness – Webbing, Stitching, Hardware"),
    ("three_ring", "3-Ring System – Function & Wear"), ("main", "Main Canopy – Fabric, Lines, Trim"),
    ("reserve", "Reserve Canopy – Fabric, Lines, Trim"), ("closing_loop", "Closing Loop – Condition & Length"),
    ("aad", "AAD – Test / Battery / Install"), ("reserve_pack", "Reserve Pack – Pack & Seal"),
    ("main_pack", "Main Pack – Pack & Stow"), ("data_card", "Data Card – Update & Sign"),
    ("final_qc", "Final – QC & Airworthiness"),
]
CONDITIONS = ["Good", "Fair", "Worn", "Needs Repair", "Unserviceable"]


def today() -> date:
    return datetime.now(AK).date()


def _rows(db: Session, sql: str, p: dict | None = None) -> list[dict]:
    return [dict(r) for r in db.execute(text(sql), p or {}).mappings().all()]


def _one(db: Session, sql: str, p: dict | None = None) -> dict | None:
    r = db.execute(text(sql), p or {}).mappings().first()
    return dict(r) if r else None


def available(db: Session) -> bool:
    return bool(db.execute(text("SELECT to_regclass('loft.work_orders')")).scalar())


def wo_no(i: int | None) -> str:
    return f"WO-{i:04d}" if i else "—"


def initials(name: str | None) -> str:
    parts = [p for p in (name or "").replace(".", " ").split() if p]
    return ((parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")) if parts else "?").upper()


def cert_of(g: dict | None) -> str:
    """What prints in a record's certificate box (20 characters): the certificate number, else the rating."""
    if not g:
        return ""
    return (g.get("cert_no") or g.get("rating") or "")[:20]


INACTIVE_STATE = {"key": "inactive", "label": "Inactive", "tone": "muted"}


def repack_state(days: int | None) -> dict:
    if days is None:
        return {"key": "none", "label": "No Record", "tone": "muted"}
    if days < 0:
        return {"key": "overdue", "label": "Overdue", "tone": "bad"}
    if days <= 7:
        return {"key": "due7", "label": "Due in 7 Days", "tone": "warn"}
    if days <= 30:
        return {"key": "due30", "label": "Due in 30 Days", "tone": "warn"}
    return {"key": "ok", "label": "In Compliance", "tone": "ok"}


# ------------------------------------------------------------------ rigs
_RIG_SQL = """
    WITH res AS (
        SELECT DISTINCT ON (rig_id) rig_id, id AS rec_id, pack_date, due_date, by_name, by_cert
        FROM loft.records WHERE record_type = 'reserve' AND rig_id IS NOT NULL
        ORDER BY rig_id, pack_date DESC NULLS LAST, id DESC
    ), pj AS (
        SELECT DISTINCT ON (rig_id) rig_id, pack_date FROM loft.records WHERE record_type = 'pack_job' AND rig_id IS NOT NULL
        ORDER BY rig_id, pack_date DESC NULLS LAST, id DESC
    )
    SELECT r.*, c.name AS owner_name, c.email AS owner_email, c.phone AS owner_phone,
           res.rec_id AS reserve_rec_id, res.pack_date AS reserve_packed, res.due_date AS reserve_due,
           res.by_name AS reserve_rigger, res.by_cert AS reserve_cert, pj.pack_date AS last_pack_job
    FROM loft.rigs r
    LEFT JOIN loft.customers c ON c.id = r.owner_id
    LEFT JOIN res ON res.rig_id = r.id
    LEFT JOIN pj ON pj.rig_id = r.id
"""


def _rig_out(r: dict, t: date) -> dict:
    r["label"] = r.get("rig_label") or f"Rig {r['id']}"
    r["owner"] = "Dropzone" if r.get("is_dz_rig") else (r.get("owner_name") or "Unassigned")
    r["container"] = " ".join(x for x in (r.get("harness_mfr") or r.get("manufacturer"), r.get("harness_model") or r.get("model")) if x)
    r["container_sn"] = r.get("harness_sn") or r.get("serial_number")
    r["reserve_name"] = " ".join(str(x) for x in (r.get("reserve_model") or r.get("canopy_reserve"), r.get("reserve_size_sqft") or r.get("reserve_size")) if x)
    r["main_name"] = " ".join(str(x) for x in (r.get("main_model") or r.get("canopy_main"), r.get("main_size_sqft") or r.get("main_size")) if x)
    r["aad_name"] = " ".join(x for x in (r.get("aad_mfr"), r.get("aad_model")) if x) or (r.get("aad") or "")
    due = r.get("reserve_due")
    r["reserve_days"] = (due - t).days if due else None
    r["inactive"] = not r.get("is_active", True)
    # An inactive rig keeps its history but is out of the repack schedule: it never shows as due or overdue.
    r["state"] = INACTIVE_STATE if r["inactive"] else repack_state(r["reserve_days"])
    return r


def rigs(db: Session, *, owner_id: int | None = None, active_only: bool = True, inactive_only: bool = False) -> list[dict]:
    where, p = [], {}
    if inactive_only:
        where.append("r.is_active = false")
    elif active_only:
        where.append("r.is_active = true")
    if owner_id:
        where.append("r.owner_id = :o"); p["o"] = owner_id
    sql = _RIG_SQL + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY r.rig_label"
    t = today()
    return [_rig_out(r, t) for r in _rows(db, sql, p)]


def rig(db: Session, rig_id: int) -> dict | None:
    r = _one(db, _RIG_SQL + " WHERE r.id = :id", {"id": rig_id})
    return _rig_out(r, today()) if r else None


RIG_FIELDS = ["rig_label", "harness_mfr", "harness_model", "harness_sn", "harness_dom", "main_mfr", "main_model", "main_size_sqft",
              "main_sn", "main_dom", "reserve_mfr", "reserve_model", "reserve_size_sqft", "reserve_sn", "reserve_canopy_dom",
              "aad_mfr", "aad_model", "aad_sn", "aad_dom", "aad_cutter_dom", "aad_battery_change_due", "notes"]
_DATE_FIELDS = {"harness_dom", "main_dom", "reserve_canopy_dom", "aad_dom", "aad_cutter_dom", "aad_battery_change_due"}
_INT_FIELDS = {"main_size_sqft", "reserve_size_sqft"}


def _clean(field: str, v):
    v = (v or "").strip() if isinstance(v, str) or v is None else v
    if v in ("", None):
        return None
    if field in _DATE_FIELDS:
        return date.fromisoformat(v)
    if field in _INT_FIELDS:
        return int(v)
    return v


def save_rig(db: Session, rig_id: int | None, form: dict, owner_id: int | None, is_dz: bool) -> int:
    vals = {f: _clean(f, form.get(f)) for f in RIG_FIELDS}
    if not vals["rig_label"]:
        raise ValueError("A rig tag is required")
    # SkyForge sees a rig when it is a dropzone rig or its owner is a SkyForge member (customer_id = SkyForge user id).
    if owner_id:
        member = db.execute(text("SELECT skyforge_user_id FROM loft.customers WHERE id = :o"), {"o": owner_id}).scalar()
    else:  # no loft customer picked: keep whatever SkyForge member the rig already belongs to
        member = db.execute(text("SELECT customer_id FROM loft.rigs WHERE id = :id"), {"id": rig_id}).scalar() if rig_id else None
    vals.update({"owner_id": owner_id, "is_dz_rig": is_dz, "customer_id": None if is_dz else member})
    # Gear type + AAD toggle (owner rule: tandem and student rigs always carry an AAD; others toggle, default off).
    gt = (form.get("gear_type") or "").strip()
    if "gear_type" in form:
        vals["gear_type"] = gt if gt in {"student", "rental", "tandem", "pilot_rig"} else None
    if "aad_present" in form:  # the edit form was used (it always sends this marker)
        must = gt in ("tandem", "student") or (rig_id and db.execute(text("SELECT is_tandem FROM loft.rigs WHERE id = :id"), {"id": rig_id}).scalar())
        vals["aad_installed"] = bool(must) or form.get("aad_installed") == "1"
    if rig_id:
        sets = ", ".join(f"{k} = :{k}" for k in vals)
        db.execute(text(f"UPDATE loft.rigs SET {sets}, updated_at = now() WHERE id = :id"), {**vals, "id": rig_id})
    else:
        cols = ", ".join(vals)
        rig_id = db.execute(text(f"""INSERT INTO loft.rigs ({cols}, is_active, track_due, dropzone_id, created_at, updated_at)
            VALUES ({', '.join(':' + k for k in vals)}, true, true, 1, now(), now()) RETURNING id"""), vals).scalar()
    db.commit()
    return rig_id


def set_rig_active(db: Session, rig_id: int, active: bool) -> dict:
    """Mark a rig Active or Inactive. Inactive rigs keep every record but drop out of lists, the repack schedule,
    dashboard counts, pickers and the customer portal, and can't take new records or work orders."""
    r = rig(db, rig_id)
    if not r:
        raise ValueError("Rig not found")
    db.execute(text("UPDATE loft.rigs SET is_active = :a, updated_at = now() WHERE id = :id"), {"a": active, "id": rig_id})
    db.commit()
    return r


def _refuse_inactive_rig(r: dict) -> None:
    if r.get("inactive") or r.get("is_active") is False:
        raise ValueError(f"{r.get('label') or r.get('rig_label') or 'This rig'} is inactive. Reactivate it first.")


# ------------------------------------------------------------------ customers
def customers(db: Session, *, include_inactive: bool = False, keep_id: int | None = None) -> list[dict]:
    """Loft customers, active ones only unless include_inactive. keep_id keeps one inactive customer in the list
    (e.g. the current owner in a rig's owner picker, so saving the rig doesn't drop its owner)."""
    where = "" if include_inactive else "WHERE c.is_active OR c.id = :keep"
    rows = _rows(db, f"""SELECT c.*, (SELECT COUNT(*) FROM loft.rigs r WHERE r.owner_id = c.id AND r.is_active) AS n_rigs,
                               (SELECT COUNT(*) FROM loft.rigs r WHERE r.owner_id = c.id AND NOT r.is_active) AS n_inactive_rigs,
                               (SELECT COUNT(*) FROM loft.work_orders w WHERE w.customer_id = c.id AND w.status NOT IN ('completed','cancelled')) AS n_open
                        FROM loft.customers c {where} ORDER BY c.name""", {"keep": keep_id or 0})
    by_owner: dict[int, list] = {}
    for r in rigs(db):
        if r.get("owner_id"):
            by_owner.setdefault(r["owner_id"], []).append(r)
    for c in rows:
        own = by_owner.get(c["id"], [])
        dues = [r["reserve_due"] for r in own if r["reserve_due"]]
        c["next_due"] = min(dues) if dues else None
        worst = min((r["reserve_days"] for r in own if r["reserve_days"] is not None), default=None)
        c["state"] = ({"label": "Inactive", "tone": "muted"} if not c["is_active"] else
                      {"label": "Overdue", "tone": "bad"} if worst is not None and worst < 0 else
                      {"label": "Due Soon", "tone": "warn"} if worst is not None and worst <= 30 else
                      {"label": "Active", "tone": "ok"})
        c["initials"] = initials(c["name"])
        c["cno"] = f"C-{c['id']:04d}"
    return rows


def customer(db: Session, cid: int) -> dict | None:
    c = _one(db, """SELECT c.*, (SELECT COUNT(*) FROM loft.rigs r WHERE r.owner_id = c.id AND r.is_active) AS n_rigs,
                           (SELECT COUNT(*) FROM loft.rigs r WHERE r.owner_id = c.id AND NOT r.is_active) AS n_inactive_rigs
                    FROM loft.customers c WHERE c.id = :id""", {"id": cid})
    if c:
        c["initials"], c["cno"] = initials(c["name"]), f"C-{c['id']:04d}"
    return c


def set_customer_active(db: Session, cid: int, active: bool, *, rigs_too: bool = False) -> int:
    """Mark a customer Active or Inactive. Their rigs change too only when rigs_too is set (the page asks).
    Returns how many rigs changed."""
    if not customer(db, cid):
        raise ValueError("Customer not found")
    db.execute(text("UPDATE loft.customers SET is_active = :a, updated_at = now() WHERE id = :id"), {"a": active, "id": cid})
    n = 0
    if rigs_too:
        n = db.execute(text("UPDATE loft.rigs SET is_active = :a, updated_at = now() WHERE owner_id = :id AND is_active <> :a"),
                       {"a": active, "id": cid}).rowcount or 0
    db.commit()
    return n


def save_customer(db: Session, cid: int | None, name: str, email: str, phone: str, address: str, notes: str) -> int:
    if not name.strip():
        raise ValueError("A customer name is required")
    p = {"n": name.strip(), "e": email.strip() or None, "p": phone.strip() or None, "a": address.strip() or None, "no": notes.strip() or None}
    from app.shared_customers import email_owner
    old = customer(db, cid) if cid else None
    if p["e"] and p["e"].lower() != ((old or {}).get("email") or "").lower():
        dup = email_owner(db, p["e"], not_loft_id=cid)
        if dup:
            raise ValueError(f"{dup['name']} already has that email on the customer list. Open their record instead.")
    if cid:
        db.execute(text("UPDATE loft.customers SET name=:n, email=:e, phone=:p, address=:a, notes=:no, updated_at=now() WHERE id=:id"), {**p, "id": cid})
    else:
        cid = db.execute(text("INSERT INTO loft.customers (name, email, phone, address, notes) VALUES (:n,:e,:p,:a,:no) RETURNING id"), p).scalar()
    db.commit()
    return cid


# ------------------------------------------------------------------ pack records & logbook
def records(db: Session, *, rig_id: int | None = None, owner_id: int | None = None, limit: int = 300) -> list[dict]:
    where, p = ["1=1"], {"lim": limit}
    if rig_id:
        where.append("rec.rig_id = :rid"); p["rid"] = rig_id
    if owner_id:
        where.append("r.owner_id = :oid"); p["oid"] = owner_id
    rows = _rows(db, f"""SELECT rec.*, r.rig_label, r.is_dz_rig, c.name AS cust_name FROM loft.records rec
                        LEFT JOIN loft.rigs r ON r.id = rec.rig_id LEFT JOIN loft.customers c ON c.id = r.owner_id
                        WHERE {' AND '.join(where)} ORDER BY rec.pack_date DESC NULLS LAST, rec.id DESC LIMIT :lim""", p)
    kinds = dict(SERVICES)
    for r in rows:
        r["kind"] = kinds.get(r["record_type"], (r["record_type"] or "").replace("_", " ").title())
        r["owner"] = "Dropzone" if r.get("is_dz_rig") else (r.get("cust_name") or r.get("owner_name") or "—")
    return rows


def logbook(db: Session, *, rig_id: int | None = None, limit: int = 300) -> list[dict]:
    items = []
    for r in records(db, rig_id=rig_id, limit=limit):
        items.append({"date": r["pack_date"], "rig_id": r["rig_id"], "rig": r["rig_label"], "owner": r["owner"], "kind": r["kind"],
                      "rtype": r["record_type"], "summary": r["service_performed"] or r["kind"], "detail": r["notes"] or "",
                      "by": r["by_name"] or "", "cert": r["by_cert"] or "", "due": r["due_date"], "locked": r["is_locked"]})
    p = {"lim": limit}
    extra = " AND l.rig_id = :rid" if rig_id else ""
    if rig_id:
        p["rid"] = rig_id
    for e in _rows(db, f"""SELECT l.*, r.rig_label, r.is_dz_rig, c.name AS cust_name FROM loft.rig_logbook l JOIN loft.rigs r ON r.id = l.rig_id
                          LEFT JOIN loft.customers c ON c.id = r.owner_id WHERE COALESCE(l.is_voided, false) = false{extra}
                          ORDER BY l.entry_date DESC LIMIT :lim""", p):
        items.append({"date": e["entry_date"], "rig_id": e["rig_id"], "rig": e["rig_label"],
                      "owner": "Dropzone" if e["is_dz_rig"] else (e["cust_name"] or "—"), "kind": "Rigging Work", "rtype": "work",
                      "summary": e["work_summary"] or "", "detail": e["work_details"] or "", "by": e["performed_by"] or "",
                      "cert": e["signed_off_by"] or "", "due": None, "locked": True})
    items.sort(key=lambda i: i["date"] or date.min, reverse=True)
    return items


def riggers(db: Session, active_only: bool = True) -> list[dict]:
    rows = _rows(db, "SELECT * FROM loft.riggers" + (" WHERE is_active" if active_only else "") + " ORDER BY name")
    for r in rows:
        r["initials"] = initials(r["name"])
    return rows


def _gear_snapshot(r: dict) -> dict:
    keys = ["rig_label", "harness_mfr", "harness_model", "harness_sn", "main_model", "main_size_sqft", "main_sn",
            "reserve_mfr", "reserve_model", "reserve_size_sqft", "reserve_sn", "aad_mfr", "aad_model", "aad_sn"]
    return {k: (str(r.get(k)) if r.get(k) is not None else None) for k in keys}


def add_record(db: Session, *, rig_id: int, kind: str, pack_date: date, by_name: str, by_cert: str, service: str, notes: str,
               user_name: str, commit: bool = True) -> int:
    """A signed loft record. Reserve repacks get a due date 180 days out and reset the pack count."""
    r = rig(db, rig_id)
    if not r:
        raise ValueError("Rig not found")
    _refuse_inactive_rig(r)
    if kind not in ("reserve", "pack_job", "inspection"):
        raise ValueError("Unknown record type")
    if pack_date > today():
        raise ValueError("The pack date can't be in the future")
    if not by_name.strip():
        raise ValueError("The rigger or packer's name is required")
    due = pack_date + timedelta(days=RESERVE_DAYS) if kind == "reserve" else None
    owner = None if r["is_dz_rig"] else r.get("owner_name")
    rid = db.execute(text("""
        INSERT INTO loft.records (customer_id, rig_id, pack_date, due_date, record_type, owner_name, owner_phone, service_performed,
               by_name, by_cert, notes, pack_job_count, is_locked, dropzone_id, gear_snapshot, created_at, updated_at)
        VALUES (:cust, :rig, :pd, :due, :k, :on, :op, :svc, :bn, :bc, :notes, :pjc, true, 1, CAST(:gs AS jsonb), now(), now()) RETURNING id
    """), {"cust": r.get("customer_id"), "rig": rig_id, "pd": pack_date, "due": due, "k": kind, "on": owner, "op": r.get("owner_phone"),
           "svc": service.strip() or dict(SERVICES)[kind], "bn": by_name.strip(), "bc": by_cert.strip()[:20] or None,
           "notes": (notes.strip() + f"\n(Entered in Hoodoo Forge by {user_name})").strip(),
           "pjc": 1, "gs": json.dumps(_gear_snapshot(r))}).scalar()
    if kind == "pack_job":
        db.execute(text("UPDATE loft.rigs SET pack_jobs_since_inspection = COALESCE(pack_jobs_since_inspection,0) + 1, updated_at = now() WHERE id = :id"), {"id": rig_id})
    else:
        db.execute(text("UPDATE loft.rigs SET pack_jobs_since_inspection = 0, jumps_since_inspection = 0, last_inspection_at = now(), updated_at = now() WHERE id = :id"), {"id": rig_id})
    if commit:
        db.commit()
    return rid


# ------------------------------------------------------------------ work orders
def work_orders(db: Session, *, status: str = "", customer_id: int | None = None, rig_id: int | None = None) -> list[dict]:
    where, p = ["1=1"], {}
    if customer_id:
        where.append("w.customer_id = :c"); p["c"] = customer_id
    if rig_id:
        where.append("w.rig_id = :r"); p["r"] = rig_id
    rows = _rows(db, f"""SELECT w.*, c.name AS cust_name, r.rig_label, r.is_dz_rig, r.harness_model, r.harness_sn, r.reserve_model, r.reserve_sn,
                                g.name AS rigger_name, inv.invoice_number, inv.status AS inv_status,
                                (SELECT string_agg(DISTINCT l.code, ',') FROM loft.work_order_lines l WHERE l.work_order_id = w.id) AS line_codes,
                                (SELECT i.status FROM loft.inspections i WHERE i.work_order_id = w.id ORDER BY i.id DESC LIMIT 1) AS insp_status
                         FROM loft.work_orders w LEFT JOIN loft.customers c ON c.id = w.customer_id
                         LEFT JOIN loft.rigs r ON r.id = w.rig_id LEFT JOIN loft.riggers g ON g.id = w.rigger_id
                         LEFT JOIN loft.invoices inv ON inv.id = w.invoice_id
                         WHERE {' AND '.join(where)} ORDER BY w.id DESC""", p)
    t = today()
    pr, st, sv = {k: (l, tone) for k, l, tone in PRIORITIES}, {k: (l, tone) for k, l, tone in STATUSES}, dict(SERVICES)
    out = []
    for w in rows:
        w["no"] = wo_no(w["id"])
        w["customer"] = w["cust_name"] or ("Dropzone" if w.get("is_dz_rig") else "—")
        codes = (w.get("line_codes") or "").split(",")
        rl = "Reserve A&R" if any(c.startswith("ar_") for c in codes) else ("Reserve I&R" if any(c.startswith("res_") for c in codes) else None)
        w["service_labels"] = ", ".join((rl if s == "reserve" and rl else sv.get(s, s)) for s in (w["services"] or "").split(",") if s)
        w["billed"] = bool(w.get("invoice_id")) and w.get("inv_status") != "void"
        w["prio"] = pr.get(w["priority"], ("Med", "warn"))
        w["overdue"] = w["status"] not in ("completed", "cancelled") and w["due_date"] is not None and w["due_date"] < t
        w["due_soon"] = w["status"] not in ("completed", "cancelled") and w["due_date"] is not None and 0 <= (w["due_date"] - t).days <= 7
        w["st"] = ("Overdue", "bad") if w["overdue"] else st.get(w["status"], (w["status"], "muted"))
        w["rigger_initials"] = initials(w["rigger_name"]) if w["rigger_name"] else ""
        if status == "open" and w["status"] != "open":
            continue
        if status == "in_progress" and w["status"] != "in_progress":
            continue
        if status == "due" and not w["due_soon"]:
            continue
        if status == "overdue" and not w["overdue"]:
            continue
        if status == "completed" and w["status"] != "completed":
            continue
        out.append(w)
    return out


def work_order(db: Session, wid: int) -> dict | None:
    for w in work_orders(db):
        if w["id"] == wid:
            return w
    return None


def create_work_order(db: Session, *, customer_id: int | None, rig_id: int | None, services: list[str], priority: str,
                      due: date | None, rigger_id: int | None, notes: str, price_cents: int | None, user_name: str) -> int:
    services = [s for s in services if s in dict(SERVICES)]
    if not services:
        raise ValueError("Pick at least one service")
    if not rig_id and not customer_id:
        raise ValueError("Pick a rig or a customer")
    if rig_id:
        r = rig(db, rig_id)
        if not r:
            raise ValueError("Rig not found")
        _refuse_inactive_rig(r)
        if not customer_id:
            customer_id = r.get("owner_id") or (dz_customer_id(db) if r.get("is_dz_rig") else None)
    if customer_id and db.execute(text("SELECT is_active FROM loft.customers WHERE id = :c"), {"c": customer_id}).scalar() is False:
        raise ValueError("That customer is inactive. Reactivate them first.")
    wid = db.execute(text("""INSERT INTO loft.work_orders (customer_id, rig_id, services, priority, status, due_date, rigger_id, notes, price_cents, created_by)
        VALUES (:c, :r, :s, :p, :st, :d, :g, :n, :pc, :u) RETURNING id"""),
        {"c": customer_id, "r": rig_id, "s": ",".join(services), "p": priority if priority in ("low", "med", "high") else "med",
         "st": "scheduled" if due else "open", "d": due, "g": rigger_id, "n": notes.strip() or None, "pc": price_cents, "u": user_name}).scalar()
    db.commit()
    return wid


def dz_customer_id(db: Session) -> int | None:
    """The loft customer that dropzone-owned rigs are billed to (Loft Financials > Settings), if set."""
    if not db.execute(text("SELECT to_regclass('loft.settings')")).scalar():
        return None
    v = db.execute(text("SELECT value FROM loft.settings WHERE key = 'dz_customer_id'")).scalar()
    return int(v) if v and str(v).isdigit() else None


def set_wo_status(db: Session, wid: int, status: str) -> None:
    if status not in dict((k, l) for k, l, _ in STATUSES):
        raise ValueError("Unknown status")
    db.execute(text("""UPDATE loft.work_orders SET status = CAST(:s AS varchar), updated_at = now(),
                       completed_at = CASE WHEN CAST(:s AS varchar) = 'completed' THEN COALESCE(completed_at, now()) ELSE NULL END WHERE id = :id"""), {"s": status, "id": wid})
    db.commit()
    if status == "completed":
        _completed(wid)


def _completed(wid: int) -> None:
    """A work order just became Completed: the customer's thank-you email (sent once, in the background)."""
    try:
        from app.hhio import emails as em
        em.on_work_order_completed(wid)
    except Exception:  # noqa: BLE001 - email must never break the loft
        pass


# ------------------------------------------------------------------ inspection & packing workflow
def inspection_for(db: Session, wid: int) -> dict | None:
    w = work_order(db, wid)
    if not w or not w["rig_id"]:
        return None
    i = _one(db, "SELECT * FROM loft.inspections WHERE work_order_id = :w ORDER BY id DESC LIMIT 1", {"w": wid})
    if not i:
        svcs = (w["services"] or "").split(",")
        kind = "reserve" if "reserve" in svcs else ("pack_job" if svcs == ["pack_job"] else "inspection")
        iid = db.execute(text("INSERT INTO loft.inspections (work_order_id, rig_id, kind, rigger_id) VALUES (:w, :r, :k, :g) RETURNING id"),
                         {"w": wid, "r": w["rig_id"], "k": kind, "g": w["rigger_id"]}).scalar()
        if w["status"] in ("open", "scheduled"):
            db.execute(text("UPDATE loft.work_orders SET status = 'in_progress', updated_at = now() WHERE id = :id"), {"id": wid})
        db.commit()
        i = _one(db, "SELECT * FROM loft.inspections WHERE id = :id", {"id": iid})
    return i


def save_inspection(db: Session, iid: int, data: dict) -> None:
    cur = _one(db, "SELECT status FROM loft.inspections WHERE id = :id", {"id": iid})
    if not cur:
        raise ValueError("Inspection not found")
    if cur["status"] == "complete":
        raise ValueError("This inspection is signed and locked")
    db.execute(text("""UPDATE loft.inspections SET checklist = CAST(:cl AS jsonb), main = CAST(:m AS jsonb), reserve = CAST(:r AS jsonb),
                       harness = CAST(:h AS jsonb), aad = CAST(:a AS jsonb), findings = :f, rigger_id = :g, updated_at = now() WHERE id = :id"""),
               {"cl": json.dumps(data["checklist"]), "m": json.dumps(data["main"]), "r": json.dumps(data["reserve"]), "h": json.dumps(data["harness"]),
                "a": json.dumps(data["aad"]), "f": data["findings"] or None, "g": data["rigger_id"], "id": iid})
    db.commit()


def complete_inspection(db: Session, iid: int, user_name: str, mdc: str | None = None) -> int:
    """Sign an inspection. `mdc` names the approved checklist (doc + revision) whose items were already checked."""
    i = _one(db, "SELECT * FROM loft.inspections WHERE id = :id", {"id": iid})
    if not i:
        raise ValueError("Inspection not found")
    if i["status"] == "complete":
        raise ValueError("Already signed")
    if i.get("mdc_doc") and not mdc:
        raise ValueError(f"This reserve repack runs on checklist {i['mdc_doc']}. Sign it from that checklist.")
    missing = [] if mdc else [label for k, label in CHECKLIST if not (i["checklist"] or {}).get(k)
               and not (i["kind"] != "reserve" and k == "reserve_pack") and not (i["kind"] == "reserve" and k == "main_pack")]
    if missing:
        raise ValueError(f"{len(missing)} checklist step(s) still open: {missing[0]}")
    g = _one(db, "SELECT * FROM loft.riggers WHERE id = :id", {"id": i["rigger_id"]}) if i["rigger_id"] else None
    if not g:
        raise ValueError("Pick the signing rigger")
    w = work_order(db, i["work_order_id"]) if i["work_order_id"] else None
    findings = (i["findings"] or "").strip()
    if mdc:
        findings = (f"Checklist {mdc} completed and signed." + (f" Seal symbol {g['seal_symbol']}." if g and g.get("seal_symbol") else "")
                    + (f" {findings}" if findings else ""))
    rec = add_record(db, rig_id=i["rig_id"], kind=i["kind"], pack_date=today(), by_name=g["name"],
                     by_cert=cert_of(g),
                     service=(w["service_labels"] if w else dict(SERVICES)[i["kind"]]), notes=findings, user_name=user_name, commit=False)
    aad = i["aad"] or {}
    if aad.get("battery_due"):
        try:
            db.execute(text("UPDATE loft.rigs SET aad_battery_change_due = :d WHERE id = :id"), {"d": date.fromisoformat(aad["battery_due"]), "id": i["rig_id"]})
        except ValueError:
            pass
    db.execute(text("""UPDATE loft.inspections SET status = 'complete', rigger_name = :n, rigger_cert = :c, signed_at = now(), record_id = :rec, updated_at = now()
                       WHERE id = :id"""), {"n": g["name"], "c": cert_of(g) or None, "rec": rec, "id": iid})
    if i["work_order_id"]:
        db.execute(text("UPDATE loft.work_orders SET status = 'completed', completed_at = now(), updated_at = now() WHERE id = :id"), {"id": i["work_order_id"]})
    db.commit()
    if i["work_order_id"]:
        _completed(i["work_order_id"])
    return rec


# ------------------------------------------------------------------ dashboard
def dashboard(db: Session) -> dict:
    rs = rigs(db)
    st = Counter(r["state"]["key"] for r in rs)
    t = today()
    wos = work_orders(db)
    open_wo = [w for w in wos if w["status"] not in ("completed", "cancelled")]
    known = [r for r in rs if r["reserve_days"] is not None]
    win = lambda a, b: sum(1 for r in known if a <= r["reserve_days"] <= b)  # noqa: E731
    n = len(rs)
    return {
        "n_rigs": n, "st": st, "ok_pct": round((st["ok"] + st["due7"] + st["due30"]) / n * 100, 1) if n else None,
        "n_open_wo": len(open_wo), "recent_wo": wos[:6], "riggers": riggers(db),
        "sched": [("Today", win(0, 0)), ("Next 7 Days", win(0, 7)), ("Next 30 Days", win(0, 30)), ("Next 60 Days", win(0, 60))],
        "upcoming": sorted([r for r in known if r["reserve_days"] <= 30], key=lambda r: r["reserve_days"])[:8],
        "battery_due": sum(1 for r in rs if r.get("aad_battery_change_due") and (r["aad_battery_change_due"] - t).days <= 30),
        "n_customers": db.execute(text("SELECT COUNT(*) FROM loft.customers WHERE is_active")).scalar(),
        "recent_records": records(db, limit=6),
    }
