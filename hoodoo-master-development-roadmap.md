# Hoodoo master development roadmap

Updated 30 November 2026. Production checkout is `104fcb1` and Alembic is `b5f2c7a81d64`. Phases 1–15 are deployed. Phase 16 remediation is on `cursor/phase-16` and is not deployed. The public storefront, live payments, carrier billing, and outbound email remain off.

| Phase | Subject | Status |
| --- | --- | --- |
| 1 | Dropbox, files, backups | Deployed |
| 2 | Branding customers | Deployed |
| 3 | Manufacturing products and variants | Deployed |
| 3B | Development dashboard and checklist | Deployed |
| 4 | Pattern library and product folders | Deployed |
| 5 | Material and thread libraries | Deployed |
| 6 | Inventory, purchasing, receiving | Deployed. Shop stock was not copied. |
| 7 | Customers, quotes, invoices, payments | Deployed. Live payments are off. |
| 8 | Equipment and manufacturing instructions | Deployed. |
| 9 | Bills of materials and costing | Deployed. Shop prices were not changed. |
| 10 | Configurator framework. Shop configurator kept. No GLB assets. Publishing refused. | Deployed. Public publishing stays off. |
| 11 | Online store, listings, checkout. Public storefront and live payments stay off. | Deployed. Public storefront and live payments remain off. |
| 12 | Production orders, labor, inspection, finished goods | Deployed. No shop work centers were seeded. |
| 13 | Fulfillment, manual shipping rates, returns | Deployed. No carrier billing. |
| 14 | Operational reports. Not an accounting system. | Deployed. External report delivery remains off. |
| 15 | Shop-floor scan, PDF and ZPL labels | Deployed. No hardware scan was run. |
| 16 | Production closeout, owner setup, and interface fixes | Tested on an isolated copy. Not deployed. |

Offline backup recovery-key copies are still an owner responsibility. Fingerprint `1b2154d6bc1182a6`.
