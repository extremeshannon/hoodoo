#!/usr/bin/env python3
"""Publish the Forge Windows telemetry package to Dropbox (no secrets)."""

from __future__ import annotations

import hashlib
from pathlib import Path

from app.database import SessionLocal
import app.models  # noqa: F401
from app.mfg.connections import client_for

ROOT = Path(__file__).resolve().parent / "windows"
DROPBOX = "/Hoodoo Forge/Modules/Forge Monitor/windows-telemetry/"
PARENT_PY = Path(__file__).resolve().parent / "forge_host_telemetry.py"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    if PARENT_PY.is_file():
        ROOT.joinpath("forge_host_telemetry.py").write_bytes(PARENT_PY.read_bytes())
    files = sorted(p for p in ROOT.iterdir() if p.is_file())
    db = SessionLocal()
    try:
        client = client_for(db, "manufacturing", unrestricted=True)
        for path in files:
            remote = DROPBOX + path.name
            body = path.read_bytes()
            client.upload(remote, body, mode="overwrite")
            print(f"ok {remote} {len(body)} {sha256(path)[:12]}…")
    finally:
        db.close()


if __name__ == "__main__":
    main()