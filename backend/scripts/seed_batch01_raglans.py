#!/usr/bin/env python3
"""Allocate and seed HF-APP-BATCH-01 raglan preview products (staff mfg owner)."""

from __future__ import annotations

import sys

from sqlalchemy import select

from app.config import get_settings
from app.database import SessionLocal
from app.mfg import batch01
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
        results = batch01.seed_batch01_products(db, actor.id)
        for row in results:
            print(row["permanent_id"], row["product_id"], row.get("intake_id") or "")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())