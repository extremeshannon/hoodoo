# Hoodoo AK storefront (www.hoodooak.com)

The public storefront pages at the repo root (`index.html`, `shop.html`, `product.html`, `checkout-*.html`,
`portal*.html`, `request-quote.html`, `project-*.html`, `mfg-*.html`, `about.html`, `contact.html`, …) come from the
storefront mockup (tech packs 001–010). The owner approved the move to the live site on 2026-12-09.

## How the live pages get data

| Page data | Source |
| --- | --- |
| `js/catalog.js` (`window.HAK`): products, options, add-ons, prices, shipping | Built per request from the database and `data/shipping.json` (`backend/app/storefront.py`) |
| `js/mfg-data.js` (`window.HAK_MFG`): decoration pricing, garment blanks, equipment | `data/decoration-pricing.json`, `data/screenprint|embroidery/garments.json`, the `mfg_equipment` table (name, make, model and category only) |
| Sign-in, account, orders | `/api/auth/token`, `/api/auth/me`, `/api/orders` (bearer token in `HoodooApi` storage, shared with the old pages) |
| Contact, quote and project requests | `POST /api/store/inquiries`, files via `POST /api/store/uploads`; staff work them in Forge → Customers → Web Inquiries |
| Cart and checkout progress, saved designs, measurement profiles | This browser only (localStorage) until server-side carts and designs are wired |

`window.HAK_LIVE = true` (added by `make_live.py`) switches each page script from mockup behaviour to the API.

## Regenerating the pages

1. Edit the mockup source (Dropbox `Hoodoo Forge/Dashboard/HoodooAK/Site Mockup/site`) or the page builders in
   `tools/storefront/build/`.
2. Rebuild the mockup: `STOREFRONT_MOCKUP=<mockup site dir> python3 tools/storefront/build/build.py`
3. Convert it to the live site: `python3 tools/storefront/make_live.py <mockup site dir>`

`make_live.py` drops the mockup notes, adds the live scripts, moves the 3D jersey to `/models` (the `/3d` path needs
a customer sign-in) and renames `quote-request.html` to `request-quote.html` (`/quote*` is staff-only).

## Pages added after the mockup (2026-12-09)

`snowmachine.html` and `gear.html` (section listing pages), plus the Snowmachine/Gear footer links and the
Snowmachine shop tile, were made directly in the live site, not in the mockup source. If you regenerate with
`make_live.py`, keep these pages and re-apply those links.
