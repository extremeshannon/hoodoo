# Packages 001–003 corrective review

Branch `cursor/forge-corrective`. Production checkout remains `b7bfca6266651a228d52af9b5fd39f8dc30e703c`. This branch is not deployed. Production records, settings, files, and the live API were not changed.

Checked independently: both `/home/ubuntu/projects/hoodoo` and this worktree were at `b7bfca6266651a228d52af9b5fd39f8dc30e703c` before the branch. Alembic head remains `c7e2a1b04d90`. No migration was added.

## Confirmed failures

File download. The Forge shell signs API calls with the bearer token, but a version link is a normal browser navigation. `GET /api/mfg/file-versions/{id}/content` previously accepted only that bearer token, so the staff session cookie produced `401 Not authenticated`. The endpoint now accepts the same staff session cookie or a bearer token, then applies `mfg.download`. The response uses the stored original filename. Provider credentials and provider URLs are not returned. Disposable-database coverage: authorized staff session, anonymous 401, staff without download permission 404, customer 404, missing stored bytes 404, and a session whose credential version no longer matches 401.

Storage providers. The stored sync error is current ORM metadata, not a missing database column. `mfg_files.created_by` references `users.id`, and the users table is registered only when the shop `User` model is imported. The sync command imported manufacturing models without that model, so SQLAlchemy could not resolve the foreign key. The stored production error text is that failure. Linking now imports the shop models before a file row is created. New failures are logged with the traceback and stored as an operator sentence. The storage screen translates the old stored sentence instead of showing the SQLAlchemy text. The production row was not rewritten.

Cross-module links. The dashboard In production metric now opens `/forge/production`. Open orders open `/forge/orders`. New product opens `/forge/products`. Templates is a disabled control labeled not available. Edit product stays on the product workspace at `#recorded-actions`. Vault product and file names open the product workspace or the authorized version link when one exists. A missing remote version is labeled and is not given a provider URL.

## Route map

| Approved screen | Route | Template | API | Permission |
|---|---|---|---|---|
| Dashboard | `/forge` | `home.html`, `home.js` | `GET /api/v1/forge/home` | `mfg.view` |
| Product list | `/forge/products` | `products.html`, `products.js` | `GET /api/mfg/products` | `mfg.products` |
| Product workspace | `/forge/products/{id}` | `products.js` | `GET /api/mfg/products/{id}` | `mfg.products` |
| Variants | `?tab=variants` | `products.js` | product detail variants | `mfg.products` |
| Materials library | `/forge/materials` | `library.js` | `GET /api/v1/forge/materials`, inventory dashboard | `mfg.view`, `mfg.inventory` |
| Files | `?tab=files`, `/forge/vault` | `products.js`, `library.js` | product files, `GET /api/v1/forge/vault` | `mfg.products`, `mfg.view` |
| Version bytes | content link | browser navigation | `GET /api/mfg/file-versions/{id}/content` | `mfg.download` |
| Configurator | `?tab=config` | `products.js` | `GET /api/mfg/configurator/products/{id}` | `mfg.products` |
| Orders | `/forge/orders` | `orders.js` | `GET /api/v1/forge/flow` | `mfg.view` |
| Approvals | `/forge/orders?tab=approvals` | `orders.js` | `GET /api/v1/forge/approve` | `mfg.view` |
| Customer portal | `/forge/orders?tab=customer` | `orders.js` | none | staff page; portal is not available |
| Production | `/forge/production` | `production.js` | `GET /api/v1/forge/flow` | `mfg.view` |
| Monitor | `/forge/monitor` | `monitor.js` | existing monitor read API | `mfg.view` |
| Command | `/forge/command` | existing command page | unchanged | existing owner boundary; not started from the dashboard |

## Verification

Disposable database, not production: `tests/test_forge_corrective.py`, 4 passed. The file used a TEST LightBurn-category upload named `Cuffs-Adult-18.lbrn2`. No production product, order, inventory, or customer row was written.

Viewport captures against the approved PNGs were not taken. This branch is not on the live site, and the remaining layout work below would make those captures stale.

## Remaining blockers before a full package sign-off

- Approved icon-led navigation, dashboard density, selected-row preview, and thumbnail treatment are not rebuilt to the PNG layouts.
- Product overview still does not have separate production, inventory, order, and history destinations beyond the recorded actions already on the workspace.
- Gauntlet and garment sizing records are not stored, so the variants panel cannot show product-specific measurements.
- Configurator render, share, order, and 3D loading stay disabled. No verified model is stored, and the reference jersey is not applied to Ultimate Paw Covers.
- Orders are a staff quote form, not the approved list, preview, and create-order wizard. Artwork, sizing, shipping, and financial views are not separate granted panels.
- A customer-scoped proof portal and proof-revision identity are not stored. Customer approval is still separate from manufacturing release, and no portal was invented.
- Production scheduling, station queues, revisioned routing, scans, timers, labels, and shipment handoff do not have stored services to call. Completion and manufacturing release remain server-side refusals. Finished-goods receipt still requires a completed order and an existing inventory item.
- Packages 004–011 stay unimplemented.

Owner review is required before this branch is deployed.
