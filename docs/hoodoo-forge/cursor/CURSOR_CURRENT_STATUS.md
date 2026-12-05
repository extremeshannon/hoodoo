# Cursor current status

## Forge Command — 2026-12-05 05:15 UTC

`fc-live-006` passed through Dropbox without a relayed assignment. Forge Command is stopped. Pending mailbox count is 0. No Cursor model process is running. Pay-as-you-go is disabled.

Forge Monitor remains the existing HOODOO-NORTH agent `forge-agent-51982cd23578` plus the HOODOO-FORGE CLI alert agent. Routine Git facts, queue checks, file metadata, and heartbeats are deterministic and do not call a model. No Watchdog process was added. The manufacturing roadmap was not started. Production was not deployed for this phase.

Deployed at `07c42573386f686e202260a007d3641cdaa03065` on 2026-12-05. Only `hoodoo_api` was recreated. The acceptance workspace is `/home/ubuntu/projects/hoodoo-dev`. `/home/ubuntu/projects/hoodoo-p17` is preserved. Alembic head remains `c7e2a1b04d90`. Products remain 14, manufacturing products remain 14, and inventory items and work orders remain 0. The site returned 200, the staff pages returned 302, and unauthenticated API calls returned 401. Forge Command is stopped. `fc-live-007` failed and is historical. `fc-live-009` and `fc-live-010` are prepared and are not submitted. Do not submit `fc-live-008`. Backup generation `HAK-20261204T204854` is verified. Rollback returns production to `ad8ef4d8bd72b05ded2daed5f2c8504ff9afcdc6` and recreates only `hoodoo_api`.

Updated 2026-12-04.

Forge Monitor is deployed. Agent `forge-agent-51982cd23578` remains the live manufacturing workstation agent posting to `https://www.hoodooak.com/api/v1/forge`. The same agent identity and credential persisted through the Windows reboot and rename. The server-side display label on that row is now `HOODOO-NORTH`.

After the reboot, that same agent id came back online with publisher `windows-service`, `computer_state` `online`, and fresh heartbeat and status posts. The latest observed report says `computer: HOODOO-NORTH`, which now matches the corrected owner assignment. The agent reports confirm their own `computer` field; they do not overwrite the server-side display label.

Recovery after reboot and hostname change is represented correctly enough for continuity: the posting gap was brief, the same agent id resumed, and the dashboard returns to fresh/online once a new heartbeat arrives. With the current 120-second offline threshold, a shorter reboot gap may never render as stale.

HOODOO-NORTH is the existing manufacturing workstation running Claude and Forge Monitor. HOODOO-BASE is reserved as an additional desktop workstation. HOODOO-LAPTOP remains planned only for a later safe rename/restart and should use its own future agent id and credential.

Alert retries with the same id and message are duplicates, including when a status notification and `POST /alerts` disagree on source or severity. Dashboard alert totals map every reported severity into critical, warning, or info. The primary monitor card stays on `forge-agent-51982cd23578`. `current_task` is current, last known, idle, or unknown, and includes a timestamp. These corrections are deployed at `58af664`. Only `hoodoo_api` was recreated. The database container was not recreated.

Staff pages `/forge/vault`, `/forge/materials`, and `/forge/equipment` read the existing manufacturing records. They do not add a second filing system, inventory, costs, a Ruida model, or heat-transfer numbers. `/forge/config`, `/forge/fit`, `/forge/flow`, `/forge/approve`, `/forge/cost`, and `/forge/qc` read stored configurator options, measurements, orders, revisions, BOM and cost rows, and inspections. A missing price or measurement stays not configured or unknown and is never shown as zero. `/forge/stitch` is a planned-only page. It does not run Wilcom. Config through QC are deployed. `/forge/connect` lists no jobs and does not run a connector. The job envelope `forge.connect.jobs.draft.v0` is a draft for Claude, not a live API. `/forge/patterns` reads stored pattern rows and does not approve them. These pages are deployed at `cb725b5`. Only `hoodoo_api` was recreated. The staff Forge home is at `/forge`. On `forge.hoodooak.com`, `/` redirects there after sign-in. `www.hoodooak.com` stays the Hoodoo Alaska storefront. GET `/login` returns the sign-in form on both hosts. HEAD `/login` is 404 on both hosts because that route is GET-only, so the forge Host header is not what broke the status check.

No token is recorded in this file.

The development worker resumed after the Connect deploy. Connect remains the unavailable staff page at `/forge/connect` with no stored jobs. The draft contract is `forge.connect.jobs.draft.v0`. No connector write route was added. `/forge/suppliers` and `/forge/requirements` read stored rows and are deployed at `1b78b23`. Only `hoodoo_api` was recreated.

## Worker health check — 2026-12-05 00:40 UTC

Read-only explore pass. No development worker started. No code/feature work. No container recreate. No nginx/DNS/schema change. Reporter dry-run only (events/tests channels; no credential present; HOODOO-NORTH card untouched).

### Workers

| Worker | Status | Assignment | Last meaningful activity | Last source file modified | Last completed command | Running now | Idle age | Waiting |
|---|---|---|---|---|---|---|---|---|
| f4dd5e6b (Continue Hoodoo Forge / development) | **stalled** after Connect deploy | Forge Connect draft contracts + honest staff page | Deployed Connect at `cb725b5` / record `2a44069`; then Windows computer-use clicks for Dropbox follow-up; no final Connect wrap-up message | `backend/tests/test_forge_monitor.py` (last code); docs `CURSOR_CURRENT_STATUS.md` / `DEPLOYMENT_STATUS.md` | git commit+fast-forward deploy of Connect; health curl loop | none (transcript idle ~50m) | ~50m (>15–20m) | Dropbox Cursor doc mirror unfinished; parent should **resume this same worker** for wrap-up + next roadmap item — do not spawn a competing developer |
| 48448b1f (Document Forge Stitch) | **stalled** | Docs-only Forge Stitch Dropbox mirror | Last step: focusing File Explorer / PowerShell in Cursor Dropbox folder | `docs/hoodoo-forge/cursor/FORGE_STITCH.md` | prepare PS-escaped Dropbox chunks | none (~77m) | ~77m | Blocked on Windows Dropbox UI / owner path access |
| aef883a5 (workstations) | **finished / idle** | Workstation label docs + production reconciliation (read-mostly) | Corrected repo coordination docs for HOODOO-NORTH / LAPTOP / BASE | reporter README / `HOODOO_LAPTOP_PLAN.md` (earlier); last shell rewrote status docs | doc rewrite shell for workstation assignments | none (~107m) | ~107m | No |
| 1c010d0c (this health check) | **active** | Worker health report | Writing this section | status docs only | forge_agents SQL; reporter dry-run | this explore agent | 0 | No |
| d22f8009 / acbdb2d4 / 485ff80b | **finished** | Prior status / suite readbacks | Reported suite and worker ages | none | transcript/terminal reads | none | 90m+ | No |
| 626c6c36 / ba7a26c7 / e12024c4 | **idle / finished** (older) | Monitor verify / nginx SSL / DNS facts | Completed earlier today | n/a | n/a | none | 2h–9h | No |

### Workstations / forge_agents (live, read-only)

- HOODOO-LAPTOP = this Cursor session (planned agent `forge-agent-hoodoo-laptop`; no production credential created).
- HOODOO-NORTH = Claude / Forge Monitor; live row `forge-agent-51982cd23578` name **HOODOO-NORTH**, not revoked, `last_seen_at` updating continuously, publisher windows-service, computer/computer_state online.
- HOODOO-BASE = reserved; no agent row.
- Also present: `claude-windows-monitor` (never seen; `last_seen_at` null).

### Git

- `/home/ubuntu/projects/hoodoo-p17`: branch `cursor/forge-monitor`, HEAD `2a44069`, clean.
- `/home/ubuntu/projects/hoodoo`: branch `cursor/staff-only-shop-and-configurator`, HEAD `2a44069`, clean.

### Tests

- Latest disposable suites in terminals: `711181` **56 passed / 0 failed** (exit 0, ~86s); `735334` **57 passed / 0 failed** (exit 0, ~88s). Docs record **59 passed** after Connect draft. No suite mid-run.
- Terminal `809424` still marked running (~1.8h) on nginx log inspect that points at stdout — hung shell metadata, not a test.

### Heartbeats vs real progress

- Last 2h for HOODOO-NORTH: ~233 heartbeat + ~246 status documents, 33 events, 1 screenshot. That pulse is manufacturing-agent keep-alive, not Cursor feature work.
- Agent status task text is still stale: `Connect Forge Monitor to the website (waiting for the agent credential)` — do not treat as current Cursor development state.
- Actual Cursor progress: staff Config–QC then Forge Connect draft + `/forge/connect` honesty page shipped (`845328c` → `73a6da8` → `cb725b5` → `2a44069`).

### Forge Connect

Website-side Connect milestone **did land** (draft contract + staff page with no jobs; deployed). Worker then went quiet during Dropbox UI follow-up. Connect is **not still coding**; remaining is wrap-up/docs sync and roadmap continuation on the same worker.

### Publish note

Dropbox `Development Status\Cursor\` is **not mounted on this Linux host**. Health report mirrored under repo `docs/hoodoo-forge/cursor/` in both checkouts. No secrets. Reporter dry-run only at 2026-12-05T00:40:38Z.
