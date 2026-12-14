"""Manufacturer line trim charts shown as web pages (Line Set Builder > Trim charts).

Each chart lives in trim_charts/<slug>.json and holds the values exactly as the
manufacturer prints them (Icarus decimal commas shown as points). The original
PDF copies are kept on the server only (MDC content/files, sign-in only).
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

DIR = Path(__file__).parent / "trim_charts"

# Charts we still need a PDF for. PD's site blocks server downloads, so these
# are listed with their official link until a copy is on file.
PENDING = [
    {"title": "PD Sabre2 97-170", "doc": "LTC-0057 Rev H",
     "url": "https://www.performancedesigns.com/_files/ugd/cc1125_679cb12021cf4c77803d3aa25b55c959.pdf"},
    {"title": "PD Sabre2 190-260", "doc": "LTC-0024 Rev F",
     "url": "https://www.performancedesigns.com/_files/ugd/cc1125_766593c2e66143bfa19725a386961450.pdf"},
    {"title": "PD Spectre 097-135", "doc": "PD trim chart",
     "url": "https://www.performancedesigns.com/_files/ugd/cc1125_863365c2141b4db28899bf82ba21cdee.pdf"},
    {"title": "PD Spectre 150-230", "doc": "LTC-0031 Rev I",
     "url": "https://www.performancedesigns.com/_files/ugd/cc1125_d073732c86aa48778c814f82043ef0fc.pdf"},
]


@lru_cache(maxsize=1)
def charts() -> dict[str, dict]:
    out = {}
    for p in sorted(DIR.glob("*.json")):
        c = json.loads(p.read_text())
        out[c["slug"]] = c
    return out


def get(slug: str) -> dict | None:
    return charts().get(slug)


def file_for(chart: dict, size: str | None) -> str | None:
    files = chart.get("files") or {}
    return files.get(size or "") or files.get("*") or (next(iter(files.values())) if files else None)


def _size(v) -> str | None:
    m = re.search(r"\d{2,3}", str(v or ""))
    return str(int(m.group(0))) if m else None


def for_rig(r: dict) -> dict | None:
    """Chart + size for a rig's main canopy, or None. Matches on make, model and a charted size."""
    mfr = (r.get("main_mfr") or "").lower()
    model = (r.get("main_model") or r.get("canopy_main") or "").lower()
    size = _size(r.get("main_size_sqft") or r.get("main_size"))
    if not model or not size:
        return None
    for c in charts().values():
        m = c.get("match") or {}
        if mfr and not any(k in mfr for k in m.get("mfr", [])):
            continue
        if not any(k in model for k in m.get("model", [])):
            continue
        sizes = [str(s) for s in m.get("sizes", c["sizes"])]
        if size in sizes:
            return {"chart": c, "size": size, "label": c["size_label"].format(size=size),
                    "url": f"/loft/line-sets/trim-charts/{c['slug']}?size={size}",
                    "pdf": f"/loft/mdc/file/{file_for(c, size)}" if file_for(c, size) else None}
    return None
