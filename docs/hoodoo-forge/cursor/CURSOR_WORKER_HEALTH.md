# Cursor worker health

## Recovery — 2026-12-05

The same development worker resumed on `cursor/forge-monitor`. Connect coding was not restarted and no second branch worker was started. At resume, HEAD was `2a44069` in both checkouts. Signed-out `/forge/connect` still redirects to login. The job list stays empty. `forge-agent-51982cd23578` was not rotated. After that check, suppliers and requirements shipped at `1b78b23`.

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
