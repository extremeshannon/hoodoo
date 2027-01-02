"""Live data for the public storefront pages (www.hoodooak.com).

The storefront pages read ``window.HAK`` (catalog + shipping) and ``window.HAK_MFG`` (decoration pricing,
garment blanks and shop equipment). These used to be static snapshots; they are now built from the
database and the repo data files on every request, so prices, options and equipment are always current.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.decoration import load_pricing
from app.shipping import load_shipping_config

SECTIONS = {
    # section -> (listing scope used by the pages, display name, listing page, fallback image)
    "apparel": ("apparel", "Custom Apparel", "category.html", "p-tee.jpg"),
    "snowmachine": ("upc", "Snowmachine", "paw-covers.html", "p-upc.jpg"),
    "skydiving": ("jumpsuits", "Skydiving", "skydiving.html", "p-suit.jpg"),
    "other": ("other", "Gear", "shop.html", "p-tee.jpg"),
}
PAGE_SLOTS = {"studio-jersey": "Jersey design studio", "paw-covers": "Paw Covers page", "skydiving-suit": "Skydiving suit page"}
SLOT_HREF = {"paw-covers": "paw-covers.html", "skydiving-suit": "skydiving-suit.html"}


def _money(v: Any) -> float:
    return float(v or 0)


def listing_rows(db: Session, *, only_in_store: bool = True):
    """(listing, product) pairs, store order. Only listed products with a price ever reach the store."""
    from app.mfg.models import MfgProduct
    from app.storefront_models import StoreListing

    q = select(StoreListing, MfgProduct).join(MfgProduct, MfgProduct.id == StoreListing.product_id)
    if only_in_store:
        q = q.where(StoreListing.in_store.is_(True), StoreListing.price.is_not(None), MfgProduct.status != "archived")
    return db.execute(q.order_by(StoreListing.sort_order, MfgProduct.name)).all()


def product_groups(product, listing) -> list[dict[str, Any]]:
    prices = listing.option_prices or {}
    groups = []
    for opt in sorted(product.options, key=lambda o: (o.sort_order, o.name)):
        vals = sorted(opt.values, key=lambda v: (v.sort_order, v.label))
        if not vals:
            continue
        adj = prices.get(opt.code) or {}
        groups.append({
            "id": opt.code, "label": opt.name, "required": True,
            "choices": [{"id": v.code, "label": v.label, "priceAdjust": _money(adj.get(v.code))} for v in vals],
        })
    return groups


def public_images(db: Session, product_id) -> list[str]:
    from app.forge.north_live import product_gallery

    out = []
    for url in product_gallery(db, product_id):
        vid = url.rstrip("/").split("/")[-2]
        out.append(f"/api/store/media/{vid}")
    return out


def catalog_entry(listing, product, images: list[str]) -> dict[str, Any]:
    """One product as the store pages read it. Also used by the staff preview (app/storefront_preview.py)."""
    scope, cname, chref, fallback = SECTIONS.get(listing.section, SECTIONS["other"])
    imgs = images or ["img/store/" + fallback]
    summary = (listing.summary or product.description or "").strip()
    short = summary.split(". ")[0].rstrip(".") + "." if summary else ""
    slot = listing.page_slot or None
    return {
        "id": product.code, "name": product.name, "sku": product.code, "summary": summary,
        "cat": scope, "catName": cname, "catHref": chref,
        "type": product.category.name if product.category else cname, "short": short,
        "keywords": " ".join(filter(None, [product.category.name if product.category else "", cname, product.code])).lower(),
        "base": _money(listing.price), "mto": product.fulfillment_type in ("made_to_order", "configured", "quote_required"),
        "measurements": bool(listing.requires_measurements),
        "groups": product_groups(product, listing),
        "addons": [{"id": a["code"], "label": a["label"], "price": _money(a.get("price"))} for a in (listing.addons or [])],
        "img": imgs[0], "imgs": imgs, "slot": slot,
        "href": SLOT_HREF.get(slot or "", "product.html?id=" + product.code),
        "customize": "design-studio.html" if slot == "studio-jersey" else None,
    }


def storefront_catalog(db: Session) -> dict[str, Any]:
    products = [catalog_entry(listing, product, public_images(db, product.id)) for listing, product in listing_rows(db)]
    from app.storefront_guide import mark_quotes

    mark_quotes(db, products)
    shipping = {k: v for k, v in load_shipping_config().items() if k in ("pickup", "checkout", "zones")}
    from app.mailer import mail_enabled

    from app.storefront_mode import cached as store_mode

    return {"products": products, "shipping": shipping, "live": True, "mail": mail_enabled(),
            "maintenance": bool(store_mode().get("maintenance")), "source": "Forge products marked In store"}


class StorePricingError(ValueError):
    pass


def price_store_line(db: Session, code: str, configuration: dict[str, Any]):
    """Price one order line for a Forge product listed in the store. Returns (listing, product, unit, label)."""
    from decimal import Decimal

    from app.mfg.models import MfgProduct
    from app.storefront_models import StoreListing

    row = db.execute(
        select(StoreListing, MfgProduct).join(MfgProduct, MfgProduct.id == StoreListing.product_id).where(MfgProduct.code == code)
    ).first()
    if row is None or not row[0].in_store or row[0].price is None:
        raise StorePricingError(f"{code} isn't available in the store")
    listing, product = row
    cfg = configuration or {}
    sel: dict[str, str] = dict(cfg.get("option_selections") or {})
    unit = Decimal(listing.price)
    parts = [product.name]
    for g in product_groups(product, listing):
        pick = sel.get(g["id"])
        choice = next((c for c in g["choices"] if c["id"] == pick), None)
        if choice is None:
            raise StorePricingError(f"Choose {g['label'].lower()} for {product.name}")
        unit += Decimal(str(choice["priceAdjust"]))
        parts.append(f"{g['label']}: {choice['label']}")
    from app.storefront_guide import quote_only

    if quote_only(db, code, sel):
        raise StorePricingError(f"{product.name} with those options needs a quote first. Call 907.202.5634 or send a quote request")
    addons = {a["code"]: a for a in (listing.addons or [])}
    for aid in cfg.get("addon_ids") or []:
        a = addons.get(aid)
        if a is None:
            raise StorePricingError(f"Unknown option for {product.name}")
        unit += Decimal(str(a.get("price") or 0))
        parts.append("+ " + a["label"])
    return listing, product, unit.quantize(Decimal("0.01")), " · ".join(parts)


def _repo_root() -> Path:
    from app.shipping import _repo_root as shipping_root

    return shipping_root()


def _data_json(rel: str) -> dict[str, Any]:
    path = _repo_root() / "data" / rel
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


PUBLIC_EQUIPMENT_EXCLUDED = {"retired", "disposed", "sold"}


def public_equipment(db: Session) -> list[dict[str, str]]:
    """Name, make, model and category only. Codes, serials, cost, status and maintenance stay internal."""
    from app.mfg.equipment_models import MfgEquipment

    rows = db.scalars(select(MfgEquipment).order_by(MfgEquipment.category, MfgEquipment.name)).all()
    return [
        {"name": e.name, "make": e.manufacturer or "", "model": e.model or "", "category": e.category}
        for e in rows
        if (e.status or "").lower() not in PUBLIC_EQUIPMENT_EXCLUDED
    ]


def storefront_mfg(db: Session) -> dict[str, Any]:
    pricing = load_pricing()
    screen = _data_json("screenprint/garments.json")
    emb = _data_json("embroidery/garments.json")
    return {
        "pricing": pricing,
        "screen": {k: screen.get(k) for k in ("categories", "locations", "garments", "disclaimer") if k in screen},
        "emb": {k: emb.get(k) for k in ("categories", "locations", "garments", "disclaimer", "stitchesPerSqIn") if k in emb},
        "equipment": public_equipment(db),
        "jumpsuit": pricing.get("jumpsuit") or {"patterns": [], "addons": []},
        "live": True,
    }


def as_script(var: str, data: dict[str, Any]) -> str:
    body = json.dumps(data, separators=(",", ":"), default=str).replace("</", "<\\/")
    return f"/* Live data from the Hoodoo AK system. */\nwindow.{var} = {body};\n"


def listing_form(db: Session, product) -> dict[str, Any]:
    """Context for the Store listing panel on the Forge product page."""
    from app.storefront_models import StoreListing

    listing = db.get(StoreListing, product.id)
    prices = (listing.option_prices if listing else {}) or {}
    options = []
    for opt in sorted(product.options, key=lambda o: (o.sort_order, o.name)):
        vals = sorted(opt.values, key=lambda v: (v.sort_order, v.label))
        options.append({"code": opt.code, "name": opt.name,
                        "vals": [{"code": v.code, "label": v.label, "adj": (prices.get(opt.code) or {}).get(v.code, "")} for v in vals]})
    addons = (listing.addons if listing else []) or []
    return {
        "in_store": bool(listing and listing.in_store), "price": f"{listing.price:.2f}" if listing and listing.price is not None else "",
        "summary": (listing.summary if listing else "") or "", "section": listing.section if listing else "apparel",
        "requires_measurements": bool(listing and listing.requires_measurements), "sort_order": listing.sort_order if listing else 100,
        "page_slot": (listing.page_slot if listing else "") or "",
        "options": options, "addons_text": "\n".join(f"{a['code']} | {a['label']} | {a.get('price', 0)}" for a in addons),
        "images": len(public_images(db, product.id)) if listing and listing.in_store else None,
        "sections": [(k, v[1]) for k, v in SECTIONS.items()], "slots": list(PAGE_SLOTS.items()),
        "url": f"/product.html?id={product.code}",
    }


def save_listing(db: Session, product, form: dict[str, Any], user_id) -> str:
    """Validate and save the Store listing form. Returns a one-line result. Raises StorePricingError."""
    import re
    from decimal import Decimal, InvalidOperation

    from app.storefront_models import StoreListing

    def money(raw: str, what: str, allow_negative: bool = False) -> Decimal | None:
        raw = (raw or "").strip().replace("$", "").replace(",", "")
        if not raw:
            return None
        try:
            val = Decimal(raw).quantize(Decimal("0.01"))
        except InvalidOperation as e:
            raise StorePricingError(f"{what} must be a number") from e
        if val < 0 and not allow_negative:
            raise StorePricingError(f"{what} can't be negative")
        return val

    price = money(form.get("price", ""), "Price")
    in_store = form.get("in_store") in ("on", "true", "1", True)
    if in_store and (price is None or price <= 0):
        raise StorePricingError("Set a price before putting the product in the store")
    section = form.get("section") or "apparel"
    if section not in SECTIONS:
        raise StorePricingError("Unknown store section")
    slot = (form.get("page_slot") or "").strip() or None
    if slot and slot not in PAGE_SLOTS:
        raise StorePricingError("Unknown store page")
    option_prices: dict[str, dict[str, str]] = {}
    for opt in product.options:
        for v in opt.values:
            adj = money(form.get(f"opt__{opt.code}__{v.code}", ""), f"{opt.name} {v.label}", allow_negative=True)
            if adj:
                option_prices.setdefault(opt.code, {})[v.code] = str(adj)
    addons = []
    for n, line in enumerate((form.get("addons") or "").splitlines(), 1):
        if not line.strip():
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) != 3 or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", parts[0]) or not parts[1]:
            raise StorePricingError(f"Add-on line {n}: use code | label | price (code in lowercase letters, numbers and dashes)")
        addons.append({"code": parts[0], "label": parts[1][:80], "price": str(money(parts[2], f"Add-on {parts[0]} price") or Decimal("0.00"))})
    try:
        sort_order = int(form.get("sort_order") or 100)
    except ValueError as e:
        raise StorePricingError("Sort order must be a whole number") from e
    if slot:
        for other in db.scalars(select(StoreListing).where(StoreListing.page_slot == slot, StoreListing.product_id != product.id)).all():
            other.page_slot = None
    row = db.get(StoreListing, product.id) or StoreListing(product_id=product.id)
    row.in_store, row.price, row.section, row.page_slot = in_store, price, section, slot
    row.summary = (form.get("summary") or "").strip() or None
    row.requires_measurements = form.get("requires_measurements") in ("on", "true", "1", True)
    row.option_prices, row.addons, row.sort_order, row.updated_by = option_prices, addons, sort_order, user_id
    db.add(row)
    db.commit()
    return f"{product.code} {'is in the store' if in_store else 'saved (not in the store)'}"
