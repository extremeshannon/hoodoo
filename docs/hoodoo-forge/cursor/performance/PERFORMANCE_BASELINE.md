# Hoodoo Forge performance baseline (2026-12-07)

## Method
- Authenticated Playwright/Chromium runs against an **isolated clone** of production data (pg_dump restore, its own JWT secret, a throw-away admin user). No production credentials were created or used.
- Desktop 1440x900 and iPhone 13 emulation with 4x CPU throttling. 26 pages, cold (fresh context) plus two warm loads each.
- "Settled" = time until the network is idle (includes a 500 ms idle floor). Server side: per-request timing and per-statement DB timing logged by a profiling ASGI wrapper.
- Limits: the clone has no Dropbox credentials, so Dropbox latency is from code reading, not measurement. Single uvicorn worker, as in production. Wire sizes are before nginx gzip.

## Production host (before)
- `hoodoo_api` container at ~100% CPU, load ~3, swap 2.8/4 GB in use, disk 91%, disk I/O not a bottleneck, DB 102 MB (`forge_documents` 18,485 rows, largest table).
- nginx: gzip only for text/html (no gzip_types). No upstream keepalive.

## Baseline results (cold, settled ms)
| Page | Desktop | iPhone |
|---|---|---|
| Command Center | 23,588 | 30,363 |
| AI Agents | 20,164 | 30,679 |
| Computers | 8,911 | 22,689 |
| Forge home | 14,010 | 25,496 |
| Forge monitor | 29,288 | 14,613 |
| Products (forge) | 5,206 | 1,498 |
| Material Library | 2,505 | 925 |
| Other Forge pages (tasks, activity, product detail, design library, production, orders, equipment) | 0.8-1.2 s | 0.7-2.4 s |
| Manufacturing SPA sections (dashboard, products, materials, files, designs, inventory, production, accounts, setup) | 1.2-1.6 s | 1.2-1.6 s |

Slowest APIs: `/api/v1/forge/command/overview` p50 31 s, `/forge/monitor` 18 s, `/forge/home` 17 s, `/forge/infrastructure` 18 s (20-56 DB statements each).
Full per-page data: PERFORMANCE_METRICS.json.

## Phase 2 additions (2026-12-07 evening)
- Production authenticated baseline taken with a temporary test account (admin + mfg_admin, random credential kept in a 0600 file, never in reports, account deactivated afterwards). Run from the VPS through nginx/TLS, so no WAN latency is included.
- Production (after phase 1, before phase 2), desktop cold settled ms: Command Center 2,321; Computers 920; AI Agents 926; Forge home 5,109; Forge monitor 960; Products 30,180; Product detail 1,678; Material Library 851; Design Library 5,476; Manufacturing dashboard 2,779; Mfg Files 2,967; other sections 1.2-1.8 s.
- Host (16:00 UTC): RAM 7.7 GB, 3.7 GB available; swap 3.5/4.0 GB used but si/so ~0 (idle pages parked, no thrashing); load 1.0; disk 95% (4.5 GB free); iostat util ~0.2%; hoodoo_api 1-2% CPU, 158-200 MB RSS; hoodoo_db 512 MB limit, 40% used.
