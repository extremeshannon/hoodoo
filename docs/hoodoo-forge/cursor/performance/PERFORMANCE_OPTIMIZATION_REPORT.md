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

# Phase 2 (commit 7b59218, deployed 2026-12-07 16:21 UTC; backup `/home/ubuntu/hoodoo-backups/deploy-20261207T162054`, previous 00e8617)

## Changes
1. Forge shell: identical in-flight GETs share one request (never cached after completion).
2. Forge Products: thumbnails load lazily.
3. `/api/mfg/products/dashboard`: bulk loading, 284 -> 128 queries, identical output.
4. Remote image cache for thumbnails (<= 2 MB, hash-verified, revision-keyed); DB transaction released before Dropbox calls.
5. Manufacturing app: 16 of 19 scripts load on demand.
6. Mfg sync commits every 10 changed files (effective from the next run).
7. Static-asset session cache narrowed to code files under `/forge/`, `/manufacturing/`, `/js/` (.js .css .svg .ico .woff*); denials are never cached.
8. Guards: `backend/tests/test_performance_guards.py` (10 tests) and `tools/forge-perf/{measure.js,check_budget.py}`.

## Results (cold load, settled ms; clone = clean copy of production data)
| Page | clone baseline | clone now (desktop) | iPhone 13 now | production now* |
|---|---|---|---|---|
| Command Center | 23,588 | 2,498 | 974 | 2,523 |
| Computers | 8,911 | 938 | 1,195 | 1,225 |
| AI Agents | 20,164 | 797 | 960 | 1,060 |
| Forge home | 14,010 | 897 | 985 | 12,586* |
| Forge monitor | 29,288 | 712 | 840 | 1,191 |
| Products (forge) | 5,206 | 1,020 | 1,148 | 30,210* |
| Product detail | 1,163 | 796 | 962 | 7,278* |
| Material Library | 2,505 | 796 | 923 | 759 |
| Design Library | 1,008 | 860 | 894 | 8,082* |
| Manufacturing dashboard | 1,283 | 1,185 | 1,326 | 7,546* |
| Mfg Files | 1,189 | 1,174 | 1,362 | 11,508* |
| other Forge / Mfg pages | 0.7-1.6 s | 0.6-1.5 s | 0.8-1.6 s | 0.8-1.7 s |

\* Production figures were taken while the 1 h 50 min sync transaction described in PERFORMANCE_FINDINGS.md was open; they are DB-bound and NOT representative of the code. The clone has no such transaction. All 52 clone measurements pass `check_budget.py`.
Other numbers: Products page API calls 17 -> 11; manufacturing first-load scripts 19 -> 3; dashboard raw bytes 318 KB -> 180 KB; production wire bytes per Forge page fell 60-75% with gzip (e.g. Command Center 105 KB -> 29 KB); dashboard API 696 ms -> ~400 ms. Production pages not touching the sync's tables (Command Center, Computers, AI Agents, Tasks, Activity, Monitor, Production, Orders, Equipment, Material Library) are 0.8-1.2 s on both viewports; Command Center overview 1.5 s cold, ~170 ms warm.

## Asset-cache safety (item 7)
Tested: after revoking a session, page routes redirect immediately, APIs and protected files return 401/403 immediately, and static code assets are denied once the 10 s TTL lapses; denials are never cached; no dynamic or user-data route exists under the cache-eligible prefixes/suffixes (asserted over all registered routes). The exposure is limited to application JS/CSS for up to 10 s after revocation.

## Computers (item 9)
HOODOO-NORTH, HOODOO-BASE, HOODOO-FORGE online; four agent credentials heartbeating (NORTH has two), ages 9-24 s; five registrations, none revoked (`claude-windows-monitor` has never reported). NORTH shows "degraded" only because its monitor still reports the earlier 502 upload error. No computers were restarted.

## Tests and deployment
Full suite 192 passed (was 182). Backup taken by deploy.sh; heartbeats fresh after deploy.
