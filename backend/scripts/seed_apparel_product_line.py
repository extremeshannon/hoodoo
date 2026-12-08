#!/usr/bin/env python3
"""Sync owner apparel product line (45 products). Run lifecycle migration + seed first."""

from __future__ import annotations

import json
import sys

from sqlalchemy import select

from app.config import get_settings
from app.database import SessionLocal
from app.mfg.apparel_product_line import sync_apparel_product_line
from app.mfg.bootstrap import bootstrap_mfg_owner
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
        report = sync_apparel_product_line(db, actor.id)
        print(json.dumps(report, indent=2))
        return 0 if not report.get("skipped") else 2
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())