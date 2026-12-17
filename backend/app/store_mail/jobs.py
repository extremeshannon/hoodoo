"""Store email jobs, run from cron on the VPS:

    docker compose exec -T api python -m app.store_mail.jobs carts          # send due cart reminders
    docker compose exec -T api python -m app.store_mail.jobs carts --dry-run
"""
from __future__ import annotations

import sys


def main(argv: list[str]) -> int:
    from app.database import SessionLocal
    from app.store_mail.carts import run_cart_reminders

    if not argv or argv[0] != "carts":
        print(__doc__)
        return 2
    db = SessionLocal()
    try:
        out = run_cart_reminders(db, dry_run="--dry-run" in argv)
    finally:
        db.close()
    from datetime import UTC, datetime

    print(datetime.now(UTC).strftime("%Y-%m-%dT%H:%MZ"), "cart reminders", out, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
