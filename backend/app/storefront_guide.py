"""The guided shop: cover type > series > model > product page with base price, colors, options and a 3D preview.

Customers pick one step at a time and see very few products. The steps are content (``store_settings`` key ``shop_guide``,
edited in Forge > Products > Shop Guide; the starting copy is ``storefront_guide_default``). Prices, options and what is for
sale always come from the Forge product and its store listing, never from here.

Customers only see paths that end at something they can buy. Signed-in staff see every path, with what is missing.
"""

from __future__ import annotations

import copy
import os
import re
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import oauth2_scheme, user_from_bearer_or_session
from app.storefront import _repo_root, as_script, product_groups, public_images
from app.storefront_guide_default import DEFAULT, STAGE_TEXT
from app.storefront_models import StoreListing, StoreSetting

KEY = "shop_guide"
PAGE = "/shop-guide.html"
INHERIT = ("scene", "colors", "options", "notes", "accessories", "quote_if", "measure")
PRICED_EXTRAS = {"VG": {"YES"}}  # extras that cost more: quote only until Forge has a price for them, so they never look free
INTERNAL_OPTIONS = {"SET"}  # build-direction sets on concept products, not a customer choice
NO_STORE = {"Cache-Control": "no-store"}

STAGES = {"testing": "Pattern in testing", "measure": "No pattern yet"}

router = APIRouter(tags=["storefront-guide"])


# ---------------------------------------------------------------- content

def load(db: Session) -> dict[str, Any]:
    row = db.get(StoreSetting, KEY)
    data = (row.value or {}).get("guide") if row else None
    return copy.deepcopy(data or DEFAULT)


def save(db: Session, guide: dict[str, Any], user_id) -> None:
    """Keeps the copy it replaces, so the last change can be undone."""
    row = db.get(StoreSetting, KEY) or StoreSetting(key=KEY)
    row.value = {"guide": guide, "previous": load(db)}
    row.updated_by = user_id
    db.add(row)
    db.commit()


def undo(db: Session, user_id) -> bool:
    row = db.get(StoreSetting, KEY)
    prev = (row.value or {}).get("previous") if row else None
    if not prev:
        return False
    row.value = {"guide": prev, "previous": row.value["guide"]}
    row.updated_by = user_id
    db.commit()
    return True


def full_path(guide: dict[str, Any], path: str) -> str:
    """Addresses from before the landing pages (wing-covers/...) still work: look for the first step under each landing page."""
    first = (path or "").split("/")[0]
    if first and not any(n["slug"] == first for n in guide["lines"]):
        for n in guide["lines"]:
            if n.get("landing") and any(k["slug"] == first for k in n.get("children") or []):
                return f"{n['slug']}/{path}"
    return path or ""


def find(guide: dict[str, Any], path: str) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """(the list holding the node, the node). An empty path is the top level."""
    level, node = guide["lines"], None
    parts = [p for p in full_path(guide, path).split("/") if p]
    for i, slug in enumerate(parts):
        node = next((n for n in level if n["slug"] == slug), None)
        if node is None:
            return level, None
        if i < len(parts) - 1:
            level = node.get("children") or []
    return level, node


def leaf_items(node: dict[str, Any]) -> list[dict[str, Any]]:
    """Every Forge product a path can end at: one, or one per style."""
    if node.get("styles"):
        return [{"pick": i.get("pick") or {}, "product": i.get("product"), "preset": i.get("preset") or {}} for i in node["styles"]["items"]]
    return [{"pick": {}, "product": node.get("product"), "preset": node.get("preset") or {}}]


def is_leaf(node: dict[str, Any]) -> bool:
    return not node.get("children") and bool(node.get("product") or node.get("styles") or node.get("stage"))


def stage_text(guide: dict[str, Any], stage: str, noun: str) -> str:
    """The message on a page that can't sell yet. {item} is the product in lower case, one of them ("wing cover")."""
    item = (noun or "pattern").lower()
    item = item[:-1] if item.endswith("s") and not item.endswith("ss") else item
    return ((guide.get("stage_text") or {}).get(stage) or STAGE_TEXT[stage]).replace("{item}", item)


def codes(guide: dict[str, Any]) -> set[str]:
    out: set[str] = set()

    def walk(nodes):
        for n in nodes:
            out.update(n.get("accessories") or [])
            if is_leaf(n):
                out.update(i["product"] for i in leaf_items(n) if i["product"])
            walk(n.get("children") or [])

    walk(guide["lines"])
    return out


# ---------------------------------------------------------------- Forge data

def _products(db: Session, wanted: set[str]) -> dict[str, tuple[Any, StoreListing | None]]:
    from app.mfg.models import MfgProduct

    rows = db.execute(
        select(MfgProduct, StoreListing).outerjoin(StoreListing, StoreListing.product_id == MfgProduct.id).where(MfgProduct.code.in_(wanted))
    ).all()
    return {p.code: (p, listing) for p, listing in rows}


def _for_sale(product, listing) -> bool:
    return bool(listing and listing.in_store and listing.price is not None and product.status != "archived")


def resolve(item: dict[str, Any], products: dict[str, Any]) -> dict[str, Any]:
    """Price, options and status of one Forge product as it is reached by this path."""
    code = item["product"]
    row = products.get(code)
    out: dict[str, Any] = {"pick": item["pick"], "product": code, "sel": {}, "base": None, "groups": [], "addons": [], "sale": False, "missing": []}
    if row is None:
        out["missing"].append(f"There is no product {code} in Forge." if code else "No Forge product picked.")
        return out
    product, listing = row
    out["name"] = product.name
    out["summary"] = ((listing.summary if listing else None) or "").strip()
    blank = StoreListing(option_prices={}, addons=[])
    groups = [g for g in product_groups(product, listing or blank) if g["id"] not in INTERNAL_OPTIONS]
    for g in groups:
        for c in g["choices"]:
            if c["id"] in PRICED_EXTRAS.get(g["id"], ()) and not c["priceAdjust"]:
                c["quote"] = True
    base = float(listing.price) if listing and listing.price is not None else None
    for option, value in item["preset"].items():
        g = next((g for g in groups if g["id"].lower() == option.lower()), None)
        choice = next((c for c in g["choices"] if c["id"].lower() == value.lower()), None) if g else None
        if choice is None:
            out["missing"].append(f"{code} needs an option {option} with the choice {value}, so orders say which one.")
            continue
        groups.remove(g)
        out["sel"][g["id"]] = choice["id"]
        if base is not None:
            base += choice["priceAdjust"]
    out["groups"] = groups
    out["base"] = base
    out["addons"] = [{"id": a["code"], "label": a["label"], "price": float(a.get("price") or 0)} for a in ((listing.addons if listing else None) or [])]
    if base is None:
        out["missing"].insert(0, "No price yet.")
    if not (listing and listing.in_store):
        out["missing"].append("Not turned on in the store.")
    if any(o.code in INTERNAL_OPTIONS for o in product.options):
        out["missing"].append(f"{code} still has the internal option SET. Orders can't go through until it is taken off.")
    out["sale"] = _for_sale(product, listing) and not out["missing"]
    return out


def build(db: Session, staff: bool) -> dict[str, Any]:
    """The tree the store page reads. Customers get only paths that end at something for sale, and every landing page."""
    guide = load(db)
    products = _products(db, codes(guide))

    def accessory(code: str) -> dict[str, Any] | None:
        row = products.get(code)
        if row is None:
            return None
        product, listing = row
        # Accessories with choices of their own are bought on their own page.
        sale = _for_sale(product, listing) and not product_groups(product, listing)
        return {"product": code, "name": product.name, "price": float(listing.price) if listing and listing.price is not None else None, "sale": sale} if sale or staff else None

    def walk(nodes, inherited, path):
        out = []
        for n in nodes:
            if n.get("hidden") and not staff:
                continue
            ctx = inherited | {k: n[k] for k in INHERIT if k in n}
            if n.get("noun"):
                ctx["noun"] = n["title"]
            here = f"{path}/{n['slug']}".strip("/")
            node = {"slug": n["slug"], "path": here, "title": n["title"], "blurb": n.get("blurb") or "", "prompt": n.get("prompt") or "", "hint": n.get("hint") or "", "img": n.get("img") or ""}
            if staff and n.get("hidden"):
                node["hidden"] = True
            if n.get("link"):
                out.append({k: v for k, v in node.items() if v} | {"link": n["link"], "sale": True})
                continue
            if n.get("landing"):
                node |= {"landing": True, "intro": n.get("intro") or ""}
            if is_leaf(n):
                items = [resolve(i, products) for i in leaf_items(n)]
                stage = n.get("stage") if n.get("stage") in STAGES else None
                if stage:
                    node["stage"] = stage
                    for i in items:
                        i["sale"] = False
                if stage and not staff:
                    items = []
                elif not staff:
                    items = [i for i in items if i["sale"]]
                    if not items:
                        continue
                    for i in items:
                        i.pop("missing")
                node["leaf"] = {
                    "items": items, "dims": (n.get("styles") or {}).get("dims") or [], "scene": ctx.get("scene"), "noun": ctx.get("noun") or "", "colors": ctx.get("colors") or [],
                    "notes": ctx.get("notes") or [], "quote_if": ctx.get("quote_if") or {}, "measure": bool(ctx.get("measure")),
                    "accessories": [a for a in map(accessory, ctx.get("accessories") or []) if a],
                    "draft_options": (ctx.get("options") or []) if staff else [],
                }
                if stage and not ctx.get("scene"):  # there can be hundreds of these, so send only what the page shows
                    node["leaf"] = {"noun": ctx.get("noun") or ""} | ({"items": items} if staff else {"items": []})
                if stage:
                    node["leaf"]["ask"] = {"stage": stage, "text": stage_text(guide, stage, ctx.get("noun") or "")}
                node["sale"] = any(i["sale"] for i in items)
                prices = [i["base"] for i in items if i["base"] is not None and (i["sale"] or staff) and not stage]
                node["from"] = min(prices) if prices else None
            else:
                node["children"] = walk(n.get("children") or [], ctx, here)
                if not node["children"] and not staff and not n.get("landing"):
                    continue
                node["sale"] = any(c["sale"] for c in node["children"])
                prices = [c["from"] for c in node["children"] if c.get("from") is not None]
                node["from"] = min(prices) if prices else None
            out.append({k: v for k, v in node.items() if v not in ("", None) or k == "from"})
        return out

    palettes = {k: {"colors": p["colors"], **({"sample": bool(p.get("sample")), "label": p["label"]} if staff else {})} for k, p in guide["palettes"].items()}
    return {"lines": walk(guide["lines"], {}, ""), "palettes": palettes, "staff": staff}


def _guide_items(nodes):
    for n in nodes:
        if is_leaf(n):
            yield from leaf_items(n)
        yield from _guide_items(n.get("children") or [])


# These keep their colors on the regular product page even if they are taken out of the steps.
MORE_COVERS = ("RND-FLOAT-COVERS", "RND-SPINNER-COVER", "RND-PROP-COVERS", "RND-TIRE-COVERS", "RND-SPOILER-STRIPS")


def _sewn_colors(guide: dict[str, Any]) -> dict[str, tuple[list[dict[str, Any]], str]]:
    """{product: (color zones, page in the steps)} for covers and carriers. Clothing picks its colors in the steps or the Design Studio."""
    found: dict[str, tuple[list[dict[str, Any]], str]] = {}

    def walk(nodes, colors, parent, scene=None):
        for n in nodes:
            here, view = n.get("colors") or colors, n.get("scene") or scene
            if is_leaf(n) and here and all(c["palette"] in ("cover", "cowl", "tactical") for c in here):
                for i in leaf_items(n):
                    page = (parent or n["slug"]) if view else ""  # only where there is a 3D view
                    if i["product"] in found:  # sold under several steps: link to the step they share
                        page = "/".join(os.path.commonprefix([page.split("/"), found[i["product"]][1].split("/")]))
                    found[i["product"]] = (found.get(i["product"], (here,))[0], page)
            walk(n.get("children") or [], here, f"{parent}/{n['slug']}" if parent else n["slug"], view)

    walk(guide["lines"], [], "")
    for code in MORE_COVERS:
        found.setdefault(code, ([{"zone": "main", "label": "Cover fabric", "palette": "cover", "default": "black"}], ""))
    return found


def page_3d(db: Session, code: str) -> str:
    """This product's page in the steps, where the 3D view is. Blank when it has none."""
    path = _sewn_colors(load(db)).get(code, ([], ""))[1]
    return "shop-guide.html?p=" + path if path else ""


def sample_colors(db: Session, code: str) -> bool:
    """True when this product's color list is still marked as examples."""
    guide = load(db)
    return any((guide["palettes"].get(c["palette"]) or {}).get("sample") for c in _sewn_colors(guide).get(code, ([], ""))[0])


def add_guide(db: Session, entries: list[dict[str, Any]]) -> None:
    """What regular product pages take from the guide: color choices, the 3D page, and which choices need a quote (same rules as checkout)."""
    guide = load(db)
    lines, sewn = guide["lines"], _sewn_colors(guide)
    listed = {i["product"] for i in _guide_items(lines)}
    for p in entries:
        zones, path = sewn.get(p["id"], ([], ""))
        asked = {g["id"].lower() for g in p["groups"]} | {g["label"].lower() for g in p["groups"]}  # a real option in Forge wins
        colors = [{"zone": c["zone"], "label": c["label"], "default": c["default"], "colors": (guide["palettes"].get(c["palette"]) or {}).get("colors") or []}
                  for n, c in enumerate(zones) if not {c["zone"].lower(), c["label"].lower()} & asked and not (n == 0 and "color" in asked)]
        if colors := [c for c in colors if c["colors"]]:
            p["colors"] = colors
        if path:
            p["guide"] = "shop-guide.html?p=" + path
        if p["id"] in listed:
            for g in p["groups"]:
                for c in g["choices"]:
                    if quote_only(db, p["id"], {g["id"]: c["id"]}, lines):
                        c["quote"] = True


def quote_only(db: Session, code: str, sel: dict[str, str], lines: list[dict[str, Any]] | None = None) -> bool:
    """True when the guide says this model or these options have no finished pattern, so it can't be ordered online.
    Also true for an extra that has no price in Forge yet."""
    from app.mfg.models import MfgProduct

    lines = load(db)["lines"] if lines is None else lines
    extras = [(o, sel[o]) for o, vals in PRICED_EXTRAS.items() if sel.get(o) in vals]
    if extras and any(i["product"] == code for i in _guide_items(lines)):
        prices = db.scalar(select(StoreListing.option_prices).join(MfgProduct, MfgProduct.id == StoreListing.product_id).where(MfgProduct.code == code)) or {}
        if any(not float((prices.get(o) or {}).get(v) or 0) for o, v in extras):
            return True

    def unfinished(n):
        return n.get("stage") in STAGES and any(i["product"] == code and all(str(sel.get(o)).lower() == v.lower() for o, v in i["preset"].items()) for i in leaf_items(n))

    def walk(nodes, rules):
        for n in nodes:
            here = n.get("quote_if", rules)
            if unfinished(n):
                return True
            if is_leaf(n) and here and any(i["product"] == code for i in leaf_items(n)) and any(sel.get(o) in vals for o, vals in here.items()):
                return True
            if walk(n.get("children") or [], here):
                return True
        return False

    return walk(lines, {})


def product_photos(db: Session, guide: dict[str, Any]) -> None:
    """Real photos for products that are for sale (the public photo links only open for those)."""
    from app.mfg.models import MfgProduct

    def walk(nodes):
        for n in nodes:
            for i in (n.get("leaf") or {}).get("items", []):
                if i["sale"]:
                    pid = db.scalar(select(MfgProduct.id).where(MfgProduct.code == i["product"]))
                    i["photos"] = public_images(db, pid) if pid else []
                    if i["photos"] and not n.get("img") and not n["leaf"].get("scene"):
                        n["img"] = i["photos"][0]
            walk(n.get("children") or [])

    walk(guide["lines"])


# ---------------------------------------------------------------- store pages

def _is_staff(request: Request, db: Session, token: str | None) -> bool:
    user = user_from_bearer_or_session(db, token, request.scope.get("session") or {})
    return bool(user and user.role in ("staff", "admin"))


Token = Annotated[str | None, Depends(oauth2_scheme)]


@router.get("/js/shop-guide-data.js", include_in_schema=False)
def guide_script(request: Request, token: Token, db: Session = Depends(get_db), top: int = 0) -> Response:
    data = build(db, _is_staff(request, db, token))
    if top:  # shop.html needs only the first step
        def asks(n):
            return bool(n.get("stage")) or any(map(asks, n.get("children") or []))

        for n in data["lines"]:
            n["asks"] = asks(n)
            n.pop("leaf", None)
            n["children"] = []
        data["palettes"] = {}
    product_photos(db, data)
    return Response(as_script("HAK_GUIDE", data), media_type="application/javascript", headers=NO_STORE)


@router.get("/api/store/guide")
def guide_json(db: Session = Depends(get_db)) -> dict[str, Any]:
    """What customers can shop, for the phone app. Empty while the store is closed."""
    from app.storefront_mode import cached

    if cached().get("maintenance"):
        return {"lines": [], "palettes": {}, "staff": False}
    data = build(db, False)
    product_photos(db, data)
    return data


IMPORTMAP = '<script type="importmap">{"imports":{"three":"/js/vendor/three/three.module.js","three/addons/":"/js/vendor/three/addons/"}}</script>'
MAIN = """<main id="main" class="guide">
<div class="wrap"><div id="guide" aria-live="polite"><p class="g-load">Loading…</p></div>
<noscript><p class="g-load">The shop needs JavaScript. Call 907.202.5634 and we’ll help you order.</p></noscript></div>
</main>"""


@router.get(PAGE, include_in_schema=False)
def guide_page() -> HTMLResponse:
    """Same header, footer and icons as shop.html, so the two can't drift apart."""
    page = (_repo_root() / "shop.html").read_text(encoding="utf-8")
    page, n = re.subn(r'<main id="main">.*?</main>', lambda _: MAIN, page, flags=re.S)
    if n != 1:
        raise RuntimeError("shop.html layout changed: expected one <main id=\"main\">")
    page = re.sub(r"<title>.*?</title>", "<title>Build yours | Hoodoo AK</title>", page, count=1, flags=re.S)
    page = page.replace("</head>", f'  <link rel="stylesheet" href="css/shop-guide.css">\n  {IMPORTMAP}\n</head>', 1)
    page = page.replace('<script src="js/shop-guide-data.js?top=1"></script>\n', "").replace('<script src="js/shop-tiles.js"></script>\n', "")
    page = page.replace("</body>", '<script src="js/shop-guide-data.js"></script>\n<script type="module" src="js/shop-guide.js"></script>\n</body>', 1)
    return HTMLResponse(page, headers={"Cache-Control": "no-cache"})
