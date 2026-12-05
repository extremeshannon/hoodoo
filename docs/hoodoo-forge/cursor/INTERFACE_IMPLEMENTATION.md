# Interface implementation register

Updated 2026-12-05. One register for every package. Production records were not deleted. Public sales, live payments, and outbound email stay off. Forge Command stays stopped. Forge Monitor stays on its existing page.

Backup before the corrective deployment: `HAK-20261205T141755`. Database, website, configuration, manufacturing, and verify succeeded and verified. Corrective production commit `a75c2dd098da41afb8ceb3cf46dc19df916031dc`. The customer-list and route group is `8289d72622f97deb56309f95a7427ae6f11e35a3`, backed up first as `HAK-20261205T142323`. Rollback of that group returns production to `a75c2dd098da41afb8ceb3cf46dc19df916031dc`. Rollback of the corrective deploy returns production to `b7bfca6266651a228d52af9b5fd39f8dc30e703c`. Either rollback recreates only `hoodoo_api`. Earlier backups remain `HAK-20261205T130519` and `HAK-20261205T140041`.

## Status key

Implemented means the control exists. Functionally tested means a disposable-database test passed. Visually verified means a browser capture was compared with the approved PNG. Deployed means the commit is on the production checkout. Incomplete means the approved behavior is only partly present. Blocked means a missing record, permission, or unapproved design stops the work.

## Packages

| Package | Approval | Implementation | Function | Tests | Deployment |
|---|---|---|---|---|---|
| 001 Dashboard, products, variants, materials, files, configurator | Approved 2026-12-05 | Implemented for stored records and actions. Incomplete for approved layout, thumbnails, and 3D | Product create, edit, stage, option, variant, revision, file upload, image preview, BOM header, and release call existing services. File download accepts the staff session and returns the original filename. Configurator render, share, and 3D stay disabled until a verified asset exists | Functionally tested on the disposable database, including anonymous, denied, customer, missing-file, and revoked-session download. Not visually verified | Deployed through `8289d72` |
| 002 Orders, workspace, approvals, customer portal | README says approved visual references | Incomplete. Staff quote form exists. Wizard, artwork, and proof revision are not built | Customer list is a read of stored customers. Quote, line, accept, and convert stay on the existing sales services. Public checkout stays off | Quote conversion and customer list tested. Not visually verified | Deployed through `8289d72` |
| 003 Production, work order, schedule, floor, routing, finished goods | README says approved visual references | Incomplete. Work-order actions exist. Gantt, assignments, scans, and shipment handoff do not | Work order, center, operation, reservation, inspection, status, draft route, route sequence, and finished-goods receipt call existing services. Completion and receipt stay refused until their gates pass | Work-order, completion-gate, and route-sequence tests passed. Not visually verified | Deployed through `8289d72` |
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
- Incomplete: approved product-list layout, thumbnails, create-order wizard, artwork attachments, customer proof revisions, Gantt scheduling, shop-floor scans, production assignments, and interactive 3D. The website asset contract stays the identity for a future UPC model. No substitute geometry was created.
- Blocked: customer proof portal, because a proof revision tied to one customer is not stored and the customer portal setting is a quote list, not an approval record. Packages 004–011 remain blocked on unverified approval.
- Catalog materials stay separate from physical inventory. No production customers, orders, or stock were created for these tests.

Live check after `a75c2dd`: staff download of `Cuffs-Adult-18.lbrn2` returned 200 with that filename by bearer and by session cookie. Anonymous and a token with a stale credential version returned 401. Storage settings, home, and vault returned 200. www 200, login 200, Forge pages 302, health 401, Alembic `c7e2a1b04d90`, 14 products, 0 inventory items, 0 work orders, 0 sales orders. Forge Command stayed stopped. One bridge process stayed running. The storefront does not show the Forge wordmark. No customer or viewer account exists in production, so those two refusals were verified on the disposable database. Visual comparison against the approved PNGs was not performed, so none of these screens are visually accepted.

Packages 004–011 stay unimplemented until their approval status is confirmed. Packages 001–003 are not functionally complete, so ChatGPT has not been asked for the independent work audit.
