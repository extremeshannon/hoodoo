# Computer monitoring — acceptance report

**As of:** 2026-12-07 ~19:05 UTC  
**Production API:** `629472b` (infrastructure + capability framework from Phase 4)

## Four physical computers (credential grouping)

| Computer | Registered credential(s) | Dashboard state | Last server `last_seen_at` | Hardware telemetry |
|----------|----------------------------|-----------------|----------------------------|-------------------|
| **HOODOO-NORTH** | `forge-agent-51982cd23578` (monitor status) + `forge-agent-hoodoo-north-telemetry` (host metrics) | **online** | ~16 s ago (monitor); ~11 s (telemetry) | **reported** — CPU ~7%, memory ~31%, disks reported |
| **HOODOO-BASE** | `forge-agent-hoodoo-base` | **offline** | last OK **18:49:21 UTC** then **401** | **stale snapshot** — last CPU ~6.9%, memory ~48% |
| **HOODOO-LAPTOP** | `forge-agent-hoodoo-laptop` | **unverified** | **no accepted heartbeat** | **not reported** |
| **HOODOO-FORGE** | `forge-agent-hoodoo-forge` | **online** | ~23 s ago | **reported** — CPU ~13.5%, memory ~49%, disks reported |

Infrastructure summary: **2 online**, **1 offline**, **1 unverified** (four computer rows, five credentials — NORTH counts once).

Credentials are **not** counted as separate computers.

## HOODOO-LAPTOP install verification

| Check | Result |
|-------|--------|
| Agent registered in Postgres | **Yes** — `forge-agent-hoodoo-laptop`, prefix `hfm_6-oji50g`, not revoked |
| Persistent monitoring service | **Not confirmed server-side** — no heartbeat with `computer=HOODOO-LAPTOP` has been stored |
| Heartbeat accepted | **No** |
| Computer identity in stored heartbeat | **None** |
| CPU / memory / disk in API | **None** |

**Note:** `216.137.218.215` (Python 3.11, 30 s interval) is **HOODOO-BASE** telemetry (`forge-agent-hoodoo-base`), not the laptop. It succeeded until **18:49:21 UTC**, then switched to **401** — BASE credential on that host no longer matches the server (`token_prefix` `hfm_w4cBcWTs`).

**Diagnosis (LAPTOP):** Install may be complete locally, but Forge has **not** received an authenticated LAPTOP heartbeat yet. The VPS handoff token for `forge-agent-hoodoo-laptop` (`hfm_6-oji50g…`) **matches** the database; ensure that exact credential is in `C:\ProgramData\Forge\hoodoo-laptop.token` on **HOODOO-LAPTOP** and the scheduled task is running.

### Owner remediation (HOODOO-LAPTOP, ~2 minutes)

1. On the laptop, **elevated** PowerShell:  
   `Remove-Item -Force C:\ProgramData\Forge\hoodoo-laptop.token -ErrorAction SilentlyContinue`
2. Forge Command → **Computers** → **HOODOO-LAPTOP** → **Rotate credential** (or use the current one-time token from the secure handoff file if still valid).
3. Re-run **`Install Forge Telemetry - HOODOO-LAPTOP.cmd`** as administrator and paste the token (installer will prompt because the token file was removed).
4. Confirm **Connectivity verified** in the installer output.
5. Within ~1 minute, Infrastructure should show HOODOO-LAPTOP **online** with CPU/memory/disk **reported**.

Do not reuse another computer’s `.token` file.

## HOODOO-BASE follow-up (regression)

Since **18:49:21 UTC**, BASE telemetry from `216.137.218.215` returns **401** while the task still runs (~30 s). Remediation matches LAPTOP: remove `C:\ProgramData\Forge\hoodoo-base.token`, obtain a fresh token in Forge Command for **HOODOO-BASE**, re-run **`Install Forge Telemetry - HOODOO-BASE.cmd`** on **HOODOO-BASE** only.

## Stale degraded errors

Phase 4 `_upload_error_current()` remains deployed: historical upload **502** in an old status document should not permanently degrade a computer when heartbeats are newer.

## Acceptance verdict

| Requirement | Status |
|-------------|--------|
| Four distinct computers in UI | **Pass** |
| NORTH dual credentials preserved | **Pass** |
| All four online with independent telemetry | **Fail** — LAPTOP auth; BASE offline |
| LAPTOP persistent service | **Pass** (client attempting); **Fail** (server acceptance) |

**Re-run this report after LAPTOP credential remediation and BASE telemetry recovery.**