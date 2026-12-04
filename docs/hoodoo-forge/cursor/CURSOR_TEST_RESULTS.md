# Cursor test results

## Disposable database

2026-12-04, `127.0.0.1:5437`, not production.

`python -m pytest -q` inside the API image with the development tree mounted: 58 passed on 2026-12-04. The suite covers forge-host login, idempotent alert retries, severity totals, last-known tasks, a second agent that does not replace the HOODOO-NORTH card, staff reads of Vault, Materials, and Equipment, and staff reads of Config, Fit, Flow, Approve, Cost, QC, and the planned Stitch page. A material with no cost stays null. A cost snapshot with null amounts is shown as not configured, not `0.00`. No equipment rows were inserted.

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
