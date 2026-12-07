# Overnight standby and resume checkpoint, 2026-12-07 08:00 UTC

**Development is stopped. Do not resume until the owner explicitly authorizes it.** Nothing resumes automatically.

## Acceptance

Live development acceptance **PASSED**. Assignment `fc-chatgpt-dev-002` (ChatGPT -> GitHub -> Forge Command -> Cursor CLI -> Dropbox): ChatGPT independently verified all criteria and the Dropbox deliverable contents. Recorded in the audit history (`acceptance_passed`). The earlier `fc-chatgpt-dev-001` was rejected for `invalid_scope` (bare-string scope); the contract was republished.

## State at standby

| Item | Value |
| --- | --- |
| Production commit (running, published) | `729cad8fd66e53255499f0b18275be9a6b708fb2`, deployed 2026-12-07 07:51 UTC |
| Repository | `/home/ubuntu/projects/hoodoo-p17`, branch `cursor/forge-command-on-registry`; clean working tree; this checkpoint is one docs-only commit ahead of production (not deployed; no service restart tonight) |
| `hoodoo-dev` workspace | clean |
| Uncommitted work | none |
| Last backup before deploy | `/home/ubuntu/hoodoo-backups/deploy-20261207T075052/` (prev commit `6053921`) |
| Tests at last full run | 181 passed (plus 60 relevant after the last change) |
| Migrations | none this session |
| Computers | HOODOO-NORTH, HOODOO-BASE, HOODOO-FORGE all online with hardware telemetry; VPS up 150 days; disk 91% (7.5 GB free), no cleanup done |

## Controls set tonight

- Forge Command session **stopped** (mode stopped, dispatch off, inbox polling off, automated communication off).
- Development grant **revoked**; read-only submission grant **revoked**.
- No Cursor CLI run active; launch queue empty; `cursor-launch/` empty.
- No cron jobs for AI; the systemd timers on the VPS are only backups, apt, certbot, logs and sysstat.
- Kept running: runner (read-only GitHub mirror and idle Cursor launcher), bridge (passive status and heartbeat, no model calls, no inbox reading while stopped), Forge host telemetry, website, database, backups, remote access.
- Anything ChatGPT commits to GitHub tonight is mirrored but not read or registered until the owner presses Start development.

## Processes that could still consume AI tokens (not stopped by me)

1. **Claude on HOODOO-BASE**: attended Claude Desktop check-ins are scheduled until 2026-12-07 15:00 UTC (next 08:05 UTC). Only the owner can end them on BASE. With dispatch stopped there is no Forge Command work queued for Claude.
2. **Claude remote session on this VPS** (`ccd-cli`, pid 1987300, running 79 days): idle unless someone sends it a message.
3. **Cursor agent workers on this VPS** (`cursor-agent`, several) and the **Grok/Cursor host daemon**: idle; they only act when a person prompts them.
4. Chat sessions the owner opens (including this one).
Not AI: a headless Chromium (pid 3712725, 7.5 h) from an earlier screenshot session; leave or kill tomorrow.

## Tomorrow's priorities (start only on explicit owner authorization)

- **P1** Website performance: measure a baseline first (page load, API latency, DB queries, Dropbox requests, dashboard refresh frequency, caching, VPS resources), then fix.
- **P1** Permanent overnight standby mode that stops AI processing without touching monitoring or remote access.
- **P1** Automated ChatGPT supervision and controlled development assignment capabilities.
- **P2** Register HOODOO-LAPTOP with Forge Monitor; distinguish Cursor Desktop from the VPS Cursor CLI.
- **P2** AI usage monitoring, spending limits, budget controls.
- **P2** Claude coordination: replace unnecessary polling with event-driven dispatch.
- **P2** VPS storage (review in `docs/hoodoo-forge/infrastructure/VPS_STORAGE_REVIEW_2026-12-07.md`; cleanup needs approval).

## To resume

Owner: press Start development on https://forge.hoodooak.com/forge/command and, for a ChatGPT assignment, issue the development grant. Standing deployment authorization stays in force (`docs/hoodoo-forge/STANDING_DEPLOYMENT_AUTHORIZATION.md`); deploy with `tools/forge-deploy/deploy.sh`. Pending owner decisions: storage tier approval; BASE installer re-run is no longer needed (BASE now reports).
