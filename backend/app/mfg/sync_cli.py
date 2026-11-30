"""Synchronize Dropbox manufacturing files. Run by systemd, not by the web process."""

from __future__ import annotations

from app.database import SessionLocal
from app.mfg.connections import client_for, roots_for
from app.mfg.linking import synchronize


def main() -> int:
    db = SessionLocal()
    try:
        client = client_for(db, "manufacturing")
        synchronize(db, client, roots_for(db), None)
        return 0
    except Exception as exc:
        print(str(exc)[:300])
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
