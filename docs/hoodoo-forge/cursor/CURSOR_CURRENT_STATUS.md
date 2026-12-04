# Cursor current status

Updated 2026-12-04.

Forge Monitor is deployed. Agent `forge-agent-51982cd23578` remains the live manufacturing workstation agent posting to `https://www.hoodooak.com/api/v1/forge`. The same agent identity and credential persisted through the Windows reboot and rename. The server-side display label on that row is now `HOODOO-NORTH`.

After the reboot, that same agent id came back online with publisher `windows-service`, `computer_state` `online`, and fresh heartbeat and status posts. The latest observed report says `computer: HOODOO-NORTH`, which now matches the corrected owner assignment. The agent reports confirm their own `computer` field; they do not overwrite the server-side display label.

Recovery after reboot and hostname change is represented correctly enough for continuity: the posting gap was brief, the same agent id resumed, and the dashboard returns to fresh/online once a new heartbeat arrives. With the current 120-second offline threshold, a shorter reboot gap may never render as stale.

HOODOO-NORTH is the existing manufacturing workstation running Claude and Forge Monitor. HOODOO-BASE is reserved as an additional desktop workstation. HOODOO-LAPTOP remains planned only for a later safe rename/restart and should use its own future agent id and credential.

Alert retries with the same id and message are duplicates, including when a status notification and `POST /alerts` disagree on source or severity. Dashboard alert totals map every reported severity into critical, warning, or info. The primary monitor card stays on `forge-agent-51982cd23578`. `current_task` is current, last known, idle, or unknown, and includes a timestamp. These corrections are deployed at `58af664`. Only `hoodoo_api` was recreated. The database container was not recreated.

Staff pages `/forge/vault`, `/forge/materials`, and `/forge/equipment` read the existing manufacturing records. They do not add a second filing system, inventory, costs, a Ruida model, or heat-transfer numbers. `/forge/config`, `/forge/fit`, `/forge/flow`, `/forge/approve`, `/forge/cost`, and `/forge/qc` read stored configurator options, measurements, orders, revisions, BOM and cost rows, and inspections. A missing price or measurement stays not configured or unknown and is never shown as zero. `/forge/stitch` is a planned-only page. It does not run Wilcom. Config through QC are deployed. `/forge/connect` lists no jobs and does not run a connector. The job envelope `forge.connect.jobs.draft.v0` is a draft for Claude, not a live API. `/forge/patterns` reads stored pattern rows and does not approve them. These pages are deployed at `cb725b5`. Only `hoodoo_api` was recreated. The staff Forge home is at `/forge`. On `forge.hoodooak.com`, `/` redirects there after sign-in. `www.hoodooak.com` stays the Hoodoo Alaska storefront. GET `/login` returns the sign-in form on both hosts. HEAD `/login` is 404 on both hosts because that route is GET-only, so the forge Host header is not what broke the status check.

No token is recorded in this file.
