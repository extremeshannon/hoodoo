# Computer monitoring — Phase 4 report

**As of:** 2026-12-07 post-deploy (`629472b`)

## Four computers in Forge Command / Infrastructure

| Computer | Registry agent(s) | DB registration | Heartbeat |
|----------|-------------------|-----------------|-----------|
| **HOODOO-NORTH** | `forge-agent-51982cd23578`, `forge-agent-hoodoo-north-telemetry` | Both registered | **Seen** (dual credentials, same machine) |
| **HOODOO-BASE** | `forge-agent-hoodoo-base` | Registered | **Seen** |
| **HOODOO-LAPTOP** | `forge-agent-hoodoo-laptop` | Registered | **Not yet** (awaiting monitor install) |
| **HOODOO-FORGE** | `forge-agent-hoodoo-forge` | Registered | **Seen** |

UI groups credentials under each computer; infrastructure detail lists **credentials** and **capabilities** tables.

## HOODOO-LAPTOP registration

- Production agent row **`forge-agent-hoodoo-laptop`** / name **HOODOO-LAPTOP** created via supported Forge Monitor token workflow.
- Install token stored for owner handoff (not reproduced in this report). File on VPS manufacturing store: `forge-command/HOODOO-LAPTOP-INSTALL.token` (rotate via Forge Command if lost).

### Owner install steps (exact)

1. Open **Forge Command → Computers**: `https://forge.hoodooak.com/forge/command/computers`
2. Select **HOODOO-LAPTOP** → **Install** (or **Rotate credential** if the token was not saved).
3. On the laptop, run the Forge Monitor installer with the issued token (same workflow as BASE/FORGE).
4. Confirm the computer shows **online** and credentials list `forge-agent-hoodoo-laptop`.

## NORTH credentials

- **Preserved:** primary monitor + `forge-agent-hoodoo-north-telemetry` (host metrics collector). Do not revoke without mapping installers.

## Stale degraded / historical 502

- Code path `_upload_error_current()` in `infrastructure.py` treats status-document upload **502** as non-current when heartbeat is newer than the error timestamp, so resolved deploy blips should not permanently mark a healthy machine degraded.

## Legacy

- `claude-windows-monitor` remains **superseded** (audit only); does not count as a fifth computer.

## Not done on VPS

- No physical computer restarts.