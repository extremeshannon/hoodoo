"""The back ends this app serves, side by side: Forge (manufacturing) and Loft (parachute loft).

Each back end's name, brand, home page and menu toggle label live here and nowhere else, so either
one can be re-branded (or run on its own for another business) by changing this file or by pointing
BACKENDS_JSON at a JSON file with the same keys. Pages read these values; they don't hard-code them.
"""

from __future__ import annotations

import json
import os
from copy import deepcopy

DEFAULTS: dict[str, dict] = {
    "forge": {
        "key": "forge",
        "label": "Forge",
        "name": "Hoodoo Forge",
        "tagline": "Design | Build | Manufacture",
        "home": "/forge",
        "accent": "#FF7900",
        "accent_text": "#FFFFFF",
    },
    "loft": {
        "key": "loft",
        "label": "Loft",
        "name": "Here's Hopin It Opens",
        "short": "HHIO",
        "company": "HERE'S HOPIN<br>IT OPENS LLC",
        "tagline": "Parachute Loft · Wasilla, AK",
        "division": "Parachute Loft",
        "home": "/loft",
        "logo": "/loft/static/mascot.png",
        "logo_alt": "Here's Hopin It Opens polar bear",
        "accent": "#49B3D8",
        "accent_text": "#14232D",
    },
    # Get Out Aviation (the aircraft company). Only QR & Stock lives here for now; its own app comes with the
    # Get Out Aviation rebuild. Brand colours are placeholders until the mockup arrives.
    "goa": {
        "key": "goa",
        "label": "GOA",
        "name": "Get Out Aviation",
        "short": "GOA",
        "company": "GET OUT<br>AVIATION",
        "tagline": "Aircraft Parts & Hardware",
        "division": "Aviation",
        "home": "/goa/qr",
        "icon": "send",
        "accent": "#E0A526",
        "accent_text": "#14232D",
    },
}

ORDER = ["forge", "loft", "goa"]
COOKIE = "hf_side"


def _load() -> dict[str, dict]:
    data = deepcopy(DEFAULTS)
    path = os.getenv("BACKENDS_JSON")
    if path and os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            for key, over in (json.load(fh) or {}).items():
                data.setdefault(key, {"key": key}).update(over or {})
    return data


BACKENDS = _load()
BACKEND_LIST = [BACKENDS[k] for k in ORDER if k in BACKENDS]


def side_for_path(path: str) -> str | None:
    for b in BACKEND_LIST:
        home = b["home"]
        if path == home or path.startswith(home + "/"):
            return b["key"]
    return None
