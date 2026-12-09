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

from app.catalog_json import build_catalog_dict
from app.decoration import load_pricing
from app.shipping import load_shipping_config

# Storefront presentation for known products. Prices, options and add-ons always come from the database;
# this only adds the product type, short line, search words, images and the page a product opens.
PRODUCT_META: dict[str, dict[str, Any]] = {
    "tee-premium": dict(type="Tees", short="Midweight ringspun cotton tee, ready for screen print or embroidery.", img="p-tee.jpg", kw="shirt t-shirt cotton"),
    "tee-heavy": dict(type="Tees", short="Heavyweight box tee with a structured collar and dense knit.", img="p-tee.jpg", kw="shirt t-shirt heavyweight"),
    "tee-performance": dict(type="Tees", short="Tri-blend with stretch and moisture movement, sublimation-friendly.", img="p-tee.jpg", kw="shirt t-shirt performance technical"),
    "jersey-pro-sub": dict(type="Jerseys", short="Full-color sublimated jersey. No crack, no peel.", img="p-jersey-pro.jpg",
                           imgs=["p-jersey-pro.jpg", "p-jersey-back.jpg", "p-jersey-fabric.jpg", "p-jersey-collar.jpg"], kw="jersey team sublimated custom", customize="studio.html#colors"),
    "jersey-mesh": dict(type="Jerseys", short="Traditional mesh body with screen print or sewn tackle twill.", img="p-jersey-mesh.jpg", kw="jersey team mesh twill"),
    "hood-pullover": dict(type="Hoodies", short="Fleece-lined pullover, ready for embroidery or screen print.", img="p-hoodie.jpg", kw="hoodie sweatshirt fleece"),
    "beanie-watch": dict(type="Headwear", short="Acrylic watch cap, patch- and embroidery-friendly.", img="p-beanie.jpg", kw="hat beanie cap headwear"),
    "upc-custom": dict(type="Paw Covers", short="Insulated snowmachine handlebar gauntlets.", img="p-upc.jpg",
                       imgs=["p-upc.jpg", "p-upc-fabric.jpg", "p-upc-insul.jpg", "p-upc-strap.jpg", "p-upc-layers.jpg"],
                       kw="paw cover covers ultimate snowmachine handlebar gauntlet mitt snowmobile", customize="/suit.html", href="paw-covers.html"),
    "suit-freefly-jacket": dict(type="Jackets", short="Head-down / sit-fly jacket, built to order.", img="p-suit-fly.jpg", imgs=["p-suit-fly.jpg", "p-suit-seam.jpg", "p-suit-zip.jpg"], kw="skydiving freefly jacket suit", customize="/suit.html"),
    "suit-jumpsuit": dict(type="Jumpsuits", short="Full custom skydiving jumpsuit, built to order.", img="p-suit.jpg",
                          imgs=["p-suit.jpg", "p-suit-fly.jpg", "p-suit-seam.jpg", "p-suit-vent.jpg", "p-suit-zip.jpg"], kw="skydiving jumpsuit suit freefly", customize="/suit.html", href="skydiving-suit.html"),
    "suit-pants": dict(type="Pants", short="Jumpsuit pants with optional booties and Cordura knees.", img="p-suit.jpg", imgs=["p-suit.jpg", "p-suit-seam.jpg"], kw="skydiving pants booties", customize="/suit.html"),
    "suit-camera-jacket": dict(type="Jackets", short="Camera-flyer jacket with extra Cordura and trim.", img="p-suit-fly.jpg", imgs=["p-suit-fly.jpg", "p-suit-zip.jpg"], kw="skydiving camera jacket wings", customize="/suit.html"),
}
CATEGORY_META = {"apparel": ("Custom Apparel", "category.html"), "upc": ("Snowmachine", "paw-covers.html"), "jumpsuits": ("Skydiving", "skydiving.html")}
CATEGORY_IMAGE = {"apparel": "p-tee.jpg", "upc": "p-upc.jpg", "jumpsuits": "p-suit.jpg"}
_LABEL_TRIM = re.compile(r"\s*\(CLO later\)", re.I)


def _summary(text: str) -> str:
    return (text or "").split(" — configure")[0].split(" Male and female")[0].split(" One unisex")[0].strip()


def storefront_catalog(db: Session) -> dict[str, Any]:
    cat = build_catalog_dict(db)
    products: list[dict[str, Any]] = []
    for c in cat.get("categories", []):
        cid = c.get("id") or ""
        cname, chref = CATEGORY_META.get(cid, (c.get("name") or cid.title(), "shop.html"))
        for p in c.get("products", []):
            m = PRODUCT_META.get(p["id"], {})
            img = m.get("img") or CATEGORY_IMAGE.get(cid, "p-tee.jpg")
            summary = _summary(p.get("summary") or "")
            products.append({
                "id": p["id"], "name": p["name"], "sku": p.get("sku") or "", "summary": summary,
                "cat": cid, "catName": cname, "catHref": chref,
                "type": m.get("type") or cname, "short": m.get("short") or summary, "keywords": m.get("kw", ""),
                "base": p.get("basePrice") or 0, "mto": bool(p.get("madeToOrder")),
                "groups": [{
                    "id": g["id"], "label": _LABEL_TRIM.sub("", g.get("label") or ""), "required": bool(g.get("required")),
                    "choices": [{"id": ch["id"], "label": _LABEL_TRIM.sub("", ch.get("label") or ""), "priceAdjust": ch.get("priceAdjust", 0)}
                                for ch in g.get("choices", [])],
                } for g in p.get("optionGroups", [])],
                "addons": [{"id": a["id"], "label": a["label"], "price": a["price"]} for a in p.get("addons", [])],
                "img": "img/store/" + img, "imgs": ["img/store/" + i for i in m.get("imgs", [img])],
                "href": m.get("href", "product.html?id=" + p["id"]), "customize": m.get("customize"),
            })
    shipping = {k: v for k, v in load_shipping_config().items() if k in ("pickup", "checkout", "zones")}
    return {"products": products, "shipping": shipping, "live": True,
            "source": "Live catalog and shipping settings"}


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
