"""Load shop equipment (machines, specs, photos, manuals) from a JSON manifest.

    python -m app.mfg.equipment_import MEDIA_DIR [--manifest app/mfg/seed/shop_equipment_2026_12.json] [--apply]

MEDIA_DIR is the unzipped folder the manifest's photo/manual paths are relative to. Without --apply it
only reports what it would do. Safe to re-run: equipment is matched by code; details and specs are
updated to the manifest; a photo or manual already stored under the same name is skipped.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from sqlalchemy import select

DEFAULT_MANIFEST = Path(__file__).with_name("seed") / "shop_equipment_2026_12.json"


def run(media_dir: Path, manifest: Path, apply: bool) -> list[str]:
    import app.mfg.business_models  # noqa: F401  (register every mapped table before the first flush)
    import app.mfg.models  # noqa: F401
    import app.mfg.sales_models  # noqa: F401
    import app.mfg.work_order_models  # noqa: F401
    import app.models  # noqa: F401
    from app.database import SessionLocal
    from app.mfg.equipment_media import list_media, save_equipment, save_media
    from app.mfg.equipment_models import MfgEquipment

    data = json.loads(manifest.read_text(encoding="utf-8"))
    log: list[str] = []
    missing = [
        p for e in data["equipment"] for p in e["photos"] + [m[0] for m in e["manuals"]] if not (media_dir / p).is_file()
    ]
    if missing:
        raise SystemExit("Missing files in MEDIA_DIR:\n  " + "\n  ".join(missing))
    db = SessionLocal()
    try:
        for e in data["equipment"]:
            existing = db.scalar(select(MfgEquipment).where(MfgEquipment.code == e["code"]))
            fields = {k: e.get(k, "") for k in (
                "name", "category", "status", "manufacturer", "model", "machine_type", "needles", "gauge", "thread_size", "notes",
            )}
            action = "update" if existing else "create"
            log.append(f"{action:6s} {e['code']:7s} {e['name']}  ({len(e['photos'])} photos, {len(e['manuals'])} manuals)")
            if not apply:
                continue
            eq = save_equipment(db, e["code"] if existing else None, {**fields, "code": e["code"]})
            have = {m["name"] for kind in list_media(eq).values() for m in kind}
            seen: set[str] = set()
            for rel in e["photos"]:
                target = f"{Path(rel).stem}.jpg"
                if target in have:
                    continue
                save_media(eq, Path(rel).name, (media_dir / rel).read_bytes())
            for rel, as_name in e["manuals"]:
                blob = (media_dir / rel).read_bytes()
                digest = hashlib.sha256(blob).hexdigest()
                name = as_name or Path(rel).name
                if digest in seen or name in have:
                    continue
                seen.add(digest)
                save_media(eq, name, blob)
    finally:
        db.close()
    return log


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("media_dir", type=Path)
    ap.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    for line in run(args.media_dir, args.manifest, args.apply):
        print(line)
    print("Applied." if args.apply else "Dry run only. Re-run with --apply to load these.")


if __name__ == "__main__":
    main()
