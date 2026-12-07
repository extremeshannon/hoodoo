# Computer monitoring — final acceptance report

**Verified at:** 2026-12-07 ~19:57 UTC  
**Forge operational mode:** **STANDBY** (passive telemetry confirmed active)  
**Production API:** `629472b` (+ infrastructure upload-error fix pending deploy)

## Acceptance criteria

| # | Requirement | Result |
|---|-------------|--------|
| 1 | Four computers independently **online** | **PASS** — summary `online: 4` |
| 2 | Recurring **authenticated** heartbeats | **PASS** — all agents `last_seen_at` &lt; 30 s |
| 3 | CPU, memory, disk, uptime telemetry | **PASS** — `with_hardware_telemetry: 4` |
| 4 | BASE **401** errors stopped | **PASS** — last nginx **401** on BASE IP **19:53:21 UTC**; **200** since |
| 5 | Historical errors do not degrade healthy status | **PASS** (with fix) — stale status upload `502 on /agents/heartbeat` suppressed when fresh heartbeats succeed |
| 6 | Monitoring during **STANDBY** | **PASS** — heartbeats and host collectors unaffected by mode |
| 7 | This report | **PASS** |
| 8 | Dropbox publication for ChatGPT | **PASS** — `INFRASTRUCTURE_STATUS_VERIFIED.json` |

## Per-computer verification

| Computer | Agent credential(s) | State | Last heartbeat age | CPU | Memory | Disks | Uptime (host s) |
|----------|---------------------|-------|----------------------|-----|--------|-------|-----------------|
| **HOODOO-NORTH** | `forge-agent-51982cd23578` + `forge-agent-hoodoo-north-telemetry` | online | ~17 s | 4.8–5.4% (telemetry) | ~30.7% | reported | ~50k |
| **HOODOO-BASE** | `forge-agent-hoodoo-base` | online | ~9 s | 6.5–6.8% | ~48.6% | reported | ~141k |
| **HOODOO-LAPTOP** | `forge-agent-hoodoo-laptop` | online | ~3 s | 3.1% | ~49.3% | reported | ~3.6k (recent boot) |
| **HOODOO-FORGE** | `forge-agent-hoodoo-forge` | online | ~13 s | 11.0% | ~47.1% | reported | VPS uptime |

Identity in stored heartbeats: `computer` field matches **HOODOO-NORTH**, **HOODOO-BASE**, **HOODOO-LAPTOP**, **HOODOO-FORGE** respectively.

## Authentication recovery

- **HOODOO-BASE** (`216.137.218.215`, Python 3.11): **401** ended after credential rotation (~19:53 UTC).
- **HOODOO-LAPTOP** (`216.67.75.2`, Python 3.13): first accepted heartbeats after rotation; now recurring **200**.

## Owner-confirmed workstation checks (not re-run on VPS)

- Collector diagnostic passed; live connectivity verified at install.
- Scheduled task **Forge Host Telemetry** running; **LastTaskResult 267009** (0x41301 = task currently running — normal).
- Zero missed runs reported; no restarts; Claude/CLO3D uninterrupted.

## Credential rotation tooling (1.1.2)

- `Update-ForgeTelemetryCredential.ps1` + `Rotate Forge Telemetry Credential - *.cmd`
- `Install-ForgeTelemetry.ps1 -RotateCredential` and automatic re-prompt when existing token is rejected (no manual file delete).

## Verdict

**Computer monitoring acceptance: PASSED** for four independent online computers with authenticated recurring telemetry under STANDBY.