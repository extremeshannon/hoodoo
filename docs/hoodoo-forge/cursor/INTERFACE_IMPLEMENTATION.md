# Interface implementation register

Updated 2026-12-05. One register for every package. Production records were not deleted. Public sales, live payments, and outbound email stay off. Forge Command stays stopped. Forge Monitor stays on its existing page.

Backup before the Package 001 deployment: `HAK-20261205T130519`. Database, website, configuration, and manufacturing succeeded and verified. Rollback of Package 001 returns production to `1ab4bd6a92b68437c64c6beb30ed670d931357e0`. Rollback of Packages 002 and 003 returns production to `2efa653e3408cd6bf37e97ccd803a4014e28988c`. Either rollback recreates only `hoodoo_api`.

## Packages

| Package | Approval | Implementation | Function | Tests | Deployment |
|---|---|---|---|---|---|
| 001 Dashboard, products, variants, materials, files, configurator | Approved 2026-12-05, rev 2.0 / 1.0 | Implemented | Product create, description, stage, option, variant, revision, file upload, BOM header, and manufacturing release call the existing product services. Materials page reads the inventory dashboard and does not create stock. Configurator render, share, and 3D loading stay disabled | Isolated TEST records: product edit, option, variant, revision, BOM, and release refusal passed | Live shell remains `2efa653e`. Functional forms deploy with the next verified increment |
| 002 Orders, order workspace, approvals, customer portal | README says approved visual references | Implemented against stored flow and approval records | Staff quote, line, accept, and convert call the existing sales services. Public checkout and payment stay off. No customer-scoped proof portal | Isolated TEST quote converted to a sales order | Live shell remains `9154c74`. Functional form deploys with the next verified increment |
| 003 Production, work order, scheduling, shop floor, routing, finished goods | README says approved visual references | Implemented against stored work orders and work centers | Staff can create a work order, work center, operation, reservation, inspection, and status change through the existing production services. Completion stays refused without a passed inspection. Schedule and routing records are still absent | Isolated TEST work order appeared on the flow record list. Completion without inspection returned 409 | Live shell remains `9154c74`. Functional forms deploy with the next verified increment |
| 004 Inventory and purchasing | Approval order unverified. Receiving and suppliers was missing from the zip | Not implemented | — | — | Not deployed |
| 005 Customers | Approval order unverified | Not implemented | — | — | Not deployed |
| 006 Design applications | Approval unverified. Instructions say wait for dispatch. Mockups are missing | Not implemented | — | — | Not deployed |
| 007 Equipment and quality | Approval order unverified | Not implemented | — | — | Not deployed |
| 008 Documents and files | Approval order unverified | Not implemented | — | — | Not deployed |
| 009 Monitor and command | Approval order unverified. One reference is named approval unverified. Forge Command stays suspended | Not implemented | — | — | Not deployed |
| 010 Financials | Approval order unverified. Shipping, packaging, returns, and cost analysis mockups are missing | Not implemented | — | — | Not deployed |
| 011 Reports | Approval order unverified. Several report mockups are missing | Not implemented | — | — | Not deployed |

## Live URLs

Staff sign-in is required. Anonymous requests return 302 to login.

- https://www.hoodooak.com/forge
- https://www.hoodooak.com/forge/products
- https://www.hoodooak.com/forge/products/{id}
- https://www.hoodooak.com/forge/materials
- https://forge.hoodooak.com/forge
- https://forge.hoodooak.com/forge/products
- https://www.hoodooak.com/forge/monitor

Orders and production URLs are added in the same deployment as Packages 002 and 003:

- https://www.hoodooak.com/forge/orders
- https://www.hoodooak.com/forge/orders?tab=workspace
- https://www.hoodooak.com/forge/orders?tab=approvals
- https://www.hoodooak.com/forge/orders?tab=customer
- https://www.hoodooak.com/forge/production

Post-deploy check for Package 001: www 200, login 200, Forge pages 302, `/api/health` 401, Alembic `c7e2a1b04d90`, products 14, manufacturing products 14, inventory 0, work orders 0. The public storefront does not show the Forge wordmark.

## Functional gaps

- Wired to existing services: product create and edit, organization stage, options, variants, revisions, file upload by existing role, BOM header, manufacturing release, staff quote-to-order, work order, work center, operation, material reservation, inspection, and work-order status. Flow responses now include record ids beside the existing text lists.
- Still refused by the existing services: manufacturing release while the revision is draft; work-order completion without a passed inspection; finished-goods receipt before completion.
- Still unavailable: import, export, duplicate, barcode scan, shift controls, configurator render and share, interactive 3D loading, customer proof portal, schedule edits, stored routing, and purchasing. No migration was added for those.
- Catalog materials stay separate from physical inventory. The materials page reads inventory state and does not create quantities.
- Missing stored fields: per-product inventory, price, lead time, gauntlet measurements, product material assignments, routing, capacity, and finished-goods locations.
- Missing integrations: CLO3D, Illustrator, Photoshop, InDesign, Wasatch, LightBurn, vision, nesting, Wilcom. None are operational. File roles already include clo3d, pattern, lightburn, artwork, photograph, instruction, quality, specification, costing, cutting, and layout. No new asset identifier was added.
- Ultimate Paw Covers keeps the stored cut file `Cuffs-Adult-18.lbrn2`. The workspace can store a later CLO3D file revision and does not generate geometry or change cutting files.

Packages 004–011 stay unimplemented until their approval status is confirmed. That is the blocker for those screens.

Packages 004–011 stay unimplemented until their approval status is confirmed. That is the blocker for those screens.
