#!/usr/bin/env python3
"""Apply owner apparel lifecycle seed table (migration d3e4f5a6b7c8 should run first)."""

from __future__ import annotations

import json
import sys

from sqlalchemy import select

from app.config import get_settings
from app.database import SessionLocal
from app.mfg.bootstrap import bootstrap_mfg_owner
from app.mfg.forge_lifecycle import seed_apparel_lifecycle
from app.models import User


def main() -> int:
    settings = get_settings()
    db = SessionLocal()
    try:
        bootstrap_mfg_owner(db, settings)
        email = (settings.mfg_owner_email or "").strip().lower()
        if not email:
            print("mfg_owner_email not configured", file=sys.stderr)
            return 1
        actor = db.scalar(select(User).where(User.email == email))
        if actor is None:
            print("mfg owner user missing", file=sys.stderr)
            return 1
        report = seed_apparel_lifecycle(db, actor.id)
        print(json.dumps(report, indent=2))
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())