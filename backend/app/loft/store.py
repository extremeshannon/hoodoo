"""Loft Parts & Services items sold in the Hoodoo AK store (hoodooak.com), and install orders coming back to the loft.

One catalog (loft.catalog_items) feeds loft work orders, the HHIO price list and the store. An item with
"Sell in Hoodoo AK store" ticked becomes a Forge product (category Parachute Parts) with a store listing:
price = part price, plus an "Installation" choice (Part only / Installed by HHIO loft) when the item has a
service charge. Prices are edited in Loft > Parts & Services only; saving there re-syncs the store product.

A paid (or placed, when card payment is off) store order whose line picked "Installed by HHIO loft" becomes
a request in Loft > Website Inbox, ready to accept into a work order.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

CODE_PREFIX = "HHIO-"
CAT_CODE, CAT_NAME = "PARACHUTE-PARTS", "Parachute Parts"
OPT, OPT_NAME = "install", "Installation"
PART_ONLY, INSTALLED = ("part", "Part only"), ("install", "Installed by HHIO loft")
SECTION = "skydiving"


def _one(db: Session, sql: str, p: dict | None = None) -> dict | None:
    r = db.execute(text(sql), p or {}).mappings().first()
    return dict(r) if r else None


def _category(db: Session) -> uuid.UUID:
    row = _one(db, "SELECT id FROM public.mfg_product_categories WHERE code = :c", {"c": CAT_CODE})
    if row:
        return row["id"]
    parent = _one(db, "SELECT id FROM public.mfg_product_categories WHERE code = 'SKY'")
    return db.execute(text("""INSERT INTO public.mfg_product_categories (parent_id, code, name, description, sort_order)
                              VALUES (:p, :c, :n, 'Parachute parts sold by the HHIO loft (synced from Loft > Parts & Services)', 50)
                              RETURNING id"""), {"p": parent["id"] if parent else None, "c": CAT_CODE, "n": CAT_NAME}).scalar()


def product_code(item: dict) -> str:
    return (CODE_PREFIX + item["code"].upper().replace("_", "-"))[:60]


def _summary(item: dict) -> str:
    s = (item.get("summary") or "").strip()
    if s:
        return s
    bits = [item["name"]]
    if item.get("manufacturer"):
        bits.append(f"by {item['manufacturer']}")
    s = " ".join(bits) + ". Sold by Here's Hopin It Opens parachute loft in Wasilla, Alaska."
    if item.get("service_cents"):
        s += " Choose \"Installed by HHIO loft\" and our rigger installs it for you."
    return s


def sync_item(db: Session, item_id: int, user_id: Any = None) -> str | None:
    """Create / update / hide the store product for one catalog item. Returns the product code when it's in the store.
    Does not commit."""
    it = _one(db, "SELECT * FROM loft.catalog_items WHERE id = :i", {"i": item_id})
    if not it:
        return None
    pid = it.get("store_product_id")
    if pid and not _one(db, "SELECT id FROM public.mfg_products WHERE id = :p", {"p": pid}):
        pid = None
    want = bool(it["in_store"] and it["is_active"] and it["part_cents"] > 0)
    if not want:
        if pid:
            db.execute(text("UPDATE public.store_listings SET in_store = false, updated_at = now() WHERE product_id = :p"), {"p": pid})
        return None
    code = product_code(it)
    summary = _summary(it)
    if not pid:
        existing = _one(db, "SELECT id FROM public.mfg_products WHERE code = :c", {"c": code})
        if existing:
            pid = existing["id"]
        else:
            pid = db.execute(text("""INSERT INTO public.mfg_products (category_id, code, name, description, product_type, fulfillment_type,
                                         status, manufacturing_status, lifecycle_stage, notes, created_by)
                                     VALUES (:cat, :code, :name, :d, 'purchased', 'stocked', 'active', 'ready', 'production',
                                         'Sold by the HHIO parachute loft. Price and install charge are edited in Loft > Parts & Services.', :u)
                                     RETURNING id"""),
                             {"cat": _category(db), "code": code, "name": it["name"][:200], "d": summary, "u": user_id}).scalar()
        db.execute(text("UPDATE loft.catalog_items SET store_product_id = :p WHERE id = :i"), {"p": pid, "i": item_id})
    db.execute(text("UPDATE public.mfg_products SET name = :n, description = :d, status = 'active', updated_at = now() WHERE id = :p"),
               {"n": it["name"][:200], "d": summary, "p": pid})
    prices: dict = {}
    if it["service_cents"] > 0:
        oid = db.execute(text("""INSERT INTO public.mfg_product_options (product_id, code, name, sort_order) VALUES (:p, :c, :n, 0)
                                 ON CONFLICT (product_id, code) DO UPDATE SET name = EXCLUDED.name RETURNING id"""),
                         {"p": pid, "c": OPT, "n": OPT_NAME}).scalar()
        for n, (vc, vl) in enumerate((PART_ONLY, INSTALLED)):
            db.execute(text("""INSERT INTO public.mfg_product_option_values (option_id, code, label, sort_order) VALUES (:o, :c, :l, :s)
                               ON CONFLICT (option_id, code) DO UPDATE SET label = EXCLUDED.label, sort_order = EXCLUDED.sort_order"""),
                       {"o": oid, "c": vc, "l": vl, "s": n})
        prices = {OPT: {PART_ONLY[0]: 0, INSTALLED[0]: round(it["service_cents"] / 100, 2)}}
    else:
        db.execute(text("DELETE FROM public.mfg_product_options WHERE product_id = :p AND code = :c"), {"p": pid, "c": OPT})
    db.execute(text("""INSERT INTO public.store_listings (product_id, in_store, price, summary, section, option_prices, addons, sort_order, updated_by)
                       VALUES (:p, true, :price, :s, :sec, CAST(:op AS jsonb), '[]'::jsonb, 200, :u)
                       ON CONFLICT (product_id) DO UPDATE SET in_store = true, price = EXCLUDED.price, summary = EXCLUDED.summary,
                           section = EXCLUDED.section, option_prices = EXCLUDED.option_prices, updated_by = EXCLUDED.updated_by, updated_at = now()"""),
               {"p": pid, "price": round(it["part_cents"] / 100, 2), "s": summary, "sec": SECTION, "op": json.dumps(prices), "u": user_id})
    return code


def install_requests(db: Session, order, user) -> int:
    """For each line of a placed / paid store order that picked "Installed by HHIO loft", add a request to the
    Loft Website Inbox (once per order line). Commits. Returns how many were added."""
    try:
        if not db.execute(text("SELECT to_regclass('loft.service_requests')")).scalar():
            return 0
        from app.store_emails import order_number

        num = order_number(order.id)
        added = 0
        for ln in order.lines:
            cfg = ln.configuration or {}
            if (cfg.get("option_selections") or {}).get(OPT) != INSTALLED[0]:
                continue
            if not (ln.product_slug_snapshot or "").startswith(CODE_PREFIX):
                continue
            prof = _one(db, "SELECT phone FROM public.customer_profiles WHERE user_id = :u", {"u": str(user.id)}) or {}
            paid = "paid online" if order.payment_status == "paid" else "not paid online yet"
            msg = (f"Hoodoo AK store order {num} ({paid}): {ln.quantity} x {ln.label_snapshot or ln.product_name_snapshot}, "
                   f"${ln.line_total:.2f}. The customer bought this part with installation by the loft. "
                   f"Bring in or ship the gear, then do the install on a work order (the part and install are already paid "
                   f"through the store when it says paid online).")
            if order.customer_note:
                msg += "\n\nOrder note: " + order.customer_note
            r = db.execute(text("""INSERT INTO loft.service_requests (portal_user_id, name, email, phone, gear, services, message,
                                       store_order_id, store_line_id)
                                   VALUES (:u, :n, :e, :p, :g, '', :m, :o, :l)
                                   ON CONFLICT (store_line_id) WHERE store_line_id IS NOT NULL DO NOTHING RETURNING id"""),
                           {"u": str(user.id), "n": (user.full_name or user.username or user.email)[:160], "e": (user.email or "")[:320],
                            "p": (prof.get("phone") or "")[:40] or None, "g": f"Install: {ln.product_name_snapshot}"[:2000], "m": msg[:4000],
                            "o": str(order.id), "l": ln.id}).first()
            added += 1 if r else 0
        db.commit()
        if added:
            try:
                from app.hhio import emails as em
                em.alert("alert_store", f"Store order {num}: part install request", [("Customer", user.full_name or user.email or ""),
                                ("Email", user.email or ""), ("Request", msg)], reply_to=user.email,
                                link="https://forge.hoodooak.com/loft/website")
            except Exception:  # noqa: BLE001
                pass
        return added
    except Exception:  # noqa: BLE001  never break checkout over the loft inbox
        db.rollback()
        import logging
        logging.getLogger(__name__).exception("loft install request for store order failed")
        return 0
