# Manufacturing synchronization — root cause report

**Date:** 2026-12-07 UTC  
**Failure:** `sqlalchemy.exc.OperationalError: out of shared memory` / `max_locks_per_transaction` during `mfg_sync_runs` update.

## Summary

The defect is **application transaction scope**, not VPS capacity. A single synchronization run held one database transaction open for up to hours while:

1. **`db.begin_nested()`** created a **savepoint per file**, multiplying lock and shared-memory bookkeeping.
2. **Incremental `SYNC_COMMIT_EVERY = 10`** only committed after counted *mutations*; unchanged files still entered savepoints; large stretches of work stayed in one transaction.
3. **`_mark_missing()`** loaded and updated **all** `mfg_remote_files` rows in the **same** transaction as the crawl, after thousands of prior locks accumulated.
4. **`rollback()` on per-file `LinkError`** could undo **prior uncommitted successes** in the same transaction, encouraging larger transactions before commit.

Readers (`mfg_files`, `mfg_file_versions`, `mfg_remote_files`) suffered multi-second scans while sync was `idle in transaction` (documented in Phase 4 performance findings).

## Contributing factors

| Area | Effect |
|------|--------|
| ORM session lifecycle | One `SessionLocal` for entire `synchronize()` |
| Nested transactions | Savepoint per file via `begin_nested()` |
| Triggers on insert | `mfg_guard_*` triggers add FK/row locks per version |
| `flag_source_dependents` | Extra updates on new versions |
| Full-folder `list_folder` | Re-listed entire tree every run before cursor work |

## Permanent correction (implemented)

| Measure | Implementation |
|---------|----------------|
| No savepoints | Removed `begin_nested()` |
| Bounded writes | **Commit after each successful file mutation**; deleted entries commit immediately |
| Failure isolation | `rollback()` only clears failed file attempt; prior commits retained |
| Skip unchanged | Rev + `content_hash` + path peek avoids writes/downloads |
| Isolated missing pass | `_mark_missing_isolated()` — new session, batched commits (`MARK_MISSING_BATCH`) |
| Checkpoints | `mfg_sync_state.checkpoint` + Dropbox page cursor for resume |
| Incremental cursors | `mfg_sync_state.dropbox_cursors` + `iter_folder_pages` / `list_folder/continue` |
| Overlap prevention | Existing `/tmp/hoodoo-mfg-sync.lock` flock |
| Lock monitoring | `SYNC_LOCK_MONITOR=1` logs `pg_locks` count |

**No PostgreSQL `max_locks_per_transaction` change** — not required for correct app behavior.

## Deployment

Shipped via normal `tools/forge-deploy/deploy.sh` (no container hot-patch). Migration `e3c7a9b12f40` adds `mfg_sync_state`.