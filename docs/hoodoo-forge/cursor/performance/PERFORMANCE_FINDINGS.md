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
