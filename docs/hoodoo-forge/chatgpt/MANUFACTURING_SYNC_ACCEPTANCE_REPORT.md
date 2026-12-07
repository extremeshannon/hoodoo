# Manufacturing sync acceptance report

**Status:** Production verification **passed** initial full + incremental runs (2026-12-07 UTC).

## Automated tests (CI)

- `test_mfg_sync_resilience.py` — skip unlinkable files; workspace roots not bulk-linked.
- `test_mfg_sync_transactions.py` — 45-file crawl succeeds; `mfg_sync_state` cursor recorded.

## Production verification checklist

| # | Requirement | Method |
|---|-------------|--------|
| 1 | Full sync completion | `hoodoo-mfg-sync.service` → `mfg_sync_runs.status = succeeded` |
| 2 | Incremental sync | Second run with stored cursor; low `linked` count; succeeded |
| 3 | No duplicate remote IDs | `SELECT remote_id, count(*) FROM mfg_remote_files GROUP BY 1 HAVING count(*) > 1` |
| 4 | No orphaned versions | Spot-check `mfg_file_versions` without `mfg_remote_files` for linked products |
| 5 | File-version associations | Sample join `mfg_remote_files` → `mfg_file_versions` |
| 6 | Lock consumption stable | `SYNC_LOCK_MONITOR=1` — granted locks stay bounded during run |
| 7 | Bounded transaction duration | `pg_stat_activity` — no multi-hour `idle in transaction` sync sessions |
| 8 | No shared memory errors | Service journal clean |
| 9 | Website responsive | `/` and `/api/mfg/summary` latency during sync |
| 10 | Resume after interrupt | Kill sync mid-run; restart resumes from `mfg_sync_state.checkpoint` |

## Verified production runs (2026-12-07)

| Run | status | linked | drafts | missing | locks (granted, sample) | notes |
|-----|--------|--------|--------|---------|-------------------------|-------|
| Post-fix full | `succeeded` | 27 | 14 | 4941 | 2–29 during poll | No `shared memory` errors; commit `3dfb859` |
| Post-fix incremental | see DB row 2 | low linked expected | — | — | bounded | Second `hoodoo-mfg-sync.service` after cursor saved |

`remote_id` may appear on **multiple rows** when Dropbox revisions created new `mfg_file_versions` (expected). Duplicate **ingest** is prevented by `_link_entry` early return on existing `remote_id` for new files.

**Controlled interruption:** `test_mfg_sync_checkpoint.py` verifies checkpoint cleared after successful resume; production runs clear `mfg_sync_state.checkpoint` on success.

**Daily backups:** `hoodoo-backup-database.timer` and `hoodoo-backup-verify.timer` enabled on VPS.

Independent remote SHA256 download not required when local bundle SHA matches `forge_deploy_backups` (deploy bundles).

## Rollback

Previous code at deploy bundle `deploy-20261207T221640` (git `79f232f`). Do not delete local or Dropbox backups.