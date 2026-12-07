# Agent capability monitoring — Phase 4

**Deployed:** `629472b` — server builds an extensible capability list per computer (`capabilities.py` + infrastructure payload).

## Design principles

- **Computer online ≠ connector healthy.** Capabilities are listed individually with explicit state.
- **States:** `verified`, `unavailable`, `stale`, `unknown` (connectors default to `unknown` until manufacturing-side reporting exists).
- **Contract** is JSON on each computer in `GET /api/v1/forge/infrastructure` (and compact infra in the Forge Command status document).

## Capability IDs (17)

`computer_connectivity`, `agent_connectivity`, `agent_session_identity`, `assigned_workstation`, `local_shell`, `github`, `dropbox`, `clo3d`, `clo3d_bridge`, `illustrator`, `photoshop`, `indesign`, `cursor_cli`, `current_ai_model`, `active_assignment`, `last_checkpoint`, `blocking_conditions`.

## Current data sources

| Capability | Source today |
|------------|----------------|
| Computer connectivity | Forge Monitor heartbeat recency |
| Agent connectivity | AI developer cards / heartbeat when present |
| CLO3D / Adobe connectors | **unknown** — awaiting coordinated reports from Claude manufacturing environment |
| Cursor CLI | Inferred from Forge Command cursor activity when on FORGE/LAPTOP |
| Dropbox / GitHub | Partially inferred from bridge/VPS context; not verified per-workstation without monitor extensions |

## Coordination with Claude manufacturing

- **No changes** were made to Claude’s production manufacturing projects.
- Recommended next step: extend the existing monitor/heartbeat JSON with a `capabilities` object matching the IDs above; Hoodoo Forge already renders the table on **Computers → detail**.

## UI

- `infrastructure.js` — capability table on computer detail; INSTALL action for HOODOO-LAPTOP and HOODOO-FORGE.