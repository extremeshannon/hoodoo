#!/usr/bin/env python3
"""Re-sync Hoodoo Forge UI Mockup North from Dropbox into tools/ui-mockup-north-ref/."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

DROPBOX_ROOT = "/Hoodoo Forge/Dashboard/Hoodoo_Forge_UI_Mockup_North"
CONTAINER = os.environ.get("HOODOO_API_CONTAINER_NAME", "hoodoo_api")
CONTAINER_STAGING = "/tmp/ui-mockup-north-ref-sync"

RECURSIVE_PREFIXES = (
    "app/templates",
    "app/static",
)

SINGLE_FILES = (
    "app/main.py",
    "app/data.py",
    "tools/shoot.py",
    "tools/build_sprite.py",
)

REFERENCE_JPEGS = (
    "01_Dashboard.jpg",
    "02_Product_List.jpg",
    "03_Product_Workspace.jpg",
    "04_Variants_and_Sizing.jpg",
    "05_Materials_and_Colors.jpg",
    "06_Files_and_Artwork.jpg",
    "07_3D_Configurator.jpg",
)


def _default_dest() -> Path:
    return Path(__file__).resolve().parent / "ui-mockup-north-ref"


def _in_api_container() -> bool:
    return Path("/app/app/database.py").is_file()


def _rel_from_root(path_display: str) -> str:
    root = DROPBOX_ROOT.rstrip("/")
    path = (path_display or "").rstrip("/")
    if path.startswith(root + "/"):
        return path[len(root) + 1 :]
    if path == root:
        return ""
    raise ValueError(f"Path outside mockup root: {path_display!r}")


def _collect_paths(client) -> list[tuple[str, dict]]:
    """Return (relative_path, entry) for every file to download."""
    wanted: dict[str, dict] = {}

    for prefix in RECURSIVE_PREFIXES:
        folder = f"{DROPBOX_ROOT}/{prefix}"
        for entry in client.list_folder(folder, recursive=True):
            if entry.get(".tag") != "file":
                continue
            rel = _rel_from_root(entry.get("path_display") or "")
            wanted[rel] = entry

    for rel in SINGLE_FILES:
        meta = client.file_metadata(f"{DROPBOX_ROOT}/{rel}")
        if meta.get(".tag") != "file":
            raise RuntimeError(f"Expected file at {rel}, got {meta.get('.tag')}")
        wanted[rel] = meta

    for name in REFERENCE_JPEGS:
        for rel in (f"reference/{name}", f"reference/built/{name}"):
            meta = client.file_metadata(f"{DROPBOX_ROOT}/{rel}")
            if meta.get(".tag") != "file":
                raise RuntimeError(f"Expected file at {rel}")
            wanted[rel] = meta

    return sorted(wanted.items())


def _download_file(client, entry: dict, dest_file: Path) -> None:
    remote_id = entry.get("id") or ""
    rev = entry.get("rev") or ""
    if not str(remote_id).startswith("id:"):
        raise RuntimeError(f"Missing stable id for {entry.get('path_display')}")
    dest_file.parent.mkdir(parents=True, exist_ok=True)
    payload = b"".join(client.download_id(remote_id, rev))
    dest_file.write_bytes(payload)


def sync_dropbox(dest: Path) -> dict[str, int]:
    from app.database import SessionLocal
    from app.mfg.connections import client_for

    dest = dest.resolve()
    dest.mkdir(parents=True, exist_ok=True)

    db = SessionLocal()
    try:
        client = client_for(db, "manufacturing")
        paths = _collect_paths(client)
        counts = {
            "app/templates": 0,
            "app/static": 0,
            "app_py": 0,
            "tools_py": 0,
            "reference_jpg": 0,
            "reference_built_jpg": 0,
            "total": 0,
        }
        for rel, entry in paths:
            local = dest / rel
            _download_file(client, entry, local)
            counts["total"] += 1
            if rel.startswith("app/templates/"):
                counts["app/templates"] += 1
            elif rel.startswith("app/static/"):
                counts["app/static"] += 1
            elif rel in ("app/main.py", "app/data.py"):
                counts["app_py"] += 1
            elif rel.startswith("tools/"):
                counts["tools_py"] += 1
            elif rel.startswith("reference/built/"):
                counts["reference_built_jpg"] += 1
            elif rel.startswith("reference/"):
                counts["reference_jpg"] += 1
        return counts
    finally:
        db.close()


def _run_via_docker(dest_host: Path) -> dict[str, int]:
    script = Path(__file__).resolve()
    dest_host = dest_host.resolve()
    dest_host.mkdir(parents=True, exist_ok=True)

    subprocess.check_call(["docker", "cp", str(script), f"{CONTAINER}:/tmp/sync_mockup_north_from_dropbox.py"])
    subprocess.check_call(
        [
            "docker",
            "exec",
            CONTAINER,
            "bash",
            "-c",
            f"cd /app && PYTHONPATH=/app MOCKUP_NORTH_DEST={CONTAINER_STAGING} python3 /tmp/sync_mockup_north_from_dropbox.py",
        ]
    )
    staging_in_container = f"{CONTAINER}:{CONTAINER_STAGING}/."
    if dest_host.exists():
        for child in dest_host.iterdir():
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()
    subprocess.check_call(["docker", "cp", staging_in_container, str(dest_host)])
    subprocess.run(
        ["docker", "exec", CONTAINER, "rm", "-rf", CONTAINER_STAGING],
        check=False,
    )
    return _count_local(dest_host)


def _count_local(dest: Path) -> dict[str, int]:
    counts = {
        "app/templates": 0,
        "app/static": len([p for p in (dest / "app/static").rglob("*") if p.is_file()]) if (dest / "app/static").is_dir() else 0,
        "app_py": sum(1 for name in ("main.py", "data.py") if (dest / "app" / name).is_file()),
        "tools_py": sum(1 for name in ("shoot.py", "build_sprite.py") if (dest / "tools" / name).is_file()),
        "reference_jpg": sum(1 for name in REFERENCE_JPEGS if (dest / "reference" / name).is_file()),
        "reference_built_jpg": sum(1 for name in REFERENCE_JPEGS if (dest / "reference/built" / name).is_file()),
        "total": 0,
    }
    if (dest / "app/templates").is_dir():
        counts["app/templates"] = len([p for p in (dest / "app/templates").rglob("*") if p.is_file()])
    counts["total"] = len([p for p in dest.rglob("*") if p.is_file()])
    return counts


def main() -> int:
    dest = Path(os.environ.get("MOCKUP_NORTH_DEST", _default_dest()))
    host_dest = _default_dest()
    if _in_api_container():
        counts = sync_dropbox(dest)
        report_dest = dest
    else:
        counts = _run_via_docker(host_dest)
        report_dest = host_dest

    print("ui-mockup-north-ref sync complete")
    print(f"  destination: {report_dest}")
    for key in (
        "app/templates",
        "app/static",
        "app_py",
        "tools_py",
        "reference_jpg",
        "reference_built_jpg",
        "total",
    ):
        print(f"  {key}: {counts[key]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())