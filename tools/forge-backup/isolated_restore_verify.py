#!/usr/bin/env python3
"""Restore a deploy db-pre.dump into an isolated Postgres and run a smoke query.

Does not touch production hoodoo_db. Uses hoodoo_phase_testdb when available.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("dump", type=Path, help="Path to db-pre.dump (custom format)")
    parser.add_argument("--db-container", default="hoodoo_phase_testdb")
    parser.add_argument("--db-name", default="hoodoo_restore_test")
    parser.add_argument("--db-user", default="hoodoo")
    args = parser.parse_args()
    if not args.dump.is_file():
        print("missing dump", args.dump, file=sys.stderr)
        return 2

    def docker_db(*cmd: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["docker", "exec", args.db_container, "sh", "-c", " ".join(cmd)],
            capture_output=True,
            text=True,
            check=False,
        )

    drop = docker_db(
        f'psql -U {args.db_user} -d postgres -c "DROP DATABASE IF EXISTS {args.db_name};"'
    )
    create = docker_db(
        f'psql -U {args.db_user} -d postgres -c "CREATE DATABASE {args.db_name};"'
    )
    if create.returncode != 0:
        print(create.stderr, file=sys.stderr)
        return 1

    load = subprocess.run(
        [
            "docker",
            "exec",
            "-i",
            args.db_container,
            "pg_restore",
            "-U",
            args.db_user,
            "-d",
            args.db_name,
            "--no-owner",
            "--no-privileges",
        ],
        stdin=args.dump.open("rb"),
        capture_output=True,
        check=False,
    )
    if load.returncode not in (0, 1):
        print(load.stderr.decode(), file=sys.stderr)
        return 1

    smoke = docker_db(
        f'psql -U {args.db_user} -d {args.db_name} -tAc "SELECT COUNT(*) FROM forge_deploy_backups"'
    )
    if smoke.returncode != 0:
        print(smoke.stderr, file=sys.stderr)
        return 1
    count = smoke.stdout.strip()
    print(
        {
            "schema": "forge.isolated_restore_verify.v1",
            "database": args.db_name,
            "forge_deploy_backups_rows": int(count or 0),
            "drop_stale": drop.returncode == 0,
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())