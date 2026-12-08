# ChatGPT end-to-end acceptance — owner runbook

**Preconditions:** Production commit `6b08d3f` or later. Forge Command **STANDBY** until step 2 unless owner has already set **ACTIVE** for this run. Four computers online.

## Repository and paths

| Role | Location |
|------|----------|
| Command repo (assignments) | GitHub `extremeshannon/hoodoo-forge-command` — branch default, files under `inbox/{id}.json` |
| Dropbox mirror (optional) | `/Hoodoo Forge/Forge Command/Inbox/{id}.json` |
| Status | `/Hoodoo Forge/Forge Command/Status/forge-command-status.json` |
| Results | `/Hoodoo Forge/Forge Command/Results/{id}.json` |
| Staff API | `https://www.hoodooak.com/api/v1/forge/command/*` (session cookie or bearer) |

Use **`CHATGPT_E2E_ASSIGNMENT_EXAMPLE.json`** as the assignment body. **Generate a new id** if `fc-e2e-phase5-accept-01` was ever used.

## Owner sequence (do not skip)

1. **Verify status (ChatGPT)** — Read `Status/forge-command-status.json`. Confirm `operational_mode.mode` is `STANDBY`, `deployment.commit` matches production, agents listed.
2. **Authorize ACTIVE (owner)** — Mobile/desktop Command Center → Operational mode → **ACTIVE** with reason `ChatGPT E2E acceptance test`.
3. **Start development session (owner)** — Command Center → **Start development** (bridge session running).
4. **Submission grant (owner)** — **Grant read-only submissions for 1 hour** (includes `assignment` only if named; for this test also grant development).
5. **Development grant (owner)** — **Grant scratch development for 1 hour** — scopes `scratch`, assignee `cursor`, max open `1`.
6. **ChatGPT submits** — Push `inbox/fc-e2e-phase5-accept-01.json` to `hoodoo-forge-command` (exact JSON from example).
7. **Bridge pickup** — Within one bridge tick (~30s) or tap **Check now**. Status document should list assignment `accepted`/`running`.
8. **Cursor execution** — Runner executes scratch assignment; result under `Results/{id}.json`.
9. **ChatGPT reviews** — Read result; verify `evidence.txt` contains `FORGE-E2E-PHASE5-OK` and the quoted operational mode from the status document.
10. **Acceptance envelope (ChatGPT)** — Publish review JSON to `Reports/fc-e2e-phase5-accept-01-review.json` (schema `forge.command.review.v1` in contract doc) **or** API lifecycle `POST .../assignments/{id}/lifecycle` with `ACCEPTED` if using staff API mirror.
11. **Return to STANDBY (owner)** — Operational mode **STANDBY**, **Stop** development session, revoke grants.

## Success criteria

- Assignment reaches terminal state **COMPLETED** or **ACCEPTED** in status document and `forge_command_assignments`.
- No dispatch while mode was STANDBY before step 2.
- No Claude queue changes (assignee is Cursor only).
- Dropbox `Results/{id}.json` exists with `participant: cursor`.

## Abort

Set **EMERGENCY_STOP** only if required; otherwise **Stop** session and **STANDBY**. Do not restart computers.