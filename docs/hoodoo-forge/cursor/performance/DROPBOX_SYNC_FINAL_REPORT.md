# Dropbox manufacturing sync — final monitoring report

**As of:** 2026-12-07 ~18:28 UTC  
**Corrected run:** batch commits (`SYNC_COMMIT_EVERY = 10`), bind-mounted `linking.py` in sync container.

## Run status

| Field | Value |
|-------|-------|
| Active run | `running` |
| Started | 2026-12-07 17:11:38 UTC |
| Elapsed at report | ~1h 17m |
| `linked` | **5810** (rising; was ~5500 mid-session) |
| `missing` | 274 (stable) |
| Prior failures | Earlier runs failed with `out of shared memory` / `max_locks_per_transaction` before batch-commit fix |

Container `angry_carson` was active for the corrected sync path. `hoodoo-mfg-sync.service` orchestrates runs on the VPS.

## Integrity

| Check | Result |
|-------|--------|
| Duplicate `remote_id` in `mfg_remote_files` | **0** |
| Orphan remote rows (linked, not missing, no version join) | **0** |
| `mfg_files` row count | **5864+** (increases with sync) |

## Database performance

`EXPLAIN ANALYZE SELECT count(*) FROM mfg_files` — **~2 ms** execution (seq scan on ~5.8k rows). This is consistent with recovery from the earlier multi-second lock contention during the abandoned long transaction.

## File associations

Remote rows attach via `mfg_remote_files.file_version_id` → `mfg_file_versions` → manufacturing file records. No duplicate remote identifiers observed.

## Conclusion

- **Corrected sync is healthy** and progressing after the rollback of the bad long transaction.
- **Completion:** run was still **in progress** at report time; re-check `mfg_sync_runs` for `status = succeeded` and stable `linked`/`missing` before treating mirror as fully caught up.
- **No destructive DB maintenance** was run as part of this recovery.

## Monitoring

Continue to watch: run `status`/`linked`/`error` on `mfg_sync_runs`, sync container logs, and `count(*)` latency on `mfg_files` during heavy link phases.