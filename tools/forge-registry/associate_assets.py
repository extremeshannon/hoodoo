"""Associate the product-master assets Claude publishes (hoodoo-forge.asset-association.v1 manifests).

Per product: link the copied files (they already sit inside the authorized /Hoodoo Forge root), check every
SHA-256 against Claude's manifest, then publish one development manifest through the registry API so the
association is audited and idempotent. Files Claude lists as not copied are never touched.

Usage: associate_assets.py MANIFESTS.json [--dry-run]
MANIFESTS.json maps permanent id -> the product's asset-association manifest.
"""
import json
import os
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
from register_library import Api  # noqa: E402

ROOT = "/Hoodoo Forge/"
ROLE_BY_FOLDER = {
    "02_Patterns": "pattern", "03_CLO3D": "clo3d", "04_Artwork": "artwork", "07_Cutting": "cutting",
    "10_Website_Assets": "artwork", "10_Website Assets": "artwork", "11_Documents": "specification",
}
# Extensions the file categories do not list: filed under the closest governed category.
FALLBACK_CATEGORY = {"pds": 2, "plt": 2, "rld": 5, "fbx": 16}
DOCUMENT_CATEGORY = 15  # everything Claude files under 11_Documents is a document, whatever its extension
KEEP = ("work_state", "priority", "blocker", "folder_id", "source_reference", "note")


def role_for(asset):
    name = asset["legacy_filename"].lower()
    if name.endswith(".lbrn2"):
        return "lightburn"
    return ROLE_BY_FOLDER.get(asset.get("functional_folder"), "other")


def main(path, dry):
    manifests = json.load(open(path))
    api = Api("https://www.hoodooak.com", "cursor-registry",
              Path("/home/ubuntu/hoodoo-secrets/forge-command/cursor-registry.password").read_text().strip())
    totals = {"products": 0, "files": 0, "skipped_products": 0}
    for pid, manifest in sorted(manifests.items()):
        assets = [a for a in manifest["assets"] if str(a["status"]).startswith("COPIED")]
        if not assets:
            print(f"{pid}: nothing copied ({len([a for a in manifest['assets']])} listed) - left alone")
            totals["skipped_products"] += 1
            continue
        tag = pid.lower()
        spec = "/".join([ROOT + manifest["product_master_folder"].replace("\\", "/"), "00_Product Specification",
                         f"{pid}_R001_ALL_ASSET-ASSOCIATION-MANIFEST.json"])
        paths = [ROOT + a["copy_path"].replace("\\", "/") for a in assets] + [spec]
        if dry:
            print(f"{pid}: would link {len(paths)} files ({len(assets)} assets + manifest)")
            continue
        groups = {}
        for asset in assets:
            ext = asset["legacy_filename"].rsplit(".", 1)[-1].lower()
            category = DOCUMENT_CATEGORY if asset.get("functional_folder") == "11_Documents" and ext != "json" else FALLBACK_CATEGORY.get(ext)
            groups.setdefault(category, []).append(ROOT + asset["copy_path"].replace("\\", "/"))
        groups.setdefault(None, []).append(spec)
        for category, group in groups.items():
            body = {"paths": group, "tags": ["asset-association", manifest.get("association_batch", "").lower(), tag], "recursive": False}
            if category:
                body["category_id"] = category
            status, result = api.json("POST", "/api/mfg/dropbox/link", body)
            if status != 200 or result.get("errors"):
                sys.exit(f"{pid}: link failed {status} {json.dumps(result)[:300]}")
        status, rows = api.json("GET", f"/api/mfg/files?tag={tag}&limit=200")
        by_sha = {}
        for row in rows:
            by_sha.setdefault(row["latest"]["sha256"], []).append(row)
        entries, wrong = [], []
        for asset in assets:
            found = by_sha.get(asset["sha256"])
            if not found:  # linked before the product tag existed: look the file up by name, then by checksum
                status, named = api.json("GET", "/api/mfg/files?limit=200&q=" + urllib.parse.quote(asset["legacy_filename"]))
                found = [row for row in named if row["latest"]["sha256"] == asset["sha256"]]
            if not found:
                wrong.append(asset["legacy_filename"])
                continue
            entries.append({"version_id": found[0]["latest"]["id"], "sha256": asset["sha256"], "role": role_for(asset)})
        spec_rows = [r for r in rows if r["title"].endswith("ASSET-ASSOCIATION-MANIFEST.json")]
        if spec_rows:
            entries.append({"version_id": spec_rows[0]["latest"]["id"], "role": "specification"})
        if wrong:
            sys.exit(f"{pid}: {len(wrong)} files are missing or do not match Claude's SHA-256 and were not associated: {wrong[:5]}")
        unique = {(e["version_id"], e["role"]): e for e in entries}
        entries = list(unique.values())
        status, history = api.json("GET", f"/api/mfg/registry/allocations/{pid}/manifests")
        have = {item["version_id"] for item in history["files"]}
        entries = [e for e in entries if e["version_id"] not in have]
        if not entries:
            print(f"{pid}: already associated")
            continue
        development = sorted((m for m in history["manifests"] if m["kind"] == "development"), key=lambda m: m["sequence"])
        previous = development[-1]["payload"] if development else {}
        body = {"contract": "R001", "sequence": (development[-1]["sequence"] if development else 0) + 1,
                "product_revision": previous.get("product_revision", 1), "files": entries}
        body.update({key: previous[key] for key in KEEP if previous.get(key) is not None})
        status, result = api.json("PUT", f"/api/mfg/registry/allocations/{pid}/manifests/development", body)
        if status != 200:
            sys.exit(f"{pid}: manifest refused {status} {json.dumps(result)[:300]}")
        totals["products"] += 1
        totals["files"] += len(entries)
        print(f"{pid}: associated {len(entries)} files (manifest sequence {body['sequence']})")
    print(json.dumps(totals))


if __name__ == "__main__":
    main(sys.argv[1], "--dry-run" in sys.argv)
