"""QR & Stock: machines, storage boxes, parts/materials and restock for every back end.

Every row carries a side (forge | loft | goa, see app/backends.py). A printed QR label holds
<side's public base>/q/<CODE>; /q/<CODE> finds the code and opens its page on Hoodoo Forge.
"""
from __future__ import annotations

import csv
import io
import os
import re
from decimal import Decimal, InvalidOperation

from sqlalchemy import text
from sqlalchemy.orm import Session

SIDES = ("forge", "loft", "goa")

# Code prefixes, and the address printed on each side's labels. Labels outlive any one app, so the
# printed address is each business's own domain; it forwards to wherever the pages live today.
PREFIX = {"forge": "HF", "loft": "HHIO", "goa": "GOA"}
LABEL_BASE = {
    "forge": os.getenv("QR_BASE_FORGE", "https://forge.hoodooak.com"),
    "loft": os.getenv("QR_BASE_LOFT", "https://heres-hopin-it-opens.com"),
    "goa": os.getenv("QR_BASE_GOA", "https://getoutaviation.com"),
}
APP_BASE = os.getenv("QR_APP_BASE", "https://forge.hoodooak.com")

CATEGORIES = ["Hardware", "Part", "Material", "Consumable", "Tool", "Fabric", "Webbing", "Thread", "Other"]
UNITS = ["ea", "pk", "box", "ft", "yd", "in", "m", "lb", "oz", "roll", "spool", "pair", "set", "qt", "gal"]
MACHINE_STATUSES = ["In service", "Needs service", "Out of service", "Retired"]
BIN_TYPES = ["Plano 3700", "Plano 3600", "Plano 3500", "Bin", "Drawer", "Shelf", "Cabinet", "Rack", "Other"]
RESTOCK_STATUSES = ["Needed", "Ordered", "Received", "Cancelled"]
CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9-]{1,39}$")


def _rows(db: Session, sql: str, p: dict | None = None) -> list[dict]:
    return [dict(r) for r in db.execute(text(sql), p or {}).mappings().all()]


def _one(db: Session, sql: str, p: dict | None = None) -> dict | None:
    r = db.execute(text(sql), p or {}).mappings().first()
    return dict(r) if r else None


def available(db: Session) -> bool:
    return bool(db.execute(text("SELECT to_regclass('qrs.items')")).scalar())


def label_url(side: str, code: str) -> str:
    return f"{LABEL_BASE.get(side, APP_BASE)}/q/{code}"


PAGE = {"machine": "machines", "bin": "boxes", "item": "parts"}


def page_url(kind: str, side: str, rid: int) -> str:
    return f"/{side}/qr/{PAGE[kind]}/{rid}"


# ------------------------------------------------------------------ numbers
def num(v) -> Decimal | None:
    s = str(v if v is not None else "").strip().replace(",", "")
    if not s:
        return None
    try:
        return Decimal(s)
    except InvalidOperation:
        raise ValueError(f"'{v}' isn't a number")


def cents(v) -> int | None:
    s = str(v if v is not None else "").strip().replace("$", "").replace(",", "")
    if not s:
        return None
    try:
        return int((Decimal(s) * 100).quantize(Decimal("1")))
    except InvalidOperation:
        raise ValueError(f"'{v}' isn't a price")


def qfmt(v) -> str:
    if v is None:
        return "—"
    d = Decimal(v).normalize()
    return f"{d:f}"


# ------------------------------------------------------------------ codes
def lookup(db: Session, code: str) -> dict | None:
    code = (code or "").strip().upper()
    for kind, table in (("machine", "machines"), ("bin", "bins"), ("item", "items")):
        r = _one(db, f"SELECT id, side FROM qrs.{table} WHERE code = :c", {"c": code})
        if r:
            return {"kind": kind, **r}
    return None


def next_code(db: Session, side: str, kind: str) -> str:
    letter = {"machine": "M", "bin": "B", "item": "P"}[kind]
    table = {"machine": "machines", "bin": "bins", "item": "items"}[kind]
    stem = f"{PREFIX[side]}-{letter}-"
    width = 4 if kind == "item" else 3
    n = db.execute(text(f"SELECT COALESCE(MAX(NULLIF(regexp_replace(substr(code, :l), '[^0-9]', '', 'g'), '')::int), 0) "
                        f"FROM qrs.{table} WHERE code LIKE :p"), {"l": len(stem) + 1, "p": stem + "%"}).scalar() or 0
    return f"{stem}{n + 1:0{width}d}"


def clean_code(db: Session, side: str, kind: str, code: str | None, own_id: int | None = None) -> str:
    code = (code or "").strip().upper().replace(" ", "-")
    if not code:
        return next_code(db, side, kind)
    if not CODE_RE.match(code):
        raise ValueError("A code can use letters, numbers and dashes only (2 to 40 characters)")
    hit = lookup(db, code)
    if hit and not (hit["kind"] == kind and hit["id"] == own_id):
        raise ValueError(f"Code {code} is already used")
    return code


def _s(v) -> str | None:
    v = (v or "").strip() if isinstance(v, str) else v
    return v or None


def _url(v) -> str | None:
    v = _s(v)
    if v and not re.match(r"^https?://", v, re.I):
        v = "https://" + v
    return v


# ------------------------------------------------------------------ dashboard
def dashboard(db: Session, side: str) -> dict:
    p = {"s": side}
    c = _one(db, """SELECT
        (SELECT count(*) FROM qrs.machines WHERE side=:s AND is_active) AS machines,
        (SELECT count(*) FROM qrs.machines WHERE side=:s AND is_active AND status IN ('Needs service','Out of service')) AS machines_down,
        (SELECT count(*) FROM qrs.bins WHERE side=:s AND is_active) AS bins,
        (SELECT count(*) FROM qrs.items WHERE side=:s AND is_active) AS items,
        (SELECT count(*) FROM qrs.items WHERE side=:s AND is_active AND min_qty IS NOT NULL AND qty <= min_qty) AS low,
        (SELECT count(*) FROM qrs.restock r JOIN qrs.items i ON i.id=r.item_id WHERE i.side=:s AND r.status IN ('Needed','Ordered')) AS restock
    """, p)
    low = _rows(db, """SELECT i.*, b.code AS bin_code, b.name AS bin_name FROM qrs.items i LEFT JOIN qrs.bins b ON b.id=i.bin_id
                       WHERE i.side=:s AND i.is_active AND i.min_qty IS NOT NULL AND i.qty <= i.min_qty ORDER BY i.name LIMIT 50""", p)
    moves = _rows(db, """SELECT m.*, i.name, i.code, i.unit FROM qrs.moves m JOIN qrs.items i ON i.id=m.item_id
                         WHERE i.side=:s ORDER BY m.at DESC LIMIT 15""", p)
    return {"c": c, "low": low, "moves": moves}


# ------------------------------------------------------------------ machines
def machines(db: Session, side: str, q: str = "", inactive: bool = False) -> list[dict]:
    return _rows(db, """SELECT * FROM qrs.machines WHERE side=:s AND (is_active OR :ia)
                        AND (:q = '' OR name ILIKE :like OR code ILIKE :like OR coalesce(make,'') ILIKE :like OR coalesce(model,'') ILIKE :like)
                        ORDER BY code""", {"s": side, "ia": inactive, "q": q, "like": f"%{q}%"})


def machine(db: Session, side: str, mid: int) -> dict | None:
    m = _one(db, "SELECT * FROM qrs.machines WHERE id=:i AND side=:s", {"i": mid, "s": side})
    if m:
        m["log"] = _rows(db, "SELECT * FROM qrs.machine_log WHERE machine_id=:i ORDER BY at DESC LIMIT 100", {"i": mid})
    return m


def machine_save(db: Session, side: str, f, user_name: str) -> int:
    mid = int(f.get("id") or 0) or None
    name = _s(f.get("name"))
    if not name:
        raise ValueError("Give the machine a name")
    status = f.get("status") if f.get("status") in MACHINE_STATUSES else "In service"
    p = {"side": side, "name": name, "kind": _s(f.get("kind")), "make": _s(f.get("make")), "model": _s(f.get("model")),
         "serial": _s(f.get("serial")), "location": _s(f.get("location")), "status": status,
         "manual_url": _url(f.get("manual_url")), "parts_url": _url(f.get("parts_url")), "settings": _s(f.get("settings")),
         "notes": _s(f.get("notes")), "act": f.get("is_active", "1") != "0"}
    if mid:
        old = _one(db, "SELECT * FROM qrs.machines WHERE id=:i AND side=:s", {"i": mid, "s": side})
        if not old:
            raise ValueError("That machine isn't on file")
        p["code"] = clean_code(db, side, "machine", f.get("code") or old["code"], mid)
        db.execute(text("""UPDATE qrs.machines SET code=:code, name=:name, kind=:kind, make=:make, model=:model, serial=:serial,
            location=:location, status=:status, manual_url=:manual_url, parts_url=:parts_url, settings=:settings, notes=:notes,
            is_active=:act, updated_at=now() WHERE id=:id"""), {**p, "id": mid})
        if old["status"] != status:
            machine_note(db, mid, "status", f"Status: {old['status']} → {status}", user_name)
    else:
        p["code"] = clean_code(db, side, "machine", f.get("code"))
        mid = db.execute(text("""INSERT INTO qrs.machines (side, code, name, kind, make, model, serial, location, status, manual_url,
            parts_url, settings, notes, is_active) VALUES (:side, :code, :name, :kind, :make, :model, :serial, :location, :status,
            :manual_url, :parts_url, :settings, :notes, :act) RETURNING id"""), p).scalar()
    db.commit()
    return mid


def machine_note(db: Session, mid: int, kind: str, note: str, user_name: str) -> None:
    note = (note or "").strip()
    if not note:
        raise ValueError("Write a note first")
    db.execute(text("INSERT INTO qrs.machine_log (machine_id, kind, note, user_name) VALUES (:m, :k, :n, :u)"),
               {"m": mid, "k": kind if kind in ("note", "service", "issue", "status") else "note", "n": note[:2000], "u": user_name})
    if kind == "issue":
        db.execute(text("UPDATE qrs.machines SET status='Needs service', updated_at=now() WHERE id=:m AND status='In service'"), {"m": mid})
    db.commit()


# ------------------------------------------------------------------ boxes
def bins(db: Session, side: str, q: str = "", inactive: bool = False) -> list[dict]:
    return _rows(db, """SELECT b.*, (SELECT count(*) FROM qrs.items i WHERE i.bin_id=b.id AND i.is_active) AS n_items,
                        (SELECT count(*) FROM qrs.items i WHERE i.bin_id=b.id AND i.is_active AND i.min_qty IS NOT NULL AND i.qty <= i.min_qty) AS n_low
                        FROM qrs.bins b WHERE b.side=:s AND (b.is_active OR :ia)
                        AND (:q = '' OR b.name ILIKE :like OR b.code ILIKE :like OR coalesce(b.location,'') ILIKE :like)
                        ORDER BY b.code""", {"s": side, "ia": inactive, "q": q, "like": f"%{q}%"})


def bin_(db: Session, side: str, bid: int) -> dict | None:
    b = _one(db, "SELECT * FROM qrs.bins WHERE id=:i AND side=:s", {"i": bid, "s": side})
    if b:
        b["items"] = _rows(db, """SELECT * FROM qrs.items WHERE bin_id=:i AND is_active
                                  ORDER BY NULLIF(regexp_replace(coalesce(compartment,''), '[^0-9]', '', 'g'), '')::int NULLS LAST, compartment, name""", {"i": bid})
    return b


def bin_save(db: Session, side: str, f) -> int:
    bid = int(f.get("id") or 0) or None
    name = _s(f.get("name"))
    if not name:
        raise ValueError("Give the box a name, like 'AN3 bolts' or 'Box 1'")
    comp = f.get("compartments")
    p = {"side": side, "name": name, "bin_type": _s(f.get("bin_type")) or "Plano 3700", "location": _s(f.get("location")),
         "compartments": int(comp) if str(comp or "").strip().isdigit() else None, "notes": _s(f.get("notes")),
         "act": f.get("is_active", "1") != "0"}
    if bid:
        old = _one(db, "SELECT code FROM qrs.bins WHERE id=:i AND side=:s", {"i": bid, "s": side})
        if not old:
            raise ValueError("That box isn't on file")
        p["code"] = clean_code(db, side, "bin", f.get("code") or old["code"], bid)
        db.execute(text("""UPDATE qrs.bins SET code=:code, name=:name, bin_type=:bin_type, location=:location, compartments=:compartments,
            notes=:notes, is_active=:act, updated_at=now() WHERE id=:id"""), {**p, "id": bid})
    else:
        p["code"] = clean_code(db, side, "bin", f.get("code"))
        bid = db.execute(text("""INSERT INTO qrs.bins (side, code, name, bin_type, location, compartments, notes, is_active)
            VALUES (:side, :code, :name, :bin_type, :location, :compartments, :notes, :act) RETURNING id"""), p).scalar()
    db.commit()
    return bid


# ------------------------------------------------------------------ parts / materials
def items(db: Session, side: str, q: str = "", category: str = "", bin_id: int = 0, low: bool = False,
          inactive: bool = False) -> list[dict]:
    return _rows(db, """SELECT i.*, b.code AS bin_code, b.name AS bin_name,
                        (SELECT r.status FROM qrs.restock r WHERE r.item_id=i.id AND r.status IN ('Needed','Ordered') ORDER BY r.id DESC LIMIT 1) AS restock_status
                        FROM qrs.items i LEFT JOIN qrs.bins b ON b.id=i.bin_id
                        WHERE i.side=:s AND (i.is_active OR :ia) AND (:cat = '' OR i.category=:cat) AND (:b = 0 OR i.bin_id=:b)
                        AND (NOT :low OR (i.min_qty IS NOT NULL AND i.qty <= i.min_qty))
                        AND (:q = '' OR i.name ILIKE :like OR i.code ILIKE :like OR coalesce(i.part_number,'') ILIKE :like
                             OR coalesce(i.description,'') ILIKE :like OR coalesce(i.manufacturer,'') ILIKE :like)
                        ORDER BY i.name""", {"s": side, "ia": inactive, "cat": category, "b": bin_id, "low": low, "q": q, "like": f"%{q}%"})


def item(db: Session, side: str, iid: int) -> dict | None:
    i = _one(db, """SELECT i.*, b.code AS bin_code, b.name AS bin_name, b.location AS bin_location FROM qrs.items i
                    LEFT JOIN qrs.bins b ON b.id=i.bin_id WHERE i.id=:i AND i.side=:s""", {"i": iid, "s": side})
    if i:
        i["moves"] = _rows(db, "SELECT * FROM qrs.moves WHERE item_id=:i ORDER BY at DESC LIMIT 50", {"i": iid})
        i["restock"] = _rows(db, "SELECT * FROM qrs.restock WHERE item_id=:i ORDER BY id DESC LIMIT 20", {"i": iid})
    return i


def _bin_id(db: Session, side: str, v) -> int | None:
    v = str(v or "").strip()
    if not v:
        return None
    if v.isdigit():
        r = _one(db, "SELECT id FROM qrs.bins WHERE id=:i AND side=:s", {"i": int(v), "s": side})
    else:
        r = _one(db, "SELECT id FROM qrs.bins WHERE code=:c AND side=:s", {"c": v.upper(), "s": side})
    if not r:
        raise ValueError(f"Box '{v}' isn't on file")
    return r["id"]


def item_save(db: Session, side: str, f, user_name: str, commit: bool = True) -> int:
    iid = int(f.get("id") or 0) or None
    name = _s(f.get("name"))
    if not name:
        raise ValueError("Give the part a name")
    cat = _s(f.get("category")) or "Part"
    p = {"side": side, "name": name, "category": cat, "part_number": _s(f.get("part_number")),
         "manufacturer": _s(f.get("manufacturer")), "description": _s(f.get("description")), "specs": _s(f.get("specs")),
         "unit": _s(f.get("unit")) or "ea", "min_qty": num(f.get("min_qty")), "reorder_qty": num(f.get("reorder_qty")),
         "supplier": _s(f.get("supplier")), "restock_url": _url(f.get("restock_url")), "cost": cents(f.get("unit_cost")),
         "bin_id": _bin_id(db, side, f.get("bin_id")), "compartment": _s(f.get("compartment")), "location": _s(f.get("location")),
         "notes": _s(f.get("notes")), "act": f.get("is_active", "1") != "0"}
    if iid:
        old = _one(db, "SELECT code FROM qrs.items WHERE id=:i AND side=:s", {"i": iid, "s": side})
        if not old:
            raise ValueError("That part isn't on file")
        p["code"] = clean_code(db, side, "item", f.get("code") or old["code"], iid)
        db.execute(text("""UPDATE qrs.items SET code=:code, name=:name, category=:category, part_number=:part_number,
            manufacturer=:manufacturer, description=:description, specs=:specs, unit=:unit, min_qty=:min_qty, reorder_qty=:reorder_qty,
            supplier=:supplier, restock_url=:restock_url, unit_cost_cents=:cost, bin_id=:bin_id, compartment=:compartment,
            location=:location, notes=:notes, is_active=:act, updated_at=now() WHERE id=:id"""), {**p, "id": iid})
    else:
        p["code"] = clean_code(db, side, "item", f.get("code"))
        iid = db.execute(text("""INSERT INTO qrs.items (side, code, name, category, part_number, manufacturer, description, specs, unit,
            min_qty, reorder_qty, supplier, restock_url, unit_cost_cents, bin_id, compartment, location, notes, is_active)
            VALUES (:side, :code, :name, :category, :part_number, :manufacturer, :description, :specs, :unit, :min_qty, :reorder_qty,
            :supplier, :restock_url, :cost, :bin_id, :compartment, :location, :notes, :act) RETURNING id"""), p).scalar()
        start = num(f.get("qty"))
        if start:
            move(db, side, iid, "count", start, "Starting count", user_name, commit=False)
    if commit:
        db.commit()
    return iid


def move(db: Session, side: str, iid: int, reason: str, amount, note: str | None, user_name: str, commit: bool = True) -> dict:
    """reason: used (takes amount out), received (adds), count (sets the on-hand to amount)."""
    amount = num(amount)
    if amount is None or amount < 0:
        raise ValueError("Enter a quantity")
    it = _one(db, "SELECT id, qty FROM qrs.items WHERE id=:i AND side=:s FOR UPDATE", {"i": iid, "s": side})
    if not it:
        raise ValueError("That part isn't on file")
    if reason == "used":
        delta = -amount
    elif reason == "received":
        delta = amount
    elif reason == "count":
        delta = amount - it["qty"]
    else:
        raise ValueError("Unknown stock change")
    after = it["qty"] + delta
    if after < 0:
        raise ValueError(f"Only {qfmt(it['qty'])} on hand")
    db.execute(text("UPDATE qrs.items SET qty=:q, updated_at=now() WHERE id=:i"), {"q": after, "i": iid})
    db.execute(text("INSERT INTO qrs.moves (item_id, delta, qty_after, reason, note, user_name) VALUES (:i, :d, :a, :r, :n, :u)"),
               {"i": iid, "d": delta, "a": after, "r": reason, "n": _s(note), "u": user_name})
    if reason == "received":
        # A delivery closes the open restock request for this part.
        db.execute(text("UPDATE qrs.restock SET status='Received', updated_at=now() WHERE item_id=:i AND status IN ('Needed','Ordered')"), {"i": iid})
    if commit:
        db.commit()
    return {"qty": after, "delta": delta}


# ------------------------------------------------------------------ restock
def restock_list(db: Session, side: str, status: str = "open") -> list[dict]:
    where = "r.status IN ('Needed','Ordered')" if status == "open" else "true"
    return _rows(db, f"""SELECT r.*, i.code, i.name, i.part_number, i.supplier, i.restock_url, i.qty AS on_hand, i.min_qty, i.unit,
                         i.unit_cost_cents, b.code AS bin_code FROM qrs.restock r JOIN qrs.items i ON i.id=r.item_id
                         LEFT JOIN qrs.bins b ON b.id=i.bin_id
                         WHERE i.side=:s AND {where} ORDER BY i.supplier NULLS LAST, i.name, r.id DESC LIMIT 500""", {"s": side})


def restock_request(db: Session, side: str, iid: int, qty, note: str | None, user_name: str) -> bool:
    it = _one(db, "SELECT id, reorder_qty FROM qrs.items WHERE id=:i AND side=:s", {"i": iid, "s": side})
    if not it:
        raise ValueError("That part isn't on file")
    if _one(db, "SELECT id FROM qrs.restock WHERE item_id=:i AND status IN ('Needed','Ordered')", {"i": iid}):
        return False
    db.execute(text("INSERT INTO qrs.restock (item_id, qty, note, requested_by) VALUES (:i, :q, :n, :u)"),
               {"i": iid, "q": num(qty) if str(qty or "").strip() else it["reorder_qty"], "n": _s(note), "u": user_name})
    db.commit()
    return True


def restock_status(db: Session, side: str, rid: int, status: str) -> None:
    if status not in RESTOCK_STATUSES:
        raise ValueError("Unknown status")
    n = db.execute(text("""UPDATE qrs.restock r SET status=:st, updated_at=now() FROM qrs.items i
                           WHERE r.id=:r AND i.id=r.item_id AND i.side=:s"""), {"st": status, "r": rid, "s": side}).rowcount
    if not n:
        raise ValueError("That request isn't on file")
    db.commit()


def restock_low(db: Session, side: str, user_name: str) -> int:
    """Put every part at or under its minimum on the restock list (once)."""
    n = db.execute(text("""INSERT INTO qrs.restock (item_id, qty, note, requested_by)
        SELECT i.id, i.reorder_qty, 'Low stock', :u FROM qrs.items i
        WHERE i.side=:s AND i.is_active AND i.min_qty IS NOT NULL AND i.qty <= i.min_qty
          AND NOT EXISTS (SELECT 1 FROM qrs.restock r WHERE r.item_id=i.id AND r.status IN ('Needed','Ordered'))"""),
                   {"s": side, "u": user_name}).rowcount
    db.commit()
    return n


# ------------------------------------------------------------------ CSV import / export
IMPORT_COLUMNS = ["code", "name", "category", "part_number", "manufacturer", "description", "specs", "unit", "qty", "min_qty",
                  "reorder_qty", "supplier", "restock_url", "unit_cost", "box", "compartment", "location", "notes"]


def import_csv(db: Session, side: str, raw: bytes, user_name: str) -> dict:
    """Add or update parts from a CSV. Rows with a code that's already on file update that part (qty becomes a count)."""
    try:
        txt = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        txt = raw.decode("latin-1")
    rd = csv.DictReader(io.StringIO(txt))
    if not rd.fieldnames or "name" not in [h.strip().lower() for h in rd.fieldnames]:
        raise ValueError("The CSV needs a header row with at least a 'name' column")
    added = updated = 0
    errors: list[str] = []
    boxes_made: list[str] = []
    for n, row in enumerate(rd, start=2):
        r = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        if not any(r.values()):
            continue
        try:
            with db.begin_nested():
                box = r.get("box") or r.get("bin") or ""
                if box and not _one(db, "SELECT id FROM qrs.bins WHERE side=:s AND (code=:c OR lower(name)=lower(:n))",
                                    {"s": side, "c": box.upper(), "n": box}):
                    code = box.upper() if CODE_RE.match(box.upper()) and box.upper().startswith(PREFIX[side] + "-") else None
                    db.execute(text("INSERT INTO qrs.bins (side, code, name) VALUES (:s, :c, :n)"),
                               {"s": side, "c": code or next_code(db, side, "bin"), "n": box})
                    boxes_made.append(box)
                b = _one(db, "SELECT id FROM qrs.bins WHERE side=:s AND (code=:c OR lower(name)=lower(:n)) ORDER BY id LIMIT 1",
                          {"s": side, "c": box.upper(), "n": box}) if box else None
                f = {**r, "bin_id": str(b["id"]) if b else ""}
                code = (r.get("code") or "").upper()
                old = _one(db, "SELECT id FROM qrs.items WHERE code=:c AND side=:s", {"c": code, "s": side}) if code else None
                if old:
                    f["id"] = str(old["id"])
                    item_save(db, side, f, user_name, commit=False)
                    if r.get("qty"):
                        move(db, side, old["id"], "count", r["qty"], "CSV import", user_name, commit=False)
                    updated += 1
                else:
                    item_save(db, side, f, user_name, commit=False)
                    added += 1
        except ValueError as e:
            errors.append(f"Row {n}: {e}")
    db.commit()
    return {"added": added, "updated": updated, "errors": errors[:30], "boxes": boxes_made}


def export_rows(db: Session, side: str) -> tuple[list, list]:
    rows = items(db, side)
    out = [[r["code"], r["name"], r["category"], r["part_number"] or "", r["manufacturer"] or "", r["description"] or "",
            r["specs"] or "", r["unit"], qfmt(r["qty"]), qfmt(r["min_qty"]) if r["min_qty"] is not None else "",
            qfmt(r["reorder_qty"]) if r["reorder_qty"] is not None else "", r["supplier"] or "", r["restock_url"] or "",
            f"{r['unit_cost_cents'] / 100:.2f}" if r["unit_cost_cents"] is not None else "", r["bin_code"] or "",
            r["compartment"] or "", r["location"] or "", r["notes"] or ""] for r in rows]
    return IMPORT_COLUMNS, out


# ------------------------------------------------------------------ labels
def label_rows(db: Session, side: str, kind: str, ids: list[int] | None = None, bin_id: int = 0) -> list[dict]:
    if kind == "machine":
        rows = _rows(db, "SELECT id, code, name, coalesce(make,'') || ' ' || coalesce(model,'') AS sub, location AS extra FROM qrs.machines WHERE side=:s AND is_active ORDER BY code", {"s": side})
    elif kind == "bin":
        rows = _rows(db, """SELECT b.id, b.code, b.name, b.bin_type AS sub, b.location AS extra,
                            (SELECT count(*) FROM qrs.items i WHERE i.bin_id=b.id AND i.is_active) AS n_items
                            FROM qrs.bins b WHERE b.side=:s AND b.is_active ORDER BY b.code""", {"s": side})
    else:
        rows = _rows(db, """SELECT i.id, i.code, i.name, i.part_number AS sub,
                            concat_ws(' · ', b.code, CASE WHEN i.compartment IS NOT NULL THEN 'Slot ' || i.compartment END) AS extra
                            FROM qrs.items i LEFT JOIN qrs.bins b ON b.id=i.bin_id
                            WHERE i.side=:s AND i.is_active AND (:b = 0 OR i.bin_id=:b)
                            ORDER BY b.code NULLS LAST, NULLIF(regexp_replace(coalesce(i.compartment,''), '[^0-9]', '', 'g'), '')::int NULLS LAST, i.name""",
                     {"s": side, "b": bin_id})
    if ids:
        keep = set(ids)
        rows = [r for r in rows if r["id"] in keep]
    for r in rows:
        r["url"] = label_url(side, r["code"])
        r["sub"] = (r.get("sub") or "").strip() or None
    return rows
