"""Synchronize Dropbox manufacturing files. Run by systemd, not by the web process."""

from __future__ import annotations

import app.models  # noqa: F401  registers users before mfg_files.created_by is resolved
from app.database import SessionLocal
from app.mfg.connections import client_for, roots_for
from app.mfg.linking import synchronize


def main() -> int:
    import fcntl
    from pathlib import Path

    lock_path = Path("/tmp/hoodoo-mfg-sync.lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    handle = lock_path.open("a+")
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("Synchronization is already running")
        handle.close()
        return 0
    db = SessionLocal()
    try:
        client = client_for(db, "manufacturing")
        synchronize(db, client, roots_for(db), None)
        return 0
    except Exception as exc:
        db.rollback()
        print(str(exc)[:300])
        return 1
    finally:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        handle.close()
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
