"""Generate Hoodoo AK store mockup pages (Package 002) next to the landing mockup."""
import json, re, sys
from pathlib import Path

import os
SITE = Path(os.environ.get("STOREFRONT_MOCKUP", "/home/claude/hoodooak-landing"))
src = json.load(open(Path(__file__).with_name("src.json")))
cat = src["catalog"]

# ---------- catalog snapshot for the mockup ----------
META = {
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
CATS = {"apparel": ("Custom Apparel", "category.html"), "upc": ("Snowmachine", "paw-covers.html"), "jumpsuits": ("Skydiving", "skydiving.html")}
products = []
for c in cat["categories"]:
    for p in c["products"]:
        m = META[p["id"]]
        products.append({
            "id": p["id"], "name": p["name"], "sku": p["sku"], "summary": p["summary"].split(" — configure")[0].split(" Male and female")[0].split(" One unisex")[0],
            "cat": c["id"], "catName": CATS[c["id"]][0], "catHref": CATS[c["id"]][1],
            "type": m["type"], "short": m["short"], "keywords": m.get("kw", ""),
            "base": p["basePrice"], "mto": bool(p.get("madeToOrder")),
            "groups": [{"id": g["id"], "label": g["label"].replace("Youth (CLO later)", "Youth"), "required": g.get("required", False),
                        "choices": [{"id": ch["id"], "label": ch["label"].replace(" (CLO later)", ""), "priceAdjust": ch.get("priceAdjust", 0)} for ch in g["choices"]]}
                       for g in p.get("optionGroups", [])],
            "addons": [{"id": a["id"], "label": a["label"], "price": a["price"]} for a in p.get("addons", [])],
            "img": "img/store/" + m["img"], "imgs": ["img/store/" + i for i in m.get("imgs", [m["img"]])],
            "href": m.get("href", "product.html?id=" + p["id"]), "customize": m.get("customize"),
        })
data = {"products": products, "shipping": src["shipping"],
        "source": "Snapshot of data/catalog.json (lastUpdated %s) and data/shipping.json" % cat["meta"].get("lastUpdated")}
(SITE / "js").mkdir(exist_ok=True)
(SITE / "js/catalog.js").write_text("/* Mockup data: " + data["source"] + " */\nwindow.HAK = " + json.dumps(data, separators=(",", ":")) + ";\n")
counts = {}
for p in products:
    counts[p["cat"]] = counts.get(p["cat"], 0) + 1

# ---------- shared chrome from the landing page ----------
index = (SITE / "index.html").read_text()
sprite = re.search(r'<svg width="0".*?</svg>\n', index, re.S).group(0)
EXTRA = """  <symbol id="gauntlet" viewBox="0 0 24 24"><path d="M3 8Q3 4 8 4H15Q20 4 21 9L20 17Q19 20 15 20H8Q3 20 3 16Z M8 4Q5 12 8 20 M15 4Q12 12 15 20 M20 10H23V14H20 M1 10H3V14H1"/><ellipse cx="5.5" cy="12" rx="2.5" ry="6"/></symbol>
  <symbol id="home" viewBox="0 0 24 24"><path d="M3 11l9-7 9 7"/><path d="M5 10v10h5v-6h4v6h5V10"/></symbol>
  <symbol id="alert" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><path d="M12 8v4M12 16h.01"/></symbol>
  <symbol id="pin" viewBox="0 0 24 24"><path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="3"/></symbol>
  <symbol id="truck" viewBox="0 0 24 24"><path d="M14 18V6a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2v11a1 1 0 0 0 1 1h2M15 18H9M19 18h2a1 1 0 0 0 1-1v-3.65a1 1 0 0 0-.22-.62l-3.48-4.35A1 1 0 0 0 17.52 8H14"/><circle cx="17" cy="18" r="2"/><circle cx="7" cy="18" r="2"/></symbol>
  <symbol id="filter" viewBox="0 0 24 24"><path d="M22 3H2l8 9.46V19l4 2v-8.54L22 3z"/></symbol>
  <symbol id="x" viewBox="0 0 24 24"><path d="M18 6 6 18M6 6l12 12"/></symbol>
  <symbol id="snow" viewBox="0 0 24 24"><path d="M12 2v20M4.9 4.9l14.2 14.2M2 12h20M4.9 19.1 19.1 4.9M9 3l3 3 3-3M9 21l3-3 3 3M3 9l3 3-3 3M21 9l-3 3 3 3"/></symbol>
  <symbol id="shield" viewBox="0 0 24 24"><path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m9 12 2 2 4-4"/></symbol>
  <symbol id="needle" viewBox="0 0 24 24"><path d="M3 21 15 9M14 4a6 6 0 0 1 6 6l-3 1-4-4z"/><path d="M9 15c-3 0-5 1-6 3"/></symbol>
  <symbol id="gridicon" viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/></symbol>
  <symbol id="chute" viewBox="0 0 24 24"><path d="M2 10a10 7 0 0 1 20 0"/><path d="M2 10c2-1.5 4-1.5 5 0 1.5-1.5 3.5-1.5 5 0 1.5-1.5 3.5-1.5 5 0 1-1.5 3-1.5 5 0"/><path d="M2 10l8 8M22 10l-8 8M7 10l3 8M17 10l-3 8"/><rect x="10" y="18" width="4" height="4" rx="1"/></symbol>
  <symbol id="lockic" viewBox="0 0 24 24"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></symbol>
  <symbol id="refresh" viewBox="0 0 24 24"><path d="M3 12a9 9 0 0 1 15-6.7L21 8M21 3v5h-5M21 12a9 9 0 0 1-15 6.7L3 16M3 21v-5h5"/></symbol>
  <symbol id="folder" viewBox="0 0 24 24"><path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/></symbol>
  <symbol id="eye" viewBox="0 0 24 24"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></symbol>
  <symbol id="eyeoff" viewBox="0 0 24 24"><path d="M9.9 4.24A9 9 0 0 1 12 4c6.5 0 10 7 10 7a18 18 0 0 1-2.16 3.19M6.6 6.6A18 18 0 0 0 2 12s3.5 7 10 7a9.7 9.7 0 0 0 5.4-1.6M2 2l20 20"/></symbol>
  <symbol id="upload" viewBox="0 0 24 24"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12"/></symbol>
  <symbol id="download" viewBox="0 0 24 24"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3"/></symbol>
  <symbol id="type" viewBox="0 0 24 24"><path d="M4 7V4h16v3M9 20h6M12 4v16"/></symbol>
  <symbol id="copy" viewBox="0 0 24 24"><rect x="8" y="8" width="14" height="14" rx="2"/><path d="M4 16a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2"/></symbol>
  <symbol id="up" viewBox="0 0 24 24"><path d="m5 12 7-7 7 7M12 19V5"/></symbol>
  <symbol id="down" viewBox="0 0 24 24"><path d="M12 5v14M19 12l-7 7-7-7"/></symbol>
  <symbol id="trash" viewBox="0 0 24 24"><path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></symbol>
  <symbol id="users" viewBox="0 0 24 24"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/></symbol>
  <symbol id="ruler" viewBox="0 0 24 24"><path d="M21.3 15.3a2.4 2.4 0 0 1 0 3.4l-2.6 2.6a2.4 2.4 0 0 1-3.4 0L2.7 8.7a2.41 2.41 0 0 1 0-3.4l2.6-2.6a2.41 2.41 0 0 1 3.4 0Z"/><path d="m14.5 12.5 2-2M11.5 9.5l2-2M8.5 6.5l2-2M17.5 15.5l2-2"/></symbol>
  <symbol id="save" viewBox="0 0 24 24"><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><path d="M17 21v-8H7v8M7 3v5h8"/></symbol>
  <symbol id="cube" viewBox="0 0 24 24"><path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><path d="M3.3 7 12 12l8.7-5M12 22V12"/></symbol>
  <symbol id="zoomin" viewBox="0 0 24 24"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3M11 8v6M8 11h6"/></symbol>
  <symbol id="zoomout" viewBox="0 0 24 24"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3M8 11h6"/></symbol>
  <symbol id="expand" viewBox="0 0 24 24"><path d="M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7"/></symbol>
  <symbol id="image" viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.1-3.1a2 2 0 0 0-2.8 0L6 21"/></symbol>
  <symbol id="palette" viewBox="0 0 24 24"><circle cx="13.5" cy="6.5" r=".5"/><circle cx="17.5" cy="10.5" r=".5"/><circle cx="8.5" cy="7.5" r=".5"/><circle cx="6.5" cy="12.5" r=".5"/><path d="M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10c.93 0 1.65-.75 1.65-1.69 0-.44-.18-.84-.44-1.13-.29-.29-.44-.65-.44-1.13a1.64 1.64 0 0 1 1.67-1.67h2c3.05 0 5.55-2.5 5.55-5.55C21.97 6.01 17.46 2 12 2z"/></symbol>
</svg>
"""
sprite = sprite.replace("</svg>\n", EXTRA)

NAV = [("Home", "index.html"), ("Shop", "shop.html"), ("Custom Design", "design-studio.html"),
       ("Manufacturing", "manufacturing.html"), ("Quotes &amp; Projects", "quote-request.html"), ("About", "about.html"), ("Contact", "contact.html")]
CARET = ' <svg class="i caret"><use href="#chev"/></svg>'


def header(active):
    links = "\n".join('      <a%s href="%s">%s%s</a>' % (' class="on" aria-current="page"' if n == active else "", h, n,
                      CARET if n in ("Shop", "Custom Design", "Manufacturing") else "") for n, h in NAV)
    return f"""<a class="skip" href="#main">Skip to content</a>
<header class="top">
  <div class="wrap">
    <a class="brand" href="index.html" aria-label="Hoodoo AK home"><img src="img/logo.png" alt=""><b>HOODOO <span>AK</span></b></a>
    <nav class="nav" aria-label="Main">
{links}
    </nav>
    <div class="tools">
      <a class="iconbtn search" href="search.html" aria-label="Search the shop"><svg class="i"><use href="#search"/></svg></a>
      <a class="iconbtn" href="portal.html" aria-label="Account"><svg class="i"><use href="#user"/></svg></a>
      <a class="iconbtn" href="checkout-cart.html" aria-label="Cart"><svg class="i"><use href="#cart"/></svg><span class="count">0</span></a>
      <a class="btn btn-solid btn-sm" href="quote-request.html">Request a Quote</a>
      <a class="iconbtn menu-btn" href="#" aria-label="Menu"><svg class="i"><use href="#menu"/></svg></a>
    </div>
  </div>
</header>
"""


footer = re.search(r"<footer>.*?</footer>\n", index, re.S).group(0)
footer = (footer.replace('<li><a href="#featured">All Products</a></li><li><a href="design-studio.html">Apparel</a></li><li><a href="/suit.html">Skydiving Gear</a></li><li><a href="#featured">Paw Covers</a></li>',
                         '<li><a href="shop.html">All Products</a></li><li><a href="category.html">Apparel</a></li><li><a href="custom-jerseys.html">Custom Jerseys</a></li><li><a href="skydiving.html">Skydiving Suits</a></li><li><a href="paw-covers.html">Paw Covers</a></li>')
          .replace('<li><a href="/dyesub.html">Dye Sublimation</a></li><li><a href="/screenprint.html">Screen Printing</a></li><li><a href="/embroidery.html">Embroidery</a></li><li><a href="#capabilities">Cut and Sew</a></li>', '<li><a href="mfg-dye-sublimation.html">Dye Sublimation</a></li><li><a href="mfg-screen-printing.html">Screen Printing</a></li><li><a href="mfg-embroidery.html">Embroidery</a></li><li><a href="mfg-cut-and-sew.html">Cut and Sew</a></li><li><a href="mfg-pricing.html">Pricing</a></li>')
          .replace('href="/account.html"', 'href="portal.html"').replace('href="quote-request.html"', 'href="quote-request.html"')
          .replace('<li><a href="#why">About Hoodoo AK</a></li><li><a href="#capabilities">Our Capabilities</a></li><li><a href="/pricing.html">Pricing</a></li><li><a href="#contact">Contact Us</a></li>', '<li><a href="about.html">About Hoodoo AK</a></li><li><a href="our-story.html">Our Story</a></li><li><a href="equipment.html">Equipment</a></li><li><a href="showcase.html">Showcase</a></li><li><a href="contact.html">Contact Us</a></li>')
          .replace('<li><a href="#">Sizing Guides</a></li><li><a href="#">Shipping &amp; Returns</a></li>', '<li><a href="measure-apparel.html">Sizing Guides</a></li><li><a href="faq.html">FAQ</a></li><li><a href="shipping-returns.html">Shipping &amp; Returns</a></li><li><a href="product-care.html">Product Care</a></li>')
          .replace('href="#capabilities"', 'href="index.html#capabilities"').replace('href="#why"', 'href="index.html#why"').replace('href="#contact"', 'href="index.html#contact"'))

TRUST = """<section class="strip" aria-label="Why Hoodoo AK">
  <div class="wrap"><ul>
    <li><svg class="i"><use href="#alaska"/></svg><div><b>Alaska Built</b><span>Designed and sewn in Wasilla</span></div></li>
    <li><svg class="i"><use href="#sliders"/></svg><div><b>Full Customization</b><span>Your colors, your art, your names</span></div></li>
    <li><svg class="i"><use href="#layers"/></svg><div><b>In-House Production</b><span>Print, cut and sew under one roof</span></div></li>
    <li><svg class="i"><use href="#pin"/></svg><div><b>Free Local Pickup</b><span>Wasilla, by arrangement</span></div></li>
    <li><svg class="i"><use href="#file"/></svg><div><b>Team Quotes</b><span>Volume and contract pricing</span></div></li>
  </ul></div>
</section>
"""


def note(text, states=False, label="Store mockup."):
    sel = ""
    if states:
        sel = ('<label for="preview-state" style="display:block;margin-top:6px">Preview a page state:</label>'
               '<select id="preview-state"><option value="normal">Normal</option><option value="loading">Loading</option>'
               '<option value="empty">Empty</option><option value="error">Error</option><option value="unavailable">Unavailable</option></select>')
    return f'<div class="mock-note" id="mock-note"><button type="button" aria-label="Hide note" onclick="this.parentElement.remove()">×</button><b>{label}</b> {text}{sel}</div>'


def page(fname, title, desc, active, body, notetext, states=False, head="", scripts=None):
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <meta name="description" content="{desc}">
  <link rel="preload" href="fonts/barlow-condensed-latin-900-italic.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="icon" href="img/logo.png">
  <link rel="stylesheet" href="css/site.css">
  <link rel="stylesheet" href="css/store.css">
{head}</head>
<body>
{sprite}{header(active)}
<main id="main">
{body}
</main>

{footer}
{note(notetext, states, 'Design Studio mockup.' if fname in STUDIO_PAGES else ('Manufacturing mockup.' if fname.startswith(('mfg-','manufacturing')) else 'Store mockup.'))}
{scripts if scripts is not None else '<script src="js/catalog.js"></script>\n<script src="js/store.js"></script>'}
</body>
</html>
"""
    (SITE / fname).write_text(html)


def crumbs(*items):
    li = []
    for i, (n, h) in enumerate(items):
        li.append(f'<li aria-current="page">{n}</li>' if i == len(items) - 1 else f'<li><a href="{h}">{n}</a></li>')
    return '<nav aria-label="Breadcrumb"><ol class="crumbs">' + "".join(li) + "</ol></nav>"


def hero(img, kicker, steel, blue, lede, crumb, slim=False, cta=""):
    return f"""<section class="phero{' slim' if slim else ''}">
  <div class="art" style="background-image:url(img/store/{img})" aria-hidden="true"></div>
  <span class="concept-tag">Concept image</span>
  <div class="wrap">
    {crumb}
    <p class="kicker">{kicker}</p>
    <h1><span class="h-steel">{steel}</span> <span class="h-blue">{blue}</span></h1>
    {f'<p class="lede">{lede}</p>' if lede else ''}
    {cta}
  </div>
</section>"""


def listing(scope, heading, ids="", search=False, extra_top="", extra_bottom=""):
    sb = ""
    if search:
        sb = """<form class="searchbar" id="searchform" role="search">
        <div class="box"><svg class="i"><use href="#search"/></svg><label class="sr" for="q">Search products</label>
        <input class="field" id="q" type="search" value="paw cover" placeholder="Search products, apparel, suits…" autocomplete="off"></div>
        <button class="btn btn-ghost btn-sm" type="button" id="q-clear" style="height:54px">Clear</button>
        <button class="btn btn-solid" type="submit">Search</button>
      </form>
      <div class="suggest"><span>Try:</span><button class="chip" type="button" data-q="paw cover">paw covers</button><button class="chip" type="button" data-q="jersey">jerseys</button><button class="chip" type="button" data-q="jumpsuit">jumpsuits</button><button class="chip" type="button" data-q="hoodie">hoodies</button><button class="chip" type="button" data-q="snowmachine">snowmachine</button></div>"""
    return f"""<div class="wrap shop" data-list="{scope}" data-ids="{ids}">
  <aside class="filters" id="filters" aria-label="Filters">
    <div class="fhead"><h2><svg class="i"><use href="#filter"/></svg>Filters</h2>
      <span><button class="linkbtn" type="button" data-clear>Clear all</button>
      <button class="iconbtn drawer-close" type="button" aria-label="Close filters"><svg class="i"><use href="#x"/></svg></button></span></div>
    <div id="filter-body"></div>
  </aside>
  <div>
    {extra_top}{sb}
    <div class="toolbar">
      <p class="count" id="count" aria-live="polite"></p>
      <button class="btn btn-ghost btn-sm filter-open" type="button" aria-controls="filters" aria-expanded="false"><svg class="i"><use href="#filter"/></svg>Filters <span class="n"></span></button>
      <label for="sort">Sort by <select class="field" id="sort"><option value="featured">Featured</option><option value="price-asc">Price: low to high</option><option value="price-desc">Price: high to low</option><option value="name">Name</option></select></label>
    </div>
    <h2 class="sr">{heading}</h2>
    <div class="pgrid" id="grid"></div>
    <div class="state" id="state" hidden></div>
    {extra_bottom}
  </div>
</div>"""


STUDIO_PAGES = {'design-studio.html','studio-select.html','studio.html','measure-apparel.html','measure-suit.html'}
NOTE_DATA = "Products, prices, options and add-ons come from the live catalog (data/catalog.json). Product images are concept art until real photos are shot."

# ---------- 002-01 Shop dashboard ----------
tiles = [("Ultimate Paw Covers", "paw-covers.html", "p-upc.jpg", "Snowmachine gauntlets"),
         ("Custom Jerseys", "custom-jerseys.html", "p-jersey-pro.jpg", "Sublimated and mesh"),
         ("Apparel", "category.html", "p-hoodie.jpg", "Tees, hoodies, beanies"),
         ("Skydiving Suits", "skydiving.html", "p-suit.jpg", "Built to order"),
         ("Custom Manufacturing", "index.html#capabilities", None, "Print, embroider, cut and sew")]
tile_html = "".join(
    f'<a class="tile" href="{h}" style="background-image:url({"img/store/" + i if i else "img/cap-cutsew.jpg"})">{"<span class=concept-tag>Concept image</span>" if i else "<span class=real>Our shop</span>"}<span><b>{n} <svg class="i"><use href="#chevr"/></svg></b><small>{s}</small></span></a>'
    for n, h, i, s in tiles)
shop_body = hero("hero-shop.jpg", "Online store", "Shop", "Hoodoo AK",
                 "Performance apparel, custom gear and Alaska-built products, sewn in our Wasilla shop.",
                 crumbs(("Home", "index.html"), ("Shop", "shop.html")),
                 cta='<div class="hero-cta"><a class="btn btn-solid" href="category.html"><svg class="i"><use href="#cart"/></svg> Shop products <svg class="i"><use href="#chevr"/></svg></a><a class="btn btn-ghost" href="design-studio.html"><svg class="i"><use href="#design"/></svg> Design custom gear <svg class="i"><use href="#chevr"/></svg></a></div>') + f"""
<section class="block" aria-labelledby="cats-h"><div class="wrap">
  <h2 class="sl" id="cats-h">Shop by category</h2>
  <div class="tiles">{tile_html}</div>
</div></section>
<section class="block" style="padding-top:0" aria-labelledby="feat-h"><div class="wrap">
  <div class="toolbar"><h2 class="sl" id="feat-h" style="margin:0 auto 0 0">Featured products</h2>
    <form class="searchbar" action="search.html" role="search" style="margin:0;flex:0 1 420px"><div class="box"><svg class="i"><use href="#search"/></svg><label class="sr" for="hq">Search products</label><input class="field" id="hq" name="q" type="search" placeholder="Search products…" style="height:44px;font-size:16px"></div><button class="btn btn-solid btn-sm" type="submit" style="height:44px">Search</button></form>
    <a href="category.html" style="color:var(--cyan2);font-weight:600">View all products ›</a></div>
  <div class="feat-row">
    <div class="pgrid" data-cards="upc-custom,jersey-pro-sub,hood-pullover,suit-jumpsuit"></div>
    <aside class="studio-card" aria-labelledby="studio-h">
      <div><h2 id="studio-h"><span class="h-steel" style="font:inherit">3D Design</span><br><span class="h-blue" style="font:inherit">Studio</span></h2>
        <ul class="ticks"><li>Pick colors and materials</li><li>Add your artwork and names</li><li>See it in 3D before we cut</li></ul>
        <a class="btn btn-solid btn-sm" href="design-studio.html" style="margin-top:10px">Start designing <svg class="i"><use href="#chevr"/></svg></a></div>
      <img src="img/store/studio-jersey.jpg" alt="">
    </aside>
  </div>
</div></section>
{TRUST}"""
page("shop.html", "Shop | Hoodoo AK", "Shop Hoodoo AK: Ultimate Paw Covers, custom jerseys, apparel and custom skydiving suits, made in Alaska.",
     "Shop", shop_body, NOTE_DATA + " Use the menu below to preview loading, empty, error and unavailable states.", states=True)

# ---------- 002-02 Product category (Custom Apparel) ----------
cat_body = hero("hero-jersey.jpg", "Alaska-built apparel", "Custom", "Apparel",
                "Tees, jerseys, hoodies and beanies, decorated in-house with screen print, embroidery or dye sublimation.",
                crumbs(("Home", "index.html"), ("Shop", "shop.html"), ("Custom Apparel", "category.html")), slim=True) + listing("apparel", "Custom apparel products") + TRUST
page("category.html", "Custom Apparel | Hoodoo AK Shop", "Custom tees, jerseys, hoodies and beanies decorated in Alaska.",
     "Shop", cat_body, NOTE_DATA + " Filters, sort and counts work on the real catalog.", states=True)

# ---------- 002-04 Search and filters ----------
search_body = hero("band-mountains.jpg", "Shop", "Search", "&amp; Filters", "Find the right gear, apparel or custom product.",
                   crumbs(("Home", "index.html"), ("Shop", "shop.html"), ("Search", "search.html")), slim=True) + listing("all", "Search results", search=True)
page("search.html", "Search | Hoodoo AK Shop", "Search Hoodoo AK products.", "Shop", search_body,
     "Search runs across all " + str(len(products)) + " catalog products. Try a word that matches nothing to see the empty state.", states=True)

# ---------- 002-06 Custom jerseys ----------
team = """<section class="info-grid" style="margin-bottom:22px" aria-label="Team orders">
  <div class="card"><h3><svg class="i"><use href="#shirt"/></svg>Team orders</h3>
    <p>Every jersey is printed and sewn here. Send your roster and art, or build the look in the 3D Design Studio.</p>
    <ul class="ticks"><li>Names and numbers: +$16 per jersey</li><li>Captain or alternate patch: +$8</li><li>Youth and adult sizes on the sublimated jersey</li></ul></div>
  <div class="card"><h3><svg class="i"><use href="#file"/></svg>Need 12 or more?</h3>
    <p>Volume and contract pricing are quoted. Tell us the count, sizes and deadline.</p>
    <a class="btn btn-solid btn-sm" href="quote-request.html">Request a team quote <svg class="i"><use href="#chevr"/></svg></a></div>
</section>"""
jersey_body = hero("hero-jersey.jpg", "Fully custom • Team orders", "Custom", "Jerseys",
                   "Sublimated and classic mesh jerseys for teams, clubs and events.",
                   crumbs(("Home", "index.html"), ("Shop", "shop.html"), ("Custom Jerseys", "custom-jerseys.html")), slim=True,
                   cta='<div class="hero-cta"><a class="btn btn-solid" href="design-studio.html"><svg class="i"><use href="#design"/></svg> Design your jersey <svg class="i"><use href="#chevr"/></svg></a></div>') + \
    listing("apparel", "Jerseys", ids="jersey-pro-sub,jersey-mesh", extra_top=team,
            extra_bottom='<div class="note-band"><svg class="i"><use href="#alert"/></svg><span>The concept showed a dozen named jersey designs (Alaska Peak, Velocity, Topo and others). Those aren\'t catalog products yet, so they aren\'t listed here. They could become design starters in the configurator.</span></div>') + TRUST
page("custom-jerseys.html", "Custom Jerseys | Hoodoo AK Shop", "Custom sublimated and mesh team jerseys made in Alaska.", "Shop", jersey_body,
     NOTE_DATA, states=True)

# ---------- 002-07 Performance apparel ----------
perf_body = hero("hero-shop.jpg", "Apparel", "Performance", "Apparel",
                 "Technical tees and sublimated jerseys for work, sport and Alaska weather.",
                 crumbs(("Home", "index.html"), ("Shop", "shop.html"), ("Performance Apparel", "performance-apparel.html")), slim=True) + \
    listing("apparel", "Performance apparel", ids="tee-performance,jersey-pro-sub,tee-heavy,hood-pullover",
            extra_bottom='<div class="note-band"><svg class="i"><use href="#alert"/></svg><span>The concept page showed jackets, bibs, base layers and shorts. None of those are in the catalog, so this page lists the closest real products. Add the technical line to the catalog and it fills in here automatically.</span></div>') + TRUST
page("performance-apparel.html", "Performance Apparel | Hoodoo AK Shop", "Technical tees and jerseys made in Alaska.", "Shop", perf_body,
     NOTE_DATA + " The concept art for this page said “Hoodoo Forge”; it is corrected to Hoodoo AK.", states=True)

# ---------- 002-08 Skydiving products ----------
sky_body = hero("hero-sky.jpg", "Shop / Skydiving", "Skydiving", "Suits",
                "Custom jumpsuits, freefly and camera jackets, and pants, cut and sewn to order in Alaska.",
                crumbs(("Home", "index.html"), ("Shop", "shop.html"), ("Skydiving", "skydiving.html")), slim=True,
                cta='<div class="hero-cta"><a class="btn btn-solid" href="/suit.html"><svg class="i"><use href="#design"/></svg> Design your suit <svg class="i"><use href="#chevr"/></svg></a></div>') + \
    listing("jumpsuits", "Skydiving suits",
            extra_bottom='<div class="note-band"><svg class="i"><use href="#alert"/></svg><span>Hoodoo AK makes suits and soft goods. Helmets, altimeters, goggles, handles and other life-support gear from the concept are not sold here.</span></div>') + TRUST
page("skydiving.html", "Skydiving Suits | Hoodoo AK Shop", "Custom skydiving jumpsuits, freefly jackets, camera jackets and pants made to order in Alaska.", "Shop", sky_body,
     NOTE_DATA + " The concept art for this page said “Hoodoo Forge” and showed third-party gear; both are corrected.", states=True)

# ---------- shared PDP blocks ----------
def ship_panel():
    return """<div class="card"><h3><svg class="i"><use href="#truck"/></svg>Shipping &amp; pickup</h3>
    <div data-shipping></div>
    <p style="margin-top:10px;font-size:13.5px;color:var(--muted)">Guide rates from our shipping table. Canada and international are quoted before payment. Card checkout is coming soon.</p></div>"""


def related(ids):
    return f"""<section class="block" style="padding-top:10px" aria-labelledby="rel-h"><div class="wrap">
  <h2 class="sl" id="rel-h">Related products</h2>
  <div class="pgrid" data-cards="{ids}"></div>
</div></section>"""


def tabs(prefix, items):
    btns = "".join(f'<button type="button" role="tab" id="{prefix}-t{i}" aria-controls="{prefix}-p{i}">{t}</button>' for i, (t, _) in enumerate(items))
    panels = "".join(f'<div class="tabpanel" role="tabpanel" id="{prefix}-p{i}" aria-labelledby="{prefix}-t{i}" tabindex="0">{c}</div>' for i, (_, c) in enumerate(items))
    return f'<div class="tabs" role="tablist" aria-label="Product information">{btns}</div>{panels}'


# ---------- 002-03 Product details (generic, default Pro Sublimated Jersey) ----------
pdp_body = f"""<div class="wrap" style="padding-top:18px">
  <nav aria-label="Breadcrumb"><ol class="crumbs"><li><a href="index.html">Home</a></li><li><a href="shop.html">Shop</a></li><li><a data-fill="crumb-cat" href="category.html">Custom Apparel</a></li><li aria-current="page" data-fill="name">Pro Sublimated Jersey</li></ol></nav>
  <div class="pdp">
    <div id="gallery" class="gallery"></div>
    <div class="pinfo">
      <p class="eyebrow" data-fill="type">Jerseys</p>
      <h1 data-fill="name">Pro Sublimated Jersey</h1>
      <div class="meta"><span>SKU <span data-fill="sku">JRSY-SUB</span></span><span>Made in Wasilla, Alaska</span></div>
      <p class="lead" data-fill="summary">Full-color sublimated body—no crack, no peel. Designed for aggressive wash cycles.</p>
      <div id="buy" class="buy"></div>
    </div>
  </div>
  {tabs("pd", [
    ("Details", '<h3>Built in our shop</h3><p>Printed, cut and sewn in Wasilla. Pick your size and options; we confirm art and colors before production.</p><ul class="ticks"><li>Decorated in-house: dye sublimation, screen print or embroidery</li><li>Team, contract and volume pricing available by quote</li><li>Options and add-ons shown are from the live catalog</li></ul>'),
    ("Fabric &amp; care", '<h3>Fabric and care <span class="ph-tag">To confirm</span></h3><p>Fabric content, weight and care instructions per product still need to be entered in the catalog. They will show here once verified.</p>'),
    ("Shipping", '<div class="info-grid">' + ship_panel() + '<div class="card"><h3><svg class="i"><use href="#pin"/></svg>Pickup in Wasilla</h3><p>Free. We call or text when your order is ready and confirm a pickup window.</p></div></div>'),
    ("Reviews", '<div class="state"><svg class="i"><use href="#badge"/></svg><h3>No reviews yet</h3><p>Reviews show up here after verified orders. Nothing is shown until real customers leave one.</p></div>'),
  ])}
</div>
{related("jersey-mesh,hood-pullover,tee-performance,beanie-watch")}"""
page("product.html", "Product | Hoodoo AK Shop", "Hoodoo AK product details.", "Shop", pdp_body,
     "This product page is a template: <code>product.html?id=…</code> renders any catalog product. Price updates live as you pick options and add-ons.")

# ---------- 002-05 Ultimate Paw Covers ----------
upc_tabs = tabs("upc", [
    ("Overview", """<div class="info-grid"><div><h3>Built for Alaska riding</h3>
      <p>Ultimate Paw Covers are insulated gauntlets that mount on your snowmachine handlebars. Slide your hands in and keep riding warm, with wind and snow kept off your grips.</p>
      <ul class="ticks"><li>One unisex fit</li><li>Choose your colors in the 3D configurator</li><li>Optional embroidered name or call sign (+$22)</li><li>Designed and sewn in Wasilla, Alaska</li></ul></div>
      <div class="card"><h3><svg class="i"><use href="#design"/></svg>Make them yours</h3><p>Pick body, trim and binding colors and see them in 3D before we cut.</p><a class="btn btn-solid btn-sm" href="/suit.html">Open the configurator <svg class="i"><use href="#chevr"/></svg></a></div></div>"""),
    ("Materials &amp; construction", """<div class="layers"><img src="img/store/p-upc-layers.jpg" alt="Concept cross-section showing an outer shell, insulation and a liner">
      <ol class="layer-list">
        <li><b>500D Cordura outer</b><span>Tough outer shell that stands up to abrasion, wind and snow.</span></li>
        <li><b>High-loft batting</b><span>Insulation layer that traps warmth around your hands.</span></li>
        <li><b>Ripstop inner</b><span>Durable lining that's easy to slide your hands in and out of.</span></li>
        <li><b>Folded 1-inch nylon binding</b><span>Edges finished with folded binding, sewn with a ¼-inch double needle.</span></li>
      </ol></div>"""),
    ("Fitment", """<h3>Fitment <span class="ph-tag">Data needed</span></h3>
      <p>Fitment and compatibility data hasn't been entered yet. The concept art listed brands and dimensions; those are not verified, so they aren't shown.</p>
      <p>Not sure they'll fit your sled? <a style="color:var(--cyan2);text-decoration:underline" href="index.html#contact">Ask us</a> with your make, model and year.</p>"""),
    ("Shipping", '<div class="info-grid">' + ship_panel() + '<div class="card"><h3><svg class="i"><use href="#pin"/></svg>Pickup in Wasilla</h3><p>Free. We call or text when your order is ready.</p></div></div>'),
    ("Reviews", '<div class="state"><svg class="i"><use href="#badge"/></svg><h3>No reviews yet</h3><p>Reviews show up here after verified orders.</p></div>'),
])
upc_body = f"""<div class="wrap" style="padding-top:18px">
  {crumbs(("Home", "index.html"), ("Shop", "shop.html"), ("Snowmachine", "paw-covers.html"), ("Ultimate Paw Covers", "paw-covers.html"))}
  <div class="pdp">
    <div id="gallery" class="gallery"></div>
    <div class="pinfo">
      <p class="eyebrow">Snowmachine accessory</p>
      <h1><span class="h-steel" style="font:inherit">Ultimate</span> <span class="h-blue" style="font:inherit">Paw Covers</span></h1>
      <div class="meta"><span>SKU UPC-CFG</span><span>Insulated handlebar gauntlets</span><span>Made in Wasilla, Alaska</span></div>
      <p class="lead">Insulated gauntlets for snowmachine handlebars. A 500D Cordura shell over high-loft batting and a ripstop liner keeps your hands warm and dry.</p>
      <div id="buy" class="buy" data-product="upc-custom"></div>
    </div>
  </div>
  <div class="featbar" style="margin-bottom:26px">
    <div><svg class="i"><use href="#shield"/></svg><b>500D Cordura<br>outer</b></div>
    <div><svg class="i"><use href="#snow"/></svg><b>High-loft<br>insulation</b></div>
    <div><svg class="i"><use href="#layers"/></svg><b>Ripstop<br>inner liner</b></div>
    <div><svg class="i"><use href="#alaska"/></svg><b>Sewn in<br>Alaska</b></div>
  </div>
  {upc_tabs}
</div>
{related("beanie-watch,hood-pullover,suit-jumpsuit,jersey-pro-sub")}"""
page("paw-covers.html", "Ultimate Paw Covers | Hoodoo AK Shop", "Ultimate Paw Covers: insulated snowmachine handlebar gauntlets, 500D Cordura outer, high-loft insulation, ripstop liner. Made in Alaska.",
     "Shop", upc_body, "Price, fit and add-on come from the catalog. Construction is from the tech pack. Fitment, dimensions and real photos are still needed.")

# ---------- 002-09 Skydiving suit details ----------
suit_tabs = tabs("st", [
    ("Overview", """<div class="info-grid"><div><h3>The Hoodoo AK jumpsuit</h3>
      <p>A full custom jumpsuit, cut and sewn to order. Male and female patterns are ready now; youth sizing is available.</p>
      <ul class="ticks"><li>Built after you order</li><li>Dye-sub custom art panels (+$180)</li><li>Name embroidery (+$28)</li><li>Design colors and panels in the 3D suit builder</li></ul></div>
      <div class="card"><h3><svg class="i"><use href="#design"/></svg>Customize your suit</h3><p>Add graphics, colors, logos and your name, then send it to us for a fit check.</p><a class="btn btn-solid btn-sm" href="/suit.html">Design yours <svg class="i"><use href="#chevr"/></svg></a></div></div>"""),
    ("Materials", '<h3>Materials <span class="ph-tag">Provisional</span></h3><p>Fabric, panel and hardware specifications are not verified yet. They will be listed here once confirmed against the production pattern.</p>'),
    ("Sizing &amp; fit", '<h3>Sizing and fit</h3><p>Suits are built to your measurements. After you order we send a measurement sheet and confirm fit before cutting.</p><p><span class="ph-tag">Size guide to come</span></p>'),
    ("Shipping", '<div class="info-grid">' + ship_panel() + '<div class="card"><h3><svg class="i"><use href="#pin"/></svg>Pickup in Wasilla</h3><p>Free. We call or text when your suit is ready.</p></div></div>'),
    ("Reviews", '<div class="state"><svg class="i"><use href="#badge"/></svg><h3>No reviews yet</h3><p>Reviews show up here after verified orders.</p></div>'),
])
suit_body = f"""<div class="wrap" style="padding-top:18px">
  {crumbs(("Home", "index.html"), ("Shop", "shop.html"), ("Skydiving", "skydiving.html"), ("Jumpsuit", "skydiving-suit.html"))}
  <div class="pdp">
    <div id="gallery" class="gallery"></div>
    <div class="pinfo">
      <p class="eyebrow">Hoodoo AK skydiving</p>
      <h1><span class="h-steel" style="font:inherit">Custom</span> <span class="h-blue" style="font:inherit">Jumpsuit</span></h1>
      <div class="meta"><span>SKU JS-JMP</span><span>Made to order in Wasilla, Alaska</span></div>
      <p class="lead">A full custom skydiving jumpsuit in your colors, cut and sewn to your measurements.</p>
      <div id="buy" class="buy" data-product="suit-jumpsuit"></div>
    </div>
  </div>
  {suit_tabs}
  <div class="note-band"><svg class="i"><use href="#alert"/></svg><span>Specifications (materials, features, pricing) and product availability are provisional until verified.</span></div>
</div>
{related("suit-freefly-jacket,suit-camera-jacket,suit-pants")}"""
page("skydiving-suit.html", "Custom Jumpsuit | Hoodoo AK Shop", "Custom skydiving jumpsuit made to order in Alaska.", "Shop", suit_body,
     "Price, fits and add-ons come from the catalog (Jumpsuit, JS-JMP). The concept's “HDX Elite” name isn't a catalog product, so the real name is used.")

exec(open(Path(__file__).with_name('studio_pages.py')).read())
exec(open(Path(__file__).with_name('mfg_pages.py')).read())
exec(open(Path(__file__).with_name('checkout_pages.py')).read())
exec(open(Path(__file__).with_name('project_pages.py')).read())
exec(open(Path(__file__).with_name('portal_pages.py')).read())
exec(open(Path(__file__).with_name('company_pages.py')).read())

# ---------- landing page: point Shop links at the store ----------
idx = index.replace('<a href="#featured">Shop <svg', '<a href="shop.html">Shop <svg').replace('href="/configurator.html"', 'href="design-studio.html"').replace('<a href="#capabilities">Manufacturing Services', '<a href="manufacturing.html">Manufacturing Services')
idx = idx.replace('<a class="iconbtn search" href="#" aria-label="Search">', '<a class="iconbtn search" href="search.html" aria-label="Search the shop">')
idx = idx.replace(re.search(r"<footer>.*?</footer>\n", idx, re.S).group(0), footer.replace('href="index.html#', 'href="#'))
if 'css/store.css' not in idx:
    idx = idx.replace('<link rel="stylesheet" href="css/site.css">', '<link rel="stylesheet" href="css/site.css">\n  <link rel="stylesheet" href="css/store.css">')
if '<script src="js/store.js">' not in idx:
    idx = idx.replace("</body>", '<script src="js/catalog.js"></script>\n<script src="js/store.js"></script>\n</body>')
# idx_header_swap
idx = re.sub(r'(<a class="skip"[^\n]*\n)?<header class="top">.*?</header>\n', header("Home"), idx, count=1, flags=re.S)
# idx_home_symbol
if 'symbol id="home"' not in idx: idx = idx.replace("</svg>", '<symbol id="home" viewBox="0 0 24 24"><path d="M3 11l9-7 9 7"/><path d="M5 10v10h5v-6h4v6h5V10"/></symbol></svg>', 1)
(SITE / "index.html").write_text(idx)
# 009 mobile layer on every page
for _f in SITE.glob("*.html"):
    _t = _f.read_text()
    if "css/mobile.css" not in _t:
        _t = _t.replace("</head>", '  <link rel="stylesheet" href="css/mobile.css">\n</head>', 1)
    if 'name="viewport"' in _t and "viewport-fit=cover" not in _t:
        _t = re.sub(r'(<meta name="viewport" content="[^"]*)"', r'\1, viewport-fit=cover"', _t, count=1)
    _f.write_text(_t)
print("built", len(products), "products;", counts)
