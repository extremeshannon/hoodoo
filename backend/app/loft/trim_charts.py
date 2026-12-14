"""Manufacturer line trim charts shown as web pages (Line Set Builder > Trim charts).

Each chart lives in trim_charts/<slug>.json and holds the values exactly as the
manufacturer prints them (Icarus decimal commas shown as points). The original
PDF copies are kept on the server only (MDC content/files, sign-in only).
"""
from __future__ import annotations

import json
import re
from urllib.parse import quote
from functools import lru_cache
from pathlib import Path

DIR = Path(__file__).parent / "trim_charts"

PENDING: list[dict] = []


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


def _key_for(c: dict, size: str) -> str | None:
    for k in c["sizes"]:
        m = re.findall(r"\d{2,4}", k)
        if (m and str(int(m[0])) == size) or k == size:
            return k
    return None


def for_rig(r: dict) -> dict | None:
    """Chart + size for a rig's main canopy, or None. Matches on make, model and a charted size."""
    mfr = (r.get("main_mfr") or "").lower()
    model = " " + (r.get("main_model") or r.get("canopy_main") or "").lower() + " "
    size = _size(r.get("main_size_sqft") or r.get("main_size"))
    if not model.strip() or not size:
        return None
    for c in sorted(charts().values(), key=lambda c: (bool(c.get("pdf_only")), bool(c.get("legacy")))):
        m = c.get("match") or {}
        if mfr and m.get("mfr") and not any(k in mfr for k in m["mfr"]):
            continue
        if not any(k in model for k in m.get("model", [])):
            continue
        if any(k in model for k in m.get("exclude", [])) or not all(k in model for k in m.get("require", [])):
            continue
        sizes = [str(s) for s in m.get("sizes", c["sizes"])]
        if size in sizes:
            key = _key_for(c, size) or size
            return {"chart": c, "size": key, "label": c.get("size_label", "{size}").format(size=key),
                    "url": f"/loft/line-sets/trim-charts/{c['slug']}?size={quote(key)}",
                    "pdf": f"/loft/mdc/file/{file_for(c, key)}" if file_for(c, key) else None}
    return None


def grouped() -> list[tuple[str, list[dict]]]:
    """Charts for the index page: by manufacturer, current before legacy."""
    out: dict[str, list[dict]] = {}
    for c in charts().values():
        g = c["manufacturer"] + (" · legacy canopies" if c.get("legacy") else "")
        out.setdefault(g, []).append(c)
    for v in out.values():
        v.sort(key=lambda c: (c.get("kind") != "main", c["title"]))
    return sorted(out.items(), key=lambda kv: (kv[0].endswith("legacy canopies"), kv[0]))
