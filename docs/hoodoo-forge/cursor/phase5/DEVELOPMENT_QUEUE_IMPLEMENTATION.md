# Development queue implementation

**Schema:** `forge.development_queue.v1`  
**API:** `GET /api/v1/forge/command/queue` (staff, `mfg.view`)

## Buckets

`active`, `queued`, `review`, `blocked`, `done` — derived from `lifecycle_state` on `forge_command_assignments` plus assignment `status`.

## Lifecycle transitions

Owner-only: `POST /api/v1/forge/command/assignments/{key}/lifecycle` with body `{"lifecycle_state":"AUTHORIZED","note":""}`.

See `docs/hoodoo-forge/chatgpt/ASSIGNMENT_LIFECYCLE_SPECIFICATION.md`.

## Overview integration

`GET /api/v1/forge/command/overview` includes compact queue counts for Command Center cards (mobile + desktop).