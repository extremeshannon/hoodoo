# Command Center Phase 4 — acceptance report

**Date:** 2026-12-07  
**Deployed commit:** `629472b`  
**Previous commit:** `7b59218` (performance Phases 1–2)  
**Backup:** `~/hoodoo-backups/deploy-20261207T182639`

## P0 — VPS storage recovery

| Criterion | Status |
|-----------|--------|
| Before/after disk recorded | Yes — 95% → ~78% |
| Production / rollback images preserved | Yes |
| No volume prune / no indiscriminate system prune | Yes |
| Target &lt;80% | **Met** (~18 GB free) |
| Expansion recommendation | **120–160 GB** minimum; **200 GB** preferred — see `VPS_STORAGE_RECOVERY.md` |

## P0 — Dropbox sync monitoring

| Criterion | Status |
|-----------|--------|
| Corrected run progressing | Yes — **5810+** linked, 0 duplicate/orphan integrity issues |
| DB performance | ~2 ms count on `mfg_files` |
| Final completion | Run still **running** at acceptance time — see `DROPBOX_SYNC_FINAL_REPORT.md` |

## P1 — Operational modes

| Criterion | Status |
|-----------|--------|
| Persistent server state | Yes — DB + API |
| Dispatch / execution enforcement | Yes — bridge + `authorize_development` + grants |
| Visible in Forge Command | Yes |
| Desktop + iPhone (web) controls | Yes — admin mode POST |
| Audit trail | `forge_operational_mode_events` |
| Bridge acknowledgement | **Verified** in production |
| Default STANDBY | Yes (migration) |
| No physical power-down for standby | Confirmed |

## P1 — Computer monitoring

| Criterion | Status |
|-----------|--------|
| Four distinct computers | Yes |
| HOODOO-LAPTOP registered | Yes — **owner install pending** |
| NORTH credentials preserved | Yes |
| Stale 502 degradation fix | Implemented |

## P1 — Capability monitoring

| Criterion | Status |
|-----------|--------|
| Extensible contract | Yes — 17 capabilities |
| verified / unavailable / stale / unknown | Yes |
| No connector inferred from online alone | Yes — defaults to unknown |

## P2 — Testing & deploy

| Criterion | Status |
|-----------|--------|
| Regression tests (Phase 4 subset) | **60 passed** |
| Backup before deploy | Yes |
| Deploy health | API 401 (auth), bridge tick, fresh heartbeats |
| Mode survives API restart | DB-backed; verified post-recreate |

## Published artifacts

Repo path: `docs/hoodoo-forge/cursor/performance/`

- `VPS_STORAGE_RECOVERY.md`
- `DROPBOX_SYNC_FINAL_REPORT.md`
- `STANDBY_MODE_IMPLEMENTATION.md`
- `COMPUTER_MONITORING_REPORT.md`
- `AGENT_CAPABILITY_MONITORING.md`
- `PHASE4_ACCEPTANCE_REPORT.md`

Mirror: Dropbox `Hoodoo Forge/Development Status/Cursor/Performance/` (upload step below).

## Owner actions

1. **HOODOO-LAPTOP:** install Forge Monitor using Command Center → Computers (see `COMPUTER_MONITORING_REPORT.md`).
2. **Resume development:** set operational mode to **ACTIVE** when authorized.
3. **Optional:** approve unused Docker volume reclaim (~6.9 GB) and/or VPS disk resize.
4. **Sync:** confirm final `mfg_sync_runs.status = succeeded` when linking completes.

## Out of scope / not executed

- Physical computer restarts.
- Docker volume prune.
- Destructive database maintenance.
- Modifications to unrelated tenant apps or Claude production manufacturing repos.