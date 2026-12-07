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
