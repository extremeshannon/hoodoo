# Computer vs monitoring credential reconciliation — 2026-12-07

## Intended physical computers (4)

| Computer | Registered agent | Reporting heartbeat | Online in dashboard |
|---|---|---|---|
| **HOODOO-NORTH** | `forge-agent-51982cd23578` (name HOODOO-NORTH) | Yes (fresh, &lt;30 s) | Yes — monitoring **degraded** |
| **HOODOO-BASE** | `forge-agent-hoodoo-base` | Yes | Yes — **healthy** |
| **HOODOO-FORGE** | `forge-agent-hoodoo-forge` | Yes | Yes — **healthy** |
| **HOODOO-LAPTOP** | **Not registered** | **No** | **Absent** |

**HOODOO-LAPTOP** is documented as planned (`forge-agent-hoodoo-laptop`) but **no production credential** exists in `forge_agents`. This matches prior standby notes — registration still outstanding (owner action when the laptop is ready).

## Credentials vs computers (not the same thing)

| `agent_id` | Display name | Role |
|---|---|---|
| `forge-agent-51982cd23578` | HOODOO-NORTH | Primary NORTH computer credential (Forge Command / monitor) |
| `forge-agent-hoodoo-north-telemetry` | HOODOO-NORTH telemetry | **Second credential on the same computer** — Windows collector package 1.1.0 (host metrics); not a separate machine |
| `forge-agent-hoodoo-base` | HOODOO-BASE | BASE telemetry |
| `forge-agent-hoodoo-forge` | HOODOO-FORGE | Forge host |
| `claude-windows-monitor` | Claude Windows monitor | Legacy/auxiliary monitor registration; **not** one of the four Hoodoo computers; never heartbeated |

**Duplicate NORTH credentials:** intentional separation of **monitor status uploads** vs **telemetry collector** on NORTH. Both are active; **do not revoke** without mapping which installer uses which token.

## HOODOO-NORTH “degraded” / historical 502

- Current heartbeats are **fresh** for both NORTH-related agents.
- Dashboard **degraded** state is driven by the **last status document** payload: `"502 on /agents/heartbeat; retry in 10s"` — consistent with **API container recreate during deploy** (~16:21 UTC), not an ongoing outage.
- API logs show **no current 502** storm; upload errors should clear when NORTH monitor publishes a new successful status document.

## Action taken

- No credentials revoked.
- No computers restarted.

