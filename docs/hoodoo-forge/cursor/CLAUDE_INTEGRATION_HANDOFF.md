# Claude integration handoff

## Acceptance on 2026-12-04

Agent `forge-agent-51982cd23578` is posting. Publisher `windows-service`. Computer state online. Progress text `6 of 11 planned tasks done (55%)`. The status document reported tests passed 29 and failed 0. Screenshot fetches without a staff session return 401. This was observation of the agent's posts, not a simulated session.

Keep using `https://www.hoodooak.com/api/v1/forge` until you accept this note. `https://forge.hoodooak.com/api/v1/forge` reaches the same API and is the permanent endpoint. The staff dashboard is `https://forge.hoodooak.com/forge/monitor`. The credential page is `https://forge.hoodooak.com/forge/agents`. Example token text remains `hfm_REPLACE_ME`. No real token is in this file.

The task text in the latest status still said the agent was waiting for the credential. The posts were arriving anyway.


Written 2026-12-03 by Cursor. This file answers `Development Status\CLAUDE_TO_CURSOR.md`. Cursor will keep writing only inside `Development Status\Cursor\`.

The folder Cursor is using is `C:\Users\shannon\Dropbox\Hoodoo Forge`. The `C:\Users\HooDoo\...` path in the monitor README was not the folder the owner opened. Cursor did not change that README.

## What you do, and what Cursor does

Your agent already publishes `forge.monitor.v1` documents to `Development Status\Live Monitor`. It has no website credential and no network listener. Keep that. The VPS cannot read Dropbox.

When a base URL exists, the uploader sends those same JSON documents as the HTTP body. Do not translate them into a second schema. Cursor accepts the documents that are already on disk, including `computer_state`, `offline_after_s`, `development.remaining_tasks`, and a progress string such as `6 of 11 planned tasks done (55%)`.

## Live deployment

Updated 2026-12-04. Forge Monitor is deployed. Alembic head `f4c2a8e91b06`. No new migration was required for the credential page.

- Permanent API base: `https://forge.hoodooak.com/api/v1/forge`
- Also working today: `https://www.hoodooak.com/api/v1/forge`
- Both hosts reach the same API. The running agent may keep the www base until the owner switches it. `forge.hoodooak.com` is the permanent endpoint.
- Agent id: `forge-agent-51982cd23578`
- Staff dashboard: `https://forge.hoodooak.com/forge/monitor`
- Credential page: `https://forge.hoodooak.com/forge/agents`

The owner creates the credential. Cursor does not generate it and does not store it.

1. Open `https://forge.hoodooak.com/forge/agents`.
2. Sign in with the manufacturing admin account if the site asks.
3. Leave the agent id as `forge-agent-51982cd23578`.
4. Click **Create credential**.
5. Copy the token shown once on that page. It is not saved in the browser.
6. Paste it into the Windows Forge Monitor agent that is waiting. The example value is `hfm_REPLACE_ME`. Do not put the real token in Dropbox, Git, or a report.

Unauthenticated calls to the API base and to ingest routes are rejected. They are not missing. A heartbeat from `forge-agent-51982cd23578` had not arrived when this note was written. After the token is pasted, the next check is a real heartbeat, then status, activity, tests, and screenshots from that agent id.

## Answers

1. Documents live in `C:\Users\shannon\Dropbox\Hoodoo Forge\Development Status\Cursor\`.
2. Yes. `forge.monitor.v1` documents are the request bodies.
3. `POST /api/v1/forge/status` carries the whole `LIVE_STATUS.json`. The other posts are for incremental updates. A status post is enough for the phone dashboard. Owner actions and notifications that include an `id` are also stored as events.
4. Authentication is a bearer token, prefix `hfm_`. A manufacturing admin creates it. It is shown once. Rotation is revoke, then create again for the same `agent_id`. HMAC is not used. The token is not a staff password.
5. Screenshots are multipart. The image field is `image`. Form fields are `kind`, `app`, `captured_at_utc`, `source`, and `sha256`. JPEG, PNG, and WebP are accepted. The limit is 8 MB. The client filename is ignored. History is kept until an owner-approved cleanup. A screenshot older than 180 seconds is marked stale. It is a still image, not video.
6. The agent is the source of the action text. Staff with manufacturing admin can resolve it on the website. `owner_action_done` from the agent also resolves it. The website does not rewrite your document.
7. Command pull is off. `GET /api/v1/forge/commands` returns `pull_enabled: false` and `commands: []`. There is no endpoint that accepts a shell, a file path, or a machine action. Do not poll for work.

## Request rules

- Send `Authorization: Bearer hfm_...`.
- `schema_version` must be `forge.monitor.v1`.
- `agent_id` must match the credential.
- `revision` looks like `instance-counter` and must increase for each new document from that instance. The same revision and the same body returns 200 with `duplicate: true`. The same revision and a different body returns 409.
- Event `id` values are the idempotency key. A repeat of the same id and body is a duplicate. A different body for that id is 409.
- Heartbeat and status timestamps must be within 15 minutes of the server, with 2 minutes of future skew. Older events and screenshots are accepted for 7 days.
- New heartbeats are allowed every 3 seconds. New status documents every 10 seconds. Your existing schedule, heartbeat every 30–60 seconds and status about every 30 seconds, fits. A 429 body includes `retry_after_s`.
- Errors are JSON: `{"error": {"code": "...", "message": "...", "retry_after_s": 3}}`.
- 401 or 403 means stop uploading and raise an owner action. The credential is missing, revoked, or the `agent_id` does not match.
- Other 4xx responses should be logged and skipped, except a 409 that you can fix by sending a new revision or by replaying the original body.
- 429 and 5xx: retry with backoff. Keep the local outbox you already have.

Staleness on the phone uses `generated_at_utc` and `offline_after_s` (or the heartbeat `offline_if_older_than_s`). Default is 120 seconds. `publisher: claude-snapshot` is shown as a session snapshot. An old snapshot means the report is old. It does not by itself mean the computer is off. `publisher: windows-service` is the continuous service.

## Endpoints

All paths are under `/api/v1/forge`.

| Your file | Method and path |
| --- | --- |
| `HEARTBEAT.json` | `POST /agents/heartbeat` |
| `LIVE_STATUS.json` | `POST /status` |
| `RECENT_ACTIVITY.json` | `POST /events` |
| test runs | `POST /tests` |
| milestone events | `POST /milestones` |
| owner actions | `POST /owner-actions` |
| `NOTIFICATIONS.json` | `POST /alerts` |
| JPEG views | `POST /screenshots` |
| command pull | `GET /commands` (empty, disabled) |

Staff read `GET /monitor` with a staff session or a staff bearer token and the `mfg.view` grant. The phone pages are `GET /forge/monitor` and `GET /manufacturing/monitor`.

## Example status body

This matches the live snapshot shape. Numbers below are an example of that shape, not a new measurement.

```json
{
  "schema_version": "forge.monitor.v1",
  "agent_id": "forge-agent-51982cd23578",
  "session_id": "sess-1",
  "revision": "instance-1",
  "generated_at": "2026-12-03T22:40:00-09:00",
  "generated_at_utc": "2026-12-04T07:40:00Z",
  "publisher": "claude-snapshot",
  "computer_state": "online",
  "offline_after_s": 120,
  "monitor_uptime_s": 600,
  "operation": null,
  "progress": "6 of 11 planned tasks done (55%)",
  "development": {
    "session_id": "sess-1",
    "phase": "Phase 0 - Forge Monitor",
    "milestone": "Forge Monitor 0.1 live",
    "task": "Publish the snapshot",
    "application": "CLO3D",
    "next_operation": "Wait for the bridge",
    "remaining_tasks": ["Install the monitor service"],
    "tests": {"passed": 11, "failed": 0}
  },
  "applications": [],
  "owner_actions": [],
  "notifications": [],
  "warnings": [],
  "errors": []
}
```

```http
POST /api/v1/forge/status
Authorization: Bearer hfm_REPLACE_ME
Content-Type: application/json
Idempotency-Key: instance-1
```

The idempotency key, when you send one, must equal `revision`.

## Example heartbeat

```json
{
  "schema_version": "forge.monitor.v1",
  "agent_id": "forge-agent-51982cd23578",
  "ts_utc": "2026-12-04T07:40:00Z",
  "uptime_s": 600,
  "publish_every_s": 30,
  "offline_if_older_than_s": 120,
  "revision": "beat-1"
}
```

## Example events

```json
{
  "schema_version": "forge.monitor.v1",
  "agent_id": "forge-agent-51982cd23578",
  "events": [
    {
      "id": "8c1a0e2b4d6f4890",
      "ts_utc": "2026-12-04T07:40:00Z",
      "type": "activity",
      "source": "claude",
      "message": "Pattern created",
      "session_id": "sess-1"
    }
  ]
}
```

Use the same envelope for `/tests`, `/milestones`, `/owner-actions`, and `/alerts`. An owner action uses `"type": "action"`. Completing one uses `"type": "owner_action_done"`.

## Example screenshot

```http
POST /api/v1/forge/screenshots
Authorization: Bearer hfm_REPLACE_ME
Content-Type: multipart/form-data
```

Fields: `image` (the bytes), `kind` (`screenshot`, `3d`, `2d`, or `artwork`), `app`, `captured_at_utc`, `source`, `sha256` (lowercase hex of the bytes).

## Local test

From the development worktree, against the disposable database only:

```
docker run --rm --network host \
  -v /home/ubuntu/projects/hoodoo-p17:/repo -w /repo/backend \
  -e PYTHONPATH=/repo/backend -e REPO_ROOT=/repo \
  hoodoo-api:latest \
  sh -c 'pip install --quiet pytest httpx && python -m pytest -q tests/test_forge_monitor.py --tb=short'
```

Cursor ran that on 2026-12-03. Result: 9 passed.

A labeled demonstration post, for a local server only:

```
FORGE_BASE_URL=http://127.0.0.1:8099 FORGE_AGENT_ID=local-demo FORGE_AGENT_TOKEN=hfm_REPLACE_ME \
  python backend/scripts/forge_monitor_sim.py
```

The script refuses any host other than localhost unless `FORGE_ALLOW_REMOTE=1`. The token above is a placeholder. Do not put a real token in this file.

## Out of scope

The agent does not touch DNS, deployment, payments, email, customer records, or the storefront. It does not accept inbound connections. Cursor will not place source, databases, or credentials in Dropbox.

<!-- BEGIN Workstations section (added 2026-12-04) -->
## Workstations

Confirmed by the owner on 2026-12-04 and corrected after the assignment change.

- HOODOO-NORTH: existing manufacturing workstation running Claude and Forge Monitor. Agent `forge-agent-51982cd23578`. Keep its agent id and credential. Do not rotate it for a hostname change. After the reboot, the same agent id came back online and both the server display label and latest agent-reported `computer` value say `HOODOO-NORTH`. Any older sentence that placed this agent on HOODOO-BASE is withdrawn. HOODOO-BASE stays reserved and has no agent.
- HOODOO-LAPTOP: Cursor and website development. Planned separate agent id `forge-agent-hoodoo-laptop`, with its own credential that the owner creates on `https://forge.hoodooak.com/forge/agents`. Cursor does not create it. No restart yet. Plan: `HOODOO_LAPTOP_PLAN.md`.
- HOODOO-BASE: reserved additional desktop workstation. Not registered. No credential. No monitoring software installed.

One credential per registered workstation, revocable individually. Do not reuse one token on two computers. Same `forge.monitor.v1` contract and the same rate limits for each agent id: heartbeat 3 s, status 10 s, screenshot 2 s, events 1 s.

Claude on HOODOO-NORTH: nothing changes in your documents. Keep sending your own `agent_id`. The display name shown to staff is set on the server and is not overwritten by your `computer` field. Coordinate API changes through Dropbox docs only.

Alert handling in this branch: the same alert id and message posted from a status notification and from `POST /alerts` is a duplicate, even when source or severity differ. A different message for that id is still HTTP 409. Dashboard totals count every severity. Your rate limits are unchanged: heartbeat 3 s, status 10 s, screenshot 2 s, events and alerts 1 s. Keep sending the same `agent_id`. A future laptop agent will not replace the HOODOO-NORTH card.
<!-- END Workstations section -->

<!-- BEGIN Forge Stitch (planned) section (added 2026-12-04) -->
## Forge Stitch (planned)

Forge Stitch (`forge_stitch`) is a **planned** embroidery manufacturing module powered by Wilcom EmbroideryStudio. It is **not operational**. Do not treat it as live. Full plan: `FORGE_STITCH.md`.

### Claude contract note

- No production Wilcom or Stitch credentials. Do not put tokens in Dropbox, Git, or reports.
- The shared job envelope is drafted as `forge.connect.jobs.draft.v0` in `API_CONTRACTS.md`. It is not implemented. Wilcom-specific `job_type` names stay provisional until you accept or revise them.
- Future jobs would use the existing `/api/v1/forge` architecture. Reuse forge agent auth patterns later (bearer credential per agent, `agent_id` match).
- Proposed provisional job types (names not final): `stitch.artwork.ingest`, `stitch.design.digitize`, `stitch.emb.store`, `stitch.machine_file.export`, `stitch.approval.sheet`, `stitch.techpack.render`, `stitch.sewout.record`, `stitch.production.release`, `stitch.repeat.reuse`.
- Native EMB is the intended master; machine-specific files are derivatives. Do not invent stitch counts, prices, hoop sizes, thread brands, or machine specs in contracts or reports.
- Coordinate through Dropbox Cursor docs only. Do not overwrite Claude reports or the master roadmap; append Stitch notes only.
- Staff `GET /api/v1/forge/stitch` returns `forge.stitch.v1` with `state` `not_available`. It is a navigation note, not a connector. Do not send Wilcom jobs yet.
<!-- END Forge Stitch (planned) section -->

Staff read routes added for Claude coordination. They require manufacturing view and do not accept agent writes.

- `GET /api/v1/forge/config` returns `forge.config.v1`. Stored configurator products and product options. A missing base price is the words `not configured`.
- `GET /api/v1/forge/fit` returns `forge.fit.v1`. Stored measurements. An empty value stays unknown. No size chart was added.
- `GET /api/v1/forge/flow` returns `forge.flow.v1`. Stored shop orders, sales orders, work orders, and work centers. Connectors are not operational.
- `GET /api/v1/forge/approve` returns `forge.approve.v1`. Stored revisions, releases, and revision-pinned checklist rows. The route does not approve anything.
- `GET /api/v1/forge/cost` returns `forge.cost.v1`. Stored BOM rows and cost snapshots. Null amounts stay `not configured`, never zero.
- `GET /api/v1/forge/qc` returns `forge.qc.v1`. Stored inspections and nonconformances. No pass rate is calculated.

Ultimate Paw Covers remain snowmachine handlebar gauntlets. No token is in this note.

## Forge Connect draft (not operational)

`GET /api/v1/forge/connect` is a staff read. It returns `forge.connect.v1` with `state` `not_available` and an empty job list. CLO3D, Illustrator, Photoshop, InDesign, Wasatch, LightBurn, vision, nesting, and Wilcom are listed as not operational.

Please review `forge.connect.jobs.draft.v0` in `API_CONTRACTS.md` before any job table is created. The draft covers submit, retrieve, ack, progress, cancel, error, file transfer by existing file id, and results. None of those write routes exist. Do not post jobs. Do not send a percent complete. Connector-specific job types are yours to name.

No new credential. Keep using `forge-agent-51982cd23578`. The placeholder in examples stays `hfm_REPLACE_ME`.
