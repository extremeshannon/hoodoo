# Interface implementation register

Updated 2026-12-05. One register for every package. Production records were not deleted. Public sales, live payments, and outbound email stay off. Forge Command stays stopped. Forge Monitor stays on its existing page.

Backup before the corrective deployment: `HAK-20261205T141755`. Database, website, configuration, manufacturing, and verify succeeded and verified. Corrective production commit `a75c2dd098da41afb8ceb3cf46dc19df916031dc`. The customer-list and route group is `8289d72622f97deb56309f95a7427ae6f11e35a3`, backed up first as `HAK-20261205T142323`. The draft-quote group is `5b517e9b2d5b074e3629a99cfdd9a7562afc52a2`, backed up first as `HAK-20261205T143953`. The order-workspace group is `dd8de06769b691e1ed819f5d70e40f109f863203`, backed up first as `HAK-20261205T144542`. The variant-value group is `0f752a12cea9a6fc813c3964575aca4525aadb22`, backed up first as `HAK-20261205T144859`. The quality-record group is `15e64d74d23e796a3a09334ca671962b88c24ed6`, backed up first as `HAK-20261205T150412`. Rollback of that group returns production to `7566d95`. Rollback of the variant-value group returns production to `516ac4facd3c52157873498b0898fb12d7b36779`. Rollback of the order-workspace group returns production to `ef90f2facd3c52157873498b0898fb12d7b36779`. Rollback of the draft-quote group returns production to `ca410d512233dfc15c3cb458662503b3546b6d20`. Rollback of the customer-list group returns production to `a75c2dd098da41afb8ceb3cf46dc19df916031dc`. Rollback of the corrective deploy returns production to `b7bfca6266651a228d52af9b5fd39f8dc30e703c`. A rollback recreates only `hoodoo_api`. Earlier backups remain `HAK-20261205T130519` and `HAK-20261205T140041`.

## Status key

Implemented means the control exists. Functionally tested means a disposable-database test passed. Visually verified means a browser capture was compared with the approved PNG. Deployed means the commit is on the production checkout. Incomplete means the approved behavior is only partly present. Blocked means a missing record, permission, or unapproved design stops the work.

## Packages

| Package | Approval | Implementation | Function | Tests | Deployment |
|---|---|---|---|---|---|
| 001 Dashboard, products, variants, materials, files, configurator | Approved 2026-12-05 | Implemented for stored records. Incomplete for approved layout, thumbnails, and 3D loading | Product list shows stored SKU, category, and variant count. Inventory stays Not recorded. The variants tab can add an option value and store it on a variant. A stored bill of materials can be read and given a component line. An unpublished options configuration stays unloaded. Render, share, and model loading stay off | Disposable test stores an option value on a variant and reads it back. Not visually verified | Deployed at `0f752a1` |
| 002 Orders, workspace, approvals, customer portal | README says approved visual references | Incomplete. Draft quote, lines, and the order workspace read stored lines. Artwork file attachment and proof revision are not built | A quote stays draft until the accept step. A chosen variant is copied into the line description and is not stored as a variant reference. The workspace lists the selected sales order’s stored lines. Public checkout stays off | Disposable test reads the converted line description. Not visually verified | Deployed at `dd8de06` |
| 003 Production, work order, schedule, floor, routing, finished goods | README says approved visual references | Incomplete. Stored operations can change status. Quality lists stored inspections. Gantt, person assignments, scans, and shipment handoff do not | Work orders and routes choose a stored product. Operations can name a stored work center. The shop floor lists operations and allows the stored next status. Quality lists each stored inspection and nonconformance and does not calculate a pass rate. Scheduling stays empty | Disposable test lists a new operation, starts it, records a passed inspection, and reads that inspection back. Completion before that inspection stays refused. Not visually verified | Deployed at `15e64d7` |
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

## Account administration

Existing and admin-only at `/api/admin/accounts`: list accounts, create an account, change email, username, name, shop role, active flag, and manufacturing roles, and set a password. Setting a password increments the credential version, which revokes older sessions and bearer tokens. Shop roles are customer, staff, and admin. Manufacturing roles are the stored `mfg_*` grants. Passwords are never returned.

Not built: a Forge accounts screen, session listing, forced sign-out of one device, permission editing beyond assigning an existing role, and the final Accounts or Roles visual design. Those wait for an approved interface. No new account table was added.

## Functional gaps

- Deployed and tested: session or bearer file download with the original filename; dashboard, product, and vault links; UTC monitor timestamps; separate agent-process and integration labels.
- Deployed at `8289d72` after backup `HAK-20261205T142323`: stored-customer list, image preview for image files, draft route plus sequenced operation, and finished-goods receipt through the existing output service.
- Still refused by the services: manufacturing release on a draft revision; completing a work order without a passed inspection; finished-goods receipt before completion.
- Deployed at `5b517e9` after backup `HAK-20261205T143953`: product-list variant count, draft quote with a separate accept step, artwork as a priced line without a file, unpublished options configuration, and shop-floor operation status.
- Deployed at `dd8de06` after backup `HAK-20261205T144542`: the order workspace reads stored line descriptions, a variant SKU is copied into the quote line text, and a product bill of materials can be listed. A component line that points at its own product stays refused.
- Deployed at `0f752a1` after backup `HAK-20261205T144859`: a product option value can be stored on a variant from the variants tab. The function test read that value back. Garment sizes are not created.
- Deployed at `15e64d7` after backup `HAK-20261205T150412`: the quality page lists stored inspections and nonconformances and does not calculate a pass rate. Function and monitor tests passed, 21 in total. Live check: www 200, login 200, Forge and quality pages 302, health and the quality API 401, Alembic `c7e2a1b04d90`, 14 products, 0 customers, 0 inventory items, 0 work orders, 0 sales orders, 0 inspections. Forge Command stayed stopped. One bridge process stayed running. Not visually verified.
- Incomplete: approved product-list layout and thumbnails, artwork file attachment, customer proof revisions, Gantt scheduling, shop-floor scans, person assignments, and interactive 3D. The website asset contract stays the identity for a future UPC model. No substitute geometry was created.
- Blocked: customer proof portal, because a proof revision tied to one customer is not stored and the customer portal setting is a quote list, not an approval record. Packages 004–011 remain blocked on unverified approval.
- Catalog materials stay separate from physical inventory. No production customers, orders, or stock were created for these tests.

Live check after `a75c2dd`: staff download of `Cuffs-Adult-18.lbrn2` returned 200 with that filename by bearer and by session cookie. Anonymous and a token with a stale credential version returned 401. Storage settings, home, and vault returned 200. www 200, login 200, Forge pages 302, health 401, Alembic `c7e2a1b04d90`, 14 products, 0 inventory items, 0 work orders, 0 sales orders. Forge Command stayed stopped. One bridge process stayed running. The storefront does not show the Forge wordmark. No customer or viewer account exists in production, so those two refusals were verified on the disposable database.

Visual comparison, 2026-12-05, after a signed-in browser session: the dashboard at 1920×1080 and 1440×900 shows text navigation, open orders 0, in production 0, awaiting materials and ready to ship as Not available, an empty production queue, and connectors marked Not operational. Purchasing stays disabled. That was compared with Package 001 `01_Dashboard.png`. The approved reference uses icon navigation, a photographed queue, online connector lights, resource gauges, and illustrative counts. Those values were not copied. The layout is not accepted. The product list at 1920×1080 shows the stored columns for SKU, category, variant count, and inventory as Not recorded, with no thumbnail. That was compared with `02_Product_List.png`, which uses product photos and inventory quantities. The layout is not accepted. Orders and production at 1920×1080 show the draft-quote form and the production forms with empty stored lists. Their approved package mockups were not opened beside these captures, so those screens are not visually verified. The 390×844 dashboard frame was taken before the sections finished loading, so it is not a comparison frame. The 390×844 product list shows the create form and summary cards stacked under a single header row. On that width the signed-in name wrapped out of the header. The header rule deployed at `0ce1165`, after backup `HAK-20261205T150011`, keeps the name on one line and clips it with an ellipsis. Rollback of that stylesheet returns production to `93fb767`. A fresh 390-wide capture was not taken after the change. The correction is not a visual acceptance of the approved layout. Captures are stored with this register.

Packages 004–011 stay unimplemented until their approval status is confirmed. Packages 001–003 are not functionally complete, so ChatGPT has not been asked for the independent work audit.
