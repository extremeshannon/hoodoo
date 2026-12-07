# Performance findings

## Verified bottlenecks
1. **Unbounded `forge_documents` lookups (root cause of the 8-30 s pages).** `_latest()` and four sibling queries used `db.scalar(select(ForgeDocument).order_by(...))` with no `LIMIT`. SQLAlchemy takes the first row but the driver had already fetched every match: ~10.5k heartbeats and ~7.9k status documents (43 MB of JSONB, status docs ~5.7 KB each) per call, several calls per request. The SQL itself runs in 14-33 ms; the cost was transferring and decoding tens of MB. The same pattern ran on every heartbeat ingest and on the 40 s bridge tick, which is why the production API sat near 100% CPU.
2. **Session lookup on every static asset.** 1,278 `users` queries and 386 permission queries in one test run; every JS/CSS file did a DB round trip (a manufacturing page pulls 19 scripts).
3. **No compression for JS/CSS/JSON.** nginx compressed only HTML. The manufacturing app is 205 KB of JS across 19 requests, products.js alone 90 KB.
4. **Revalidation on every navigation.** All `/forge*` and `/manufacturing*` responses are `no-cache, must-revalidate` (ETags exist, so 304s are possible). Kept deliberately: it preserves authentication on every request.

## Checked and found NOT to be a problem
- Indexes: `forge_documents` has `(agent_pk, kind, generated_at DESC)` and a unique revision index; thumbnail lookup on `mfg_remote_files` is 1 ms. Slow thumbnail timings were collateral from the busy single worker.
- Disk I/O, DB size, DB memory: fine. No blocking Dropbox calls found in page-navigation paths (Dropbox work is in the bridge daemon and sync jobs).
- Image payloads: thumbnails are small (~80 bytes headers, `private, max-age=300`). Design Library page is 259 KB.

## Remaining
- Manufacturing SPA loads 19 scripts (≈320 KB uncompressed at origin) and takes ~1.2 s cold; `/api/mfg/registry` product list ~780 ms.
- Forge Products page issues 17 API calls (opportunity for batching).
- Dashboard polling: Computers refreshes every 30 s and re-renders in place (no full reload), now ~100 ms per call.
- Host memory pressure (swap in use, other tenants), single uvicorn worker, no upstream keepalive.
- Pruning old heartbeat/status documents would keep tables small (not done: production records).

# Phase 2 findings

## Forge Products page (17 requests)
15 of the 17 were one thumbnail request per product on the page, plus `/api/mfg/me` fetched twice (shell and page) and `/api/auth/me`. The list itself was already paginated. Thumbnails now load only when they approach the viewport (IntersectionObserver on the visible wrapper), and identical in-flight GETs share one request. Result: 17 -> 10-11 on desktop, 4 on a phone-sized first screen.

## `/api/mfg/registry/*`
All registry endpoints (`library`, `terms`, `provisional`, `library/{key}`) measure 20-50 ms in the clone with 7 queries; no change was needed there. The slow call that looked like "registry" was `/api/mfg/products/dashboard` (696-834 ms, 284 queries): an N+1 loop issuing ~12 queries per product. Requirements, tasks, categories and file counts are now bulk-loaded: 128 queries, ~400 ms, byte-identical output.

## Blocking Dropbox on thumbnails (production only)
`file_version_response` downloaded the image from Dropbox on every request when the file was not on local disk, holding a worker thread and an open DB transaction (22 s for 13 thumbnails on production, not visible in the clone, which has no Dropbox credentials). Small images (<= 2 MB) are now cached on disk under the storage root, keyed by Dropbox id and revision and verified against the recorded sha256; concurrent requests share one download; the DB transaction is released before the network call. 51 thumbnails (624 KB) were pre-warmed.

## Manufacturing scripts (19)
Only `api.js`, `branding.js` and `app.js` load up front; the 16 section scripts load on first visit to their section. First load of the dashboard: 19 -> 3 scripts and 318 KB -> 180 KB raw. No cross-script dependencies exist, so the lazy loader only had to wait for the matching script before dispatching the section. All 20 sections render without errors on desktop and iPhone emulation.

## NEW production bottleneck: a long-running sync transaction (not fixed, needs owner decision)
`hoodoo-mfg-sync.service` (container `hardcore_heisenberg`, started 14:43 UTC, 1 h 50 min and counting) runs `synchronize()` in ONE database transaction: `pg_stat` shows ~35,000 uncommitted inserted rows each in `mfg_files`, `mfg_file_versions` and `mfg_remote_files` against ~365 committed ones, plus one savepoint per file and an `idle in transaction` session of 1 h 48 min. Every reader of those tables must step over the uncommitted rows: `SELECT count(*) FROM mfg_files` takes 1.7-2.6 s on production versus 4 ms on the clone, and the pages built on them are slow (Forge home 5-25 s, Design Library 5-8 s, Mfg Files 2-11 s, `/api/mfg/summary` 2-7 s, registry library 1 s). The slowdown grew during the session. The same code means a failure at the end rolls back everything. I could not reproduce the exact mechanism with a synthetic 300-savepoint transaction, so the cause is established by correlation plus `pg_stat` counters, not proven.
Fix prepared and deployed: `synchronize()` now commits every 10 changed files (savepoint per file kept), and marks a started run failed on error. It takes effect on the next sync run; the running one was NOT interrupted.

## Host
- Memory is not the constraint: 3.7 GB available, swap pages are cold (si/so 0), API worker 158-200 MB RSS and ~1-2% CPU. A second worker would add ~150 MB for no gain; not recommended. The tenant `derethium_wiki` sits at 98% of its 640 MB limit (not ours; not touched).
- Disk is 95% (was 91%) with 4.5 GB free; our backups total 59 MB and are not the cause. Needs the owner's storage decision (see the storage review).
- DB pool: SQLAlchemy defaults (5 + 10 overflow), 10 of 100 Postgres connections in use; two `idle in transaction` sessions belong to the sync.
- Collector note: HOODOO-NORTH's monitor keeps reporting "502 on /agents/heartbeat" after the 502s seen while the API container was recreated at deploy time; telemetry itself is fresh.
