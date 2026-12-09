"""Turn the Hoodoo AK storefront mockup into the live site at the repo root.

usage: python3 tools/storefront/make_live.py <mockup-site-dir> [<repo-root>]

The mockup (built by tools/storefront/build/*.py) runs on snapshots and browser storage. The live copy:
  * drops the mockup notes and sample-data controls,
  * loads js/api.js + js/hak-live.js and sets window.HAK_LIVE so pages call the real API,
  * reads js/catalog.js and js/mfg-data.js from the backend (live data, see backend/app/storefront.py),
  * serves the 3D jersey from /models (the /3d path needs a customer sign-in),
  * renames quote-request.html to request-quote.html (/quote* is staff-only on this server).
"""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

JS = ["store.js", "checkout.js", "checkout-data.js", "company.js", "mfg.js", "portal.js", "project.js", "studio.js", "hak-live.js"]
SLOTS = {'data-product="upc-custom"': 'data-product="slot:paw-covers"', 'data-product="suit-jumpsuit"': 'data-product="slot:skydiving-suit"'}
EXTRA_PAGES = {"portal-verify.html": ("verify", "Confirm your email"), "reset-password.html": ("reset", "Reset your password")}
STUDIO_LOADER = """/* Live site: open the jersey studio only when Forge has a product on the studio page slot. */
const P = ((window.HAK || {}).products || []).find((p) => p.slot === "studio-jersey");
const ok = P && P.groups.some((g) => g.id === "size") && P.groups.some((g) => g.id === "fit");
if (ok) {
  window.HAK_STUDIO_PRODUCT = P.id;
  import("./studio-app.js");
} else {
  const m = document.getElementById("main");
  if (m) m.innerHTML = '<section class="block"><div class="wrap"><div class="state"><svg class="i"><use href="#design"/></svg><h3>The jersey designer isn’t open yet</h3><p>We’re setting up the jersey for online ordering. Send us your idea and we’ll design it with you.</p><div style="display:flex;gap:10px;flex-wrap:wrap;justify-content:center"><a class="btn btn-solid btn-sm" href="request-quote.html">Request a quote</a><a class="btn btn-ghost btn-sm" href="shop.html">Shop products</a></div></div></div></section>';
}
"""

DIRS = ["css", "fonts", "img"]
RENAME = {"quote-request.html": "request-quote.html"}
LIVE_HEAD = '  <script>window.HAK_LIVE = true;</script>\n  <script src="js/api.js"></script>\n  <script src="js/hak-live.js"></script>\n'
NOTE = re.compile(r'^<div class="mock-note" id="mock-note">.*?</div>\n', re.M)


def main(src: Path, dst: Path) -> None:
    for d in DIRS:
        if (dst / d).exists():
            shutil.rmtree(dst / d)
        shutil.copytree(src / d, dst / d)
    (dst / "models").mkdir(exist_ok=True)
    shutil.copy2(src / "3d" / "jersey.gltf.json", dst / "models" / "jersey.gltf.json")
    for name in JS:
        text = (src / "js" / name).read_text()
        out = name
        if name == "studio.js":
            text = text.replace('"3d/jersey.gltf.json"', '"models/jersey.gltf.json"')
            text = text.replace('HAK.products.find((p) => p.id === "jersey-pro-sub")', 'HAK.products.find((p) => p.id === window.HAK_STUDIO_PRODUCT)')
            (dst / "js" / "studio.js").write_text(STUDIO_LOADER)
            out = "studio-app.js"
        for old, new in RENAME.items():
            text = text.replace(old, new)
        (dst / "js" / out).write_text(text)
    pages = 0
    for page in sorted(src.glob("*.html")):
        html = page.read_text()
        html = NOTE.sub("", html)
        html = re.sub(r'^\s*<meta name="claude:search"[^>]*>\n', "", html, flags=re.M)
        for old, new in RENAME.items():
            html = html.replace(old, new)
        html = html.replace("</head>", LIVE_HEAD + "</head>", 1)
        for old, new in SLOTS.items():
            html = html.replace(old, new)
        html = re.sub(r'data-ids="[^"]*"', 'data-ids=""', html)
        if page.name in ("portal-settings.html", "portal-login.html") and "js/checkout-data.js" not in html:
            html = html.replace('<script src="js/portal.js"></script>', '<script src="js/checkout-data.js"></script>\n<script src="js/portal.js"></script>', 1)
        if page.name == "portal-login.html":
            for extra, (kind, title) in EXTRA_PAGES.items():
                (dst / extra).write_text(html.replace('data-portal="login"', f'data-portal="{kind}"', 1)
                                         .replace("<title>Customer portal | Hoodoo AK</title>", f"<title>{title} | Hoodoo AK</title>", 1))
                pages += 1
        if page.name == "equipment.html" and "js/mfg-data.js" not in html:
            html = html.replace('<script src="js/store.js"></script>', '<script src="js/mfg-data.js"></script>\n<script src="js/store.js"></script>', 1)
        assert "mock-note" not in html, page.name
        (dst / RENAME.get(page.name, page.name)).write_text(html)
        pages += 1
    print(f"live storefront: {pages} pages, {len(JS)} scripts -> {dst}")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2] if len(sys.argv) > 2 else Path(__file__).resolve().parents[2]).resolve())
