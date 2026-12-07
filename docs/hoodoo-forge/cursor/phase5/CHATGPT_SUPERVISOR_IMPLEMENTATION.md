# ChatGPT Command Supervisor — Phase 5 foundation

**Status:** Engineering complete · **Mode:** STANDBY (supervisor dispatch gated; read-only status retrieval remains available via existing channels)

## Established channels (reuse)

| Function | Channel |
|----------|---------|
| Assignment inbox | GitHub `extremeshannon/hoodoo-forge-command` |
| Status + results | Dropbox `Hoodoo Forge/Forge Command/` (`Status/forge-command-status.json`, `Results/`, `Errors/`) |
| Infrastructure acceptance | Dropbox `Development Status/Cursor/Phase 5/INFRASTRUCTURE_STATUS_VERIFIED.json` |
| API (staff auth) | `GET /api/v1/forge/command/overview`, `/infrastructure`, `/operational-mode`, `/status-document` |

## Supervisor capabilities (Phase 5 plan)

1. **Read** — operational mode, computers, capabilities, assignments, blockers (via status document + API snapshots).
2. **Submit** — authorized assignments through GitHub inbox (existing `forge.command.assignment.v2`).
3. **Review** — structured acceptance/revision envelopes (lifecycle spec in progress).
4. **Scheduled** — only when mode **ACTIVE** and budget allows; `GET /supervision` + `SCHEDULED_SUPERVISION.md`.

## Limitations (honest)

- ChatGPT has no persistent VPS shell; execution is via Forge Command bridge + agents.
- Token-consuming scheduled runs are **off** in STANDBY.
- Independent ChatGPT E2E acceptance requires ChatGPT, not Cursor simulation.

## Delivered

- `docs/hoodoo-forge/chatgpt/CHATGPT_INTEGRATION_CONTRACT.md`
- `docs/hoodoo-forge/chatgpt/ASSIGNMENT_LIFECYCLE_SPECIFICATION.md`
- `DEVELOPMENT_QUEUE_IMPLEMENTATION.md`

## Remaining acceptance

- Independent ChatGPT E2E with owner ACTIVE session + grant (cannot be simulated by Cursor).