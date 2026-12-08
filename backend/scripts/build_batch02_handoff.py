#!/usr/bin/env python3
"""Crawl BATCH02 Dropbox folders and emit BATCH-02_HANDOFF.json (sha256 verified)."""

from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

from app.database import SessionLocal
from app.mfg.connections import client_for

ROOT = "/Hoodoo Forge/Product Masters/APP - Apparel"

SPECS: dict[str, dict] = {
    "RAG-Y-QRT": {
        "product_name": "Youth Raglan 3/4 Sleeve Tee",
        "sizes": "YXS-YXL",
        "body_standard": "HF-STD-004",
        "design": {"theme": "Altimeter", "story": "Skydiving altimeter dial rings, ticks and altitude colour arcs."},
        "issues": ["SIZE CHART ON HOLD (fit flag) — web still shows chart per owner 2026-12-08"],
    },
    "RAG-Y-SS": {
        "product_name": "Youth Raglan Short Sleeve Tee",
        "sizes": "YXS-YXL",
        "body_standard": "HF-STD-004",
        "design": {"theme": "Wingsuit Streak", "story": "Neon speed streaks on a night sky."},
        "issues": ["SIZE CHART ON HOLD (grading flag) — web still shows chart per owner 2026-12-08"],
    },
    "SET-M-QRT": {
        "product_name": "Men's Set-In 3/4 Sleeve Shirt",
        "sizes": "XS-5XL",
        "body_standard": "HF-STD-002",
        "design": {"theme": "Rivet Plate", "story": "Steel diamond plate with rivet seams and a forge-orange stripe."},
        "issues": [],
    },
    "SET-K-SS": {
        "product_name": "Kids Set-In Short Sleeve Shirt",
        "sizes": "YXS-YXL",
        "body_standard": "HF-STD-004",
        "design": {"theme": "Sockeye Run", "story": "Red sockeye salmon swimming upstream through green water."},
        "issues": ["SIZE CHART ON HOLD (fit flag) — web still shows chart per owner 2026-12-08"],
    },
    "SET-K-QRT": {
        "product_name": "Kids Set-In 3/4 Sleeve Shirt",
        "sizes": "YXS-YXL",
        "body_standard": "HF-STD-004 (Boy R)",
        "design": {"theme": "North Star", "story": "The Big Dipper and the North Star in gold on deep navy."},
        "issues": ["size chart HOLD (fit) — web still shows chart per owner 2026-12-08"],
    },
    "SET-K-LS": {
        "product_name": "Kids Set-In Long Sleeve Shirt",
        "sizes": "YXS-YXL",
        "body_standard": "HF-STD-004 (Boy R)",
        "design": {"theme": "Trail Mush", "story": "A winding snow trail with sled-dog paw tracks."},
        "issues": ["size chart HOLD (fit) — web still shows chart per owner 2026-12-08"],
    },
    "SET-W-SS": {
        "product_name": "Women's Set-In Short Sleeve Shirt",
        "sizes": "XS-3XL",
        "body_standard": "HF-STD-003",
        "design": {"theme": "Bore Tide", "story": "Layered teal wave bands of the Turnagain Arm bore tide."},
        "issues": ["size chart HOLD (fit/grading) — web still shows chart per owner 2026-12-08"],
    },
    "SET-W-QRT": {
        "product_name": "Women's Set-In 3/4 Sleeve Shirt",
        "sizes": "XS-3XL",
        "body_standard": "HF-STD-003",
        "design": {"theme": "Spruce Line", "story": "Black spruce silhouettes against an Alaska dusk sky."},
        "issues": ["size chart HOLD (fit/grading) — web still shows chart per owner 2026-12-08"],
    },
    "SET-W-LS": {
        "product_name": "Women's Set-In Long Sleeve Shirt",
        "sizes": "XS-3XL",
        "body_standard": "HF-STD-003",
        "design": {"theme": "Hoodoo Tartan", "story": "A Hoodoo Forge tartan in burgundy, charcoal and forge orange."},
        "issues": ["size chart HOLD (fit/grading) — web still shows chart per owner 2026-12-08"],
    },
    "RAG-W-QRT-ST": {
        "product_name": "Women's Raglan 3/4 Sleeve Shirt-Tail Tee",
        "sizes": "6-16",
        "body_standard": "HF-STD-003 (not mapped - see issues)",
        "design": {"theme": "Barnstormer", "story": "Vintage biplane tail stripes in red, cream and navy."},
        "issues": ["size chart HOLD (size map) — web still shows chart per owner 2026-12-08", "Scoop neckline — Crew/V-neck/Blunt not patterned"],
    },
    "HDY-W": {
        "product_name": "Women's Pullover Hoodie",
        "sizes": "XS-3XL",
        "body_standard": "HF-STD-003",
        "design": {"theme": "Redoubt Strata", "story": "Volcanic ash and rock layers with drifting ash."},
        "issues": ["Kangaroo pocket not in pattern — pending owner"],
    },
    "HDY-Y": {
        "product_name": "Youth Pullover Hoodie",
        "sizes": "YXS-YXL",
        "body_standard": "HF-STD-004 (Boy R)",
        "design": {"theme": "Forged Mail", "story": "Interlocking forged rings like chainmail."},
        "issues": ["Kangaroo pocket not in pattern — pending owner"],
    },
}

FABRIC_TSH = "Polyester jersey knit, all-over dye-sublimation (same as HF-APP-TSH-005); collar self fabric, printed."
FABRIC_HDY = "Polyester fleece, all-over dye-sublimation; cuffs, waistband and hood self fabric, printed (owner decision BATCH-01)."


def _visibility(name: str) -> str:
    upper = name.upper()
    if "SIZE-CHART-CUSTOMER" in upper and name.endswith(".json"):
        return "public"
    if "3D-GHOST" in upper and name.lower().endswith(".png"):
        return "public"
    return "internal"


PERMANENT_BY_KEY = {
    "RAG-Y-QRT": "HF-APP-TSH-013",
    "RAG-Y-SS": "HF-APP-TSH-014",
    "SET-M-QRT": "HF-APP-TSH-015",
    "SET-K-SS": "HF-APP-TSH-016",
    "SET-K-QRT": "HF-APP-TSH-017",
    "SET-K-LS": "HF-APP-TSH-018",
    "SET-W-SS": "HF-APP-TSH-019",
    "SET-W-QRT": "HF-APP-TSH-020",
    "SET-W-LS": "HF-APP-TSH-021",
    "RAG-W-QRT-ST": "HF-APP-TSH-022",
    "HDY-W": "HF-APP-HDY-002",
    "HDY-Y": "HF-APP-HDY-003",
}


def _folder_for_key(client, key: str) -> str:
    permanent = PERMANENT_BY_KEY.get(key)
    if permanent:
        for entry in client.list_folder(ROOT):
            name = entry.get("name") or ""
            if name.startswith(f"{permanent} -") and entry.get(".tag") == "folder":
                return entry.get("path_display") or f"{ROOT}/{name}"
    prefix = f"_PENDING-ID BATCH02-{key} -"
    for entry in client.list_folder(ROOT):
        name = entry.get("name") or ""
        if name.startswith(prefix):
            return entry.get("path_display") or f"{ROOT}/{name}"
    raise FileNotFoundError(f"No Dropbox folder for BATCH02-{key}")


def main() -> int:
    db = SessionLocal()
    try:
        client = client_for(db, "manufacturing")
    finally:
        db.close()

    products = []
    for key, spec in SPECS.items():
        folder = _folder_for_key(client, key)
        entries = client.list_folder(folder, recursive=True)
        files = []
        for entry in sorted(entries, key=lambda e: e.get("path_display") or ""):
            if entry.get(".tag") != "file":
                continue
            path = entry.get("path_display") or ""
            name = path.rsplit("/", 1)[-1]
            raw = b"".join(client.download_id(entry["id"], entry["rev"]))
            digest = hashlib.sha256(raw).hexdigest()
            files.append(
                {
                    "name": name,
                    "dropbox": path,
                    "sha256": digest,
                    "visibility": _visibility(name),
                }
            )
        fabric = FABRIC_HDY if key.startswith("HDY") else FABRIC_TSH
        products.append(
            {
                "key": key,
                "product_name": spec["product_name"],
                "id": "PENDING (allocate HF-APP id)",
                "sizes": spec["sizes"],
                "body_standard": spec["body_standard"],
                "fabric": fabric,
                "construction": "See CURSOR_PROMPT BATCH-02 for construction notes.",
                "design": spec["design"],
                "issues": spec.get("issues", []),
                "files": files,
            }
        )
        print(f"{key}: {len(files)} files", file=sys.stderr)

    handoff = {
        "batch": "BATCH-02",
        "generated": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "status": "web concept only",
        "products": products,
    }
    out_dir = Path(__file__).resolve().parents[1] / "data" / "cursor"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "BATCH-02_HANDOFF.json"
    out_path.write_text(json.dumps(handoff, indent=2) + "\n", encoding="utf-8")
    docs = out_dir.parents[1] / "docs" / "hoodoo-forge" / "cursor" / "BATCH-02_HANDOFF.json"
    if docs.parent.is_dir():
        docs.write_text(out_path.read_text(encoding="utf-8"), encoding="utf-8")
    digest = hashlib.sha256(out_path.read_bytes()).hexdigest()
    print(json.dumps({"path": str(out_path), "sha256": digest, "products": len(products)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())