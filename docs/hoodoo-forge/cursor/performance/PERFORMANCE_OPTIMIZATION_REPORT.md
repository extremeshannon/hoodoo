# Performance optimization report

## Changes (commit 00e8617, deployed 2026-12-07 ~15:42 UTC)
1. `forge/infrastructure.py::_latest`: sort narrow columns only, `LIMIT 1`, fetch the winner by primary key.
2. `forge/service.py`: `LIMIT 1` on the four other latest-document queries (including the heartbeat-ingest path).
3. `main.py`: 10 s in-process cache of the session role check for static-asset GETs (.js/.css/.svg/.ico/fonts/images) only. Pages and API calls still do the full lookup, so revocation there is immediate; assets (non-secret code) can lag a revocation by up to 10 s but remain behind the same session gate.
4. nginx (`forge.hoodooak.com` server block only): gzip for CSS/JS/JSON/SVG/plain. Backup `~/hoodooak.com.bak-20261207-perf`; `nginx -t` passed; graceful reload.

Security, permissions, records and schema untouched (no migration). Backup `/home/ubuntu/hoodoo-backups/deploy-20261207T154236` taken by deploy.sh; previous commit 729cad8 for rollback.

## Before / after (cold, settled ms, clone, desktop unless noted)
| Page | Before | After |
|---|---|---|
| Command Center | 23,588 | 1,980 (iPhone 906) |
| AI Agents | 20,164 | 917 |
| Computers | 8,911 | 1,005 |
| Forge home | 14,010 | 924 |
| Forge monitor | 29,288 | 782 |
| Products (forge) | 5,206 | 1,047 |
| Material Library | 2,505 | 765 |
| Manufacturing sections | 1.2-1.6 s | 1.1-1.6 s |

Slowest API per page: overview 22.6 s → 263 ms, computers 8.0 s → 231 ms, home 13.3 s → 291 ms, monitor 15.0 s → 150 ms. Warm API calls ~100 ms (target 200 ms met); DB-backed APIs under 500 ms except `/api/mfg/registry` product list (~780 ms).

## Production after deploy
- `hoodoo_api` CPU ~100% → 1.3%, memory 197 MB. All four agents' heartbeats fresh. gzip confirmed (`Content-Encoding: gzip` on `/js/api.js`).
- Authenticated production timings were not taken (no production credentials forged); production TTFB for the unauthenticated edge ~50-70 ms.

## Targets
- Navigation < 1 s: met on most Forge pages (idle-floor included); manufacturing sections ~1.1-1.6 s cold, instant on hash navigation.
- Dashboard < 2 s: met (≤ 1.98 s). Cached API < 200 ms: met. DB API < 500 ms: all but one.
- No full-page reloads for telemetry: confirmed, polling updates in place.

## Next
Bundle/lazy-load manufacturing scripts, batch the Products page calls, optimize the registry list query, consider heartbeat retention, nginx upstream keepalive. Regression suite: 182 passed.
