"""Backup command. Fails closed until the owner configures the encryption key outside Git."""

from __future__ import annotations

import sys
from pathlib import Path

from app.backup.service import BackupBusy, JobLock
from app.mfg.secrets import SecretError, load_key


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    kind = args[0] if args else ""
    if kind not in {"database", "website", "manufacturing", "verify", "restore"}:
        print("Use database, website, manufacturing, verify, or restore", file=sys.stderr)
        return 2
    from app.config import get_settings

    settings = get_settings()
    try:
        load_key(settings.mfg_backup_key_file)
    except SecretError:
        print("Backup encryption key is not configured", file=sys.stderr)
        return 1
    state_dir = Path(settings.mfg_backup_work_dir or "/var/lib/hoodoo/backup-state")
    from app.backup.runner import execute_configured_job

    try:
        with JobLock(state_dir / "backup.lock"):
            code = execute_configured_job(kind)
            if code != 0:
                print("Backup did not finish. See the manufacturing backup log.", file=sys.stderr)
            return code
    except BackupBusy:
        print("A backup is already running", file=sys.stderr)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
