# Manufacturing sync acceptance report

**Status:** Engineering deployed · production verification **in progress** after lock-scope fix.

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

Results are appended to this file after each verified run (timestamp + metrics).

## Rollback

Previous code at deploy bundle `deploy-20261207T221640` (git `79f232f`). Do not delete local or Dropbox backups.