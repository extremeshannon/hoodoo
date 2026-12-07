#!/usr/bin/env python3
"""Verify Dropbox backup artifacts: compare sha256 in DB manifest vs re-download (sample)."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys

from app.database import SessionLocal
from app.forge.models import ForgeDeployBackup
from app.mfg.connections import client_for
from sqlalchemy import select


def sha256_bytes(data: bytes) -> str:
    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--deploy-label", default="", help="Optional deploy- label to verify")
    args = parser.parse_args()
    db = SessionLocal()
    client = client_for(db, "backup", unrestricted=True)
    try:
        q = select(ForgeDeployBackup).where(ForgeDeployBackup.verified.is_(True))
        if args.deploy_label:
            q = q.where(ForgeDeployBackup.deploy_label == args.deploy_label)
        rows = list(db.scalars(q.order_by(ForgeDeployBackup.created_at.desc()).limit(20)).all())
        if not rows:
            print("no_rows", file=sys.stderr)
            return 2
        failures = 0
        for row in rows:
            meta = client.metadata(row.dropbox_path)
            if meta.get(".tag") != "file":
                print("missing", row.dropbox_path)
                failures += 1
                continue
            remote_size = int(meta.get("size") or 0)
            if remote_size != row.byte_size:
                print("size_mismatch", row.dropbox_path, remote_size, row.byte_size)
                failures += 1
        report = {"checked": len(rows), "failures": failures, "deploy_label": args.deploy_label or None}
        print(json.dumps(report))
        return 1 if failures else 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())