#!/usr/bin/env python3
"""Publish Phase 5 docs to Dropbox (manufacturing connection)."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from app.database import SessionLocal
from app.mfg.connections import client_for

DROPBOX_PHASE5 = "/Hoodoo Forge/Development Status/Cursor/Phase 5"
DROPBOX_CHATGPT = "/Hoodoo Forge/Forge Command/ChatGPT"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--chatgpt-only", action="store_true")
    parser.add_argument("--repo-root", default=os.environ.get("HOODOO_REPO", ""), help="Repository root containing docs/")
    args = parser.parse_args()
    root = Path(args.repo_root) if args.repo_root else Path(__file__).resolve().parents[2]
    phase5 = root / "docs/hoodoo-forge/cursor/phase5"
    chatgpt = root / "docs/hoodoo-forge/chatgpt"
    db = SessionLocal()
    client = client_for(db, "manufacturing", unrestricted=True)
    targets: list[tuple[Path, str]] = []
    if not args.chatgpt_only:
        for path in sorted(phase5.iterdir()):
            if path.is_file():
                targets.append((path, f"{DROPBOX_PHASE5}/{path.name}"))
    for path in sorted(chatgpt.iterdir()):
        if path.is_file() and path.suffix in {".md", ".json"}:
            targets.append((path, f"{DROPBOX_CHATGPT}/{path.name}"))
    for local, remote in targets:
        client.upload(remote, local.read_bytes(), mode="overwrite")
        print("uploaded", remote)
    db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())