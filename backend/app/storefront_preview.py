"""Preview a Forge product as a customer would see it in the hoodooak.com store.

The page is the real store page file (product.html, or the special page the listing is assigned to) and the product data
comes from the same builder as the live catalog (app.storefront), so it can't drift from what customers get. Only three
things are added: the staff bar at the top, a guard that turns off links and buttons, and a catalog script that also
contains this product when it isn't in the store. Nothing is saved. Staff only (app/staff_pages.py and ``reader``).

The address sits at the site root, like the store pages, because those pages use relative links to their css, js and images.
"""

from __future__ import annotations

import html
import re
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.forge.router import reader
from app.models import User
from app.storefront import (
    SECTIONS,
    SLOT_HREF,
    _repo_root,
    as_script,
    catalog_entry,
    listing_rows,
    product_groups,
    storefront_catalog,
)

router = APIRouter(tags=["storefront-preview"])

PAGE = "/product-preview.html"
HEADERS = {
    "Cache-Control": "no-store",
    "X-Robots-Tag": "noindex, nofollow",
}
# The browser itself refuses anything the page might try to send (cart, orders, quotes, uploads).
PAGE_HEADERS = HEADERS | {"Content-Security-Policy": "connect-src 'none'; form-action 'none'; frame-ancestors 'self'"}
CATALOG_TAG = '<script src="js/catalog.js"></script>'
REGISTER_NOTE = re.compile(r"^Product library register\b")


def preview_url(code: str) -> str:
    return f"{PAGE}?id={quote(code, safe='')}"


def _product(db: Session, code: str):
    from app.forge.north_live import product_by_code

    product = product_by_code(db, code)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found", headers=HEADERS)
    return product


def _listing(db: Session, product):
    """The saved store listing, or an unsaved blank one with the values the Store listing form starts with."""
    from app.storefront_models import StoreListing

    return db.get(StoreListing, product.id) or StoreListing(
        in_store=False, section="apparel", requires_measurements=False, option_prices={}, addons=[])


def _in_store(db: Session, product) -> bool:
    return any(p.id == product.id for _, p in listing_rows(db))


def _staff_images(db: Session, product) -> list[str]:
    """Same photos in the same order as the store. Store photo links only open for listed products, so use the staff ones."""
    from app.forge.north_live import product_gallery

    return product_gallery(db, product.id)


def preview_catalog(db: Session, product) -> dict[str, Any]:
    data = storefront_catalog(db)
    if not any(p["id"] == product.code for p in data["products"]):
        from app.storefront_guide import add_guide

        entry = catalog_entry(_listing(db, product), product, _staff_images(db, product))
        add_guide(db, [entry])
        data["products"].append(entry)
    return data


def missing_for_customer(db: Session, product) -> list[str]:
    from app.storefront_models import StoreListing

    listing = _listing(db, product)
    out = []
    if not listing.price:
        out.append("No price. It can't go in the store until one is set.")
    if not _staff_images(db, product):
        out.append("No photos. Customers would see this stand-in picture, which is not your product.")
    own = (product.description or "").strip()
    if not (listing.summary or "").strip():
        if not own:
            out.append("No description.")
        elif REGISTER_NOTE.match(own):
            out.append("No store description, so customers would see an internal library note instead.")
        else:
            out.append("No store description, so customers see the product's own description. Check that it reads right.")
    if not product_groups(product, listing):
        n = sum(1 for v in product.variants if v.active)
        out.append(f"{n} variants in Forge, but no choices a customer can pick." if n > 1
                   else "No size or color choices. That's fine if it only comes one way.")
    from app.storefront_guide import sample_colors

    if sample_colors(db, product.code):
        out.append("The colors are examples. Set the real ones in the Shop Guide.")
    if db.get(StoreListing, product.id) is None:
        out.append(f"No store section picked yet, so it shows under {SECTIONS['apparel'][1]}.")
    return out


STYLE = """<style>
#staff-preview{all:initial;display:block;box-sizing:border-box;background:#ffd54a;color:#16130a;font:14px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif;padding:8px 16px;border-bottom:3px solid #16130a}
#staff-preview *{font-family:inherit;color:inherit}
#staff-preview .r{display:flex;flex-wrap:wrap;gap:2px 16px;align-items:center}
#staff-preview b{font-weight:700}
#staff-preview a{display:inline-flex;align-items:center;min-height:32px;text-decoration:underline;font-weight:600;cursor:pointer}
@media (min-width:700px){#staff-preview a{margin-left:auto}}
#staff-preview summary{cursor:pointer;padding:4px 0;font-weight:600}
#staff-preview ul{margin:0 0 4px;padding-left:20px}
#staff-preview-note{position:fixed;left:50%;bottom:84px;transform:translateX(-50%);z-index:99999;width:max-content;max-width:calc(100vw - 32px);box-sizing:border-box;background:#ffd54a;color:#16130a;font:600 14px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif;padding:10px 16px;border-radius:8px;border:2px solid #16130a}
#staff-preview-note[hidden]{display:none}
</style>"""
# The store never shows a product without a price, so there is no store wording for it. Say so rather than show "$0".
NO_PRICE_STYLE = """<style>#unit,#total{font-size:0!important}#unit-note{display:none}
#unit::after,#total::after{content:"No price yet";font-size:24px}#total::after{font-size:18px}</style>"""

# Runs before the store's own scripts. The page gets an empty, throwaway browser storage, so it looks like a first-time
# visitor and never touches a real cart or sign-in. Links and form buttons do nothing but say so.
GUARD = """<script>
(function () {
  function memory() {
    var d = {};
    return { getItem: function (k) { return Object.prototype.hasOwnProperty.call(d, k) ? d[k] : null; }, setItem: function (k, v) { d[k] = String(v); },
      removeItem: function (k) { delete d[k]; }, clear: function () { d = {}; }, key: function (i) { return Object.keys(d)[i] || null; }, get length() { return Object.keys(d).length; } };
  }
  Object.defineProperty(window, "localStorage", { value: memory(), configurable: true });
  Object.defineProperty(window, "sessionStorage", { value: memory(), configurable: true });
  var timer;
  function note() {
    var n = document.getElementById("staff-preview-note");
    n.hidden = false; clearTimeout(timer); timer = setTimeout(function () { n.hidden = true; }, 2600);
  }
  function link(e) {
    var a = e.target.closest && e.target.closest("a[href]");
    if (!a || a.closest("#staff-preview") || a.getAttribute("href").charAt(0) === "#") return;
    e.preventDefault(); note();
  }
  window.addEventListener("click", link, true);
  window.addEventListener("auxclick", link, true);
  window.addEventListener("submit", function (e) { e.preventDefault(); e.stopImmediatePropagation(); note(); }, true);
})();
</script>"""


def _bar(product, in_store: bool, missing: list[str], closed: bool, page_3d: str = "") -> str:
    esc = html.escape
    state = "In the store now" if in_store else "Not in the store"
    if in_store and closed:
        state += " (the store is still closed to the public)"
    items = "".join(f"<li>{esc(m)}</li>" for m in missing)
    todo = (f'<details open><summary>To check before customers see it ({len(missing)})</summary><ul>{items}</ul></details>'
            '<script>if (window.innerWidth < 700) document.querySelector("#staff-preview details").open = false;</script>') if missing else ""
    return (f'<div id="staff-preview" role="region" aria-label="Staff preview"><div class="r"><span><b>Preview only.</b> '
            f'Links and buttons are turned off.</span><span><b>{esc(state)}</b></span>'
            + (f'<a href="/{esc(page_3d)}">See it in 3D</a>' if page_3d else "")
            + f'<a href="/forge/products/{quote(product.code, safe="")}">Back to {esc(product.code)} in Forge</a></div>{todo}</div>'
            '<div id="staff-preview-note" role="status" hidden>Preview only. This is turned off here.</div>')


def _insert(page: str, marker: str, new: str) -> str:
    if page.count(marker) != 1:
        raise RuntimeError(f"Store page layout changed: expected one {marker!r}")
    return page.replace(marker, new)


@router.get(PAGE, include_in_schema=False)
def product_preview(request: Request, id: str = "", db: Session = Depends(get_db), user: User = Depends(reader)):
    product = _product(db, id)
    if id != product.code:  # the store page matches the SKU exactly; the phone app links by record id
        return RedirectResponse(preview_url(product.code), status_code=302, headers=HEADERS)
    from app.storefront_guide import page_3d
    from app.storefront_mode import cached

    listing = _listing(db, product)
    page = (_repo_root() / SLOT_HREF.get(listing.page_slot or "", "product.html")).read_text(encoding="utf-8")
    page = _insert(page, CATALOG_TAG, f'<script src="product-preview.js?id={quote(product.code, safe="")}"></script>')
    page = _insert(page, '<script src="js/api.js"></script>', GUARD + '\n  <script src="js/api.js"></script>')
    page = _insert(page, "</head>", STYLE + ("" if listing.price else NO_PRICE_STYLE) + "\n</head>")
    page = _insert(page, "<body>", "<body>\n" + _bar(product, _in_store(db, product), missing_for_customer(db, product), bool(cached().get("maintenance")), page_3d(db, product.code)))
    return HTMLResponse(page, headers=PAGE_HEADERS)


@router.get("/product-preview.js", include_in_schema=False)
def product_preview_catalog(id: str = "", db: Session = Depends(get_db), user: User = Depends(reader)):
    return Response(as_script("HAK", preview_catalog(db, _product(db, id))), media_type="application/javascript", headers=HEADERS)
