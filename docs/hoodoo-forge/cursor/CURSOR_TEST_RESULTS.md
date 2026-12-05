# Cursor test results

## Forge Command development-readiness — 2026-12-05

`fc-live-006` passed. Exit code 0. Result text included `FORGE-LIVE-006-OK` and HEAD `ad8ef4d8bd72b05ded2daed5f2c8504ff9afcdc6`. Composer 2.5 reported 8,489 input tokens, 1,792 cache-read tokens, 211 output tokens, and 150 reasoning tokens. No dollar cost was reported. The assignment was not run again.

Offline `tests/test_cursor_execution.py` covers exact Git command forms, redirection and compound-command denial, scratch-file write authorization, production and secret denial, an approved pytest command, deterministic reports with no model usage, process exit codes, cancellation, timeout, result publishing without a second execution, and duplicate prevention. These tests do not call `grok`.

`forge-cursor` Git status, log, diff, and HEAD were verified on `/home/ubuntu/projects/hoodoo-dev`, which has its own `.git` directory. The same account remains blocked from `/home/ubuntu/projects/hoodoo` and `/home/ubuntu/hoodoo-secrets`.

Filesystem enforcement on 2026-12-05, run as `forge-cursor` and not as a model: writing `backend/app/forge/DENY_WRITE.txt` returned `Permission denied`. Writing `.git/DENY_WRITE.txt` returned `Permission denied`. Writing `.forge-scratch/acl-proof.txt` succeeded and the proof file was removed. Neither denied path was created. `git rev-parse HEAD` returned `ad8ef4d8bd72b05ded2daed5f2c8504ff9afcdc6`. `git status -sb` succeeded with `GIT_OPTIONAL_LOCKS=0` and did not rewrite `.git/index`.

The Forge Command regression suite passed 44 tests before deployment of `07c42573386f686e202260a007d3641cdaa03065`. After the API recreate, the homepage returned 200, staff routes returned 302, and unauthenticated API routes returned 401. Alembic head stayed `c7e2a1b04d90`. Product and inventory counts stayed 14, 14, and 0.

Sandboxed scratch test on 2026-12-05, also as `forge-cursor`: the host ran only `.forge-scratch/test_fc_live_007.py`. A neighboring `test_historical.py` that raises was not collected. The process exit code was 0. Pytest reported `2 passed` in 0.01 seconds. The wrapper duration was 0.463 seconds. The two tests asserted the module value and that `/home/ubuntu/hoodoo-secrets`, `/home/ubuntu/projects/hoodoo/.git`, and a write under `/usr` were unavailable inside the sandbox. The host calculated the module checksum. The proof files were removed. No model was called.

## Earlier results

## Disposable database

2026-12-04, `127.0.0.1:5437`, not production.

`python -m pytest -q` inside the API image with the development tree mounted: 60 passed on 2026-12-05. The suite covers the earlier monitor and library reads, Config through QC, the planned Stitch page, a Connect response with no jobs, a stored draft pattern with no size names, a supplier with no email, and requirement statuses without a completion percentage. A material with no cost stays null. A cost snapshot with null amounts is shown as not configured, not `0.00`. No equipment rows were inserted. No connector job was created.

Covered there, and not claimed as live integration:

- Signed-out and customer access rejected.
- Staff with manufacturing view can read.
- Agent create, show-once, and revoke. The test token was disposable and is not the production credential.
- Heartbeat replay, stale heartbeat, and recovery.
- Screenshot type and size limits. Anonymous image fetch returns 401.

## Live observation

Agent `forge-agent-51982cd23578` had `last_seen_at` 2026-12-04 20:55:10 UTC. Publisher `windows-service`. Computer state online. Progress text `6 of 11 planned tasks done (55%)`. Tests in the status document: passed 29, failed 0. Events 62. Screenshots 2. Unauthenticated screenshot URLs on both hosts returned 401.

The iPhone PWA was not installed from the server.

## Login path

2026-12-04. GET `https://forge.hoodooak.com/login` and GET `https://www.hoodooak.com/login` both return 200 and the sign-in form titled `Sign in | Hoodoo Alaska`. Signed-out `GET /forge/monitor` and `GET /forge/agents` return 302 to `/login?next=...`, and following those URLs returns 200. HEAD `/login` returns 404 on both hosts because the route is registered for GET only. The forge Host header does not change the login page. No application change was required.

## Shop checks

14 products. `upc-custom` base price 94.00. Storefront off. Live payments off. Email sink. Portal off. Orders 0. Database start time unchanged.

## Production reconciliation (2026-12-04 22:09 UTC)

Read-only reconciliation against `hoodoo_db`, `/var/log/nginx/access.log` + `error.log`, `docker logs hoodoo_api`, `/home/ubuntu/hoodoo-mfg-store/forge-monitor/`, and authenticated staff reads (`GET /api/v1/forge/monitor`, `/api/v1/forge/home`, `/api/v1/forge/screenshots/{id}`), compared with Claude's `WEBSITE_LINK_STATUS.md` and `CLAUDE_TO_CURSOR.md` (2026-12-04 12:10 AKST / 21:10 UTC).

### Claude claims vs production

- **21:09 UTC v0.1.5 snapshot match**: Claude's `16` heartbeats, `17` status reports, and `4` event batches came from `v0.1.5` (`instance 5c85aa86`, started `21:01:57 UTC`) at `21:09:43 UTC` (`upload.accepted_since_start` in revision `5c85aa86-000121` = `{"/events": 4, "/status": 17, "/agents/heartbeat": 16}`). Nginx logs for `21:01:55–21:09:45 UTC` match exactly: `16` HTTP 200 heartbeats (`15` stored rows + `1` `duplicate: true` replay at `21:02:30Z`), `17` HTTP 200 statuses, `4` HTTP 200 `/events` batches, `0` rejections in that window.
- **Cumulative production totals for `forge-agent-51982cd23578` at `2026-12-04T22:09:09Z`** (across instances `95726ef1` v0.1.3 `20:54:08–20:58:44Z`, `d37871b8` v0.1.4 `20:58:49–21:01:25Z`, `5c85aa86` v0.1.5 `21:01:58–22:08:47Z+`):
  - `forge_agents`: `2` rows (`forge-agent-51982cd23578` active, last seen updating continuously; `claude-windows-monitor` created `15:05:19 UTC` with `0` reports and `last_seen_at` null).
  - Heartbeats: `147` DB rows (`149` HTTP 200 responses, including `2` `duplicate: true` replays at `20:59:21Z` and `21:02:30Z`); `generated_at` `2026-12-04 20:54:08Z` – `22:08:47Z`; `received_at` `20:54:09.141222Z` – `22:08:58.296906Z`.
  - Status reports: `154` DB rows (`154` HTTP 200 responses, `1` `429` at `20:58:49Z`); `generated_at` `2026-12-04 20:54:08Z` – `22:08:47Z`; `received_at` `20:54:09.400800Z` – `22:08:47.950575Z`.
  - Events (`forge_events`): `94` DB rows across `28` distinct `received_at` timestamps (`22` `/events` 200s, `1` `/owner-actions` 200, `1` `/alerts` 200, plus embedded `status.notifications`/`owner_actions`); `ts_utc` `2026-12-04 16:35:35Z` – `22:00:36Z`; `received_at` `20:54:09.400800Z` – `22:00:43.316720Z`. Types: `79` `activity`, `5` `action`, `4` `warning`, `1` `application_stopped`, `1` `application_unresponsive`, `1` `development_stalled`, `1` `mcp_disconnected`, `1` `owner_action_done`, `1` `owner_input_required`; `1` `forge_action_resolutions` row (`origin=agent` at `20:54:40.046808Z`).
  - Screenshots: `2` DB rows (`3d` 53,464 B JPEG received `20:54:40.902585Z`, `2d` 66,937 B JPEG received `20:55:10.776496Z`, both `app=clo3d`, `source=native export`, `captured_at=2026-12-04 15:57:42Z`), both stored under `/home/ubuntu/hoodoo-mfg-store/forge-monitor/`.
  - Seeded or demonstration rows: `0` (`demonstration = true` count = `0`).

### Rejections and log findings

- `hoodoo_api` `docker logs` only shows 4 startup/Alembic lines (Alembic root logger level `WARNING` suppresses uvicorn access logs); HTTP status evidence comes from `/var/log/nginx/access.log` and `error.log`. Zero `422` or `500` responses occurred on `/api/v1/forge/`. Zero `401`s came from `HoodooForgeMonitor/1` (only unauthenticated curl checks/probes).
- **Discrepancy — rejections after 6 s pacing**:
  - `v0.1.3` hit `429` at `20:54:10Z` (`POST /events` 1 s after `POST /events`), `429` at `20:54:41Z` (`POST /screenshots` 1 s after `POST /screenshots`, before retrying and succeeding at `20:55:10Z`), and `409` at `20:54:40Z` (`POST /alerts`).
  - `v0.1.4` (`20:58:49–21:01:54Z`) hit **`429 rate_limited` at `20:58:49Z` on `POST /status`** (5 s after `v0.1.3`'s `20:58:44Z` status, hitting the server's 10 s `/status` interval) and **`502` at `21:01:35Z` on `POST /events`** (upstream reset during `hoodoo_api` container startup `21:01:30–32Z`, retried and accepted at `21:01:42Z`).
  - `v0.1.5` (`21:01:58Z+`) had zero `429`s, but hit **`409 event_conflict` three times on `POST /alerts`** (`21:19:01Z`, `21:27:56Z`, `22:00:55Z`; 4 total including `20:54:40Z`), which the agent's status payload records as `last_error: "409 event_conflict ... on /alerts (skipped)"`. Cause: `accept_status` embeds `status.notifications` (without `source`/`session_id`) into `forge_events` before `/alerts` posts the same `id` with different canonical fields.

### Dashboard and screenshot access control

- `GET /api/v1/forge/monitor` and `GET /api/v1/forge/home` (staff `mfg_reader` token on `www.hoodooak.com` and `forge.hoodooak.com`) match `forge-agent-51982cd23578`'s stored reports: `connection.state = "online"`, `publisher = "windows-service"`, `tests = 29 passed / 0 failed`, `progress_text = "6 of 11 planned tasks done (55%)"`, `7` applications, `1` CLO3D bridge, latest `80` of `94` stored events, `owner_actions.open_count = 0`, `demonstration = false`, `2` CLO screenshots (`captured_at_utc = 2026-12-04T15:57:42Z`, `age_seconds = 22064`, `stale = true` > 180 s threshold).
- `GET /api/v1/forge/screenshots/{id}` returns `200 image/jpeg` (`Cache-Control: no-store`, exact byte sizes `53464` and `66937`) for staff `mfg_reader` and **`401 Not authenticated`** when unauthenticated on both `www.hoodooak.com` and `forge.hoodooak.com`.
- **Dashboard discrepancy**: `alerts.items` displays 5 items (`3` `"high"`, `1` `"normal"`, `1` `"warning"`), while `alerts.critical` (`0`), `alerts.warning` (`1`), and `alerts.info` (`0`) exclude `"high"` and `"normal"` because `_alerts()` in `service.py` only tallies `critical`/`error`, `warning`, and `info`/`milestone`/`heartbeat`. Agent `development.task` also still says `(waiting for the agent credential)`.

## Worker health check — 2026-12-05 00:40 UTC

Read-only explore pass. No development worker started. No code/feature work. No container recreate. No nginx/DNS/schema change. Reporter dry-run only (events/tests channels; no credential present; HOODOO-NORTH card untouched).

### Workers

| Worker | Status | Assignment | Last meaningful activity | Last source file modified | Last completed command | Running now | Idle age | Waiting |
|---|---|---|---|---|---|---|---|---|
| f4dd5e6b (Continue Hoodoo Forge / development) | **stalled** after Connect deploy | Forge Connect draft contracts + honest staff page | Deployed Connect at `cb725b5` / record `2a44069`; then Windows computer-use clicks for Dropbox follow-up; no final Connect wrap-up message | `backend/tests/test_forge_monitor.py` (last code); docs `CURSOR_CURRENT_STATUS.md` / `DEPLOYMENT_STATUS.md` | git commit+fast-forward deploy of Connect; health curl loop | none (transcript idle ~50m) | ~50m (>15–20m) | Dropbox Cursor doc mirror unfinished; parent should **resume this same worker** for wrap-up + next roadmap item — do not spawn a competing developer |
| 48448b1f (Document Forge Stitch) | **stalled** | Docs-only Forge Stitch Dropbox mirror | Last step: focusing File Explorer / PowerShell in Cursor Dropbox folder | `docs/hoodoo-forge/cursor/FORGE_STITCH.md` | prepare PS-escaped Dropbox chunks | none (~77m) | ~77m | Blocked on Windows Dropbox UI / owner path access |
| aef883a5 (workstations) | **finished / idle** | Workstation label docs + production reconciliation (read-mostly) | Corrected repo coordination docs for HOODOO-NORTH / LAPTOP / BASE | reporter README / `HOODOO_LAPTOP_PLAN.md` (earlier); last shell rewrote status docs | doc rewrite shell for workstation assignments | none (~107m) | ~107m | No |
| 1c010d0c (this health check) | **active** | Worker health report | Writing this section | status docs only | forge_agents SQL; reporter dry-run | this explore agent | 0 | No |
| d22f8009 / acbdb2d4 / 485ff80b | **finished** | Prior status / suite readbacks | Reported suite and worker ages | none | transcript/terminal reads | none | 90m+ | No |
| 626c6c36 / ba7a26c7 / e12024c4 | **idle / finished** (older) | Monitor verify / nginx SSL / DNS facts | Completed earlier today | n/a | n/a | none | 2h–9h | No |

### Workstations / forge_agents (live, read-only)

- HOODOO-LAPTOP = this Cursor session (planned agent `forge-agent-hoodoo-laptop`; no production credential created).
- HOODOO-NORTH = Claude / Forge Monitor; live row `forge-agent-51982cd23578` name **HOODOO-NORTH**, not revoked, `last_seen_at` updating continuously, publisher windows-service, computer/computer_state online.
- HOODOO-BASE = reserved; no agent row.
- Also present: `claude-windows-monitor` (never seen; `last_seen_at` null).

### Git

- `/home/ubuntu/projects/hoodoo-p17`: branch `cursor/forge-monitor`, HEAD `2a44069`, clean.
- `/home/ubuntu/projects/hoodoo`: branch `cursor/staff-only-shop-and-configurator`, HEAD `2a44069`, clean.

### Tests

- Latest disposable suites in terminals: `711181` **56 passed / 0 failed** (exit 0, ~86s); `735334` **57 passed / 0 failed** (exit 0, ~88s). Docs record **59 passed** after Connect draft. No suite mid-run.
- Terminal `809424` still marked running (~1.8h) on nginx log inspect that points at stdout — hung shell metadata, not a test.

### Heartbeats vs real progress

- Last 2h for HOODOO-NORTH: ~233 heartbeat + ~246 status documents, 33 events, 1 screenshot. That pulse is manufacturing-agent keep-alive, not Cursor feature work.
- Agent status task text is still stale: `Connect Forge Monitor to the website (waiting for the agent credential)` — do not treat as current Cursor development state.
- Actual Cursor progress: staff Config–QC then Forge Connect draft + `/forge/connect` honesty page shipped (`845328c` → `73a6da8` → `cb725b5` → `2a44069`).

### Forge Connect

Website-side Connect milestone **did land** (draft contract + staff page with no jobs; deployed). Worker then went quiet during Dropbox UI follow-up. Connect is **not still coding**; remaining is wrap-up/docs sync and roadmap continuation on the same worker.

### Publish note

Dropbox `Development Status\Cursor\` is **not mounted on this Linux host**. Health report mirrored under repo `docs/hoodoo-forge/cursor/` in both checkouts. No secrets. Reporter dry-run only at 2026-12-05T00:40:38Z.
