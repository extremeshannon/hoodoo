#!/usr/bin/env python3
"""Create or link Product Masters Dropbox trees for HF-APP / INTAKE-APP manufacturing products."""

from __future__ import annotations

import argparse
import json
import sys

from sqlalchemy import select

from app.config import get_settings
from app.database import SessionLocal
from app.mfg.apparel_dropbox import provision_all_apparel
from app.mfg.bootstrap import bootstrap_mfg_owner
from app.mfg.connections import client_for, roots_for
from app.mfg.secrets import SecretError
from app.models import User


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Print resolved paths only")
    parser.add_argument(
        "--required-only",
        action="store_true",
        help="Skip optional template dirs (default: create full template)",
    )
    args = parser.parse_args()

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

        if args.dry_run:
            report = provision_all_apparel(
                db,
                client=None,
                roots=[],
                actor_id=actor.id,
                required_only=args.required_only,
                dry_run=True,
            )
            print(json.dumps(report, indent=2))
            return 0

        try:
            client = client_for(db, "manufacturing")
            roots = roots_for(db, "manufacturing")
        except SecretError as exc:
            print(str(exc), file=sys.stderr)
            return 1

        report = provision_all_apparel(
            db,
            client,
            roots,
            actor.id,
            required_only=args.required_only,
            dry_run=False,
        )
        print(json.dumps(report, indent=2))
        return 1 if report.get("errors") else 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())