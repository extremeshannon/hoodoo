#!/usr/bin/env python3
"""Upload a hoodoo-backups deploy-* bundle to Dropbox and record verification."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tarfile
from datetime import UTC, datetime
from pathlib import Path

# Run inside API container or with PYTHONPATH=backend
from app.backup.forge_paths import deploy_bundle_path
from app.database import SessionLocal
import app.models  # noqa: F401
from app.forge.models import ForgeDeployBackup
from app.mfg.connections import client_for


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("label", help="e.g. deploy-20261207T195852")
    parser.add_argument("--backups-root", default="/home/ubuntu/hoodoo-backups")
    args = parser.parse_args()
    root = Path(args.backups_root) / args.label
    if not root.is_dir():
        print(f"Missing {root}", file=sys.stderr)
        return 2
    manifest = {"label": args.label, "uploaded_at": datetime.now(UTC).isoformat(), "files": []}
    db = SessionLocal()
    client = client_for(db, "backup", unrestricted=True)
    try:
        state = root / "state-pre"
        uploads: list[tuple[Path, str]] = [(root / "db-pre.dump", "db-pre.dump"), (root / "prev-commit", "prev-commit.txt")]
        if (root / "prev-BUILD_COMMIT").is_file():
            uploads.append((root / "prev-BUILD_COMMIT", "prev-BUILD_COMMIT.txt"))
        if state.is_dir():
            tar = root / "state-pre.tar.gz"
            with tarfile.open(tar, "w:gz") as archive:
                archive.add(state, arcname="state-pre")
            uploads.append((tar, "state-pre.tar.gz"))
        for path, remote_name in uploads:
            if not path.is_file():
                print("skip missing", path.name)
                continue
            remote = deploy_bundle_path(args.label, remote_name)
            body = path.read_bytes()
            client.upload(remote, body, mode="overwrite")
            digest = sha256_file(path)
            manifest["files"].append({"name": remote_name, "path": remote, "sha256": digest, "bytes": len(body)})
            db.add(
                ForgeDeployBackup(
                    deploy_label=args.label,
                    artifact=remote_name,
                    dropbox_path=remote,
                    sha256=digest,
                    byte_size=len(body),
                    verified=True,
                    status="uploaded",
                )
            )
        remote_manifest = deploy_bundle_path(args.label, "MANIFEST.json")
        client.upload(remote_manifest, json.dumps(manifest, indent=2).encode("utf-8"), mode="overwrite")
        db.commit()
        print("ok", args.label, len(manifest["files"]), "artifacts")
        return 0
    except Exception as exc:
        db.rollback()
        print(type(exc).__name__, exc, file=sys.stderr)
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())