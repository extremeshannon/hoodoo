"""Loft (Here's Hopin It Opens) work order line items, edit log, invoices, payments and Loft Financials.

A work order carries priced lines (from the price list, editable). When work is completed, staff bill one or more
of a customer's completed work orders on one invoice (people own several rigs). Invoices start as a draft, are sent
by email (PDF attached) and show in the customer's HHIO portal and app. Payments are recorded by staff (cash, check,
card in person); there is no online payment. Everything lands in Loft Financials.
"""
from __future__ import annotations

import html
import logging
import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.loft import service as sv

logger = logging.getLogger("hoodoo.loft.billing")

# (code, label, cents, service category). Prices from Shannon's loft price list (2026-12-11); 0 = enter a price.
# I&R = Inspect & Repack, A&R = Assemble & Repack (assembly + I&R).
CATALOG = [
    ("res_sport", "Reserve I&R (Inspect & Repack), Sport/Student", 10000, "reserve"),
    ("res_tandem", "Reserve I&R (Inspect & Repack), Tandem", 13000, "reserve"),
    ("ar_sport", "Reserve A&R (Assemble & Repack), Sport/Student", 13000, "reserve"),
    ("ar_tandem", "Reserve A&R (Assemble & Repack), Tandem", 17000, "reserve"),
    ("asm_sport", "Assemble Main or Reserve, Sport", 3000, "assemble"),
    ("asm_tandem", "Assemble Main or Reserve, Tandem", 4000, "assemble"),
    ("insp_main", "Inspection, Main Canopy", 3000, "inspection"),
    ("insp_hc", "Inspection, Harness/Container", 3000, "inspection"),
    ("insp_other", "Inspection, Other", 3000, "inspection"),
    ("pack_sport", "Pack Main, Sport/Student", 1500, "pack_job"),
    ("pack_tandem", "Pack Main, Tandem", 3000, "pack_job"),
    ("untangle", "Untangle Main/Reserve", 1500, "pack_job"),
    ("aad_open", "AAD: Open/Close Reserve Container + Install AAD", 5500, "aad"),
    ("aad_swap", "AAD: Install/Remove", 1000, "aad"),
    ("aad_service", "AAD Service (battery / maintenance / send-out)", 0, "aad"),
    ("lines_sport", "Install Line Set, Sport", 15000, "lines"),
    ("lines_tandem", "Install Line Set, Tandem", 18000, "lines"),
    ("line_set", "Line Set (material)", 0, "lines"),
    ("wash", "Wash Container (excl. reserve & AAD work)", 10000, "other"),
    ("repair_hc", "Harness/Container Repair", 0, "repair"),
    ("canopy_repair", "Canopy Repair", 0, "canopy"),
    ("parts", "Parts / Materials", 0, "other"),
    ("custom", "Other", 0, "other"),
]
CAT = {k: (l, c, s) for k, l, c, s in CATALOG}  # fallback before the catalog table exists
FREE = {"custom": "Other service", "part": "Other part / material"}  # free-form lines (no catalog item)
INV_STATUSES = [("draft", "Draft", "muted"), ("open", "Sent · Unpaid", "warn"), ("partial", "Part Paid", "info"),
                ("paid", "Paid", "ok"), ("void", "Void", "muted")]
PAY_METHODS = [("cash", "Cash"), ("check", "Check"), ("card", "Card (in person)"), ("online", "Card (online)"), ("transfer", "Bank transfer"), ("other", "Other")]
DEFAULTS = {"terms": "Due on receipt", "terms_days": "0", "tax_pct": "0", "tax_label": "Sales tax", "dz_customer_id": "",
            # printed in the NOTES box of every invoice PDF, one line per bullet (Shannon's HHIO invoice design)
            "invoice_notes": "All work performed in accordance with current FAA, manufacturer instructions, ADs and SBs.\n"
                             "Reserve repack valid for 180 days.\n"
                             "Retain this invoice with your equipment records."}


def money(c: int | None) -> str:
    c = int(c or 0)
    return ("-" if c < 0 else "") + "${:,.2f}".format(abs(c) / 100)


def _rows(db, sql, p=None):
    return [dict(r) for r in db.execute(text(sql), p or {}).mappings()]


def _one(db, sql, p=None):
    r = db.execute(text(sql), p or {}).mappings().first()
    return dict(r) if r else None


def available(db: Session) -> bool:
    return bool(db.execute(text("SELECT to_regclass('loft.work_order_lines')")).scalar())


# ------------------------------------------------------------------ settings
def settings(db: Session) -> dict:
    out = dict(DEFAULTS)
    if available(db):
        out.update({r["key"]: r["value"] for r in _rows(db, "SELECT key, value FROM loft.settings")})
    return out


def save_settings(db: Session, vals: dict) -> None:
    for k in DEFAULTS:
        if k in vals:
            v = str(vals[k]).replace("\r\n", "\n").strip()[:1000 if k == "invoice_notes" else 200]
            if k == "tax_pct":
                try:
                    v = str(Decimal(v or "0").quantize(Decimal("0.001")))
                except InvalidOperation:
                    raise ValueError("Tax rate must be a number, like 0 or 2.5")
                if not Decimal("0") <= Decimal(v) <= Decimal("30"):
                    raise ValueError("Tax rate must be between 0 and 30%")
            if k == "dz_customer_id" and v and not v.isdigit():
                raise ValueError("Pick the dropzone customer from the list")
            if k == "terms_days":
                v = str(max(0, min(120, int(v or 0)))) if v.isdigit() or not v else "0"
            db.execute(text("""INSERT INTO loft.settings (key, value) VALUES (:k, :v)
                               ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()"""), {"k": k, "v": v})
    db.commit()


# ------------------------------------------------------------------ Parts & Services catalog
def has_catalog(db: Session) -> bool:
    return bool(db.execute(text("SELECT to_regclass('loft.catalog_items')")).scalar())


def catalog(db: Session, *, active_only: bool = True) -> list[dict]:
    """What the loft sells: each item has a part price and/or a service charge."""
    if not has_catalog(db):
        return [{"id": None, "code": k, "name": l, "category": "Services", "service": sv_, "part_cents": 0, "service_cents": c,
                 "cost_cents": None, "part_no": None, "manufacturer": None, "part_taxable": True, "service_taxable": False,
                 "is_active": True, "notes": None, "in_store": False, "on_price_list": True, "summary": None} for k, l, c, sv_ in CATALOG if k != "custom" and k != "parts"]
    return _rows(db, "SELECT * FROM loft.catalog_items " + ("WHERE is_active " if active_only else "") + "ORDER BY category, sort_order, name")


def cat_map(db: Session) -> dict:
    return {c["code"]: c for c in catalog(db, active_only=False)}


def item_lines(item: dict, qty=Decimal(1)) -> list[dict]:
    """A catalog item -> its work order lines: a part line and a service line (a zero side is left out)."""
    both = item["part_cents"] and item["service_cents"]
    out = []
    if item["part_cents"] or (not item["service_cents"] and (item["category"] or "").lower().startswith(("part", "line"))):
        out.append({"code": item["code"], "kind": "part", "description": item["name"] + (f" (#{item['part_no']})" if item.get("part_no") else ""),
                    "qty": qty, "unit_cents": item["part_cents"], "taxable": bool(item["part_taxable"]), "item_id": item.get("id")})
    if item["service_cents"] or not out:
        out.append({"code": item["code"], "kind": "service", "description": item["name"] + (" - service / install" if both else ""),
                    "qty": qty, "unit_cents": item["service_cents"], "taxable": bool(item["service_taxable"]), "item_id": item.get("id")})
    return out


CAT_FIELDS = ("name", "category", "service", "part_cents", "service_cents", "cost_cents", "part_no", "manufacturer",
              "part_taxable", "service_taxable", "is_active", "notes", "in_store", "on_price_list", "summary")


def _slug(name: str) -> str:
    return (re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "item")[:32]


def save_item(db: Session, item_id: int | None, vals: dict) -> int:
    name = (vals.get("name") or "").strip()[:300]
    if not name:
        raise ValueError("Give the item a name")
    v = {k: vals.get(k) for k in CAT_FIELDS}
    v["name"] = name
    v["category"] = (v["category"] or "Other").strip()[:60] or "Other"
    v["service"] = v["service"] if v["service"] in dict(sv.SERVICES) else "other"
    for k in ("part_cents", "service_cents"):
        v[k] = int(v[k] or 0)
        if v[k] < 0 or v[k] > 10_000_00:
            raise ValueError("Prices must be between $0 and $10,000")
    v["cost_cents"] = int(v["cost_cents"]) if v["cost_cents"] not in (None, "") else None
    for k in ("part_no", "manufacturer", "notes", "summary"):
        v[k] = (v[k] or "").strip() or None
    for k in ("part_taxable", "service_taxable", "is_active", "in_store", "on_price_list"):
        v[k] = bool(v[k])
    if item_id:
        db.execute(text("UPDATE loft.catalog_items SET " + ", ".join(f"{k} = :{k}" for k in CAT_FIELDS) + ", updated_at = now() WHERE id = :id"),
                   {**v, "id": item_id})
    else:
        base = _slug(name); code = base; n = 2
        while db.execute(text("SELECT 1 FROM loft.catalog_items WHERE code = :c"), {"c": code}).first():
            code = f"{base[:28]}_{n}"; n += 1
        item_id = db.execute(text("INSERT INTO loft.catalog_items (code, " + ", ".join(CAT_FIELDS) + ", sort_order) VALUES (:code, "
                                  + ", ".join(f":{k}" for k in CAT_FIELDS) + ", 1000) RETURNING id"), {**v, "code": code}).scalar()
    db.commit()
    return item_id


def _cents(v) -> int | None:
    v = str(v or "").replace("$", "").replace(",", "").strip()
    if not v:
        return None
    try:
        return int(round(Decimal(v) * 100))
    except InvalidOperation:
        raise ValueError(f"'{v}' isn't a price")


def import_rows(db: Session, rows: list[dict]) -> tuple[int, int]:
    """Spreadsheet rows (name, category, part price, service charge, cost, part number, manufacturer, taxable) -> catalog.
    An existing item with the same name (or part number) is updated; others are added. Returns (added, updated)."""
    def g(r, *keys):
        for k in keys:
            for rk, rv in r.items():
                if rk and rk.strip().lower().replace("_", " ") == k:
                    return rv
        return None
    def yes(v, default: bool) -> bool:
        v = str(v or "").strip().lower()
        return default if not v else v not in ("no", "n", "false", "0")
    added = updated = 0
    for r in rows:
        name = (g(r, "name", "item", "description") or "").strip()
        if not name:
            continue
        part_no = (g(r, "part number", "part no", "part #", "sku") or "").strip()
        tax = str(g(r, "taxable") or "yes").strip().lower()
        vals = {"name": name, "category": g(r, "category") or "Parts", "service": "other",
                "part_cents": _cents(g(r, "part price", "part", "price")) or 0, "service_cents": _cents(g(r, "service charge", "service", "labor")) or 0,
                "cost_cents": _cents(g(r, "cost", "our cost")), "part_no": part_no, "manufacturer": g(r, "manufacturer", "brand"),
                "part_taxable": tax not in ("no", "n", "false", "0"), "service_taxable": False, "is_active": True, "notes": g(r, "notes"),
                "in_store": yes(g(r, "in store", "sell in store", "store"), False), "on_price_list": yes(g(r, "on price list", "price list"), True),
                "summary": g(r, "summary", "store description", "public description")}
        cur = _one(db, "SELECT * FROM loft.catalog_items WHERE lower(name) = lower(:n) OR (:p <> '' AND part_no = :p) ORDER BY id LIMIT 1",
                   {"n": name, "p": part_no})
        if cur:
            vals["service"] = cur["service"]; vals["service_taxable"] = cur["service_taxable"]
            for k, col in (("in_store", ("in store", "sell in store", "store")), ("on_price_list", ("on price list", "price list")),
                           ("summary", ("summary", "store description", "public description"))):
                if g(r, *col) in (None, ""):
                    vals[k] = cur[k]
            save_item(db, cur["id"], vals); updated += 1
        else:
            save_item(db, None, vals); added += 1
    return added, updated


# ------------------------------------------------------------------ work order lines + edit log
def lines(db: Session, wid: int) -> list[dict]:
    if not available(db):
        return []
    out = _rows(db, "SELECT * FROM loft.work_order_lines WHERE work_order_id = :w ORDER BY sort_order, id", {"w": wid})
    for ln in out:
        ln["amount_cents"] = int(round(float(ln["qty"]) * ln["unit_cents"]))
        ln["qty_s"] = ("%g" % float(ln["qty"]))
    return out


def lines_for(db: Session, wids: list[int]) -> dict[int, list[dict]]:
    out: dict[int, list[dict]] = {w: [] for w in wids}
    if not wids or not available(db):
        return out
    for ln in _rows(db, "SELECT * FROM loft.work_order_lines WHERE work_order_id = ANY(:w) ORDER BY sort_order, id", {"w": list(wids)}):
        ln["amount_cents"] = int(round(float(ln["qty"]) * ln["unit_cents"]))
        ln["qty_s"] = ("%g" % float(ln["qty"]))
        out.setdefault(ln["work_order_id"], []).append(ln)
    return out


def parse_lines(codes, descs, qtys, prices, kinds=None, db: Session | None = None) -> list[dict]:
    """Form columns -> clean lines. Blank rows are skipped. Prices in dollars. kinds: 'part' | 'service' per row."""
    cm = cat_map(db) if db is not None else {k: {"code": k, "name": l, "part_cents": 0, "service_cents": c, "part_taxable": True,
                                                  "service_taxable": False, "id": None} for k, l, c, _ in CATALOG}
    kinds = kinds or []
    out = []
    for i, code in enumerate(codes):
        code = (code or "").strip()
        desc = (descs[i] if i < len(descs) else "").strip()[:300]
        qty_s = (qtys[i] if i < len(qtys) else "1").strip() or "1"
        price_s = (prices[i] if i < len(prices) else "").replace("$", "").replace(",", "").strip()
        kind = (kinds[i] if i < len(kinds) else "") or ("part" if code == "part" else "service")
        kind = kind if kind in ("part", "service") else "service"
        if not code and not desc:
            continue
        item = cm.get(code)
        if not item and code not in FREE:
            code = "part" if kind == "part" else "custom"
        default = (item["part_cents"] if kind == "part" else item["service_cents"]) if item else 0
        label = item["name"] if item else FREE[code]
        try:
            qty = Decimal(qty_s)
            unit = int(round(Decimal(price_s) * 100)) if price_s else default
        except InvalidOperation:
            raise ValueError(f"Line {i + 1}: quantity and price must be numbers")
        if qty <= 0 or qty > 999:
            raise ValueError(f"Line {i + 1}: quantity must be more than 0")
        if abs(unit) > 10_000_00:
            raise ValueError(f"Line {i + 1}: price looks too large")
        taxable = (bool(item["part_taxable"]) if kind == "part" else bool(item["service_taxable"])) if item else kind == "part"
        out.append({"code": code, "kind": kind, "description": desc or label, "qty": qty, "unit_cents": unit, "taxable": taxable,
                    "item_id": item.get("id") if item else None})
    return out


def lines_from_rates(keys: list[str], db: Session | None = None) -> list[dict]:
    cm = cat_map(db) if db is not None else {}
    out = []
    for k in keys:
        if k in cm:
            out += item_lines(cm[k])
        elif k in CAT:
            out.append({"code": k, "kind": "service", "description": CAT[k][0], "qty": Decimal(1), "unit_cents": CAT[k][1], "taxable": False, "item_id": None})
    return out


def _write_lines(db: Session, wid: int, new: list[dict]) -> int:
    db.execute(text("DELETE FROM loft.work_order_lines WHERE work_order_id = :w"), {"w": wid})
    cm = cat_map(db)
    total = 0
    cat_cols = has_catalog(db)
    for n, ln in enumerate(new):
        item = cm.get(ln["code"])
        service = item["service"] if item else ("other" if ln["code"] in FREE else CAT.get(ln["code"], CAT["custom"])[2])
        p = {"w": wid, "c": ln["code"], "s": service, "d": ln["description"], "q": ln["qty"], "u": ln["unit_cents"], "o": n,
             "k": ln.get("kind", "service"), "t": bool(ln.get("taxable")), "i": ln.get("item_id")}
        if cat_cols:
            db.execute(text("""INSERT INTO loft.work_order_lines (work_order_id, code, service, description, qty, unit_cents, sort_order, kind, taxable, item_id)
                               VALUES (:w, :c, :s, :d, :q, :u, :o, :k, :t, :i)"""), p)
        else:
            db.execute(text("""INSERT INTO loft.work_order_lines (work_order_id, code, service, description, qty, unit_cents, sort_order)
                               VALUES (:w, :c, :s, :d, :q, :u, :o)"""), p)
        total += int(round(float(ln["qty"]) * ln["unit_cents"]))
    return total


def log(db: Session, wid: int, by: str, action: str, detail: str = "") -> None:
    db.execute(text("INSERT INTO loft.work_order_events (work_order_id, by_name, action, detail) VALUES (:w, :b, :a, :d)"),
               {"w": wid, "b": by, "a": action, "d": detail[:2000] or None})


def events(db: Session, wid: int) -> list[dict]:
    if not available(db):
        return []
    return _rows(db, "SELECT * FROM loft.work_order_events WHERE work_order_id = :w ORDER BY at DESC, id DESC", {"w": wid})


def services_from(lines_: list[dict], picked: list[str], db: Session | None = None) -> list[str]:
    keys = dict(sv.SERVICES)
    cm = cat_map(db) if db is not None else {}
    out = [s for s in picked if s in keys]
    for ln in lines_:
        s = cm[ln["code"]]["service"] if ln["code"] in cm else CAT.get(ln["code"], CAT["custom"])[2]
        if s in keys and s not in out:
            out.append(s)
    return out


def set_lines_on_new(db: Session, wid: int, new: list[dict], by: str) -> None:
    if not new or not available(db):
        return
    total = _write_lines(db, wid, new)
    db.execute(text("UPDATE loft.work_orders SET price_cents = :p WHERE id = :id"), {"p": total, "id": wid})
    log(db, wid, by, "created", f"{len(new)} line(s), total {money(total)}")
    db.commit()


def invoice_lock(db: Session, w: dict) -> dict | None:
    """The invoice that blocks editing this work order (sent/paid), if any."""
    if not w.get("invoice_id"):
        return None
    inv = _one(db, "SELECT id, invoice_number, status FROM loft.invoices WHERE id = :i", {"i": w["invoice_id"]})
    return inv if inv and inv["status"] not in ("draft", "void") else None


def update_work_order(db: Session, wid: int, *, customer_id, rig_id, services: list[str], priority: str, due, rigger_id,
                      notes: str, new_lines: list[dict], by: str) -> None:
    w = sv.work_order(db, wid)
    if not w:
        raise ValueError("Work order not found")
    lock = invoice_lock(db, w)
    if lock:
        raise ValueError(f"{sv.wo_no(wid)} is on invoice {lock['invoice_number']}, which has been sent. Void that invoice first to change it.")
    if rig_id and rig_id != w["rig_id"]:
        r = sv.rig(db, rig_id)
        if not r:
            raise ValueError("Rig not found")
        sv._refuse_inactive_rig(r)
        if not customer_id:
            customer_id = r.get("owner_id") or (sv.dz_customer_id(db) if r.get("is_dz_rig") else None)
    if not rig_id and not customer_id:
        raise ValueError("Pick a rig or a customer")
    if w.get("invoice_id") and customer_id != w["customer_id"]:
        raise ValueError("This work order is on a draft invoice. Remove it from the invoice before changing the customer.")
    services = services_from(new_lines, services, db)
    if not services:
        raise ValueError("Add at least one line or pick a service")
    old_lines = lines(db, wid)
    total = _write_lines(db, wid, new_lines)
    prio = priority if priority in ("low", "med", "high") else "med"
    db.execute(text("""UPDATE loft.work_orders SET customer_id = :c, rig_id = :r, services = :s, priority = :p, due_date = :d, rigger_id = :g,
                       notes = :n, price_cents = :pc, updated_at = now() WHERE id = :id"""),
               {"c": customer_id, "r": rig_id, "s": ",".join(services), "p": prio, "d": due, "g": rigger_id,
                "n": (notes or "").strip() or None, "pc": total if new_lines else None, "id": wid})
    changes = []
    for k, label, new in (("customer_id", "customer", customer_id), ("rig_id", "rig", rig_id), ("priority", "priority", prio),
                          ("due_date", "due date", due), ("rigger_id", "rigger", rigger_id), ("services", "services", ",".join(services))):
        if (w.get(k) or None) != (new or None):
            changes.append(label)
    if ((w.get("notes") or "").strip()) != ((notes or "").strip()):
        changes.append("notes")
    sig = lambda ls: [(x["code"], x.get("kind", "service"), x["description"], float(x["qty"]), x["unit_cents"]) for x in ls]
    if sig(old_lines) != sig(new_lines):
        changes.append(f"line items ({len(new_lines)} line(s), total {money(total)})")
    log(db, wid, by, "edited", ("Changed " + ", ".join(changes)) if changes else "Saved with no changes")
    if w.get("invoice_id"):
        refresh_invoice(db, w["invoice_id"])
    db.commit()


# ------------------------------------------------------------------ invoices
INVOICE_PREFIX = "HHIO-"
INVOICE_START = 20001  # Shannon 2026-12-12: loft invoices are HHIO-2XXXX (HHIO-20001, HHIO-20002, ...)


def next_number(db: Session) -> str:
    n = db.execute(text(r"""SELECT MAX(CAST(substring(invoice_number from '^HHIO-(\d+)$') AS int))
                            FROM loft.invoices WHERE dropzone_id = 1""")).scalar()
    return f"{INVOICE_PREFIX}{max((n or 0) + 1, INVOICE_START)}"


def ready_to_invoice(db: Session, customer_id: int | None = None) -> list[dict]:
    """Completed work orders not yet billed, grouped by customer."""
    if not available(db):
        return []
    rows = [w for w in sv.work_orders(db, customer_id=customer_id) if w["status"] == "completed" and not w.get("invoice_id")]
    ls = lines_for(db, [w["id"] for w in rows])
    groups: dict = {}
    for w in rows:
        w["lines"] = ls.get(w["id"], [])
        w["total_cents"] = sum(x["amount_cents"] for x in w["lines"]) if w["lines"] else (w["price_cents"] or 0)
        key = w["customer_id"] or 0
        g = groups.setdefault(key, {"customer_id": w["customer_id"], "customer": w["customer"], "wos": [], "total_cents": 0})
        g["wos"].append(w)
        g["total_cents"] += w["total_cents"]
    return sorted(groups.values(), key=lambda g: (g["customer"] or "").lower())


def _status_of(inv: dict, paid: int) -> str:
    if inv["status"] in ("draft", "void"):
        return inv["status"]
    if paid <= 0:
        return "open"
    return "paid" if paid >= inv["amount_cents"] else "partial"


def refresh_invoice(db: Session, iid: int) -> None:
    """Rebuild a DRAFT invoice's lines from its work orders (manual lines with no work order are kept)."""
    inv = _one(db, "SELECT * FROM loft.invoices WHERE id = :i", {"i": iid})
    if not inv or inv["status"] != "draft":
        return
    db.execute(text("DELETE FROM loft.invoice_lines WHERE invoice_id = :i AND work_order_id IS NOT NULL"), {"i": iid})
    wos = _rows(db, "SELECT w.*, r.rig_label FROM loft.work_orders w LEFT JOIN loft.rigs r ON r.id = w.rig_id WHERE w.invoice_id = :i ORDER BY w.id", {"i": iid})
    ls = lines_for(db, [w["id"] for w in wos])
    n = 0
    for w in wos:
        wl = ls.get(w["id"]) or [{"code": "custom", "description": "Work order " + sv.wo_no(w["id"]), "qty": Decimal(1),
                                  "unit_cents": w["price_cents"] or 0, "amount_cents": w["price_cents"] or 0, "kind": "service", "taxable": False}]
        for ln in wl:
            db.execute(text("""INSERT INTO loft.invoice_lines (invoice_id, line_type, rig_id, work_order_id, description, qty, unit_cents, amount_cents,
                                   sort_order, kind, taxable) VALUES (:i, 'service', :r, :w, :d, :q, :u, :a, :o, :k, :t)"""),
                       {"i": iid, "r": w["rig_id"], "w": w["id"], "d": ln["description"], "q": ln["qty"], "u": ln["unit_cents"],
                        "a": ln["amount_cents"], "o": n, "k": ln.get("kind") or "service", "t": bool(ln.get("taxable"))})
            n += 1
    _retotal(db, iid)


def _retotal(db: Session, iid: int) -> None:
    sub, taxable = db.execute(text("""SELECT COALESCE(SUM(amount_cents), 0), COALESCE(SUM(amount_cents) FILTER (WHERE taxable), 0)
                                      FROM loft.invoice_lines WHERE invoice_id = :i"""), {"i": iid}).one()
    st = settings(db)
    pct = Decimal(st.get("tax_pct") or "0")
    tax = int((Decimal(taxable) * pct / 100).quantize(Decimal("1"))) if pct else 0
    nos = [sv.wo_no(r[0]) for r in db.execute(text("SELECT id FROM loft.work_orders WHERE invoice_id = :i ORDER BY id"), {"i": iid})]
    db.execute(text("""UPDATE loft.invoices SET subtotal_cents = :s, tax_cents = :t, tax_label = :tl, amount_cents = :a,
                       description = :d, updated_at = now() WHERE id = :i"""),
               {"s": sub, "t": tax, "tl": (f"{st['tax_label']} ({pct.normalize()}%)" if pct else None), "a": sub + tax,
                "d": ("Loft work: " + ", ".join(nos)) if nos else "Loft services", "i": iid})


def _inv_event(db: Session, iid: int, kind: str, detail: str) -> None:
    db.execute(text("INSERT INTO loft.invoice_events (invoice_id, event_type, detail) VALUES (:i, :k, :d)"), {"i": iid, "k": kind, "d": detail[:2000]})


def create_invoice(db: Session, customer_id: int, wo_ids: list[int], by: str, notes: str = "") -> int:
    if not wo_ids:
        raise ValueError("Pick at least one completed work order")
    cust = _one(db, "SELECT * FROM loft.customers WHERE id = :c", {"c": customer_id})
    if not cust:
        raise ValueError("Customer not found")
    wos = _rows(db, "SELECT id, customer_id, status, invoice_id FROM loft.work_orders WHERE id = ANY(:w)", {"w": list(wo_ids)})
    if len(wos) != len(set(wo_ids)):
        raise ValueError("A work order was not found")
    for w in wos:
        if w["customer_id"] != customer_id:
            raise ValueError(f"{sv.wo_no(w['id'])} belongs to a different customer")
        if w["status"] != "completed":
            raise ValueError(f"{sv.wo_no(w['id'])} isn't completed yet")
        if w["invoice_id"]:
            raise ValueError(f"{sv.wo_no(w['id'])} is already on an invoice")
    st = settings(db)
    days = int(st.get("terms_days") or 0)
    db.execute(text("LOCK TABLE loft.invoices IN SHARE ROW EXCLUSIVE MODE"))
    num = next_number(db)
    iid = db.execute(text("""INSERT INTO loft.invoices (dropzone_id, customer_id, invoice_number, amount_cents, status, due_date, notes, terms,
                             issued_on, created_by) VALUES (1, :c, :n, 0, 'draft', :d, :no, :t, :io, :by) RETURNING id"""),
                     {"c": customer_id, "n": num, "d": sv.today() + timedelta(days=days), "no": notes.strip() or None,
                      "t": st.get("terms"), "io": sv.today(), "by": by}).scalar()
    db.execute(text("UPDATE loft.work_orders SET invoice_id = :i, updated_at = now() WHERE id = ANY(:w)"), {"i": iid, "w": list(wo_ids)})
    refresh_invoice(db, iid)
    _inv_event(db, iid, "created", f"Draft created by {by} for " + ", ".join(sv.wo_no(w) for w in sorted(wo_ids)))
    for w in wo_ids:
        log(db, w, by, "invoiced", f"Added to {num} (draft)")
    db.commit()
    return iid


def invoices(db: Session, *, status: str = "", customer_id: int | None = None, portal: bool = False) -> list[dict]:
    if not available(db):
        return []
    where, p = ["i.dropzone_id = 1"], {}
    if customer_id:
        where.append("i.customer_id = :c"); p["c"] = customer_id
    if portal:
        where.append("i.status NOT IN ('draft', 'void')")
    rows = _rows(db, f"""SELECT i.*, c.name AS cust_name, c.email AS cust_email,
                                COALESCE((SELECT SUM(amount_cents) FROM loft.payments pm WHERE pm.invoice_id = i.id AND pm.voided_at IS NULL), 0) AS paid_cents,
                                (SELECT COUNT(*) FROM loft.work_orders w WHERE w.invoice_id = i.id) AS n_wo
                         FROM loft.invoices i LEFT JOIN loft.customers c ON c.id = i.customer_id
                         WHERE {' AND '.join(where)} ORDER BY i.id DESC""", p)
    stl = {k: (l, t) for k, l, t in INV_STATUSES}
    t = sv.today()
    out = []
    for r in rows:
        r["paid_cents"] = int(r["paid_cents"] or 0)
        r["balance_cents"] = 0 if r["status"] in ("void", "draft") else r["amount_cents"] - r["paid_cents"]
        r["overdue"] = r["status"] in ("open", "partial") and r["due_date"] is not None and r["due_date"] < t and r["balance_cents"] > 0
        r["st"] = ("Overdue", "bad") if r["overdue"] else stl.get(r["status"], (r["status"], "muted"))
        r["customer"] = r["cust_name"] or "—"
        if status == "unpaid" and r["status"] not in ("open", "partial"):
            continue
        if status and status != "unpaid" and r["status"] != status:
            continue
        out.append(r)
    return out


def invoice(db: Session, iid: int) -> dict | None:
    rows = [r for r in invoices(db) if r["id"] == iid]
    if not rows:
        return None
    inv = rows[0]
    inv["customer_row"] = _one(db, "SELECT * FROM loft.customers WHERE id = :c", {"c": inv["customer_id"]}) if inv["customer_id"] else None
    ls = _rows(db, """SELECT l.*, r.rig_label FROM loft.invoice_lines l LEFT JOIN loft.rigs r ON r.id = l.rig_id
                      WHERE l.invoice_id = :i ORDER BY l.sort_order, l.id""", {"i": iid})
    groups: list[dict] = []
    for ln in ls:
        ln["qty_s"] = "%g" % float(ln["qty"] or 1)
        ln["unit_cents"] = ln["unit_cents"] if ln["unit_cents"] is not None else ln["amount_cents"]
        key = ln["work_order_id"]
        if not groups or groups[-1]["work_order_id"] != key:
            groups.append({"work_order_id": key, "no": sv.wo_no(key) if key else "", "rig_label": ln["rig_label"], "lines": [], "total_cents": 0})
        groups[-1]["lines"].append(ln)
        groups[-1]["total_cents"] += ln["amount_cents"]
    if not ls and inv["description"]:  # older invoices (from SkyForge) with no lines
        groups.append({"work_order_id": None, "no": "", "rig_label": None, "total_cents": inv["amount_cents"],
                       "lines": [{"description": inv["description"], "qty_s": "1", "unit_cents": inv["amount_cents"], "amount_cents": inv["amount_cents"]}]})
    inv["groups"] = groups
    inv["payments"] = _rows(db, "SELECT * FROM loft.payments WHERE invoice_id = :i ORDER BY received_on, id", {"i": iid})
    inv["events"] = _rows(db, "SELECT * FROM loft.invoice_events WHERE invoice_id = :i ORDER BY created_at DESC, id DESC", {"i": iid})
    inv["wos"] = _rows(db, "SELECT id FROM loft.work_orders WHERE invoice_id = :i ORDER BY id", {"i": iid})
    if inv["subtotal_cents"] == 0 and inv["amount_cents"] and not inv["tax_cents"]:
        inv["subtotal_cents"] = inv["amount_cents"]
    inv["footer_notes"] = settings(db).get("invoice_notes")
    return inv


def update_draft(db: Session, iid: int, *, notes: str, due, remove_wo: list[int], extra: list[dict], by: str) -> None:
    inv = _one(db, "SELECT * FROM loft.invoices WHERE id = :i", {"i": iid})
    if not inv:
        raise ValueError("Invoice not found")
    if inv["status"] != "draft":
        raise ValueError("Only a draft invoice can be changed. Void it and make a new one.")
    if remove_wo:
        db.execute(text("UPDATE loft.work_orders SET invoice_id = NULL WHERE invoice_id = :i AND id = ANY(:w)"), {"i": iid, "w": list(remove_wo)})
        for w in remove_wo:
            log(db, w, by, "invoice", f"Removed from {inv['invoice_number']}")
    db.execute(text("DELETE FROM loft.invoice_lines WHERE invoice_id = :i AND work_order_id IS NULL"), {"i": iid})
    db.execute(text("UPDATE loft.invoices SET notes = :n, due_date = :d, updated_at = now() WHERE id = :i"),
               {"n": (notes or "").strip() or None, "d": due or inv["due_date"], "i": iid})
    refresh_invoice(db, iid)
    for n, ln in enumerate(extra):
        amt = int(round(float(ln["qty"]) * ln["unit_cents"]))
        db.execute(text("""INSERT INTO loft.invoice_lines (invoice_id, line_type, description, qty, unit_cents, amount_cents, sort_order, kind, taxable)
                           VALUES (:i, 'extra', :d, :q, :u, :a, :o, :k, :t)"""),
                   {"i": iid, "d": ln["description"], "q": ln["qty"], "u": ln["unit_cents"], "a": amt, "o": 1000 + n,
                    "k": ln.get("kind", "service"), "t": bool(ln.get("taxable"))})
    _retotal(db, iid)
    _inv_event(db, iid, "edited", f"Draft changed by {by}")
    db.commit()


def add_work_orders(db: Session, iid: int, wo_ids: list[int], by: str) -> None:
    inv = _one(db, "SELECT * FROM loft.invoices WHERE id = :i", {"i": iid})
    if not inv or inv["status"] != "draft":
        raise ValueError("Only a draft invoice can be changed")
    for w in _rows(db, "SELECT id, customer_id, status, invoice_id FROM loft.work_orders WHERE id = ANY(:w)", {"w": list(wo_ids)}):
        if w["customer_id"] != inv["customer_id"] or w["status"] != "completed" or w["invoice_id"]:
            raise ValueError(f"{sv.wo_no(w['id'])} can't be added (different customer, not completed, or already billed)")
        db.execute(text("UPDATE loft.work_orders SET invoice_id = :i WHERE id = :w"), {"i": iid, "w": w["id"]})
        log(db, w["id"], by, "invoiced", f"Added to {inv['invoice_number']} (draft)")
    refresh_invoice(db, iid)
    _inv_event(db, iid, "edited", f"{by} added " + ", ".join(sv.wo_no(w) for w in wo_ids))
    db.commit()


def void_invoice(db: Session, iid: int, by: str, reason: str = "") -> None:
    inv = invoice(db, iid)
    if not inv:
        raise ValueError("Invoice not found")
    if inv["status"] == "void":
        raise ValueError("Already void")
    if any(p["voided_at"] is None for p in inv["payments"]):
        raise ValueError("This invoice has payments. Void the payments first.")
    for w in inv["wos"]:
        log(db, w["id"], by, "invoice", f"{inv['invoice_number']} voided; work order can be billed again")
    db.execute(text("UPDATE loft.work_orders SET invoice_id = NULL WHERE invoice_id = :i"), {"i": iid})
    db.execute(text("UPDATE loft.invoices SET status = 'void', voided_at = now(), updated_at = now() WHERE id = :i"), {"i": iid})
    _inv_event(db, iid, "void", f"Voided by {by}" + (f": {reason.strip()}" if reason.strip() else ""))
    db.commit()


def record_payment(db: Session, iid: int, *, amount_cents: int, method: str, received_on: date, reference: str, notes: str, by: str) -> None:
    inv = invoice(db, iid)
    if not inv:
        raise ValueError("Invoice not found")
    if inv["status"] in ("draft", "void"):
        raise ValueError("Send the invoice before recording a payment" if inv["status"] == "draft" else "This invoice is void")
    if amount_cents <= 0:
        raise ValueError("Enter the amount received")
    if amount_cents > inv["balance_cents"]:
        raise ValueError(f"That's more than the balance of {money(inv['balance_cents'])}")
    if method not in dict(PAY_METHODS):
        method = "other"
    pid = db.execute(text("""INSERT INTO loft.payments (invoice_id, amount_cents, method, received_on, reference, notes, recorded_by)
                       VALUES (:i, :a, :m, :d, :r, :n, :b) RETURNING id"""),
               {"i": iid, "a": amount_cents, "m": method, "d": received_on, "r": reference.strip()[:120] or None, "n": notes.strip() or None, "b": by}).scalar()
    _set_paid_status(db, iid)
    _inv_event(db, iid, "payment", f"{money(amount_cents)} {dict(PAY_METHODS)[method]} received {received_on:%b %-d, %Y}, recorded by {by}")
    db.commit()
    try:
        from app.hhio import emails as em
        em.on_payment(pid)
    except Exception:  # noqa: BLE001 - a receipt must never break recording a payment
        logger.exception("payment receipt")


def void_payment(db: Session, pid: int, by: str) -> int:
    p = _one(db, "SELECT * FROM loft.payments WHERE id = :p", {"p": pid})
    if not p or p["voided_at"]:
        raise ValueError("Payment not found")
    db.execute(text("UPDATE loft.payments SET voided_at = now() WHERE id = :p"), {"p": pid})
    _set_paid_status(db, p["invoice_id"])
    _inv_event(db, p["invoice_id"], "payment_void", f"{money(p['amount_cents'])} payment voided by {by}")
    db.commit()
    return p["invoice_id"]


def _set_paid_status(db: Session, iid: int) -> None:
    inv = _one(db, "SELECT * FROM loft.invoices WHERE id = :i", {"i": iid})
    paid = db.execute(text("SELECT COALESCE(SUM(amount_cents), 0) FROM loft.payments WHERE invoice_id = :i AND voided_at IS NULL"), {"i": iid}).scalar() or 0
    st = _status_of(inv, int(paid))
    db.execute(text("""UPDATE loft.invoices SET status = CAST(:s AS varchar),
                       paid_at = CASE WHEN CAST(:s AS varchar) = 'paid' THEN COALESCE(paid_at, now()) ELSE NULL END,
                       updated_at = now() WHERE id = :i"""), {"s": st, "i": iid})


# ------------------------------------------------------------------ PDF + email
BRAND = {"name": "Here's Hopin It Opens", "legal": "Here's Hopin It Opens LLC · Parachute Loft", "addr1": "7362 W Parks Hwy PMB213",
         "addr2": "Wasilla, AK 99623", "phone": "907.202.5634", "email": "shannon@heres-hopin-it-opens.com",
         "web": "heres-hopin-it-opens.com", "portal": "https://heres-hopin-it-opens.com/account"}


def _latin(s) -> str:
    s = str(s or "")
    for a, b in (("—", "-"), ("–", "-"), ("·", "-"), ("’", "'"), ("‘", "'"), ("“", '"'), ("”", '"')):
        s = s.replace(a, b)
    return s.encode("latin-1", "replace").decode("latin-1")


def pdf_bytes(inv: dict) -> bytes | None:
    try:
        from fpdf import FPDF
    except ImportError:
        logger.warning("fpdf2 not installed; invoice PDF not made")
        return None
    from app.loft import invoice_pdf
    if invoice_pdf.available():
        try:
            return invoice_pdf.render(inv, BRAND, sv.today())  # Shannon's HHIO design
        except Exception:  # noqa: BLE001  never lose the invoice over the artwork: fall back to the plain layout
            logger.exception("HHIO invoice design failed for %s; using the plain layout", inv.get("invoice_number"))
    ink, glacier, slate = (20, 35, 45), (73, 179, 216), (82, 102, 117)
    pdf = FPDF(unit="pt", format="Letter")
    pdf.set_auto_page_break(True, margin=54)
    pdf.add_page()
    pdf.set_margins(54, 54, 54)
    pdf.set_fill_color(*glacier); pdf.rect(0, 0, 612, 8, "F")
    pdf.set_xy(54, 40); pdf.set_text_color(*ink); pdf.set_font("Helvetica", "B", 20)
    pdf.cell(300, 24, _latin(BRAND["name"]))
    pdf.set_font("Helvetica", "B", 22); pdf.set_xy(358, 40); pdf.cell(200, 24, "INVOICE", align="R")
    pdf.set_font("Helvetica", "", 9.5); pdf.set_text_color(*slate)
    y = 68
    for t in (BRAND["legal"], BRAND["addr1"], BRAND["addr2"], f"{BRAND['phone']}  -  {BRAND['email']}"):
        pdf.set_xy(54, y); pdf.cell(300, 13, _latin(t)); y += 13
    y2 = 70
    for k, v in (("Invoice #", inv["invoice_number"]), ("Date", (inv.get("issued_on") or sv.today()).strftime("%b %-d, %Y")),
                 ("Due", inv["due_date"].strftime("%b %-d, %Y") if inv.get("due_date") else "On receipt"), ("Terms", inv.get("terms") or "")):
        pdf.set_xy(380, y2); pdf.set_font("Helvetica", "", 9.5); pdf.set_text_color(*slate); pdf.cell(70, 13, k)
        pdf.set_font("Helvetica", "B", 9.5); pdf.set_text_color(*ink); pdf.cell(108, 13, _latin(v), align="R"); y2 += 13
    c = inv.get("customer_row") or {}
    y = max(y, y2) + 18
    pdf.set_xy(54, y); pdf.set_font("Helvetica", "B", 9); pdf.set_text_color(*slate); pdf.cell(200, 12, "BILL TO"); y += 14
    pdf.set_font("Helvetica", "B", 11); pdf.set_text_color(*ink); pdf.set_xy(54, y); pdf.cell(300, 14, _latin(c.get("name") or inv["customer"])); y += 14
    pdf.set_font("Helvetica", "", 9.5)
    for t in [*(str(c.get("address") or "").splitlines()), c.get("email") or "", c.get("phone") or ""]:
        if t.strip():
            pdf.set_xy(54, y); pdf.cell(300, 12, _latin(t.strip())); y += 12
    y += 16
    pdf.set_xy(54, y)
    pdf.set_fill_color(234, 245, 250); pdf.set_font("Helvetica", "B", 9); pdf.set_text_color(*ink)
    pdf.cell(304, 18, "  Description", fill=True); pdf.cell(44, 18, "Qty", align="R", fill=True)
    pdf.cell(78, 18, "Price", align="R", fill=True); pdf.cell(78, 18, "Amount  ", align="R", fill=True)
    pdf.ln(20)
    for g in inv["groups"]:
        if g["no"]:
            pdf.set_x(54); pdf.set_font("Helvetica", "B", 9.5); pdf.set_text_color(*slate)
            pdf.cell(504, 16, _latin(f"  {g['no']}" + (f"  -  Rig {g['rig_label']}" if g.get("rig_label") else "")))
            pdf.ln(16)
        pdf.set_font("Helvetica", "", 9.5); pdf.set_text_color(*ink)
        for ln in g["lines"]:
            pdf.set_x(54)
            pdf.cell(304, 15, _latin("    " + ln["description"])[:80]); pdf.cell(44, 15, ln["qty_s"], align="R")
            pdf.cell(78, 15, money(ln["unit_cents"]), align="R"); pdf.cell(78, 15, money(ln["amount_cents"]) + "  ", align="R"); pdf.ln(15)
        pdf.set_draw_color(214, 225, 232); pdf.line(54, pdf.get_y() + 2, 558, pdf.get_y() + 2); pdf.ln(6)
    pdf.ln(4)
    tots = [("Subtotal", inv["subtotal_cents"])]
    if inv.get("tax_cents"):
        tots.append((inv.get("tax_label") or "Tax", inv["tax_cents"]))
    tots.append(("Total", inv["amount_cents"]))
    if inv.get("paid_cents"):
        tots += [("Paid", -inv["paid_cents"]), ("Balance due", inv["balance_cents"])]
    for k, v in tots:
        bold = k in ("Total", "Balance due")
        pdf.set_x(358); pdf.set_font("Helvetica", "B" if bold else "", 11 if bold else 9.5)
        pdf.cell(122, 17, _latin(k), align="R"); pdf.cell(78, 17, money(v) + "  ", align="R"); pdf.ln(17)
    pdf.ln(12)
    if inv.get("notes"):
        pdf.set_x(54); pdf.set_font("Helvetica", "", 9.5); pdf.set_text_color(*ink); pdf.multi_cell(504, 13, _latin(inv["notes"])); pdf.ln(6)
    pdf.set_x(54); pdf.set_font("Helvetica", "", 9); pdf.set_text_color(*slate)
    pdf.multi_cell(504, 12, _latin("Pay at the loft by cash, check or card. Checks payable to Here's Hopin It Opens LLC. "
                                   f"See your invoices any time at {BRAND['web']} (My Loft). Thank you!"))
    return bytes(pdf.output())


def invoice_ctx(inv: dict, pay_url: str | None = None) -> dict:
    """What the invoice email template (templates/hhio_email/invoice.html) needs."""
    name = ((inv.get("customer_row") or {}).get("name") or "").split(" ")[0] or "there"
    return {"first": name, "number": inv["invoice_number"], "balance_cents": inv["balance_cents"], "amount_cents": inv["amount_cents"],
            "tax_cents": inv.get("tax_cents"), "tax_label": inv.get("tax_label"), "notes": inv.get("notes") or "", "pay_url": pay_url,
            "due": inv["due_date"].strftime("%b %-d, %Y") if inv.get("due_date") else "on receipt",
            "groups": [{"no": g["no"], "rig_label": g.get("rig_label"), "lines": g["lines"]} for g in inv["groups"]]}


def _email_html(inv: dict, pay_url: str | None = None) -> str:
    """Before the email framework; kept for anything that still imports it."""
    rows = "".join(
        f'<tr><td style="padding:6px 10px 6px 0">{html.escape(ln["description"])}'
        + (f'<br><small style="color:#526675">{html.escape(g["no"])}{" · Rig " + html.escape(g["rig_label"]) if g.get("rig_label") else ""}</small>' if g["no"] else "")
        + f'</td><td style="padding:6px 0;text-align:right;white-space:nowrap">{money(ln["amount_cents"])}</td></tr>'
        for g in inv["groups"] for ln in g["lines"])
    tax = (f'<tr><td style="padding:4px 0;color:#526675">{html.escape(inv.get("tax_label") or "Tax")}</td>'
           f'<td style="text-align:right">{money(inv["tax_cents"])}</td></tr>') if inv.get("tax_cents") else ""
    name = ((inv.get("customer_row") or {}).get("name") or "").split(" ")[0] or "there"
    due = inv["due_date"].strftime("%b %-d, %Y") if inv.get("due_date") else "on receipt"
    return (
        '<div style="font-family:Arial,Helvetica,sans-serif;color:#14232D;max-width:620px">'
        '<div style="border-bottom:3px solid #49B3D8;padding:12px 0;font-weight:bold;font-size:18px">Here\'s Hopin It Opens · Parachute Loft</div>'
        f'<p style="font-size:15px">Hi {html.escape(name)},</p>'
        f'<p style="font-size:15px">Your gear work is done. Here is invoice <b>{html.escape(inv["invoice_number"])}</b> for '
        f'<b>{money(inv["balance_cents"] or inv["amount_cents"])}</b>, due {due}. The PDF is attached.</p>'
        f'<table style="border-collapse:collapse;font-size:14px;width:100%">{rows}'
        f'<tr><td colspan="2" style="border-top:1px solid #D6E1E8"></td></tr>{tax}'
        f'<tr><td style="padding:6px 0;font-weight:bold">Total</td><td style="text-align:right;font-weight:bold">{money(inv["amount_cents"])}</td></tr></table>'
        + (f'<p style="font-size:14px;white-space:pre-wrap">{html.escape(inv["notes"])}</p>' if inv.get("notes") else "")
        + (f'<p style="margin:22px 0"><a href="{html.escape(pay_url)}" style="background:#49B3D8;color:#14232D;text-decoration:none;'
           f'font-weight:bold;padding:12px 22px;border-radius:8px;display:inline-block">Pay {money(inv["balance_cents"])} online</a></p>' if pay_url else "")
        + '<p style="font-size:14px">' + ("Or pay" if pay_url else "Pay") + ' at the loft by cash, check or card. You can also see your invoices in '
        f'<a href="{BRAND["portal"]}">My Loft</a> on our website and in the HHIO app.</p>'
        f'<p style="font-size:13px;color:#526675">{BRAND["legal"]}<br>{BRAND["addr1"]}, {BRAND["addr2"]}<br>{BRAND["phone"]} · {BRAND["email"]}</p></div>')


def send_invoice(db: Session, iid: int, by: str, to: str | None = None) -> tuple[bool, str]:
    """Mark the invoice sent (draft -> open) and email it with the PDF. Returns (emailed, message)."""
    inv = invoice(db, iid)
    if not inv:
        raise ValueError("Invoice not found")
    if inv["status"] == "void":
        raise ValueError("This invoice is void")
    if not inv["groups"] or inv["amount_cents"] <= 0 and inv["status"] == "draft":
        raise ValueError("This invoice has nothing to bill")
    to = (to or (inv.get("customer_row") or {}).get("email") or "").strip()
    if to and not re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+", to):
        raise ValueError("That email address doesn't look right")
    if inv["status"] == "draft":
        db.execute(text("UPDATE loft.invoices SET status = 'open', issued_on = :d, updated_at = now() WHERE id = :i"), {"d": sv.today(), "i": iid})
        for w in inv["wos"]:
            log(db, w["id"], by, "invoiced", f"{inv['invoice_number']} sent")
        db.commit()
        inv = invoice(db, iid)
    if not to:
        _inv_event(db, iid, "issued", f"Issued by {by}; no email on file, not emailed")
        db.commit()
        return False, f"{inv['invoice_number']} is issued, but this customer has no email on file. Print it or add their email and send again."
    from app.hhio import mail
    from app.loft import paylink
    pay_url = paylink.online_url(db, inv)
    from app.hhio import emails as em
    cust = inv.get("customer_row") or {}
    ok, _ = em.send(db, "invoice", to=to, ctx=invoice_ctx(inv, pay_url), customer_id=cust.get("id"), by=by, bcc_loft=True,
                    attachment=pdf_bytes(inv), filename=f"{inv['invoice_number']}.pdf", detail={"invoice": inv["invoice_number"]})
    if ok:
        db.execute(text("""UPDATE loft.invoices SET sent_at = now(), sent_to = :t, reminder_count = reminder_count + CASE WHEN sent_at IS NULL THEN 0 ELSE 1 END,
                           last_reminder_at = CASE WHEN sent_at IS NULL THEN NULL ELSE now() END WHERE id = :i"""), {"t": to, "i": iid})
        _inv_event(db, iid, "emailed", f"Emailed to {to} by {by}")
        db.commit()
        return True, f"{inv['invoice_number']} emailed to {to}."
    _inv_event(db, iid, "email_failed", f"Email to {to} failed ({by})")
    db.commit()
    return False, f"{inv['invoice_number']} is issued, but the email didn't go out. Try Send again, or print the PDF."


# ------------------------------------------------------------------ financials
def financials(db: Session) -> dict:
    invs = invoices(db)
    t = sv.today()
    m0 = t.replace(day=1)
    pays = _rows(db, """SELECT p.*, i.invoice_number, c.name AS cust_name FROM loft.payments p JOIN loft.invoices i ON i.id = p.invoice_id
                        LEFT JOIN loft.customers c ON c.id = i.customer_id WHERE p.voided_at IS NULL ORDER BY p.received_on DESC, p.id DESC""")
    live = [i for i in invs if i["status"] not in ("draft", "void")]
    ready = ready_to_invoice(db)
    months: dict = {}
    for i in live:
        k = (i["issued_on"] or i["created_at"].date()).strftime("%Y-%m")
        months.setdefault(k, {"billed": 0, "collected": 0, "n": 0})
        months[k]["billed"] += i["amount_cents"]; months[k]["n"] += 1
    for p in pays:
        k = p["received_on"].strftime("%Y-%m")
        months.setdefault(k, {"billed": 0, "collected": 0, "n": 0})
        months[k]["collected"] += p["amount_cents"]
    by_method: dict = {}
    for p in pays:
        if p["received_on"] >= m0:
            by_method[p["method"]] = by_method.get(p["method"], 0) + p["amount_cents"]
    return {
        "outstanding": sum(i["balance_cents"] for i in live), "n_unpaid": sum(1 for i in live if i["balance_cents"] > 0),
        "overdue": sum(i["balance_cents"] for i in live if i["overdue"]), "n_overdue": sum(1 for i in live if i["overdue"]),
        "billed_month": sum(i["amount_cents"] for i in live if (i["issued_on"] or t) >= m0),
        "collected_month": sum(p["amount_cents"] for p in pays if p["received_on"] >= m0),
        "ready_total": sum(g["total_cents"] for g in ready), "n_ready": sum(len(g["wos"]) for g in ready),
        "n_drafts": sum(1 for i in invs if i["status"] == "draft"),
        "months": sorted(months.items(), reverse=True)[:12], "payments": pays[:50], "by_method": by_method, "ready": ready,
    }
