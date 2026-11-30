# Hoodoo phases 1–15 integration report

Recorded 30 November 2026. Phases 11–15 are not deployed.

## Status of all 15 phases

| Phase | Status |
| --- | --- |
| 1–5 | Deployed. Production Alembic through `d5a1e8c04b27`, then 6–10 moved production to `c0a7e4f16b91`. |
| 6–10 | Deployed from `b702a10`. Public configurator publishing and live payments remain off. |
| 11 | Implemented and tested. Not deployed. Public storefront activation returns 409. |
| 12 | Implemented and tested. Not deployed. No work centers were seeded. |
| 13 | Implemented and tested. Not deployed. No carrier is billed. |
| 14 | Implemented and tested. Not deployed. Not an accounting system. |
| 15 | Implemented and tested. Not deployed. No phone, camera, or printer was used. |

## Actual production status

- Git checkout: `cursor/staff-only-shop-and-configurator` at `b702a10`.
- Uncommitted on that checkout: the empty-ledger inventory display fix, plus the earlier embroidery, screen-print, and 3D files. Those were not part of phases 11–15 and were not discarded.
- Alembic: `c0a7e4f16b91`.
- Containers: `hoodoo_api` and `hoodoo_db` were not recreated for phases 11–15. `hoodoo_db` has been running since 2026-09-04.
- Anonymous health remains the staff gate.
- Shop: 17 products, 15 variants, 229 units. Those figures were not changed by this assignment.
- Manufacturing: 17 products, 969 checklist rows, 0 materials, 0 thread colors.
- Dropbox manufacturing and backup connections were both `connected`.

## Completed features

- Phase 11: listings, checklist publishing, promotions, wholesale approval, server-side prices, cart holds that do not reserve, idempotent checkout that reserves manufacturing stock once, test-sink email.
- Phase 12: work orders, status rules, material issue, unknown labor, inspection, one-time finished-goods posting, traveler PDF.
- Phase 13: fulfillment limits, pickup confirmation, manual shipping rates, mock labels, return inspection before restock.
- Phase 14: Anchorage date windows, sales totals, inventory valuation that excludes customer-owned stock and unknown cost, disabled report jobs.
- Phase 15: unique scan codes, authorized lookup, PDF and ZPL labels, shop-floor entry field, product and code search.

## Partially implemented features

Staff pages for the new modules explain the rules and show live empty or blocked states. They are not full filter, card, calendar, and drag-and-drop applications. The existing shop cart and flat-rate shipping quotes were left in place. There is no new public product page.

## Blocked features

- Live card payments. No Stripe credentials.
- Public storefront. The activate route returns 409.
- Carrier labels. No USPS, UPS, FedEx, Shippo, or EasyPost credentials.
- Outbound email. Messages stop in the sink.
- Garment GLB and CLO3D files. None were supplied.
- Camera, Bluetooth, and thermal-printer hardware. Not present for this session.
- Offline recovery-key copies. Still unconfirmed. Fingerprint `1b2154d6bc1182a6`.

## Database migrations

Not applied to production. On `cursor/phases-11-15`, after `c0a7e4f16b91`:

| Revision | Subject |
| --- | --- |
| `d1b8e3c47f20` | Listings, promotions, checkout |
| `e2c9f4d58a31` | Work orders and inspection |
| `f3d0a5e69b42` | Fulfillment and returns |
| `a4e1b6f70c53` | Saved reports and jobs |
| `b5f2c7a81d64` | Scan identifiers and events |

The disposable database on port 5437 upgraded through `b5f2c7a81d64`. Downgrade is not a safe rollback for a populated database.

## API endpoints

New staff routes, all under `/api` and closed to customers:

- `/mfg/commerce` listings, price, holds, checkout, wholesale, catalog, activate.
- `/mfg/production` centers, orders, operations, labor, inspection, output, traveler.
- `/mfg/fulfillment` rates, shipments, pickup, labels, tracking events, returns.
- `/mfg/reports` sales, inventory, saved filters, jobs.
- `/mfg/scan` lookup, search, codes, events, PDF and ZPL labels.

## Frontend pages

Staff scripts: `commerce.js`, `production.js`, `fulfillment.js`, `reports.js`, `floor.js`. Navigation entries: Store, Production, Shipping, Reports, Shop floor.

## Git commits

Branch `cursor/phases-11-15`, pushed to `origin`.

- `4bec95b` empty ledger is not configured
- `e77e7ce` Phase 11
- `94e37bb` Phase 12
- `75cc28c` Phase 13
- `15b6164` Phase 14
- `d2e8b78` Phase 15

`origin/main` was not moved.

## Automated test results

`python -m pytest -q tests` against the disposable database: 31 passed, 3 warnings, about 59 seconds. Warnings are the existing Starlette and passlib notices. No test was skipped or weakened.

## Browser test results

Browser automation was not run. The public manufacturing URL still redirects to login. A manual checklist is in `hoodoo-manual-acceptance-test-checklist.md`.

## Security review

See `hoodoo-security-review.md`. Customer tokens receive 404 on the new routes. Wholesale prices are hidden from retail customers. Labels reject cost and price text. Scan lookup does not change stock. Webhook and card storage behavior from Phase 7 is unchanged. Live payments stay off.

## End-to-end workflow

The phases were tested in separate disposable tests, not as one 50-step script and not in production. Together they cover customer, material receipt, reservation, checkout, work order, inspection, output, fulfillment, return restock, a sales report, and a scan that does not move stock. Branding file upload, a real GLB configuration, and a carrier label were not part of those tests.

## Backup and restore

`HAK-20261130T123812` remains a verified full generation from the Phase 6–10 deploy. `HAK-20261130T124956` has a succeeded database archive only. Its website, configuration, and manufacturing archives were not uploaded, so that generation is not verified. Do not treat it as a complete recovery point.

## Required owner decisions

Authorize any deploy of phases 11–15. Separately authorize public publishing, live payments, carrier accounts, and outbound email. Confirm the offline recovery key. Supply tax rules, locations, opening counts, and labor rates before expecting known costs.

## Required credentials

Stripe test keys, a webhook secret, and a shipping-provider sandbox. None are in the environment.

## Required physical manufacturing data

Locations, counted stock, measured consumption, verified machine settings, inspection tolerances, and real supplier prices. None of these were invented.

## Required configurator assets

CLO3D or GLB exports, UV maps, textures, and named material slots.

## Required hardware testing

A phone camera, a wedge or Bluetooth scanner, and the actual label printer, after a deploy.

## Deployment procedure

See `hoodoo-complete-platform-deployment-plan.md`. Do not run it until authorized.

## Rollback procedure

While these revisions are not on production, leave `b702a10` and `c0a7e4f16b91` in place. After a future deploy, restore the pre-deploy backup into a new database and return the application to `b702a10`. Do not downgrade a populated production database.

## Remaining technical debt

New staff screens are thinner than the APIs. There is no scheduling optimizer, no chart library, and no offline stock queue. The new database backup generation is incomplete. `test_mfg_development.py` still depends on the Dropbox fake being configured by earlier tests in the full suite.

## Recommended future improvements

Finish the public catalog only for products the owner approves. Connect Stripe and a shipping sandbox in test mode before any live key. Add camera scanning after a device is available. Keep manufacturing cost, supplier price, and measurements off customer pages.
