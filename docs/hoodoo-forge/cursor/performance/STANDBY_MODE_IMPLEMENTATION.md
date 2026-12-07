# Forge Command operational modes — implementation report

**Deployed commit:** `629472b` (2026-12-07 UTC)  
**Production default after migration:** **STANDBY**

## Modes

| Mode | New AI dev assignments | Scheduled token check-ins | Cursor CLI auto-dispatch | Passive infra |
|------|------------------------|---------------------------|--------------------------|---------------|
| **ACTIVE** | Yes | Yes | Yes | Unchanged |
| **STANDBY** | No (held) | No | No | Telemetry, website, DB, Dropbox sync, backups, GitHub poll (manual check-now only), remote access |
| **MAINTENANCE** | Paused | No | No | Unrelated services preserved |
| **EMERGENCY_STOP** | No | No | No (grants revoked) | Production infra + remote access; resume needs `resume_authorized` |

Physical computers are **never** shut down, slept, or restarted for standby.

## Server-side persistence

- Tables: `forge_operational_mode` (singleton `id=1`), `forge_operational_mode_events` (audit).
- API: `GET/POST /api/v1/forge/command/operational-mode`, `POST .../operational-mode/ack`, `POST .../bridge/operational-mode/ack`.
- Bridge loads mode via `GET /bridge/session` (`_session_payload` embeds `operational_mode`).

## Enforcement

- **Development authorize:** `authorize_development(..., operational_mode=)` → `hold` with `operational_standby` / `maintenance_mode` / `emergency_stop`.
- **Bridge:** `should_scan_inbox` / `should_dispatch` consult mode; inbox scan only on manual check-now when not ACTIVE (except ACTIVE allows normal poll).
- **Development grant API:** 409 unless mode is ACTIVE.
- **Start development session:** 409 unless `allows_session_start` (ACTIVE only).
- **EMERGENCY_STOP:** `apply_emergency_effects()` stops session, revokes grants, records checkpoint.

## UI

- Forge Command **Command Center** — operational mode panel and cards (`command-center.js`).
- Desktop and mobile web use the same staff/admin API (Bearer auth).

## Agent acknowledgement

- On mode change, `acknowledged_at` clears until acknowledged.
- Bridge posts `POST /bridge/operational-mode/ack` when `changed_at` > `acknowledged_at`.
- **Verified in production:** `acknowledged_by = forge-command-bridge` for initial STANDBY.

## Status document

- `forge.command.status.v2` session block includes `operational_mode` snapshot for ChatGPT consumers.

## Tests

- `tests/test_operational_mode.py` — persistence, standby hold, emergency resume authorization, audit events.
- `tests/test_forge_development_dispatch.py` — grants require ACTIVE fixture.
- Full Phase 4 subset: **60 passed** before deploy.

## Resume

- Leaving **EMERGENCY_STOP** for **ACTIVE** requires `resume_authorized: true` on `POST /operational-mode`.
- Owner sets **ACTIVE** explicitly when ready to allow development and token-consuming automation again.