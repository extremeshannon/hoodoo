# Deployment status

Updated 2026-12-04.

Forge Monitor, the credential page, the staff home, and the Vault, Materials, Equipment, Config, Fit, Flow, Approve, Cost, QC, and planned Stitch pages are in the production checkout at `845328c`. They do not change the www storefront. No nginx or DNS edit. No new migration. Storefront off, live payments off, email sink. `hoodoo_api` was recreated for these pages. `hoodoo_db` was not. Signed-out `/forge/config` and `/forge/stitch` redirect to login.

`hoodoo_db` start time remains 2026-09-04T06:04:38Z. Alembic head `f4c2a8e91b06`.

Agent `forge-agent-51982cd23578` is active. Its token is not in this file.
