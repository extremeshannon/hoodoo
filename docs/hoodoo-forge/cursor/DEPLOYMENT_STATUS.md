# Deployment status

## 2026-12-08: Command Center UI overhaul + standing development authorization

Production `710ac46` (previous `3dfb859`), backup `/home/ubuntu/hoodoo-backups/deploy-20261208T002131/`, **77 passed** regression subset (`test_forge_command`, infrastructure, dropbox heartbeat, development dispatch, ChatGPT submission, performance guards) via `hoodoo-api-git:latest`. No new Alembic revision (head `e3c7a9b12f40`). No assignment running at deploy time. Bridge and VPS monitor heartbeats **fresh**.

| Item | Implemented | Tested | Committed | Deployed | Production-verified |
| --- | --- | --- | --- | --- | --- |
| Command Center status pills, operational mode banner, session/grant panels, readiness checklist, live countdown poll | yes | yes (24+ forge command/infra tests; 77 regression subset) | yes `710ac46` | yes | `BUILD_COMMIT` and container templates match; `command-center-status.js` served from API image |
| Physical computer inventory (4 registered), assignment executable vs historical counts | yes | yes | yes | yes | overview API shape covered in tests |
| Standing development authorization (2026-12-08) in `AGENTS.md`, `.cursor/rules`, `STANDING_DEPLOYMENT_AUTHORIZATION.md` | yes | n/a | yes | yes (docs in tree) | documented |
| Desktop/mobile layout (responsive cards, viewport, touch targets) | yes | CSS/media queries reviewed | yes | yes | owner signed-in screenshot capture optional; acceptance notes in `COMMAND_CENTER_UI_ACCEPTANCE.md` |

Rollback: `git reset --hard 3dfb859` in `/home/ubuntu/projects/hoodoo`, recreate `hoodoo_api`, restart `forge-command-bridge` and `forge-command-runner`. Restore `db-pre.dump` only if data regression.

---

## 2026-12-07 later: BASE collector repair, deployment reliability, acceptance readiness

Production `95f6ad1` (previous `2e40bc0`), backup `/home/ubuntu/hoodoo-backups/deploy-20261207T073852/`, 181 tests passed, no migration, no assignment running.

| Item | Implemented | Tested | Committed | Deployed | Production-verified |
| --- | --- | --- | --- | --- | --- |
| Collector 1.1.0 (per-metric failures, `--diagnose`, resilient installer), package 1.1.0 in Dropbox `windows-telemetry/` | yes | yes (collector tests); PowerShell not run here | yes | server side yes; package published, hash matches manifest | BASE install pending owner re-run; NORTH untouched and reporting |
| Deploy script health: bridge tick newer than restart, git HEAD = BUILD_COMMIT = running container = published status commit, fresh bridge and VPS monitor heartbeats | yes | script syntax-checked; exercised by this deploy | yes | yes | all three matched `95f6ad1`; heartbeats fresh |
| fc-auto-002 reconciled (closed in bridge records, history and audit kept, not replayed) | yes | yes | yes | yes | stage `historical_closed`, audit entry `reconciled` |
| `acceptance_readiness` in the status document | yes | yes | yes | yes | session running, mirror fresh, Cursor CLI ready, no open assignment; waiting only on the owner's development grant |
| VPS storage review (read-only) | yes | n/a | yes | n/a | no data changed; recommendation awaits approval |

Rollback: `git reset --hard 2e40bc0` in the production checkout, recreate `hoodoo_api`, restart `forge-command-bridge` and `forge-command-runner`.

---

## 2026-12-07 deployment report (standing authorization in force)

Previous production commit `11bc63e`. Deployed `32eb56c` (includes `c8392d9` Windows telemetry package, `40bf711` computer registration controls, and the standing-authorization record plus `tools/forge-deploy/deploy.sh`). Authorization: `docs/hoodoo-forge/STANDING_DEPLOYMENT_AUTHORIZATION.md`.

| Item | Implemented | Tested | Committed | Deployed | Production-verified |
| --- | --- | --- | --- | --- | --- |
| Development grant (FC-03) and dispatch pipeline | yes | yes (26 tests) | yes | yes | grant endpoint answers 401 signed out; panel present in served page; live Cursor round trip pending owner grant |
| Computer registration controls (register, generate, rotate, revoke, verify, instructions) | yes | yes | yes | yes | endpoints answer 401 signed out; panel present in served page; owner-signed-in click-through pending |
| Windows telemetry package in Dropbox `/Hoodoo Forge/Modules/Forge Monitor/windows-telemetry/` | yes | server side yes; PowerShell not run on Windows | yes | published | install on NORTH and BASE pending owner credentials |
| Status document | yes | yes | yes | yes | shows commit `32eb56c`, development grant, agent availability, audit |

Backups: `/home/ubuntu/hoodoo-backups/deploy-20261207T071459/` (database dump, Forge Command state, previous commit). No migration. No assignment was running. Bridge reported one transient `URLError` while the API restarted and recovered on the next tick. Full test suite 173 passed before deploy.

Rollback: `git reset --hard 11bc63e` in the production checkout, recreate `hoodoo_api`, restart `forge-command-bridge` and `forge-command-runner`.

---

Updated 2026-12-04.

Forge Monitor, the credential page, the staff home, and the library pages through Connect, patterns, suppliers, requirements, and planned Stitch are in the production checkout at `1b78b23`. Connect has no jobs and no write route. They do not change the www storefront. No nginx or DNS edit. No new migration. Storefront off, live payments off, email sink. `hoodoo_api` was recreated for the supplier and requirement pages. `hoodoo_db` was not. Signed-out `/forge/connect`, `/forge/suppliers`, and `/forge/requirements` redirect to login.

`hoodoo_db` start time remains 2026-09-04T06:04:38Z. Alembic head `f4c2a8e91b06`.

Agent `forge-agent-51982cd23578` is active. Its token is not in this file.
