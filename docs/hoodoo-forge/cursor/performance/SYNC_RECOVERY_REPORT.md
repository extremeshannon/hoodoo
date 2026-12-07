# Manufacturing Dropbox synchronization recovery — 2026-12-07

## Authorization and verification (before recovery)

| Condition | Verified |
|---|---|
| Uncommitted work can roll back safely | Yes. The long run only inserted **linked-file mirror rows** (`mfg_files`, `mfg_file_versions`, `mfg_remote_files`) inside one transaction. No Dropbox deletes/uploads occur in `synchronize()`; committed manufacturing/registry/product rows were unchanged at 364 linked files pre-recovery. |
| Sync is repeatable and idempotent | Yes. `_link_entry` returns immediately when `remote_id` already exists; deletes are soft flags only. |
| No Dropbox originals lost | Yes. Read-only crawl plus optional local storage on link; Dropbox API used for `list_folder` / `download_id` only. |
| No committed manufacturing records lost | Yes. Rollback removes only uncommitted mirror inserts from the failed transaction. |
| No other process depends on the open transaction | Yes. Only `python -m app.mfg.sync_cli` held `backend_xid`; API and website readers were slowed but not coupled to the transaction for writes. |
| Next run uses incremental commits (`SYNC_COMMIT_EVERY = 10`) | Yes. `hoodoo-mfg-sync.service` bind-mounts `/home/ubuntu/projects/hoodoo` (production at commit `7b59218`) into the sync container. |

## Recorded state (pre-recovery)

Captured at **2026-12-07 16:45 UTC** → `~/perf-evidence/sync-pre-stop-164528.txt` on the VPS.

- Disk: **95%**, 3.9 GB free.
- Sync process: `python -m app.mfg.sync_cli` elapsed **~2 h**, container `hardcore_heisenberg`.
- Postgres: session **2972402** `idle in transaction` for **~2 h**, `backend_xid` active.
- **Committed** rows: 364 files / 365 versions / 363 remote links.
- **pg_stat counters** (uncommitted inserts in the open txn): ~35k per file table; all reads on those tables took **1.7–2.6 s** for `count(*)`.

## What ended the bad run

At **17:11 UTC** the long transaction **failed** with `psycopg.errors.OutOfMemory` / `max_locks_per_transaction` (one savepoint per crawled file). systemd recorded exit code 1; PostgreSQL **rolled back** the open transaction.

**Post-rollback health (17:34 UTC)** → `~/perf-evidence/sync-post-stop-173423.txt`:

- Committed mirror rows back to baseline, then the **new** run grew safely: reads **`count(*) FROM mfg_files` in 5.6 ms** (was seconds).
- **0** orphan `mfg_remote_files` without a `mfg_file_versions` row.
- **0** duplicate `remote_id` values.

(A manual graceful stop was authorized; in practice the database rejected further locks and rolled back. No extra intervention was required.)

## Corrected sync run (monitoring)

**Restart:** systemd started a new sync at **17:11 UTC** (container `angry_carson`, bind-mounted code with batch commits).

| Time (UTC) | Linked (run counter) | `mfg_remote_files` | DB read `count(*)` | Notes |
|---|---|---|---|---|
| 17:34 | 1,690 / 274 missing flags | 2,033 | 2–8 ms | Concurrent with authenticated Forge browsing |
| 17:35 | 1,750 | 2,103 | ~8 ms | Still `running`; no lock errors |

- Incremental commits every **10** changed files; transaction age stays sub-minute instead of hours.
- **Integrity checks:** `count(distinct remote_id) = count(*)`; orphan join count **0**.
- **Resource use during sync:** `hoodoo_api` ~1–2% CPU; host swap si/so **0**; sync container ~200 MB RSS.

## Expected completion behaviour

The crawl still walks **~39k** Dropbox files under configured roots; most remain **unlinked** by design (`ingest_roots` only auto-ingests folders that already contain links). The run may take hours but should **not** hold one multi-hour transaction again. If a future run fails, only the **current batch** rolls back.

## Follow-ups (not done without approval)

- Tune PostgreSQL `max_locks_per_transaction` if batch size 10 is ever insufficient (not required so far on the corrected run).
- Review whether hourly full recursive crawl should be narrowed (operational, not emergency).

