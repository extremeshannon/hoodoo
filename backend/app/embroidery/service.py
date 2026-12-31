"""Embroidery thread colors: what is on hand and which color is on each needle of the ZSK.

Counts live in the shop's normal inventory ledger (item class embroidery_thread), so Inventory, Purchasing and
this page always agree. The ledger holds the total. This module adds where those cones are: on a needle
(mfg_needle_threads.cones), sealed on the shelf (mfg_thread_sealed), and the rest are open on the shelf.
Color names and swatches come from the Madeira Poly Neon No. 40 chart (Ink/Stitch palette); swatches are approximate.
"""
from __future__ import annotations

import json
import re
import uuid
from functools import lru_cache
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.mfg import inventory as inv
from app.mfg import library as lib
from app.mfg.business_models import MfgInventoryItem
from app.mfg.models import MfgThreadColor

MACHINE = "ZSK"
NEEDLES = 12
DEFAULT_CONES = 4
LINE = "Poly Neon No. 40"
CONE = "5,000 m cone"
_ENTRY = re.compile(r"^#?(\d{4})\b[\s:=*,-]*(.*)$")
_PART = re.compile(r"(?:x\s*)?(\d{1,3})?\s*(not\s+sealed|unsealed|not|opened|open|sealed)?[\s,+&]*", re.I)


@lru_cache(maxsize=1)
def palette() -> dict[str, list[str]]:
    return json.loads((Path(__file__).parent / "madeira_polyneon_40.json").read_text(encoding="utf-8"))


def available(db: Session) -> bool:
    return bool(db.execute(text("SELECT to_regclass('mfg_needle_threads')")).scalar())


def threads(db: Session) -> list[dict]:
    rows = db.execute(text("""
        SELECT i.id, i.code, c.manufacturer_color_number AS number, c.color_name AS name, c.swatch_hex AS hex,
               m.name AS maker, l.name AS line,
               COALESCE((SELECT SUM(g.on_hand_delta) FROM mfg_inventory_ledger g WHERE g.item_id = i.id), 0)::int AS cones,
               COALESCE((SELECT s.cones FROM mfg_thread_sealed s WHERE s.item_id = i.id), 0)::int AS sealed,
               COALESCE((SELECT SUM(n.cones) FROM mfg_needle_threads n WHERE n.item_id = i.id AND n.machine = :mc), 0)::int AS on_machine,
               ARRAY(SELECT n.needle FROM mfg_needle_threads n WHERE n.item_id = i.id AND n.machine = :mc ORDER BY n.needle) AS needles
        FROM mfg_inventory_items i
        JOIN mfg_thread_variants v ON v.id = i.thread_variant_id
        JOIN mfg_thread_colors c ON c.id = v.color_id
        JOIN mfg_thread_lines l ON l.id = c.line_id
        JOIN mfg_thread_manufacturers m ON m.id = l.manufacturer_id
        WHERE i.active AND i.item_class = 'embroidery_thread'
        ORDER BY c.manufacturer_color_number"""), {"mc": MACHINE}).mappings().all()
    out = []
    for r in rows:
        r = dict(r)
        # A count changed from the Inventory page can leave fewer cones than are placed here; never show more than the total.
        r["on_machine"] = min(r["on_machine"], r["cones"])
        r["sealed"] = min(r["sealed"], r["cones"] - r["on_machine"])
        r["open"] = r["cones"] - r["on_machine"] - r["sealed"]
        r["shelf"] = r["sealed"] + r["open"]
        out.append(r)
    return out


def overview(db: Session) -> dict:
    rows = threads(db)
    on = {n: r for r in rows for n in r["needles"]}
    per = {r.needle: r.cones for r in db.execute(text("SELECT needle, cones FROM mfg_needle_threads WHERE machine = :m"), {"m": MACHINE})}
    return {
        "machine": MACHINE, "line": f"Madeira {LINE}", "cone": CONE, "default_cones": DEFAULT_CONES,
        "needles": [{"needle": n, "thread": on.get(n), "cones": per.get(n, 0) if n in on else 0} for n in range(1, NEEDLES + 1)],
        "threads": rows,
        "shelf": [r for r in rows if r["shelf"] or not r["needles"]],
        "total_cones": sum(r["cones"] for r in rows),
        "sealed_cones": sum(r["sealed"] for r in rows),
    }


def _shelf_counts(rest: str) -> tuple[int, int] | None:
    """(sealed, open) from the words after a color number, or None when they can't be read."""
    if not rest:
        return 0, DEFAULT_CONES
    got: dict[bool, int] = {}
    pos = 0
    while pos < len(rest):
        p = _PART.match(rest, pos)
        if not p or not (p[1] or p[2]):
            return None
        sealed = (p[2] or "").lower() == "sealed"
        if sealed in got:
            return None
        got[sealed] = int(p[1] or DEFAULT_CONES)
        pos = p.end()
    return got.get(True, 0), got.get(False, 0)


def parse_list(raw: str) -> list[tuple[str, int, int]]:
    """Shelf counts as (number, sealed, open), one color per line. 4 open cones unless the line says otherwise:
    1803 | 1803 sealed | 1803 x2 | 1901 4 sealed 4 not."""
    out: dict[str, tuple[int, int]] = {}
    for line in re.split(r"[\n;]+|,\s*(?=#?\d{4}\b)", raw or ""):
        line = line.strip().rstrip(",")
        if not line:
            continue
        m = _ENTRY.match(line)
        counts = _shelf_counts(m[2].strip()) if m else None
        if counts is None:
            raise ValueError(f"Can't read “{line[:40]}”. Use lines like 1801, 1801 x2, 1801 sealed or 1801 3 sealed 1 open")
        if m[1] in out:
            raise ValueError(f"{m[1]} is in the list twice. Nothing was added")
        out[m[1]] = counts
    if not out:
        raise ValueError("Type at least one color number")
    unknown = [n for n in out if n not in palette()]
    if unknown:
        raise ValueError(f"Not on the Madeira {LINE} chart: {', '.join(unknown)}. Nothing was added")
    return [(n, *c) for n, c in out.items()]


def _item(db: Session, item_id) -> MfgInventoryItem:
    try:
        row = db.get(MfgInventoryItem, uuid.UUID(str(item_id)))
    except ValueError:
        row = None
    if row is None or row.item_class != "embroidery_thread" or not row.active:
        raise ValueError("That thread color isn't on file")
    return row


def _set_total(db: Session, item: MfgInventoryItem, total: int, user_id) -> None:
    """Correct the ledger to a counted total. The caller commits."""
    db.refresh(item, with_for_update=True)
    now = int(float(inv.balances(db, item.id)["on_hand"]))
    if total != now:
        inv.post_transaction(db, {
            "item_id": item.id, "txn_type": "cycle_count_correction", "quantity": str(total - now), "unit": "ea",
            "reason": "Thread count", "source_type": "embroidery", "idempotency_key": f"thread-count:{uuid.uuid4()}",
        }, user_id, commit=False)


def _set_sealed(db: Session, item_id, cones: int) -> None:
    db.execute(text("""INSERT INTO mfg_thread_sealed (item_id, cones) VALUES (:i, :c)
        ON CONFLICT (item_id) DO UPDATE SET cones = EXCLUDED.cones, updated_at = now()"""), {"i": item_id, "c": cones})


def _row(db: Session, item: MfgInventoryItem) -> dict:
    return next(r for r in threads(db) if r["id"] == item.id)


def set_shelf(db: Session, item_id, sealed: int, opened: int, user_id=None) -> None:
    """Set the counted shelf cones. Cones on the machine are left alone and stay in the total."""
    if not (0 <= sealed <= 999 and 0 <= opened <= 999):
        raise ValueError("Cones must be 0 to 999")
    item = _item(db, item_id)
    db.refresh(item, with_for_update=True)
    _set_total(db, item, _row(db, item)["on_machine"] + sealed + opened, user_id)
    _set_sealed(db, item.id, sealed)
    db.commit()


def add(db: Session, number: str, sealed: int, opened: int, user_id=None) -> MfgInventoryItem:
    """Put a color on file with its shelf count. A color already on file has its shelf count set instead."""
    name, swatch = palette()[number]
    code = f"THR-MAD-{number}"
    item = db.query(MfgInventoryItem).filter(MfgInventoryItem.code == code).first()
    if item is None:
        variant = lib.record_thread(db, {
            "manufacturer_code": "MADEIRA", "manufacturer_name": "Madeira", "line": LINE, "thread_use": "embroidery",
            "color_number": number, "color_name": name, "size_system": "wt", "size_label": "40",
        })
        color = db.get(MfgThreadColor, variant.color_id)
        color.swatch_hex = color.swatch_hex or swatch
        variant.composition = variant.composition or "Polyester"
        variant.spool_quantity = variant.spool_quantity or 5000
        variant.spool_unit_id = variant.spool_unit_id or db.execute(text("SELECT id FROM mfg_units WHERE code = 'm'")).scalar()
        item = inv.create_item(db, {
            "code": code, "name": f"Madeira {LINE} {number} {color.color_name}", "item_class": "embroidery_thread",
            "stock_unit": "ea", "thread_variant_id": variant.id, "notes": f"Counted in cones ({CONE})",
        })
    elif not item.active:
        item.active = True
        db.commit()
    set_shelf(db, item.id, sealed, opened, user_id)
    return item


def set_needle(db: Session, needle: int, item_id, cones: int = DEFAULT_CONES, user_name: str | None = None, user_id=None) -> None:
    """Thread a needle, or clear it when item_id is empty.

    A different color moves cones from its shelf (open ones first, then sealed) onto the needle. The color coming off
    goes back to the shelf as open cones. The same color with another number of cones corrects the count.
    """
    if not 1 <= needle <= NEEDLES:
        raise ValueError(f"The {MACHINE} has needles 1 to {NEEDLES}")
    if not 0 <= cones <= 99:
        raise ValueError("Cones must be 0 to 99")
    old = db.execute(text("SELECT item_id, cones FROM mfg_needle_threads WHERE machine = :m AND needle = :n FOR UPDATE"),
                     {"m": MACHINE, "n": needle}).first()
    if not item_id:
        db.execute(text("DELETE FROM mfg_needle_threads WHERE machine = :m AND needle = :n"), {"m": MACHINE, "n": needle})
        db.commit()
        return
    item = _item(db, item_id)
    db.refresh(item, with_for_update=True)
    row = _row(db, item)
    if old and old.item_id == item.id:
        _set_total(db, item, max(row["cones"] + cones - old.cones, 0), user_id)
    else:
        if cones > row["shelf"]:
            raise ValueError(f"Only {row['shelf']} cone{'' if row['shelf'] == 1 else 's'} of {row['number']} on the shelf. "
                             "Fix its count first or put fewer on")
        if cones > row["open"]:
            _set_sealed(db, item.id, row["sealed"] - (cones - row["open"]))
    db.execute(text("""INSERT INTO mfg_needle_threads (machine, needle, item_id, cones, updated_by) VALUES (:m, :n, :i, :c, :u)
        ON CONFLICT (machine, needle) DO UPDATE SET item_id = EXCLUDED.item_id, cones = EXCLUDED.cones,
            updated_by = EXCLUDED.updated_by, updated_at = now()"""),
               {"m": MACHINE, "n": needle, "i": item.id, "c": cones, "u": user_name})
    db.commit()


def remove(db: Session, item_id, user_id=None) -> None:
    """Take a color off the list. Its count goes to zero and its history stays in the ledger."""
    item = _item(db, item_id)
    db.execute(text("DELETE FROM mfg_needle_threads WHERE item_id = :i"), {"i": item.id})
    _set_total(db, item, 0, user_id)
    _set_sealed(db, item.id, 0)
    item.active = False
    db.commit()
