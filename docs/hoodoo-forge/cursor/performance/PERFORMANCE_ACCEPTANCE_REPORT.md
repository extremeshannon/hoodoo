# Performance acceptance report (Phase 2) - 2026-12-07

Status: **partially accepted, one production blocker open.**

| # | Item | Result |
|---|---|---|
| 1 | Authenticated production verification | Done with a temporary account (deactivated, credential not in any report). Pages independent of the sync tables: 0.8-1.2 s. Pages built on mfg_files / versions / remote_files: 2-30 s while the sync transaction is open. |
| 2 | Forge Products 17 requests | 17 -> 10-11 (lazy thumbnails, request dedupe). |
| 3 | /api/mfg/registry | Already 20-50 ms. The slow call was `/products/dashboard`: 696 -> ~400 ms, 284 -> 128 queries, identical output. |
| 4 | 19 manufacturing scripts | 19 -> 3 up front; all sections verified on desktop and iPhone emulation. |
| 5 | VPS memory/swap/IO/workers | No memory pressure (3.7 GB available, swap idle), IO ~0, API 1-2% CPU. No worker increase recommended. Disk 95% needs an owner decision. |
| 6 | Regression tests | 10 pytest guards + browser budget tool (`tools/forge-perf`). |
| 7 | 10 s asset cache | Verified safe; narrowed to code assets; denials never cached. |
| 8 | Desktop and iPhone 13 | 52 clone measurements within budget. |
| 9 | Computers | NORTH, BASE, FORGE online; four credentials heartbeating; none revoked. |
| 10 | Tests, backup, deploy | 192 passed; backup + deploy 7b59218. |

## Open blocker (owner decision)
The Dropbox sync service has held one transaction open for ~1 h 50 min with ~35,000 uncommitted rows per table, which slows every read of the manufacturing file tables on production (Forge home, Design Library, Files, Products thumbnails). The batched-commit fix is deployed and applies to the next run. Options: (a) let the current run finish (unknown duration; slowdown persists; it rolls back if it fails); (b) stop that one run and let the next timer run use the fixed code. Option (b) discards ~2 h of sync work (safely re-doable) but needs your approval because it interrupts a manufacturing-related process. I have not touched it.

## Not done / caveats
- Production figures are from the VPS itself (no WAN latency) and were skewed by the open transaction.
- Root cause of the sync slowdown is by correlation and `pg_stat` counters; a synthetic reproduction did not trigger it.
- Heartbeat/status retention and nginx upstream keepalive remain candidate follow-ups.
