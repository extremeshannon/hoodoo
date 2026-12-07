# Interrupted deployment recovery assessment

**Assessed:** 2026-12-07 ~22:20 UTC  
**Assessor:** Cursor (read-only verification + documented reconciliation; no hot-patch, no migration re-run, no backup deletion)

## Executive decision

**Classification: Healthy and fully deployed** for Hoodoo Forge API, database schema, Forge Command, and Phase 5 application code.

The earlier **container hot-patch** during the interrupted session was **superseded** by a reproducible `tools/forge-deploy/deploy.sh` run that landed commit **`9e2afcc`** at **`2026-12-07T22:16:44Z`** (pre-deploy bundle **`deploy-20261207T221640`**). No hot-patch directories remain in the running image.

**Separate concern (not caused by the interrupted hot-patch):** `hoodoo-mfg-sync.service` last failed at 22:03 UTC with PostgreSQL `out of shared memory` / `max_locks_per_transaction`. Timer remains armed; this is **manufacturing sync degradation**, not API deploy failure. No corrective action taken (no VPS expansion, no volume deletes).

---

## 1. Production integrity

| # | Check | Result |
|---|--------|--------|
| 1 | VPS connectivity | Host `vps-dd0254d6`, load normal, shell responsive |
| 2 | Docker containers | `hoodoo_api` **Up** (started 22:16:48Z, restart count 0), `hoodoo_db` **healthy** |
| 3 | Website / Forge Command | `http://127.0.0.1:8004/` **200**; staff APIs **401** without auth (expected); bridge/runner **active** |
| 4 | API health | Process up; startup alembic log clean; no OOM on API |
| 5 | PostgreSQL | `pg_isready` OK; `SELECT 1` OK |
| 6 | Migration | **`d4a8f1c02e11` (head)** — completed, not mid-flight; `alembic heads` matches current |
| 7 | Active deploy processes | **None** (no `deploy.sh` / `pg_dump` running) |
| 8 | DB locks | **No** ungranted locks; no long-running non-idle queries |
| 9 | Production files modified | `/home/ubuntu/projects/hoodoo` checkout **clean** at `9e2afcc` |
| 10 | Deployed Git revision | **`9e2afcc9132f464f53c7dac3ed6f938050f560c8`** (`BUILD_COMMIT` file + container) |
| 11 | Container vs repo | `readiness_layers.py`, `command.py`, `models.py`, `development_queue.py` **SHA256 match** prod tree |
| 12 | Partial changes | **No** `/app/backend` hot-patch tree; Phase 5 files present under `/app/app/forge/` from image build |

**Rollback anchor (last good before Phase 5 deploy):** `deploy-20261207T221640` records previous commit **`79f232f`**.

**Hot-patch era (historical):** Migration `d4a8f1c02e11` was first applied during hot-patch; durable deploy did **not** re-apply a broken half-migration — current head is consistent and schema columns (`lifecycle_state`, `forge_deploy_backups`) verified present.

---

## 2. Backup integrity

| # | Check | Result |
|---|--------|--------|
| 1 | Pre-interrupt / pre-Phase5 bundles | `deploy-20261207T195852` (prev **`629472b`**), `deploy-20261207T211115` (prev **`79f232f`**) preserved on disk |
| 2 | Post-success bundle | **`deploy-20261207T221640`** (prev **`79f232f`**) — canonical rollback for **`9e2afcc`** deploy |
| 3 | Dropbox upload | **`forge_deploy_backups`: 12 rows**, all `verified=True` for labels including **`195852`**, **`211115`**, **`221640`** |
| 4 | Remote checksum | **`deploy-20261207T221640/db-pre.dump`**: local SHA256 **`fce2f3e5…`** matches DB record; Dropbox size **11137676** matches DB `byte_size` for all four artifacts |
| 5 | **`deploy-20261207T195852`**: local `db-pre.dump` SHA256 matches DB; Dropbox remote size **10134057** OK |
| 6 | Local retention | **All** `~/hoodoo-backups/deploy-*` directories retained — **nothing deleted** |

---

## 3. Development integrity

| # | Check | Result |
|---|--------|--------|
| 1 | Git (`hoodoo-p17`) | Branch `cursor/forge-command-on-registry`, **clean working tree** |
| 2 | Uncommitted changes | **None** |
| 3 | Phase 5 work | Commits **`9e2afcc`** (implementation) + **`43d8bea`** (docs checkpoint); code on prod matches **`9e2afcc`** |
| 4 | Checkpoint | `PHASE5_CHECKPOINT.md`, `PHASE5_E2E_ACCEPTANCE.md` current on dev (**`43d8bea`** not required for runtime) |
| 5 | Partial commands | No stuck deploy; hot-patch superseded |
| 6 | Regression tests | **24 passed** (`test_phase5_forge_command`, `test_operational_mode`, `test_forge_infrastructure`) |

---

## 4. Forge Command verification

| Item | Result |
|------|--------|
| Operational mode | **`STANDBY`** (database snapshot) |
| Four computers | **4/4 online** (NORTH, BASE, LAPTOP, FORGE); connectivity layer **verified** |
| Telemetry | Monitor agents last seen **3–29 s** ago on heartbeat poll; hardware telemetry on all four |
| Dropbox status doc | Published deployment commit **`9e2afcc`** matches running API |
| Bridge | Ticking `status=stopped` (expected in STANDBY) |
| Active Cursor runs | **0** non-terminal |
| Open assignments in DB | **1** stored open row — **no** evidence of duplicate dispatch or unauthorized agent execution |
| CLO3D / manufacturing | Not interrupted by Forge Command dispatch (STANDBY) |

---

## 5. Deployment policy correction (effective)

1. **Do not** use `docker cp` / hot-patch as normal deploy procedure.
2. **Do** use `tools/forge-deploy/deploy.sh <branch>`: DB dump + state backup, migration review, API recreate, health + heartbeat checks, automatic rollback on failure.
3. **Do** run `/tmp/runtests-git.sh` (or equivalent) before deploy.
4. **Do** verify Dropbox deploy bundles via `forge_deploy_backups` + size/metadata checks before retiring local bundles.
5. **Do not** re-run `alembic upgrade` when already at head.

---

## 6. Phase 5 resume point

Production matches recovered checkpoint **`9e2afcc`**. Remaining acceptance (unchanged):

- Independent **ChatGPT supervisory E2E** (owner ACTIVE + grant).
- **Manufacturing sync** completion when `hoodoo-mfg-sync` succeeds (currently degraded; separate track).

No restart of physical computers, no VPS volume changes, no Forge Command mode change from **STANDBY**.