# Cursor test results

## Disposable database

2026-12-04, `127.0.0.1:5437`, not production.

`python -m pytest -q` inside the API image with the development tree mounted: 52 passed.

Covered there, and not claimed as live integration:

- Signed-out and customer access rejected.
- Staff with manufacturing view can read.
- Agent create, show-once, and revoke. The test token was disposable and is not the production credential.
- Heartbeat replay, stale heartbeat, and recovery.
- Screenshot type and size limits. Anonymous image fetch returns 401.

## Live observation

Agent `forge-agent-51982cd23578` had `last_seen_at` 2026-12-04 20:55:10 UTC. Publisher `windows-service`. Computer state online. Progress text `6 of 11 planned tasks done (55%)`. Tests in the status document: passed 29, failed 0. Events 62. Screenshots 2. Unauthenticated screenshot URLs on both hosts returned 401.

The iPhone PWA was not installed from the server.

## Shop checks

14 products. `upc-custom` base price 94.00. Storefront off. Live payments off. Email sink. Portal off. Orders 0. Database start time unchanged.
