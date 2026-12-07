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