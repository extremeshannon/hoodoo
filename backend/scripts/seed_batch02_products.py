#!/usr/bin/env python3
"""Seed HF-APP-BATCH-02 web concept products (12 products)."""

from __future__ import annotations

import json
import sys

from sqlalchemy import select

from app.config import get_settings
from app.database import SessionLocal
from app.mfg import batch02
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
        results = batch02.seed_batch02_products(db, actor.id)
        print(json.dumps({"results": results, "handoff_sha256": batch02.handoff_sha256()}, indent=2))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())