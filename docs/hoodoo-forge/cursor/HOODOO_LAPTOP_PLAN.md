# HOODOO-LAPTOP monitoring plan

Written 2026-12-04. Design and scaffolding only. Nothing here is registered or running against production. No token or secret is in this file.

## Workstations

- HOODOO-NORTH: existing manufacturing workstation running Claude and Forge Monitor. Agent `forge-agent-51982cd23578`.
- HOODOO-LAPTOP: Cursor and website development. Planned agent `forge-agent-hoodoo-laptop`.
- HOODOO-BASE: reserved additional desktop workstation. No agent, no credential.

One credential per registered workstation. Each is revocable on its own at `https://forge.hoodooak.com/forge/agents`.

## Plan

1. The owner opens `https://forge.hoodooak.com/forge/agents`, enters the agent id and display name below, and clicks Create. Cursor does not create it.
2. The owner copies the token shown once into a private file outside any git folder, for example `~/.hoodoo/forge-laptop.token` with mode 600, or into the `FORGE_AGENT_TOKEN` environment variable.
3. Run `tools/forge-cursor-reporter/forge_cursor_reporter.py` in dry-run first and read the payloads.
4. Go live with events only. Add heartbeat and status after the dashboard is per-agent (see "Known gap").
5. The laptop agent id never reuses the HOODOO-NORTH manufacturing agent id. Never change an agent id after it is registered.

## Example registration (what the owner types on the credential page)

```json
{
  "agent_id": "forge-agent-hoodoo-laptop",
  "name": "HOODOO-LAPTOP"
}
```

The page sends this to `POST /api/v1/forge/agents`. The reply contains the token once. The example token text is `hfm_REPLACE_ME`.

## Contract and rate limits

Same `forge.monitor.v1` contract and base `https://forge.hoodooak.com/api/v1/forge`. The limit is per agent id and per type.

| Type | Endpoint | Minimum gap |
| --- | --- | --- |
| heartbeat | `POST /agents/heartbeat` | 3 s |
| status | `POST /status` | 10 s |
| screenshot | `POST /screenshots` | 2 s |
| events | `POST /events` (tests, milestones, owner actions, alerts have their own 1 s buckets) | 1 s |

A 429 carries `Retry-After`. Revisions look like `instance-counter` and must increase per instance. Heartbeat and status timestamps must be within 15 minutes past and 2 minutes future.

## Cursor activity report

Metadata only. All times are UTC.

| Field | Source | Example |
| --- | --- | --- |
| branch | `git rev-parse --abbrev-ref HEAD` | `cursor/forge-monitor` |
| task | one short sentence supplied by the owner or Cursor | `Build the Forge dashboard` |
| last test result | counts and a time from a small result file | passed 29, failed 0, `2026-12-04T22:00:00Z` |
| last commit SHA | `git rev-parse HEAD` | 40 hex characters |
| last commit time | `git log -1 --format=%cI`, converted to UTC | `2026-12-04T21:40:00Z` |
| collected time | the reporter clock | `2026-12-04T22:31:07Z` |

Never sent: source code, file contents, diffs, commit messages, file paths beyond the repo folder name, environment values, tokens. Task text is cut to 240 characters and anything that looks like a token or secret is replaced with `[redacted]`.

Example events body (`POST /events`):

```json
{
  "schema_version": "forge.monitor.v1",
  "agent_id": "forge-agent-hoodoo-laptop",
  "events": [
    {
      "id": "cursor-act-0e1c78666c09094b240e82b4",
      "ts_utc": "2026-12-04T22:31:07Z",
      "type": "activity",
      "source": "cursor-hoodoo-laptop",
      "message": "Cursor on cursor/forge-monitor: Build the Forge dashboard | tests passed 29 failed 0 at 2026-12-04T22:00:00Z | commit b693b9fa4c46",
      "session_id": "cursor-2988ebc0"
    }
  ]
}
```

Example heartbeat body, for later (`POST /agents/heartbeat`):

```json
{
  "schema_version": "forge.monitor.v1",
  "agent_id": "forge-agent-hoodoo-laptop",
  "ts_utc": "2026-12-04T22:31:07Z",
  "computer": "HOODOO-LAPTOP",
  "uptime_s": 600,
  "publish_every_s": 30,
  "offline_if_older_than_s": 120,
  "revision": "a1b2c3d4-000001"
}
```

## Known gap: the dashboard is not per-agent

`dashboard()` in `backend/app/forge/service.py` takes the newest status and newest heartbeat across all agents. `GET /monitor` has no agent filter, and the monitor page does not show the computer name. If the laptop posted status or heartbeat today, it would take over the "Development computer" card and the HOODOO-NORTH data would flip with it. Events and tests only add rows to the shared activity feed, labelled by `source`.

Small code change needed before laptop heartbeat and status go live (not made here):

1. In `dashboard()`, select status and heartbeat per agent. Join `forge_agents` and return a list of workstations, each with `agent_id`, `name`, connection state, age, and its own current task and tests.
2. Show `ForgeAgent.name` as the card title in `monitor.js`, one card per active agent.
3. Show the agent name next to each activity event (join on `agent_pk`) so HOODOO-NORTH and HOODOO-LAPTOP events are distinguishable.
4. Add `name` to the agents page list so the owner can see which credential is which.

The reporter refuses heartbeat and status unless `--allow-status-takeover` is given, so the gap cannot be hit by accident.

## Out of scope

No multi-computer scheduling, installers, or distributed processing. The reporter never posts screenshots and never pulls commands.
