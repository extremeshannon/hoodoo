# Website architecture

Updated 2026-12-04.

`www.hoodooak.com` is the Hoodoo Alaska storefront. `forge.hoodooak.com` is the manufacturing host. Both proxy to the same API. On the forge host, `/` redirects to `/forge` after staff sign-in.

`/forge` is the staff home. It reads stored manufacturing counts and the Forge Monitor dashboard. `/forge/vault`, `/forge/materials`, and `/forge/equipment` read the existing product, file, material, and equipment records. `/forge/monitor` is the phone monitor. `/forge/agents` issues the ingest credential. `/manufacturing` remains the editor. Production, In Work, and Archive are the stored organization stages.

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
- The primary monitor card stays on HOODOO-NORTH (`forge-agent-51982cd23578`) when that agent is active. Other agents are separate workstation rows. Details: `HOODOO_LAPTOP_PLAN.md`.
- Alert retries, severity totals, and current-task states are in this branch. Showing where a remote command runs, and a reusable installer, are still open.
- No multi-computer scheduling, installer, or distributed processing exists yet.
<!-- END Workstations section -->

<!-- BEGIN Modules section (Forge Stitch planned; added 2026-12-04) -->
## Modules

Modules without a working screen stay labeled not available. This list is architecture intent, not a live feature matrix.

| Module | Internal id | Status |
| --- | --- | --- |
| Forge Monitor | (live ingest under `/api/v1/forge`) | Operational for agent heartbeat/status/events/screenshots |
| Forge Vault | `/forge/vault` | Reads existing product and file records. No second vault. |
| Materials | `/forge/materials` | Reads stored material rows. Missing cost and stock stay unknown. |
| Equipment | `/forge/equipment` | Reads stored library rows. Stated machine facts are notes, not rows. |
| Config / Fit / Flow / Connect / Approve / Cost / QC | — | Unavailable until real records support them |
| **Forge Stitch** | `forge_stitch` | **Planned only — not operational.** Embroidery manufacturing module powered by Wilcom EmbroideryStudio. Plan: `FORGE_STITCH.md`. Do not present as live. |

Forge Stitch integrates later with Vault, Materials, Equipment, Config, Cost, Flow, Approve, Docs, QC, and Monitor. Future Wilcom connector jobs would use `/api/v1/forge`. Legacy `embroidery.html` / staff decoration tooling may be evaluated later; it is not Forge Stitch complete.
<!-- END Modules section -->
