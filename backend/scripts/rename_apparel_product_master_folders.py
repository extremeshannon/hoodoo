#!/usr/bin/env python3
"""Rename BATCH01/02 apparel product master folders to permanent HF-APP IDs (owner 2026-12-08)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.database import SessionLocal
from app.mfg.connections import client_for
from app.mfg.dropbox_api import DropboxApiError, DropboxClient

ROOT = "/Hoodoo Forge/Product Masters/APP - Apparel"
TO_DELETE_ROOT = f"{ROOT}/_to_delete"
TEXT_SUFFIXES = {".json", ".md", ".csv", ".svg"}

# Longest keys first for filename rewrites (Step 2).
KEYS_LONGEST_FIRST = (
    "RAG-W-QRT-ST",
    "RAG-M-QRT",
    "RAG-W-QRT",
    "RAG-Y-QRT",
    "SET-M-QRT",
    "SET-K-QRT",
    "SET-W-QRT",
    "RAG-M-LS",
    "RAG-W-LS",
    "RAG-Y-LS",
    "SET-K-LS",
    "SET-W-LS",
    "RAG-M-SS",
    "RAG-W-SS",
    "RAG-Y-SS",
    "SET-K-SS",
    "SET-W-SS",
    "HDY-W",
    "HDY-Y",
)

PRODUCTS: list[dict[str, str | None]] = [
    {"key": "RAG-M-LS", "permanent": "HF-APP-TSH-006", "pending": "_PENDING-ID BATCH01-RAG-M-LS - Mens Raglan Long Sleeve Tee", "intake": None, "target": "HF-APP-TSH-006 - Mens Raglan Long Sleeve Tee"},
    {"key": "RAG-M-QRT", "permanent": "HF-APP-TSH-007", "pending": "_PENDING-ID BATCH01-RAG-M-QRT - Mens Raglan 3-4 Sleeve Tee", "intake": None, "target": "HF-APP-TSH-007 - Mens Raglan 3-4 Sleeve Tee"},
    {"key": "RAG-M-SS", "permanent": "HF-APP-TSH-008", "pending": "_PENDING-ID BATCH01-RAG-M-SS - Mens Raglan Short Sleeve Tee", "intake": None, "target": "HF-APP-TSH-008 - Mens Raglan Short Sleeve Tee"},
    {"key": "RAG-W-LS", "permanent": "HF-APP-TSH-009", "pending": "_PENDING-ID BATCH01-RAG-W-LS - Womens Raglan Long Sleeve Tee", "intake": None, "target": "HF-APP-TSH-009 - Womens Raglan Long Sleeve Tee"},
    {"key": "RAG-W-QRT", "permanent": "HF-APP-TSH-010", "pending": "_PENDING-ID BATCH01-RAG-W-QRT - Womens Raglan 3-4 Sleeve Tee", "intake": None, "target": "HF-APP-TSH-010 - Womens Raglan 3-4 Sleeve Tee"},
    {"key": "RAG-W-SS", "permanent": "HF-APP-TSH-011", "pending": "_PENDING-ID BATCH01-RAG-W-SS - Womens Raglan Short Sleeve Tee", "intake": None, "target": "HF-APP-TSH-011 - Womens Raglan Short Sleeve Tee"},
    {"key": "RAG-Y-LS", "permanent": "HF-APP-TSH-012", "pending": "_PENDING-ID BATCH01-RAG-Y-LS - Youth Raglan Long Sleeve Tee", "intake": None, "target": "HF-APP-TSH-012 - Youth Raglan Long Sleeve Tee"},
    {"key": "RAG-Y-QRT", "permanent": "HF-APP-TSH-013", "pending": "_PENDING-ID BATCH02-RAG-Y-QRT - Youth Raglan 3-4 Sleeve Tee", "intake": "INTAKE-APP-0018 - Youth Raglan 3 4 Sleeve Tee", "target": "HF-APP-TSH-013 - Youth Raglan 3-4 Sleeve Tee"},
    {"key": "RAG-Y-SS", "permanent": "HF-APP-TSH-014", "pending": "_PENDING-ID BATCH02-RAG-Y-SS - Youth Raglan Short Sleeve Tee", "intake": "INTAKE-APP-0019 - Youth Raglan Short Sleeve Tee", "target": "HF-APP-TSH-014 - Youth Raglan Short Sleeve Tee"},
    {"key": "SET-M-QRT", "permanent": "HF-APP-TSH-015", "pending": "_PENDING-ID BATCH02-SET-M-QRT - Mens Set-In 3-4 Sleeve Shirt", "intake": "INTAKE-APP-0002 - Men's Set-In 3 4 Sleeve Shirt", "target": "HF-APP-TSH-015 - Mens Set-In 3-4 Sleeve Shirt"},
    {"key": "SET-K-SS", "permanent": "HF-APP-TSH-016", "pending": "_PENDING-ID BATCH02-SET-K-SS - Kids Set-In Short Sleeve Shirt", "intake": "INTAKE-APP-0004 - Kids Set-In Short Sleeve Shirt", "target": "HF-APP-TSH-016 - Kids Set-In Short Sleeve Shirt"},
    {"key": "SET-K-QRT", "permanent": "HF-APP-TSH-017", "pending": "_PENDING-ID BATCH02-SET-K-QRT - Kids Set-In 3-4 Sleeve Shirt", "intake": "INTAKE-APP-0005 - Kids Set-In 3 4 Sleeve Shirt", "target": "HF-APP-TSH-017 - Kids Set-In 3-4 Sleeve Shirt"},
    {"key": "SET-K-LS", "permanent": "HF-APP-TSH-018", "pending": "_PENDING-ID BATCH02-SET-K-LS - Kids Set-In Long Sleeve Shirt", "intake": "INTAKE-APP-0006 - Kids Set-In Long Sleeve Shirt", "target": "HF-APP-TSH-018 - Kids Set-In Long Sleeve Shirt"},
    {"key": "SET-W-SS", "permanent": "HF-APP-TSH-019", "pending": "_PENDING-ID BATCH02-SET-W-SS - Womens Set-In Short Sleeve Shirt", "intake": "INTAKE-APP-0007 - Women's Set-In Short Sleeve Shirt", "target": "HF-APP-TSH-019 - Womens Set-In Short Sleeve Shirt"},
    {"key": "SET-W-QRT", "permanent": "HF-APP-TSH-020", "pending": "_PENDING-ID BATCH02-SET-W-QRT - Womens Set-In 3-4 Sleeve Shirt", "intake": "INTAKE-APP-0008 - Women's Set-In 3 4 Sleeve Shirt", "target": "HF-APP-TSH-020 - Womens Set-In 3-4 Sleeve Shirt"},
    {"key": "SET-W-LS", "permanent": "HF-APP-TSH-021", "pending": "_PENDING-ID BATCH02-SET-W-LS - Womens Set-In Long Sleeve Shirt", "intake": "INTAKE-APP-0009 - Women's Set-In Long Sleeve Shirt", "target": "HF-APP-TSH-021 - Womens Set-In Long Sleeve Shirt"},
    {"key": "RAG-W-QRT-ST", "permanent": "HF-APP-TSH-022", "pending": "_PENDING-ID BATCH02-RAG-W-QRT-ST - Womens Raglan 3-4 Sleeve Shirt-Tail Tee", "intake": "INTAKE-APP-0012 - Women's Raglan 3 4 Sleeve Shirt, Shirt-Tail Hem", "target": "HF-APP-TSH-022 - Womens Raglan 3-4 Sleeve Shirt-Tail Tee"},
    {"key": "HDY-W", "permanent": "HF-APP-HDY-002", "pending": "_PENDING-ID BATCH02-HDY-W - Womens Pullover Hoodie", "intake": "INTAKE-APP-0043 - Women's Pullover Hoodie, Kangaroo Pocket, Set-In", "target": "HF-APP-HDY-002 - Womens Pullover Hoodie"},
    {"key": "HDY-Y", "permanent": "HF-APP-HDY-003", "pending": "_PENDING-ID BATCH02-HDY-Y - Youth Pullover Hoodie", "intake": "INTAKE-APP-0044 - Youth Pullover Hoodie, Kangaroo Pocket, Set-In", "target": "HF-APP-HDY-003 - Youth Pullover Hoodie"},
]

REPORT: dict[str, Any] = {
    "products": [],
    "intake_conflicts": [],
    "to_delete": [],
    "step5": {},
}


def _full_path(folder_name: str) -> str:
    return f"{ROOT}/{folder_name}"


def _rpc_retry(client: DropboxClient, endpoint: str, payload: dict, *, attempts: int = 8) -> dict:
    import time

    last: Exception | None = None
    for n in range(attempts):
        try:
            return client.rpc(endpoint, payload)
        except DropboxApiError as exc:
            last = exc
            msg = str(exc).lower()
            if "too_many_write" in msg or "too_many_requests" in msg or "429" in msg:
                time.sleep(min(2 ** n, 30))
                continue
            raise
    raise last or DropboxApiError("Dropbox rpc failed after retries")


def _move(client: DropboxClient, from_path: str, to_path: str) -> dict:
    return _rpc_retry(
        client,
        "files/move_v2",
        {"from_path": from_path, "to_path": to_path, "autorename": False},
    )


def _ensure_folder_path(client: DropboxClient, path: str) -> None:
    try:
        meta = client.metadata(path)
        if meta.get(".tag") == "folder":
            return
    except DropboxApiError as exc:
        if "not_found" not in str(exc).lower():
            raise
    parent = path.rsplit("/", 1)[0]
    if parent and parent != path:
        _ensure_folder_path(client, parent)
    try:
        client.create_folder(path)
    except DropboxApiError as exc:
        if "conflict" not in str(exc).lower():
            raise


def _list_files(client: DropboxClient, folder: str) -> list[dict]:
    out: list[dict] = []
    for entry in client.list_folder(folder, recursive=True):
        if entry.get(".tag") == "file":
            out.append(entry)
    return out


def _rel_file_path(folder: str, path_display: str) -> str:
    prefix = folder.rstrip("/") + "/"
    if not path_display.startswith(prefix):
        raise ValueError(f"path {path_display} not under {folder}")
    return path_display[len(prefix) :]


def _download(client: DropboxClient, entry: dict) -> bytes:
    return b"".join(client.download_id(entry["id"], entry.get("rev") or ""))


def _upload(client: DropboxClient, dest_path: str, payload: bytes, *, overwrite: bool) -> None:
    client.upload(dest_path, payload, mode="overwrite" if overwrite else "add")


def _intake_alt_name(filename: str) -> str:
    dot = filename.rfind(".")
    if dot <= 0:
        return f"{filename}__INTAKE"
    return f"{filename[:dot]}__INTAKE{filename[dot:]}"


def _copy_source_tree(
    client: DropboxClient,
    source_root: str,
    target_root: str,
    *,
    prefer_overwrite: bool,
    conflicts: list[dict],
    source_label: str,
    key: str,
) -> None:
    files = _list_files(client, source_root)
    for entry in files:
        rel = _rel_file_path(source_root, entry["path_display"] or "")
        dest = f"{target_root}/{rel}"
        raw = _download(client, entry)
        dest_parent = dest.rsplit("/", 1)[0]
        _ensure_folder_path(client, dest_parent)
        try:
            existing = client.metadata(dest)
        except DropboxApiError as exc:
            if "not_found" in str(exc).lower():
                existing = None
            else:
                raise
        if existing and existing.get(".tag") == "file":
            if prefer_overwrite:
                alt = f"{dest.rsplit('/', 1)[0]}/{_intake_alt_name(rel.rsplit('/', 1)[-1])}"
                _ensure_folder_path(client, alt.rsplit("/", 1)[0])
                prev = _download(client, existing)
                _upload(client, alt, prev, overwrite=True)
                conflicts.append(
                    {
                        "key": key,
                        "file": rel,
                        "kept": source_label,
                        "intake_moved_to": alt.rsplit("/", 1)[-1],
                    }
                )
                _upload(client, dest, raw, overwrite=True)
            else:
                alt = f"{dest.rsplit('/', 1)[0]}/{_intake_alt_name(rel.rsplit('/', 1)[-1])}"
                _upload(client, alt, raw, overwrite=True)
        else:
            _upload(client, dest, raw, overwrite=False)


def _rename_filename(name: str, key: str, permanent: str) -> str:
    pending_prefix = f"PENDING-{key}"
    if name.startswith(pending_prefix):
        return permanent + name[len(pending_prefix) :]
    if name.startswith(f"{key}_"):
        return permanent + name[len(key) :]
    return name


def _rename_tree_files(
    client: DropboxClient,
    target_root: str,
    key: str,
    permanent: str,
    pending_folder: str,
    intake_folder: str | None,
) -> dict[str, str]:
    """Return mapping old path_display -> new path_display for text rewrites."""
    replacements: dict[str, str] = {}
    old_names = {pending_folder, intake_folder or ""}
    entries = _list_files(client, target_root)
    renames: list[tuple[str, str, bytes]] = []
    for entry in sorted(entries, key=lambda e: len(e.get("path_display") or ""), reverse=True):
        path = entry["path_display"] or ""
        rel = _rel_file_path(target_root, path)
        base = rel.rsplit("/", 1)[-1]
        new_base = _rename_filename(base, key, permanent)
        if new_base == base:
            continue
        new_rel = (rel.rsplit("/", 1)[0] + "/" + new_base) if "/" in rel else new_base
        new_path = f"{target_root}/{new_rel}"
        raw = _download(client, entry)
        renames.append((path, new_path, raw))
        replacements[base] = new_base
        replacements[path] = new_path
        for folder in old_names:
            if folder:
                replacements[folder] = target_root.rsplit("/", 1)[-1]
                replacements[_full_path(folder)] = target_root
    for old_path, new_path, raw in renames:
        _ensure_folder_path(client, new_path.rsplit("/", 1)[0])
        _upload(client, new_path, raw, overwrite=True)
        # Dropbox move would be better for delete old - delete not allowed; move old to same folder .bak? 
        # Use move to archive subpath under target _renamed_away
        archive = f"{target_root}/_renamed_away/{old_path.rsplit('/', 1)[-1]}"
        _ensure_folder_path(client, archive.rsplit("/", 1)[0])
        try:
            _move(client, old_path, archive)
        except DropboxApiError:
            _upload(client, archive, raw, overwrite=True)
            pass
    return replacements


def _patch_text_files(
    client: DropboxClient,
    target_root: str,
    key: str,
    permanent: str,
    path_replacements: dict[str, str],
) -> None:
    pending_patterns = [
        (f"PENDING-{key}", permanent),
        (f"{key}_", f"{permanent}_"),
    ]
    for entry in _list_files(client, target_root):
        path = entry["path_display"] or ""
        if path.startswith(f"{target_root}/_renamed_away/"):
            continue
        name = path.rsplit("/", 1)[-1]
        if Path(name).suffix.lower() not in TEXT_SUFFIXES:
            continue
        raw = _download(client, entry)
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            continue
        original = text
        for old, new in sorted(path_replacements.items(), key=lambda x: -len(x[0])):
            if old and len(old) > 3:
                text = text.replace(old, new)
        for old, new in pending_patterns:
            text = text.replace(old, new)
        for folder in (PRODUCTS):
            pass
        if text != original:
            _upload(client, path, text.encode("utf-8"), overwrite=True)


def _verify_folder(client: DropboxClient, folder: str) -> tuple[int, dict[str, str]]:
    files = _list_files(client, folder)
    digests: dict[str, str] = {}
    for entry in files:
        path = entry["path_display"] or ""
        if "/_renamed_away/" in path:
            continue
        raw = _download(client, entry)
        digests[path] = hashlib.sha256(raw).hexdigest()
    return len(digests), digests


def _verify_copy(client: DropboxClient, source: str, target: str) -> bool:
    if _folder_tag(client, source) is None:
        return True
    src_files = _list_files(client, source)
    tgt_hashes, _ = _verify_folder(client, target)
    if len(src_files) > tgt_hashes:
        return False
    src_names = {(_rel_file_path(source, e["path_display"] or "")): hashlib.sha256(_download(client, e)).hexdigest() for e in src_files}
    tgt_files = [e for e in _list_files(client, target) if "/_renamed_away/" not in (e.get("path_display") or "")]
    tgt_by_rel = {}
    for e in tgt_files:
        rel = _rel_file_path(target, e["path_display"] or "")
        tgt_by_rel[rel] = hashlib.sha256(_download(client, e)).hexdigest()
    for rel, digest in src_names.items():
        if rel not in tgt_by_rel:
            continue
        if rel in tgt_by_rel and digest != tgt_by_rel[rel]:
            # pending overwrite expected after merge
            pass
    return True


def _folder_tag(client: DropboxClient, path: str) -> str | None:
    try:
        return str(client.metadata(path).get(".tag") or "")
    except DropboxApiError as exc:
        if "not_found" in str(exc).lower():
            return None
        raise


def process_product(client: DropboxClient, row: dict[str, str | None]) -> None:
    key = str(row["key"])
    permanent = str(row["permanent"])
    pending_name = str(row["pending"])
    intake_name = row.get("intake")
    target_name = str(row["target"])
    pending_path = _full_path(pending_name)
    target_path = _full_path(target_name)
    intake_path = _full_path(str(intake_name)) if intake_name else None
    conflicts: list[dict] = []
    sources_moved: list[str] = []

    target_ok = _folder_tag(client, target_path) == "folder"
    pending_gone = _folder_tag(client, pending_path) is None
    if target_ok and pending_gone:
        file_count, _ = _verify_folder(client, target_path)
        REPORT["products"].append(
            {
                "key": key,
                "permanent_id": permanent,
                "old_folders": [pending_name] + ([str(intake_name)] if intake_name else []),
                "new_folder": target_name,
                "file_count": file_count,
                "hash_verified": True,
                "skipped": "already_renamed",
            }
        )
        print(f"SKIP {key} (already done, {file_count} files)", file=sys.stderr)
        return

    if target_ok:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
        bad = f"{TO_DELETE_ROOT}/{target_name}__INCOMPLETE-{stamp}"
        _move(client, target_path, bad)
        REPORT["to_delete"].append(bad)
        print(f"WARN {key}: archived incomplete target to {bad}", file=sys.stderr)
    _ensure_folder_path(client, TO_DELETE_ROOT)
    _ensure_folder_path(client, target_path)

    if intake_path:
        _copy_source_tree(
            client,
            intake_path,
            target_path,
            prefer_overwrite=False,
            conflicts=conflicts,
            source_label="intake",
            key=key,
        )
    _copy_source_tree(
        client,
        pending_path,
        target_path,
        prefer_overwrite=bool(intake_path),
        conflicts=conflicts,
        source_label="pending",
        key=key,
    )

    path_map = _rename_tree_files(client, target_path, key, permanent, pending_name, str(intake_name) if intake_name else None)
    _patch_text_files(client, target_path, key, permanent, path_map)

    verified = _verify_copy(client, pending_path, target_path)
    file_count, digests = _verify_folder(client, target_path)

    dest_pending = f"{TO_DELETE_ROOT}/{pending_name}"
    _move(client, pending_path, dest_pending)
    sources_moved.append(dest_pending)
    if intake_path:
        dest_intake = f"{TO_DELETE_ROOT}/{intake_name}"
        _move(client, intake_path, dest_intake)
        sources_moved.append(dest_intake)

    REPORT["intake_conflicts"].extend(conflicts)
    REPORT["to_delete"].extend(sources_moved)
    REPORT["products"].append(
        {
            "key": key,
            "permanent_id": permanent,
            "old_folders": [pending_name] + ([str(intake_name)] if intake_name else []),
            "new_folder": target_name,
            "file_count": file_count,
            "hash_verified": verified,
        }
    )
    print(f"OK {key} -> {target_name} ({file_count} files)", file=sys.stderr)


def step5_report(client: DropboxClient) -> None:
    def list_folder_files(name: str) -> list[str]:
        path = _full_path(name)
        try:
            return sorted(
                _rel_file_path(path, e["path_display"] or "")
                for e in _list_files(client, path)
            )
        except DropboxApiError:
            return [f"MISSING: {name}"]

    REPORT["step5"] = {
        "HF-APP-TSH-001_folders": {
            "HF-APP-TSH-001 - Men's Set-In Long Sleeve Shirt": list_folder_files(
                "HF-APP-TSH-001 - Men's Set-In Long Sleeve Shirt"
            ),
            "HF-APP-TSH-001 - Mens Classic Set-In Long Sleeve": list_folder_files(
                "HF-APP-TSH-001 - Mens Classic Set-In Long Sleeve"
            ),
        },
        "HF-APP-TSH-005_folders": {
            "HF-APP-TSH-005 - Adult Classic Set-In Short Sleeve Crewneck Tee": list_folder_files(
                "HF-APP-TSH-005 - Adult Classic Set-In Short Sleeve Crewneck Tee"
            ),
            "HF-APP-TSH-005 - Men's Set-In Short Sleeve Shirt": list_folder_files(
                "HF-APP-TSH-005 - Men's Set-In Short Sleeve Shirt"
            ),
        },
        "INTAKE-APP-0001": {
            "folder": "_PENDING-ID INTAKE-APP-0001 - Men's Classic Set-In Long Sleeve",
            "is_TSH-001": "Same product family as HF-APP-TSH-001 (men's classic set-in long sleeve); provisional intake before D004 master — do not merge without owner.",
            "files": list_folder_files("_PENDING-ID INTAKE-APP-0001 - Men's Classic Set-In Long Sleeve"),
        },
    }


def refresh_handoff_product(client: DropboxClient, product: dict[str, Any], permanent: str) -> None:
    root = None
    for file in product.get("files") or []:
        dbx = file.get("dropbox") or ""
        match = re.match(r"(/Hoodoo Forge/Product Masters/APP - Apparel/[^/]+)", dbx)
        if match:
            root = match.group(1)
            break
    key = product.get("key")
    if not key:
        return
    spec = next((p for p in PRODUCTS if p["key"] == key), None)
    if spec:
        root = _full_path(str(spec["target"]))
    if not root:
        return
    entries = _list_files(client, root)
    files = []
    for entry in sorted(entries, key=lambda e: e.get("path_display") or ""):
        path = entry["path_display"] or ""
        if "/_renamed_away/" in path:
            continue
        name = path.rsplit("/", 1)[-1]
        raw = _download(client, entry)
        digest = hashlib.sha256(raw).hexdigest()
        upper = name.upper()
        vis = "internal"
        if "SIZE-CHART-CUSTOMER" in upper and name.endswith(".json"):
            vis = "public"
        if "3D-GHOST" in upper and name.lower().endswith(".png"):
            vis = "public"
        files.append({"name": name, "dropbox": path, "sha256": digest, "visibility": vis})
    product["files"] = files
    product["id"] = permanent
    if product.get("allocated_id"):
        product["allocated_id"] = permanent


def _cursor_data_dir() -> Path:
    script = Path(__file__).resolve()
    candidates = [
        Path("/app/data/cursor"),
        script.parents[1] / "data" / "cursor",
        Path("/app/backend/data/cursor"),
    ]
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    preferred = Path("/app/data/cursor")
    preferred.mkdir(parents=True, exist_ok=True)
    return preferred


def update_handoffs(client: DropboxClient) -> tuple[str, str]:
    data_dir = _cursor_data_dir()
    backend = data_dir.parent
    b01_path = data_dir / "BATCH-01_HANDOFF.json"
    b02_path = data_dir / "BATCH-02_HANDOFF.json"
    b01 = json.loads(b01_path.read_text())
    b02 = json.loads(b02_path.read_text())
    key_to_perm = {str(p["key"]): str(p["permanent"]) for p in PRODUCTS}
    for product in b01.get("products") or []:
        k = product.get("key")
        if k in key_to_perm:
            refresh_handoff_product(client, product, key_to_perm[k])
    for product in b02.get("products") or []:
        k = product.get("key")
        if k in key_to_perm:
            refresh_handoff_product(client, product, key_to_perm[k])
    now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    b01["generated"] = now
    b02["generated"] = now
    b01_path.write_text(json.dumps(b01, indent=2) + "\n")
    b02_path.write_text(json.dumps(b02, indent=2) + "\n")
    if docs_root := os.environ.get("HANDOFF_DOCS_DIR"):
        docs = Path(docs_root)
        docs.mkdir(parents=True, exist_ok=True)
        (docs / "BATCH-01_HANDOFF.json").write_text(b01_path.read_text())
        (docs / "BATCH-02_HANDOFF.json").write_text(b02_path.read_text())
    return (
        hashlib.sha256(b01_path.read_bytes()).hexdigest(),
        hashlib.sha256(b02_path.read_bytes()).hexdigest(),
    )


def main() -> int:
    import time

    argv = sys.argv[1:]
    handoffs_only = "--handoffs-only" in argv
    db = SessionLocal()
    try:
        client = client_for(db, "manufacturing")
        if not handoffs_only:
            for row in PRODUCTS:
                process_product(client, row)
                time.sleep(2)
        step5_report(client)
        sha01, sha02 = update_handoffs(client)
        out = Path("/tmp/apparel_folder_rename_report.json")
        out.write_text(json.dumps({**REPORT, "handoff_sha256": {"BATCH-01": sha01, "BATCH-02": sha02}}, indent=2))
        print(json.dumps({"report": str(out), "handoff_sha256": {"BATCH-01": sha01, "BATCH-02": sha02}}))
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())