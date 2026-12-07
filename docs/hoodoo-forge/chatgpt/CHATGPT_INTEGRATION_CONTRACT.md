# ChatGPT integration contract (Phase 5)

Versioned index: `MACHINE_READABLE_CONTRACTS_INDEX.json`.

## Transport

- **Assignments:** Dropbox Inbox (`ASSIGNMENT_SCHEMA.json`, schema `forge.command.assignment.v2`) — unchanged from `CHATGPT_COMMAND_CONTRACT.md`.
- **Status:** `Status/forge-command-status.json` and staff API mirrors (`/status-document`, `/overview`, `/queue`).

## Phase 5 API additions (staff auth)

| Endpoint | Purpose |
| --- | --- |
| `GET /api/v1/forge/command/queue` | Central assignment queue buckets |
| `GET /api/v1/forge/command/supervision` | Scheduled supervision metadata (inactive in STANDBY) |
| `GET /api/v1/forge/command/ai-budget` | Spend vs monthly budget |
| `GET /api/v1/forge/command/backup-status` | Manufacturing + deploy backup health |
| `POST /api/v1/forge/command/assignments/{key}/lifecycle` | Owner lifecycle transitions (`mfg.admin`) |

## Supervisory integration rules

1. Dropbox write does not authorize dispatch — grants + operational mode **ACTIVE** still required for development assignments.
2. Lifecycle vocabulary in the database is richer than bridge `stage`; ChatGPT continues to use status-document `lifecycle` until envelopes add `lifecycle_state`.
3. Scheduled token use is documented in `SCHEDULED_SUPERVISION.md` and is **off** while mode is STANDBY.

## Operation catalog (deployed)

Auth: staff endpoints need `mfg.view` or `mfg.admin` unless noted. GitHub/Dropbox paths use repo `extremeshannon/hoodoo-forge-command` mirrored under `/Hoodoo Forge/Forge Command/`.

| Operation | Read path | Write path | Required fields | Response |
|-----------|-----------|------------|-----------------|----------|
| Infrastructure status | `GET /api/v1/forge/infrastructure` | — | Session auth | `computers[]`, `readiness_layers`, `capabilities` |
| Computer status | `GET /api/v1/forge/infrastructure/computers/{name}` | — | `name` ∈ four computers | Computer detail + events |
| Agent capabilities | Infrastructure payload `capabilities` / `readiness_layers` | — | — | Per-capability `state`, `source` |
| Assignment submission | — | GitHub `inbox/{id}.json` or Dropbox Inbox | `ASSIGNMENT_SCHEMA.json` | Bridge ack or error file |
| Assignment authorization | — | Owner: grants + ACTIVE mode | Command Center actions | `session.submission_grant`, `development_grant` |
| Assignment progress | `Status/forge-command-status.json` | — | `id` | `assignments[]` lifecycle/stage |
| Assignment completion | `Results/{id}.json` | Participant writes result | `forge.command.result.v1` | `result`, `participant` |
| Assignment review | `Reports/{id}-review.json` (convention) | ChatGPT | `decision`: accept/revise | Recorded in status |
| Acceptance decision | — | Lifecycle API or review file | `ACCEPTED` / criteria met | Terminal lifecycle |
| Revision request | — | Review file or lifecycle | `REVISION_REQUIRED` | Re-queue |
| Pause request | — | Owner: Pause session | — | `display_status: paused` |
| Cancellation | — | Lifecycle `CANCELLED` or close API | `mfg.admin` | Assignment closed |
| Operational mode | `GET /command/operational-mode` | `POST /command/operational-mode` | `mode`, `reason` | `STANDBY` default |
| Owner approval | `status.required_owner_decisions` | Resolve owner actions API | — | Open count |
| Budget reporting | `GET /command/ai-budget` | `POST /command/ai-budget/entries` | cost fields | `spent_usd`, `state` |

## Validation rules (assignments)

- Reject unknown keys; reject `command`, `shell`, `cmd`, `script`, `argv`, `exec` at any depth.
- `id` 8–80 chars `[A-Za-z0-9._:-]`; never reuse historical ids.
- `operation: assignment` requires active **development grant** with matching `scope.kind`.
- `depends_on` entries must have `Results/{dep}.json` before dispatch.

## GitHub inbox layout

```
inbox/{id}.json          # assignment envelope v2
Reports/{id}-review.json # optional ChatGPT review
```

Mirror paths replace `inbox/` with `/Hoodoo Forge/Forge Command/Inbox/` when using Dropbox transport only.