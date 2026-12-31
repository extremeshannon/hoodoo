"""Embroidery thread colors: what is on hand and which color is on each needle of the ZSK.

Counts live in the shop's normal inventory ledger (item class embroidery_thread), so Inventory, Purchasing and
this page always agree. Only the needle map (mfg_needle_threads) belongs to this module.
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
_ENTRY = re.compile(r"^#?(\d{4})(?:\s*(?:[x×*:=,-]|\s)\s*(\d{1,3}))?$", re.I)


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
               ARRAY(SELECT n.needle FROM mfg_needle_threads n WHERE n.item_id = i.id AND n.machine = :mc ORDER BY n.needle) AS needles
        FROM mfg_inventory_items i
        JOIN mfg_thread_variants v ON v.id = i.thread_variant_id
        JOIN mfg_thread_colors c ON c.id = v.color_id
        JOIN mfg_thread_lines l ON l.id = c.line_id
        JOIN mfg_thread_manufacturers m ON m.id = l.manufacturer_id
        WHERE i.active AND i.item_class = 'embroidery_thread'
        ORDER BY c.manufacturer_color_number"""), {"mc": MACHINE}).mappings().all()
    return [dict(r) for r in rows]


def overview(db: Session) -> dict:
    rows = threads(db)
    on = {n: r for r in rows for n in r["needles"]}
    return {
        "machine": MACHINE, "line": f"Madeira {LINE}", "cone": CONE, "default_cones": DEFAULT_CONES,
        "needles": [{"needle": n, "thread": on.get(n)} for n in range(1, NEEDLES + 1)],
        "threads": rows,
        "off_machine": [r for r in rows if not r["needles"]],
        "total_cones": sum(r["cones"] for r in rows),
    }


def parse_list(raw: str) -> list[tuple[str, int]]:
    """One color per line (or comma separated): 1801, or 1801 x2 for a count other than four."""
    out: dict[str, int] = {}
    for part in re.split(r"[\n;]+|,\s*(?=#?\d{4}\b)", raw or ""):
        part = part.strip().rstrip(",")
        if not part:
            continue
        m = _ENTRY.match(part)
        if not m:
            raise ValueError(f"Can't read “{part[:40]}”. Use one color number per line, like 1801 or 1801 x2")
        out[m[1]] = DEFAULT_CONES if m[2] is None else int(m[2])
    if not out:
        raise ValueError("Type at least one color number")
    unknown = [n for n in out if n not in palette()]
    if unknown:
        raise ValueError(f"Not on the Madeira {LINE} chart: {', '.join(unknown)}. Nothing was added")
    return list(out.items())


def _item(db: Session, item_id) -> MfgInventoryItem:
    try:
        row = db.get(MfgInventoryItem, uuid.UUID(str(item_id)))
    except ValueError:
        row = None
    if row is None or row.item_class != "embroidery_thread" or not row.active:
        raise ValueError("That thread color isn't on file")
    return row


def set_count(db: Session, item_id, cones: int, user_id=None) -> int:
    """Correct the cones on hand to a counted number. Returns the change."""
    if not 0 <= cones <= 999:
        raise ValueError("Cones must be 0 to 999")
    item = _item(db, item_id)
    db.refresh(item, with_for_update=True)
    now = int(float(inv.balances(db, item.id)["on_hand"]))
    if cones != now:
        inv.post_transaction(db, {
            "item_id": item.id, "txn_type": "cycle_count_correction", "quantity": str(cones - now), "unit": "ea",
            "reason": "Thread count", "source_type": "embroidery", "idempotency_key": f"thread-count:{uuid.uuid4()}",
        }, user_id)
    db.commit()
    return cones - now


def add(db: Session, number: str, cones: int, user_id=None) -> MfgInventoryItem:
    """Put a color on file with its count. A color already on file has its count set instead."""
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
    set_count(db, item.id, cones, user_id)
    return item


def set_needle(db: Session, needle: int, item_id, user_name: str | None = None) -> None:
    """Thread a needle with a color, or clear it when item_id is empty."""
    if not 1 <= needle <= NEEDLES:
        raise ValueError(f"The {MACHINE} has needles 1 to {NEEDLES}")
    if not item_id:
        db.execute(text("DELETE FROM mfg_needle_threads WHERE machine = :m AND needle = :n"), {"m": MACHINE, "n": needle})
    else:
        db.execute(text("""INSERT INTO mfg_needle_threads (machine, needle, item_id, updated_by) VALUES (:m, :n, :i, :u)
            ON CONFLICT (machine, needle) DO UPDATE SET item_id = EXCLUDED.item_id, updated_by = EXCLUDED.updated_by, updated_at = now()"""),
                   {"m": MACHINE, "n": needle, "i": _item(db, item_id).id, "u": user_name})
    db.commit()


def remove(db: Session, item_id, user_id=None) -> None:
    """Take a color off the list. Its count goes to zero and its history stays in the ledger."""
    item = _item(db, item_id)
    db.execute(text("DELETE FROM mfg_needle_threads WHERE item_id = :i"), {"i": item.id})
    set_count(db, item.id, 0, user_id)
    item.active = False
    db.commit()
