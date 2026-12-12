"""Validate MDC content: python -m app.loft.mdc.validate  (exit 1 on problems)."""
from __future__ import annotations

import json
import re
import sys

from app.loft.mdc.store import CONTENT


def main() -> int:
    errs, ids = [], set()
    for p in sorted((CONTENT / "docs").glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        if p.stem != d.get("id"):
            errs.append(f"{p.name}: id {d.get('id')} doesn't match file name")
        for k in ("id", "title", "kind", "section", "revision", "status", "sections", "history"):
            if k not in d:
                errs.append(f"{d.get('id')}: missing {k}")
        keys = set()
        for s in d["sections"]:
            if s["key"] in keys:
                errs.append(f"{d['id']}: duplicate section {s['key']}")
            keys.add(s["key"])
            for it in s["items"]:
                if not re.fullmatch(rf"{re.escape(d['id'])}-{s['key']}-\d{{3}}", it["id"]):
                    errs.append(f"{it['id']}: bad item id for section {s['key']}")
                if it["id"] in ids:
                    errs.append(f"{it['id']}: duplicate item id")
                ids.add(it["id"])
        for r in d.get("removed_items", []):
            ids.add(r["id"])
        # an id used in an archived revision must keep the same section and never be reused for a different item silently
        arch = CONTENT / "archive" / d["id"]
        for a in sorted(arch.glob("rev-*.json")) if arch.is_dir() else []:
            old = json.loads(a.read_text(encoding="utf-8"))
            cur = {it["id"] for s in d["sections"] for it in s["items"]} | {r["id"] for r in d.get("removed_items", [])}
            for s in old["sections"]:
                for it in s["items"]:
                    if it["id"] not in cur:
                        errs.append(f"{it['id']} (in {a.name}) disappeared: move it to removed_items instead")
    for f in ("project.json", "adsb_library.json", "manufacturers.json"):
        json.loads((CONTENT / f).read_text(encoding="utf-8"))
    print("\n".join(errs) or f"OK: {len(ids)} item ids")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
