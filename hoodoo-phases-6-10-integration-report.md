# Phases 6–10 integration report

Recorded 30 November 2026. These phases are implemented on `cursor/phases-6-10` and are not deployed.

## 1. Executive summary

Phases 6 through 10 extend the existing manufacturing platform with an inventory ledger, purchasing and receiving, quotes and invoices, equipment and instructions, bills of materials, and a configurator framework. The disposable suite is 26 passed. Production is unchanged: git `24f2f70`, Alembic `d5a1e8c04b27`, API and database containers still running. Shop prices and shop inventory were not written. No GLB files, machine specifications, materials, thread colors, or opening stock were invented. Public configurator publishing and live payments stay off.

## 2. Completed features by phase

- Phase 6. Append-only ledger, balances, locations, lots, physical units, unit conversions, opening import with preview, weighted-average cost, purchase orders, receipts, reorder drafts, cycle counts, customer-owned stock, and a retail source policy that does not copy shop quantities. Commit `319afcf`.
- Phase 7. Customers, contacts, addresses, exemptions, tax rules, quote revisions, sales orders, immutable issued invoices, recorded payments, mock webhook, CSV export, and a portal that stays disabled. Commit `e3f4591`.
- Phase 8. Equipment records, capabilities, revisioned settings, maintenance schedules, instructions, routes, and a traveler PDF that does not create a production order. Commit `eeba76a`.
- Phase 9. Revisioned BOMs, circular-link rejection, waste, cost snapshots, availability, and a price preview that does not change shop prices. Commit `4174919`.
- Phase 10. Configurator records, missing-asset handling, panel slots, incompatible options, server-side prices, saved designs, measurement isolation, specifications, and a publish route that returns 409. Commit `8a780fb`.

## 3. Partially completed features

- Staff pages for inventory, sales, equipment, costing, and the configurator are dashboards or explanatory pages. They do not include every filter, card view, pagination control, or drag-and-drop editor named in the assignment.
- Instruction reordering is an API. The page does not provide a drag-and-drop editor.
- The product dashboard shows inventory, assembly, cost, and configurator metrics from stored records. The portfolio does not yet filter on every new readiness category.
- There is no single search box across products, customers, inventory, orders, equipment, BOMs, and designs. Each module searches its own records.
- Navigation labels were added for the new sections. The rest of the manufacturing shell was left as it was.
- Dropbox paths for equipment, business documents, and configurator assets are not created by these phases.
- Subassembly cost stays unknown until that subassembly has its own known snapshot.
- The 3D viewer is still the existing shop configurator. This phase did not add a new WebGL scene.

## 4. Blocked features

- Live card payments. No Stripe credentials are in the environment. `live_payments_enabled` is false. The webhook returns 503 until `HOODOO_PAYMENT_WEBHOOK_SECRET` is set. Tests use a process-local secret.
- Public configurator publishing. The route refuses every request.
- Garment geometry. No approved GLB, UV map, or CLO3D export was supplied, and none was fabricated.
- Validated machine settings and physical shop locations. None were invented.
- Offline copies of the backup recovery key. Still an owner task. Fingerprint `1b2154d6bc1182a6`.
- Browser automation. No browser runner was used.

## 5. Database migrations

Not applied to production. On the development branch, in order:

| Revision | Revises | Subject |
| --- | --- | --- |
| `e6c4a1b82d50` | `d5a1e8c04b27` | Inventory and purchasing |
| `f7d8b2c41e60` | `e6c4a1b82d50` | Sales and invoices |
| `a8e5c3d14f70` | `f7d8b2c41e60` | Equipment and instructions |
| `b9f6d4e25a80` | `a8e5c3d14f70` | BOM and costing |
| `c0a7e4f16b91` | `b9f6d4e25a80` | Configurator framework |

The disposable database on `127.0.0.1:5437` upgraded through `c0a7e4f16b91`. Downgrade is not a safe rollback for a populated database.

## 6. API endpoints

All of these are under `/api` and require a manufacturing staff session. Customers receive 404.

- `/mfg/inventory` — dashboard, items, customers, locations, conversions, transactions, transfers, physical units, opening import, purchase orders, receipts, reorder, counts, retail policy.
- `/mfg/sales` — dashboard, customer contacts and addresses, tax rules, quotes, orders, invoices, payments, webhook, portal quotes, invoice CSV.
- `/mfg/equipment` — equipment, capabilities, settings, maintenance, instructions, routes, traveler PDF.
- `/mfg/costing` — BOMs, lines, labor rates, calculate, availability, price preview.
- `/mfg/configurator` — configuration, assets, panels, options, rules, price, publish, designs, specification, quote, measurements.

## 7. Frontend pages

Staff scripts, served only to a staff session: `/manufacturing/inventory.js`, `/manufacturing/sales.js`, `/manufacturing/equipment.js`, `/manufacturing/costing.js`, `/manufacturing/configurator.js`. The product page shows the new metrics. The shop configurator files were not replaced.

## 8. Git commits and remote status

Branch `cursor/phases-6-10`, parent `24f2f70`.

- `319afcf` inventory and purchasing
- `e3f4591` quotes, orders, invoices, payments
- `eeba76a` equipment and instructions
- `4174919` BOM and costing
- `8a780fb` configurator framework

The closeout documents are a following commit on the same branch. Production checkout `cursor/staff-only-shop-and-configurator` remains `24f2f70`. `origin/main` was not moved.

## 9. Automated test results

`python -m pytest -q tests` in the isolated worktree, against Postgres on port 5437: 26 passed, 3 warnings, about 49 seconds. Warnings are the existing Starlette/httpx and passlib notices. No test was skipped or weakened. `tests/test_mfg_development.py` fails if it is run alone, because an approved-revision case expects the Dropbox fake configured by the earlier tests. The full suite passes.

## 10. Browser test results

Browser automation was not run. A manual pass, after a future authorized deployment, should cover staff login, inventory receipt, quote conversion, invoice issue, traveler download, BOM calculation, configurator publish refusal, and a customer session receiving 404 on these APIs. Desktop and mobile layout were not verified in a browser.

## 11. Security test results

The suite checks customer denial, design isolation, measurement isolation, rejection of a script-bearing note, webhook signature and replay, invoice immutability, and the publish refusal. Cost fields are withheld without `mfg.costs`. There is no column for a card number or security code. There is no separate CSRF, XSS, or SQL-injection suite beyond the framework and these cases. Dropbox path restrictions from earlier phases were not re-tested here.

## 12. Cross-module workflow results

`tests/test_mfg_phase_chain.py` created disposable records for a customer, material and variant, supplier, purchase order, receipt into a bin, product, pattern piece, equipment, approved instruction and route, BOM, known cost, availability, saved design, unsent quote, sales order, issued invoice, and cash payment. The item stayed on hand. Shop prices and shop inventory matched the snapshot taken at the start. Branding artwork upload was not part of this chain. The records exist only in the disposable database.

## 13. Backup and restore verification

Generation `HAK-20261130T112854` verified after database, website, configuration, and manufacturing archives were present. The database archive was decrypted inside the API container, restored into an isolated Postgres, and matched Alembic `d5a1e8c04b27` with 17 products, 17 retail links, 17 manufacturing products, 15 variants, and 969 checklist rows. The plaintext dump and the restore container were removed. Earlier generations were left in place. `hoodoo_db` was not restored over.

## 14. Production status

Checked after the suite: production HEAD `24f2f70` on `cursor/staff-only-shop-and-configurator`, Alembic `d5a1e8c04b27`, `hoodoo_api` running since `2026-11-30T20:17:08Z`, `hoodoo_db` running since `2026-09-04`. Anonymous `/api/health` returns 401, which is the existing staff gate. Nginx was not edited. Phases 6–10 were not loaded into the production process.

## 15. Existing retail inventory preservation

Retail source policy defaults to the existing shop stock and does not copy quantities into the ledger. The Phase 6, Phase 9, and chain tests compared `product_variants.inventory` before and after. No production inventory migration ran.

## 16. Existing product price preservation

The same tests compared `products.base_price`. The price preview and configurator pricing do not write those columns. No production price update ran.

## 17. Required owner decisions

- Confirm offline copies of the backup recovery key.
- Approve any future production deployment and API recreate.
- Approve tax jurisdictions before live invoicing.
- Approve any retail price change and any copy of shop stock into the ledger.
- Approve public configurator publishing separately.
- Decide whether the customer portal should be enabled.
- Supply opening inventory only from a real count.
- Approve new Dropbox folder trees before they are created.

## 18. Required physical manufacturing data

- Real storage locations, if they are to be tracked.
- Counted opening quantities and real unit costs. Unknown cost must stay unknown.
- Supplier, freight, and duty figures for landed cost.
- Measured or owner-entered fabric and thread consumption. Filenames and stitch counts are not consumption.
- Labor rates, machine rates, and overhead the business wants to use.
- Equipment identity, manuals, and settings the shop has actually verified.

## 19. Required configurator assets

- CLO3D projects kept in Dropbox, plus approved GLB or GLTF, textures, UV maps, and material-slot names.
- Panel definitions that match those slots.
- Customer-selectable materials and display colors, marked as display colors rather than physical matches.
- Measurement instructions and allowed ranges.
- Decoration placement dimensions and artwork that the customer is allowed to use.

## 20. Required payment credentials

None are present. A later sandbox needs the provider's test keys and a webhook secret supplied by the owner. Live keys are a separate decision. The software must not receive raw card numbers.

## 21. Deployment procedure

See `hoodoo-phases-6-10-deployment-plan.md`. Do not run it until the owner authorizes production deployment.

## 22. Rollback procedure

While these revisions are not on production, rollback is to leave `24f2f70` and `d5a1e8c04b27` in place. After a future deployment, restore the pre-deploy backup generation into a new database and point the application back at the previous git revision. Do not run a downgrade migration against the populated production database.

## 23. Remaining technical debt

- Staff interfaces are thinner than the API.
- No unified search.
- Portfolio filters do not cover every readiness flag.
- Equipment and business Dropbox directories are not created.
- Quote email, purchase-order transmission, and live checkout are intentionally absent.
- The isolated development test depends on suite order for the Dropbox fake.
- Pre-existing warnings from Starlette and passlib.

## 24. Recommended Phase 11

Publish selected products only after the owner approves each one. Connect checkout to the sales order and the inventory reservation so shop stock and the ledger cannot reserve the same unit twice. Add live payments only after sandbox credentials, tax rules, and webhook verification are in place. Keep manufacturing cost, supplier price, and measurements off the customer site.
