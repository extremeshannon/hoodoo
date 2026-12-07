#!/usr/bin/env python3
"""Verify all forge_deploy_backups rows against Dropbox metadata (size + optional local sha)."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from sqlalchemy import select

from app.database import SessionLocal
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
    parser.add_argument("--backups-root", default="/home/ubuntu/hoodoo-backups")
    parser.add_argument("--local-sha", action="store_true", help="Compare local files when present")
    args = parser.parse_args()
    db = SessionLocal()
    client = client_for(db, "backup", unrestricted=True)
    rows = list(db.scalars(select(ForgeDeployBackup).order_by(ForgeDeployBackup.deploy_label, ForgeDeployBackup.artifact)).all())
    failures = []
    checked = 0
    sha_verified = 0
    for row in rows:
        checked += 1
        meta = client.metadata(row.dropbox_path)
        if meta.get(".tag") != "file":
            failures.append({"label": row.deploy_label, "artifact": row.artifact, "reason": "missing_remote"})
            continue
        rsize = int(meta.get("size") or 0)
        if rsize != row.byte_size:
            failures.append({"label": row.deploy_label, "artifact": row.artifact, "reason": "size_mismatch", "remote": rsize, "db": row.byte_size})
        local = Path(args.backups_root) / row.deploy_label / row.artifact.replace(".txt", "").replace("state-pre.tar.gz", "state-pre.tar.gz")
        if row.artifact == "db-pre.dump":
            local = Path(args.backups_root) / row.deploy_label / "db-pre.dump"
        elif row.artifact.endswith(".txt"):
            local = Path(args.backups_root) / row.deploy_label / row.artifact.replace(".txt", "")
        if args.local_sha and local.is_file():
            digest = sha256_file(local)
            if digest != row.sha256:
                failures.append({"label": row.deploy_label, "artifact": row.artifact, "reason": "local_sha_mismatch"})
            else:
                sha_verified += 1
    report = {
        "schema": "forge.deploy_backup_verification.v1",
        "rows_checked": checked,
        "local_sha_verified": sha_verified,
        "failures": failures,
        "note": "Remote verification uses Dropbox metadata byte size; full remote sha256 requires content download.",
    }
    print(json.dumps(report, indent=2))
    db.close()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())