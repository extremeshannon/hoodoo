# Dropbox manufacturing sync — verification (in progress)

**As of:** 2026-12-07 ~18:44 UTC  
**Production deploy reference:** `629472b` (sync code via bind-mounted `/home/ubuntu/projects/hoodoo`)

## Run status

| Metric | Value |
|--------|-------|
| Active run | `running` (started 17:11:38 UTC) |
| Elapsed | ~1h 32m+ |
| `linked` | **8600+** (increasing; verified 19:05 UTC) |
| `missing` | **274** (stable) |
| `status = succeeded` | **Not yet** — verification continues until completion |

Prior failed runs (pre batch-commit) showed `out of shared memory` / `max_locks_per_transaction`; the current run uses incremental commits.

## Incremental commits

- `SYNC_COMMIT_EVERY = 10` in deployed `linking.py`.
- **Long transaction check:** longest open transaction during verification ~**3.5 s** on sync work (not multi-hour `idle in transaction`).

## Integrity (production DB)

| Check | Result |
|-------|--------|
| Duplicate `remote_id` in `mfg_remote_files` | **0** |
| `mfg_remote_files` count | ~7473 |
| `mfg_file_versions` count | ~7475 |
| `count(*)` on `mfg_files` | ~2 ms execution |

## Overlap protection

- `app/mfg/sync_cli.py` uses `/tmp/hoodoo-mfg-sync.lock` so a second run exits while one is active.
- Manual: `POST /api/mfg/dropbox/sync`; scheduled: `hoodoo-mfg-sync.timer` (verify enabled state separately).

## Website responsiveness

Not re-benchmarked in this checkpoint; Phase 1–3 guards remain in CI. No full re-sync triggered.

## Discrepancies / follow-up

- **274 `missing`** — requires completion report to see if stable or actionable.
- **Await `succeeded`** before declaring Phase 5 P0 sync complete.
- Re-run this report when the active run finishes.