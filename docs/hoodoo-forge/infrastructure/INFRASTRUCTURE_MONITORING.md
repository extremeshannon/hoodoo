# Forge infrastructure monitoring

Built on the existing Forge Monitor (agents, tokens, heartbeat documents, events, screenshots). No new tables,
service or credential type. Page: `/forge/command/computers` (overview) and `/forge/command/computers/{NAME}` (detail).

## Four separate layers
| Layer | Source | Never confused with |
| --- | --- | --- |
| Computer connectivity | newest authenticated heartbeat | the AI agent being active |
| Monitoring service | heartbeat age, monitor uptime, upload errors | the computer being up |
| Application status | collector process checks and monitor status | AI agent activity |
| AI agent activity | Forge Command heartbeats and assignments (Claude, Cursor) | a process check |

An AI heartbeat on a computer that has no monitor agent does **not** verify the computer (`unregistered`, with a note).

## States
`online` (heartbeat within the monitor's own limit), `stale` (past the limit, under 15 minutes), `offline` (registered
monitor silent over 15 minutes), `unregistered` (no agent; not called offline), `unverified` (agent exists, never
reported), `restarting` (the computer announced shutdown or restart, or a restart was just detected).

## Telemetry (heartbeat `telemetry` block, `forge.host.telemetry.v1`)
CPU percent, memory, fixed disks, uptime and boot time, GPU (NVIDIA only; empty list means *unsupported*), watched
application processes, `previous_shutdown` (`clean` / `unexpected` / `unknown`), `lifecycle`. A value that is missing,
non-numeric, negative, over 100 percent or non-finite is dropped and shown as **Not reported**. It is never zero.
A monitor that already sends a `resources` block on its status document is read the same way.

## Derived records (ForgeEvent, never deleted)
Comparing consecutive heartbeats records `computer_restart`, `computer_unexpected_shutdown`, `monitor_restart`,
`heartbeat_gap`, `application_stopped`. A stopped application is recorded as "cause not known"; a crash is never claimed.
Warnings carry a `scope`: only `current` ones are counted; older or stale-report alerts are `historical`, with the report age.

## Time
Stored times are UTC. Every time in the API is `{utc, local}` with `local` in America/Anchorage.

## Read-only access
- `GET /api/v1/forge/infrastructure` and `GET /api/v1/forge/infrastructure/computers/{name}` (manufacturing reader; no write verbs).
- The same data, compact, is in the Dropbox `Status/forge-command-status.json` under `infrastructure`, which ChatGPT already reads
  through its authorized Dropbox connector.

## Registrations
`claude-windows-monitor` is an early placeholder that never reported. It is listed as `superseded` for HOODOO-BASE and kept
for audit. HOODOO-BASE reports as `forge-agent-hoodoo-base`.

## Collectors
`tools/forge-host-telemetry/` (Windows and Linux, standard library). HOODOO-FORGE: systemd `forge-host-telemetry.service`.
Windows: `install-windows.ps1` registers a boot-time scheduled task that restarts itself; it does not restart the computer
or touch any application.
