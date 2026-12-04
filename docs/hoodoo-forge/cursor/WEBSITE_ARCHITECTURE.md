# Website architecture

Updated 2026-12-04.

`www.hoodooak.com` is the Hoodoo Alaska storefront. `forge.hoodooak.com` is the manufacturing host. Both proxy to the same API. On the forge host, `/` redirects to `/forge` after staff sign-in.

`/forge` is the staff home. It reads stored manufacturing counts and the Forge Monitor dashboard. `/forge/monitor` is the phone monitor. `/forge/agents` issues the ingest credential. `/manufacturing` routes are unchanged.

Modules without a screen are marked not available. There is no second file vault. Production, In Work, and Archive remain the stored organization stages.

Colors are charcoal `#111318` and forge orange `#F97316`. No registered-mark symbol is used.

<!-- BEGIN Workstations section (added 2026-12-04) -->
## Workstations

Confirmed by the owner on 2026-12-04 and corrected after the assignment change.

| Workstation | Role | Forge agent | Status |
| --- | --- | --- | --- |
| HOODOO-NORTH | Existing manufacturing workstation running Claude and Forge Monitor | `forge-agent-51982cd23578` | Registered and back online after reboot. Server display label is `HOODOO-NORTH`. Latest agent-reported `computer` value is also `HOODOO-NORTH`. |
| HOODOO-LAPTOP | Cursor and website development | `forge-agent-hoodoo-laptop` (planned) | Planned only. No restart yet. Dry-run reporter scaffolding exists, but no production credential is in use. |
| HOODOO-BASE | Reserved additional desktop workstation | None | Reserved. No monitoring software installed yet. |

- One credential per registered workstation. Each credential is revocable on its own at `https://forge.hoodooak.com/forge/agents`.
- The agent id is fixed when the credential is created and is never changed. The display name is a separate server-side label (`forge_agents.name`). The agent's own reports confirm their own `computer` field and never overwrite that display label.
- The agent's reports carry a `computer` field. The server stores it inside the report and does not show it on the phone monitor.
- The monitor reads the newest status and heartbeat across all agents. It is not per-agent yet, so a second reporting workstation needs a small dashboard change before it posts heartbeat or status. Details: `HOODOO_LAPTOP_PLAN.md`.
- Coordination backlog: fix duplicate alerts and 409s, count every alert severity correctly, add current-task timestamps and explicit task states, show where AI clients and remote commands are running, and prepare a reusable future installer.
- No multi-computer scheduling, installer, or distributed processing exists yet.
<!-- END Workstations section -->
