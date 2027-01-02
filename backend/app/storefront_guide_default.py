"""Starting content for the guided shop. Once someone saves in Forge > Products > Shop Guide, the saved copy is used instead.

A node is {slug, title, blurb, prompt, children} or, at the end of a path, {slug, title, blurb, product, preset}.
Settings on a node (scene, colors, options, notes, accessories, quote_if) apply to everything under it unless a lower node replaces them.
 - preset: the Forge option values this path already answers, {option code: value code}
 - styles: a last choice made on the product page that switches Forge product: {dims: [{id, label}], items: [{pick, product, preset}]}
 - noun: the last name on the product page ends with this node's title ("Men's" becomes "Men's T-Shirts")
 - stage: "testing" (pattern being fitted) or "measure" (no pattern yet). Customers get a contact button instead of a price, and the
   node needs no Forge product. Without a stage the normal rule applies: for sale once the product has a price and is in the store.
 - options: shown to staff only, until the Forge product has its own options
 - landing: a first step with its own landing page; intro is the text on it
 - link: a choice that opens another store page instead of a Forge product
 - quote_if: option values that need a quote before they can be ordered, {option code: [value codes]}
"""

import re

from app.storefront_aircraft import rows

TASLAN = [["raven", "Raven", "#000000"], ["charcoal", "Charcoal", "#424242"], ["silver", "Silver", "#9fa4a5"], ["white", "White", "#ffffff"],
          ["navy", "Navy", "#2b3347"], ["cobalt", "Cobalt", "#2a4285"], ["royal", "Royal", "#364490"], ["turquoise", "Turquoise", "#00aea7"],
          ["purple", "Purple", "#534196"], ["red", "Red", "#ba1637"], ["crimson", "Crimson", "#852839"], ["tangerine", "Tangerine", "#d24628"],
          ["canary", "Canary", "#ecd733"], ["apple-green", "Apple Green", "#00913c"], ["od-khaki", "OD-Khaki", "#525344"], ["khaki", "Khaki", "#92795b"],
          ["chocolate", "Chocolate", "#3d322c"], ["blooming-pink", "Blooming Pink", "#ff7bc6"]]
COVER = [["black", "Black", "#17191c"], ["navy", "Navy", "#1b2d52"], ["royal-blue", "Royal blue", "#1f55b5"], ["red", "Red", "#b3201f"],
         ["forest-green", "Forest green", "#1f4a35"], ["gray", "Gray", "#8b9197"], ["yellow", "Yellow", "#f0b91c"], ["orange", "Orange", "#e0561b"]]
COWL = [c for c in COVER if c[0] != "orange"]  # the cowl and windscreen fabric doesn't come in orange
TACTICAL = [["ranger-green", "Ranger green", "#4b5140"], ["black", "Black", "#1b1d20"], ["coyote", "Coyote brown", "#81613c"], ["tan", "Tan", "#b39b74"],
            ["wolf-gray", "Wolf gray", "#6d7278"], ["navy", "Navy", "#1c2740"]]


def _c(zone, label, palette, default):
    return {"zone": zone, "label": label, "palette": palette, "default": default}


_ACC = ["RND-COVER-STRAPS", "RND-COVER-BAG", "RND-COVER-STREAMERS", "RND-COWL-PLUGS"]
_PARKED = "For parked aircraft only. Take every piece off and count them before flight."
_ENGINE = "Never start the engine with it on."
# (code in the address, name, years, MODEL choice in Forge or None, 3D size)
_MODELS = {
    "c150": ("cessna-150-152", "Cessna 150 / 152", [("150-to-150k", "Cessna 150 to 150K", "1959 to 1970", "150-150K", "c150"), ("150l", "Cessna 150L", "1971 to 1974", "150L", "c150"),
                                                    ("150m", "Cessna 150M", "1975 to 1977", "150M", "c150"), ("152", "Cessna 152", "1978 to 1985", "152", "c150")]),
    # grouped by when the airframe changed
    "c206": ("cessna-206-207", "Cessna 205 / 206 / 207", [
        ("205", "Cessna 205, 205A", "1963 to 1964", "205", "c206"), ("206-64-65", "Cessna 206, U206, P206", "1964 to 1965", "206-64-65", "c206"),
        ("p206b", "Cessna U206A/B, P206A/B", "1966 to 1967", "P206B", "c206"), ("206-68-69", "Cessna U206C/D, P206C/D", "1968 to 1969", "206-68-69", "c206"),
        ("206-70-71", "Cessna U206E, P206E", "1970 to 1971", "206-70-71", "c206"), ("u206f", "Cessna U206F, U206G", "1972 to 1986", "U206F", "c206"),
        ("206h", "Cessna 206H, T206H", "1998 and newer", "206H", "c206"), ("207", "Cessna 207, 207A", "1969 to 1984", "207", "c207")]),
}


# Nothing has been sewn and fitted yet, so no model is ready to sell. Change it per model in Forge > Shop Guide.
_HINTS = {"c206": "Turbo models (TU206, TP206, T207) go by the same years."}
_TESTING = {("wing", "150L"), ("wing", "P206B"), ("wing", "U206F")}


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower().replace("’", "")).strip("-")


def _aircraft(kind, code):
    """Every series for one cover type: ours with their Forge products, the rest as models we would measure."""
    out = []
    for series, models in rows():
        if series.startswith("@"):
            key = series[1:]
            slug, title, ours = _MODELS[key]
            out.append({"slug": slug, "title": title, "prompt": "Which model?", "img": f"img/guide/{kind}-{key}.jpg", **({"hint": _HINTS[key]} if key in _HINTS else {}), "children": [
                {"slug": s, "title": name, "blurb": years, "stage": "testing" if (kind, choice) in _TESTING else "measure", "scene": {"kind": "plane", "cover": kind, "size": size},
                 **({"product": f"RND-{code}-COVER-{key.upper()}", "preset": {"MODEL": choice}} if choice else {})} for s, name, years, choice, size in ours]})
        elif models:
            out.append({"slug": _slug(series), "title": series, "prompt": "Which model?", "children": [
                {"slug": _slug(f"{m} {years}"), "title": m, **({"blurb": years} if years else {}), "stage": "measure"} for m, years in models]})
        else:
            out.append({"slug": _slug(series), "title": series, "stage": "measure"})
    return out


def _cover(slug, title, blurb, kind, code, colors, notes, extra=None):
    return {"slug": slug, "title": title, "blurb": blurb, "img": f"img/guide/{kind}.jpg", "noun": True, "prompt": "Which aircraft do you have?", "accessories": _ACC,
            "colors": colors, "notes": notes, **(extra or {}), "children": _aircraft(kind, code)}


def _landing(slug, title, blurb, img, prompt, intro, children):
    """A first step. It opens a landing page, and it always shows, even while nothing under it is for sale."""
    return {"slug": slug, "title": title, "blurb": blurb, "img": img, "landing": True, "prompt": prompt, "intro": intro, "children": children}


def _plates(slug, title, blurb, cut, sizes):
    return {"slug": slug, "title": title, "blurb": blurb, "prompt": "Which plate size?", "img": f"img/guide/carrier-{cut}.jpg", "children": [
        {"slug": s.lower().replace(" ", "-"), "title": s, "blurb": f"{w} × {h} in" if "SAPI" in s else "", "product": "RND-PLATE-CARRIER", "preset": {"PLATE": code},
         "scene": {"kind": "carrier", "cut": cut, "w": w, "h": h}} for s, code, w, h in sizes]}


_CUT = {"id": "cut", "label": "Cut"}
_SLEEVE = {"id": "sleeve", "label": "Sleeve"}


def _shirts(rows):
    return {"dims": [_CUT, _SLEEVE], "items": [{"pick": {"cut": c, "sleeve": s}, "product": p} for c, s, p in rows]}


_SHIRT_SCENE = {"kind": "garment", "pick": "sleeve", "models": {"Short": "shirt-short", "3/4": "shirt-long", "Long": "shirt-long"}}
_SHIRT_COLORS = [_c("front", "Front", "taslan", "navy"), _c("back", "Back", "taslan", "navy"), _c("sleeves", "Sleeves", "taslan", "silver"), _c("collar", "Collar", "taslan", "raven")]
_SUIT_COLORS = [_c("front", "Front", "taslan", "royal"), _c("back", "Back", "taslan", "royal"), _c("sleeves", "Sleeves", "taslan", "raven"),
                _c("legs-front", "Front legs", "taslan", "raven"), _c("legs-back", "Back legs", "taslan", "raven"), _c("collar", "Collar", "taslan", "raven"), _c("zipper", "Zipper", "taslan", "silver")]
_JACKET_COLORS = [c for c in _SUIT_COLORS if not c["zone"].startswith("legs")] + [_c("waistband", "Waistband", "taslan", "raven")]
_PANT_COLORS = [_c("legs-front", "Front", "taslan", "raven"), _c("legs-back", "Back", "taslan", "royal"), _c("waistband", "Waistband", "taslan", "raven"), _c("zipper", "Zipper", "taslan", "silver")]


def _fit(code):
    return {"dims": [{"id": "fit", "label": "Fit"}], "items": [{"pick": {"fit": "Men's"}, "product": code, "preset": {"FIT": "MENS"}}, {"pick": {"fit": "Women's"}, "product": code, "preset": {"FIT": "WOMENS"}}]}


def _garment(stem):
    return {"kind": "garment", "pick": "fit", "models": {"Men's": stem + "-mens", "Women's": stem + "-womens"}}


STAGE_TEXT = {
    "testing": "We’re still fitting this cover. Ask us when it will be ready.",
    "measure": "We don’t have a {item} pattern for this aircraft yet, but we can use yours to make one. Tell us your model, year and any modifications, and we’ll set up a time to measure it.",
}

_COVERS = [
    _cover("wing-covers", "Wing Covers", "Vented covers for a parked airplane", "wing", "WING",
           [_c("main", "Cover fabric", "cover", "black"), _c("tips", "Wing tips", "cover", "black")],
           ["Tie-down straps and red warning streamers come with every set.", _PARKED],
           {"quote_if": {"STOL": ["ROBERTSON", "SPORTSMAN"], "TIP": ["DROOPED"]}}),
    _cover("cowl-covers", "Cowl Covers", "Insulated engine covers", "cowl", "COWL", [_c("main", "Cover fabric", "cowl", "black")],
           ["Put it on once the exhaust is cool.", _PARKED]),
    _cover("windscreen-covers", "Windscreen Covers", "Keep the glass clear", "windscreen", "WINDSCREEN", [_c("main", "Cover fabric", "cowl", "black")], [_PARKED]),
    _cover("tail-covers", "Tail Covers", "Covers for the tail surfaces", "tail", "TAIL", [_c("main", "Cover fabric", "cover", "black")], [_PARKED]),
    {
        "slug": "other-covers", "title": "Other Covers", "blurb": "Floats, spinner, prop, tires and spoiler strips", "prompt": "Which one do you need?",
        "colors": [_c("main", "Cover fabric", "cover", "black")], "notes": [_PARKED], "children": [
            {"slug": "float-covers", "title": "Float Covers", "blurb": "Two float sizes", "product": "RND-FLOAT-COVERS"},
            {"slug": "spinner-covers", "title": "Spinner Covers", "blurb": "2-blade or 3-blade", "product": "RND-SPINNER-COVER", "notes": [_PARKED, _ENGINE]},
            {"slug": "prop-covers", "title": "Propeller Covers", "blurb": "Sold per blade", "product": "RND-PROP-COVERS", "notes": ["Sold per blade, so order one for each.", _PARKED, _ENGINE]},
            {"slug": "tire-covers", "title": "Tire Covers", "blurb": "Three tire sizes", "product": "RND-TIRE-COVERS"},
            {"slug": "spoiler-strips", "title": "Wing Spoiler Strips", "blurb": "Used in place of full wing covers", "product": "RND-SPOILER-STRIPS",
             "notes": ["These do not keep frost, snow or ice off. Clear the whole wing by hand before flight.", _PARKED]}]},
]

_TACTICAL = [
    {
        "slug": "plate-carriers", "title": "Plate Carriers", "blurb": "Made to measure, worn over the uniform", "img": "img/guide/carrier.jpg", "noun": True, "prompt": "What shape are your plates?",
        "colors": [_c("shell", "Carrier", "tactical", "ranger-green"), _c("webbing", "Webbing", "tactical", "ranger-green")],
        "notes": ["Carrier only. It is not armor, and no armor is included. You bring your own plates and soft panels to the fitting.",
                  "Plates with the same size name differ by brand, so we measure yours before we cut."],
        "options": [{"code": "TRAUMA", "label": "Trauma plate pocket", "choices": [["NONE", "None"], ["5X7", "5 × 7 in"], ["5X8", "5 × 8 in"], ["7X9", "7 × 9 in"]]}],
        "children": [
            _plates("sapi", "SAPI cut", "Top corners clipped", "sapi", [("SAPI Small", "SAPI-S", 8.75, 11.75), ("SAPI Medium", "SAPI-M", 9.5, 12.5), ("SAPI Large", "SAPI-L", 10.25, 13.25), ("SAPI X-Large", "SAPI-XL", 11, 14)]),
            _plates("shooters-cut", "Shooter’s cut", "Corners cut deeper", "shooter", [("8 × 10 shooter’s", "SHOOTER-8X10", 8, 10), ("10 × 12 shooter’s", "SHOOTER-10X12", 10, 12)]),
            _plates("rectangle", "Rectangle", "Square corners", "rect", [("8 × 10 rectangle", "RECT-8X10", 8, 10), ("10 × 12 rectangle", "RECT-10X12", 10, 12)])],
    },
    {
        "slug": "seat-covers", "title": "Seat Covers", "blurb": "Tactical truck seat covers", "img": "img/guide/seat.jpg", "noun": True, "prompt": "Which truck do you have?",
        "colors": [_c("center", "Seat center", "tactical", "ranger-green"), _c("sides", "Sides", "tactical", "black"), _c("webbing", "Webbing", "tactical", "coyote")],
        "notes": ["We don’t make a full front cover for a seat that has a side airbag. We check your seat tag and VIN with you before we cut anything."],
        "options": [
            {"code": "SEATS", "label": "Seats", "choices": [["FRONT", "Front seats"], ["REAR", "Rear bench"], ["BOTH", "Front and rear"]]},
            {"code": "MOLLE", "label": "MOLLE panel on the seat back", "choices": [["NO", "No"], ["YES", "Yes"]]},
            {"code": "POUCHES", "label": "Pouches", "choices": [["NO", "No"], ["YES", "Flap pouch and bottle pouch"]]}],
        "children": [
            {"slug": "chevy-silverado", "title": "Chevy Silverado", "prompt": "Which year and cab?", "img": "img/guide/seat-bench.jpg", "children": [
                {"slug": "2006-2500hd-extended-cab", "title": "2006 Silverado 2500HD", "blurb": "Extended cab", "product": "RND-SEAT-COVERS", "preset": {"VEHICLE": "SILVERADO-2006"}, "scene": {"kind": "seat", "layout": "bench"}}]},
            {"slug": "ford-f-150", "title": "Ford F-150", "prompt": "Which year and cab?", "img": "img/guide/seat-buckets.jpg", "children": [
                {"slug": "2011-crew-cab", "title": "2011 F-150", "blurb": "Crew cab", "product": "RND-SEAT-COVERS", "preset": {"VEHICLE": "F150-2011"}, "scene": {"kind": "seat", "layout": "buckets"}}]}],
    },
]


DEFAULT = {
    "version": 1,
    "stage_text": STAGE_TEXT,
    "palettes": {
        "taslan": {"label": "Taslan stock colors", "sample": False, "colors": TASLAN},
        "cover": {"label": "Wing, tail and other cover fabric", "sample": True, "colors": COVER},
        "cowl": {"label": "Cowl and windscreen fabric", "sample": True, "colors": COWL},
        "tactical": {"label": "Cordura and webbing", "sample": True, "colors": TACTICAL},
    },
    "lines": [
        _landing("aircraft", "Aircraft", "Covers for parked airplanes", "img/guide/wing.jpg", "What do you want to cover?",
                 "Covers for a parked airplane, sewn in our Wasilla shop. Pick a cover, then your aircraft. If we don’t have a pattern for yours yet, we can use your airplane to make one.", _COVERS),
        _landing("tactical", "Tactical", "Plate carriers and truck seat covers", "img/guide/carrier.jpg", "What do you need?",
                 "Gear made to fit you and your truck, in the colors you pick.", _TACTICAL),
        {
            "slug": "jumpsuits", "landing": True, "intro": "Skydiving suits, jackets and pants made to your measurements, in your colors.", "title": "Jumpsuits", "blurb": "Skydiving suits, jackets and pants", "img": "img/guide/suit.jpg", "prompt": "What are you looking for?", "measure": True,
            "children": [
                {"slug": "suits", "title": "Full suits", "prompt": "Which style?", "img": "img/guide/suit.jpg", "scene": _garment("suit"), "colors": _SUIT_COLORS, "children": [
                    {"slug": "belly-rw", "title": "Belly / RW suit", "styles": _fit("JS-RW")}, {"slug": "freefly", "title": "Freefly suit", "styles": _fit("JS-FF")}, {"slug": "jumpsuit", "title": "Jumpsuit", "styles": _fit("JS-JMP")}]},
                {"slug": "jackets", "title": "Jackets", "prompt": "Which style?", "img": "img/guide/jacket.jpg", "scene": _garment("jacket"), "colors": _JACKET_COLORS, "children": [
                    {"slug": "freefly-jacket", "title": "Freefly jacket", "styles": _fit("JS-FFJ")}, {"slug": "camera-jacket", "title": "Camera jacket", "styles": _fit("JS-CAM")}]},
                {"slug": "pants-shorts", "title": "Pants and shorts", "prompt": "Which one?", "img": "img/guide/pants.jpg", "children": [
                    {"slug": "pants", "title": "Pants", "product": "JS-PNT", "scene": {"kind": "garment", "models": {"Men's": "pants-mens"}}, "colors": _PANT_COLORS}, {"slug": "shorts", "title": "Shorts", "product": "HF-SKY-SHT-001"}]}],
        },
        {
            "slug": "apparel", "landing": True, "intro": "Shirts, hoodies and jerseys in your colors, sewn in our Wasilla shop.", "title": "Apparel", "blurb": "Shirts, hoodies and jerseys in your colors", "img": "img/guide/shirt.jpg", "prompt": "What are you looking for?",
            "children": [
                {"slug": "t-shirts", "title": "T-Shirts", "noun": True, "prompt": "Who is it for?", "img": "img/guide/shirt.jpg", "scene": _SHIRT_SCENE, "colors": _SHIRT_COLORS, "children": [
                    {"slug": "mens", "title": "Men’s", "styles": _shirts([("Set-in", "Short", "HF-APP-TSH-005"), ("Set-in", "3/4", "INTAKE-APP-0002"), ("Set-in", "Long", "HF-APP-TSH-001"), ("Raglan", "Short", "HF-APP-TSH-008"), ("Raglan", "3/4", "HF-APP-TSH-007"), ("Raglan", "Long", "HF-APP-TSH-006")])},
                    {"slug": "womens", "title": "Women’s", "styles": _shirts([("Set-in", "Short", "INTAKE-APP-0007"), ("Set-in", "3/4", "INTAKE-APP-0008"), ("Set-in", "Long", "INTAKE-APP-0009"), ("Raglan", "Short", "HF-APP-TSH-011"), ("Raglan", "3/4", "HF-APP-TSH-010"), ("Raglan", "Long", "HF-APP-TSH-009"),
                                                                      ("Raglan, shirt-tail hem", "Short", "INTAKE-APP-0041"), ("Raglan, shirt-tail hem", "3/4", "INTAKE-APP-0012"), ("Raglan, shirt-tail hem", "Long", "INTAKE-APP-0040")])},
                    {"slug": "youth", "title": "Kids and youth", "styles": _shirts([("Set-in", "Short", "INTAKE-APP-0004"), ("Set-in", "3/4", "INTAKE-APP-0005"), ("Set-in", "Long", "INTAKE-APP-0006"), ("Raglan", "Short", "INTAKE-APP-0019"), ("Raglan", "3/4", "INTAKE-APP-0018"), ("Raglan", "Long", "HF-APP-TSH-012")])}]},
                {"slug": "custom-jerseys", "title": "Custom Jerseys", "blurb": "Sublimated and mesh", "img": "img/store/p-jersey-pro.jpg", "link": "custom-jerseys.html"},
                {"slug": "jerseys", "title": "Jerseys", "noun": True, "prompt": "Who is it for?", "img": "img/guide/jersey.jpg", "scene": _SHIRT_SCENE, "colors": _SHIRT_COLORS, "children": [
                    {"slug": "mens", "title": "Men’s", "styles": _shirts([("Set-in", "Short", "INTAKE-APP-0056"), ("Set-in", "3/4", "INTAKE-APP-0055"), ("Set-in", "Long", "INTAKE-APP-0054"), ("Raglan", "Short", "INTAKE-APP-0047"), ("Raglan", "3/4", "INTAKE-APP-0046"), ("Raglan", "Long", "INTAKE-APP-0045")])},
                    {"slug": "womens", "title": "Women’s", "styles": _shirts([("Set-in", "Short", "INTAKE-APP-0062"), ("Set-in", "3/4", "INTAKE-APP-0061"), ("Set-in", "Long", "INTAKE-APP-0060"), ("Raglan", "Short", "INTAKE-APP-0050"), ("Raglan", "3/4", "INTAKE-APP-0049"), ("Raglan", "Long", "INTAKE-APP-0048")])},
                    {"slug": "youth", "title": "Kids and youth", "styles": _shirts([("Set-in", "Short", "INTAKE-APP-0059"), ("Set-in", "3/4", "INTAKE-APP-0058"), ("Set-in", "Long", "INTAKE-APP-0057"), ("Raglan", "Short", "INTAKE-APP-0053"), ("Raglan", "3/4", "INTAKE-APP-0052"), ("Raglan", "Long", "INTAKE-APP-0051")])}]},
                {"slug": "hoodies", "title": "Hoodies", "noun": True, "prompt": "Who is it for?", "img": "img/store/p-hoodie.jpg", "children": [
                    {"slug": "mens", "title": "Men’s", "styles": {"dims": [_CUT], "items": [{"pick": {"cut": "Raglan"}, "product": "LAY-HOOD"}, {"pick": {"cut": "Set-in"}, "product": "INTAKE-APP-0042"}]}},
                    {"slug": "womens", "title": "Women’s", "styles": {"dims": [_CUT], "items": [{"pick": {"cut": "Raglan"}, "product": "INTAKE-APP-0022"}, {"pick": {"cut": "Standard"}, "product": "INTAKE-APP-0043"}]}},
                    {"slug": "youth", "title": "Kids and youth", "styles": {"dims": [_CUT], "items": [{"pick": {"cut": "Raglan"}, "product": "INTAKE-APP-0021"}, {"pick": {"cut": "Standard"}, "product": "INTAKE-APP-0044"}]}}]},
                {"slug": "sweatshirts", "title": "Crew Sweatshirts", "noun": True, "prompt": "Who is it for?", "children": [
                    {"slug": "mens", "title": "Men’s", "product": "HF-APP-SWT-001"}, {"slug": "womens", "title": "Women’s", "product": "HF-APP-SWT-002"}, {"slug": "youth", "title": "Kids and youth", "product": "HF-APP-SWT-003"}]},
                {"slug": "polos", "title": "Polos", "noun": True, "prompt": "Who is it for?", "children": [
                    {"slug": "mens", "title": "Men’s", "product": "HF-APP-POL-001"}, {"slug": "womens", "title": "Women’s", "product": "HF-APP-POL-003"}, {"slug": "youth", "title": "Kids and youth", "product": "HF-APP-POL-002"}]},
                {"slug": "active", "title": "Yoga and Sports Bras", "prompt": "Which one?", "children": [
                    {"slug": "yoga-pants", "title": "Yoga pants", "product": "HF-APP-PNT-001"}, {"slug": "sports-bra", "title": "Sports bra", "product": "HF-APP-BRA-001"}]},
                {"slug": "beanie", "title": "Beanie", "img": "img/store/p-beanie.jpg", "product": "LAY-BNIE"}],
        },
        _landing("snow-machines", "Snow Machines", "Ultimate Paw Covers and the Ultimate Dog Bag", "img/store/p-upc.jpg", "What are you looking for?",
                 "Gear for riding in the Alaska cold, sewn in our Wasilla shop.", [
                     {"slug": "ultimate-paw-covers", "title": "Ultimate Paw Covers", "blurb": "Insulated handlebar gauntlets", "img": "img/store/p-upc.jpg", "link": "paw-covers.html"},
                     {"slug": "ultimate-dog-bag", "title": "Ultimate Dog Bag", "product": "HF-PWR-BAG-001"}]),
    ],
}
