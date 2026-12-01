# Phase 16 production closeout

Checked 30 November 2026. Phases 1–15 are deployed. The Phase 16 interface fixes in this branch are not deployed.

## Production status

- Git commit on the production checkout and `origin/cursor/staff-only-shop-and-configurator`: `104fcb1`.
- Alembic revision: `b5f2c7a81d64`.
- Retail products: 17. Retail inventory: 229. Base-price sum: 3475.00. Prices were not changed.
- Branding customers ASC and HHIO are `ready` at `/Apps/Hoodoo/01 - Branding/ASC` and `/Apps/Hoodoo/01 - Branding/HHIO`.
- Dropbox purposes `manufacturing` and `backup` are `connected`.
- `public_storefront` false. `live_payments_enabled` false. Email delivery `sink`. Enabled report jobs: 0.
- Anonymous `/api/health` returns 401. `https://www.hoodooak.com/manufacturing` returns 302 to login.
- Commerce, production, fulfillment, reports, and scan routes are mounted. They return 401 without a staff session.
- The database container was not recreated.
- Uncommitted embroidery, screen-print, and 3D files remain in the production working tree. They are not part of `104fcb1`.

## What was verified

- The deployed commit matches the remote staff branch.
- Post-deploy recovery generation `HAK-20261130T152053` was already verified before this closeout. A newer complete generation, `HAK-20261130T152709`, was created, verified, restored, and started. See `hoodoo-post-deployment-recovery-report.md`.
- Disposable-database tests: setup 1 passed; inventory, commerce, production, fulfillment, reports, and scan tests 8 passed. These were not run against production.
- Playwright Chromium 131 ran against an isolated app on the disposable database. See `hoodoo-browser-test-report.md`.

## Defects corrected on `cursor/phase-16`

These are not on the live site until a separate deploy is approved.

- Owner setup page reads stored counts and links to the existing modules. It does not create a second checklist.
- Product dashboard metrics are buttons that open the related module.
- A product with no linked materials or thread reports `not_configured` instead of zero.
- Manufacturing on-hand reconciliation no longer returns a hardcoded zero when no ledger item is linked.
- The duplicate lot-inspection function was removed.
- The shop-floor code field accepts Enter, which is what a keyboard-wedge scanner sends. An unknown code returns "Code not found".
- The Instructions navigation item lists stored instructions. The route is registered before the equipment id route so the word "instructions" is not parsed as an id.
- Production-order and store-listing metrics were added to the product dashboard.

## Deployment readiness

Phases 1–15: ready with documented limitations. The public store, live cards, carrier billing, and outbound email stay off. No garment models and no physical scanner or printer were tested.

Phase 16 remediation: ready for a separate approval. Do not treat this branch as live.

## Owner decisions still open

- Confirm offline copies of the backup recovery key. Fingerprint `1b2154d6bc1182a6`.
- Enter real locations, equipment, materials, thread, opening inventory, labor rates, and inspection requirements.
- Supply Stripe, carrier, and email credentials before any of those services are enabled.
- Supply CLO3D or GLB assets before a product can be configured.
- Approve a later deploy of `cursor/phase-16` if the setup page and the fixes above should go live.
