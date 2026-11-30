# Hoodoo current development status

Reviewed 29 November 2026, America/Anchorage, against the running production site, the production database, Dropbox, and the working tree. A feature is listed as complete only where the code, the database, and the live environment agree. Older planning notes are not treated as evidence.

This file is the master development roadmap. `manufacturing-architecture.md` and `manufacturing-dropbox-implementation-report.md` are earlier design notes. Where they disagree with this file, this file is the current status. The closeout records are `hoodoo-phase-2-branding-report.md` and `hoodoo-phase-3-products-report.md`.

## Overall status

Phase 1, infrastructure and Dropbox, is deployed. The current verified backup is `HAK-20261129T233729`, taken after the branding migration. A disposable Dropbox exercise under `/Apps/Hoodoo` passed. The manufacturing foundation is in git at `93a86dd`, and the branding closeout is `c46289a`.

Phase 2, branding customer management, is deployed. There are 0 branding customers.

Phase 3, manufacturing products and variants, is deployed. On 29 November 2026 the owner approved a restart of `hoodoo_api` only. Startup applied migration `f6a1c8e34b20`. Production Alembic is `f6a1c8e34b20`. The database container was not recreated. Six product categories exist and there are 0 manufacturing products. The 17 shop products were not imported.

The product development dashboard is written and tested. Migration `a1c9e5d83f40` is not applied. Products on the live site do not yet show lifecycle, checklist progress, or readiness. That appears after the owner approves another restart of `hoodoo_api`.

The public shop remains a work-in-progress page. Ordering, the cart, and the 3D configurator stay behind staff login. Quote tools for embroidery, screen printing, and dye sublimation exist and have saved jobs. There is no payment gateway and no invoicing.

## 1. Infrastructure and deployment

| Item | Actual state |
|---|---|
| Git branch | `cursor/staff-only-shop-and-configurator` |
| Foundation commit | `93a86dd` — manufacturing, Dropbox, backups, migrations through `d8a4c1e09f32`, and tests. Pushed. |
| Closeout | `c46289a` — named backup folders, incoming-file uploads, branding customers, and migration `e4b7a2c19d50`. Pushed. |
| Left uncommitted | Embroidery and screen-print page edits, and 3D sizing archives. Those are not part of this phase. |
| How production runs | `hoodoo_api` bind-mounts `backend/app`. The process was recreated after the branding commit and is serving those routes. |
| Alembic revision | `f6a1c8e34b20` on production. `hoodoo_db` itself was not recreated. |
| API process | `hoodoo_api` was recreated and is up. Postgres `hoodoo_db` has been up since 4 September 2026. |
| Public home | `https://www.hoodooak.com/` returns 200. |
| Health | `GET /api/health` without a session returns 401. An admin session receives the HTML status page. |
| Manufacturing page | `https://www.hoodooak.com/manufacturing` returns 302 to login when signed out. |
| Administrator | `admin@hoodooak.com` is an active admin and holds `mfg_admin` and `mfg_backup`. No other user exists. |
| Upload limit | Nginx accepts 2048 MB, which matches the manufacturing video ceiling. |
| Production data preserved | 17 products, 15 variants, 3 categories, 0 orders, 0 customer accounts. |
| External secrets | Documented in `ops/manufacturing-configuration.md`. They are not in git. |

A clean checkout of `c46289a` can rebuild the system that is running, including branding. The external secret files are still required and are not in git.

## 2. Dropbox integration

Both applications are connected. No tokens are recorded here.

| Capability | Status |
|---|---|
| Manufacturing app | Connected. Restricted to `/Apps/Hoodoo`. Paths outside that root are rejected before a request is sent. |
| Backup app | Connected. App folder only. |
| Manufacturing root | `/Apps/Hoodoo`, and it is the default provider. |
| Master folders | Present and left in place. |
| Unassigned uploads | New files go to `/Apps/Hoodoo/10 - Incoming Files`. Confirmed with one disposable file, which was then deleted. |
| Customer uploads | Branding sends a file into the customer's folder. No customer has been created yet. Product uploads wait for Phase 3. |
| Folder browsing, upload, download, link, sync | Exercised in `/Apps/Hoodoo/_phase1-closeout` and then that folder was deleted. |
| Change detection | Modification created a new draft and archived the previous revision. Rename and move updated the stored path. A deleted file was marked missing. The previous revision was still readable before the file was removed. |
| Production file count | Returned to 0 after the disposable rows were deleted. |

Master directories under `/Apps/Hoodoo` were not renamed or deleted:

1. `01 - Branding`
2. `02 - Products`
3. `03 - Material Library`
4. `04 - Design Library`
5. `05 - Equipment`
6. `06 - Production`
7. `07 - Business`
8. `08 - Marketing`
9. `09 - Templates`
10. `10 - Incoming Files`
11. `99 - Archive`

The branding template has 41 directories, the master template 11, and the product template 53. Branding folder creation is live. It uses create-if-missing and stores the Dropbox folder id. No customer folder has been created.

## 3. Backup system

Encryption is AES-256-GCM. The recovery key file is on this server, mode 600, and is not in git. Its SHA-256 fingerprint, first 16 hex characters, is `1b2154d6bc1182a6`. The key itself is not written here. An offline copy is not yet confirmed. The owner runs `ops/export-backup-recovery-key.sh` in a private terminal, copies that output to an encrypted USB drive and a password manager, then clears the terminal. The fingerprint above is how the copy is checked.

Verified generation `HAK-20261129T231734`:

| Folder | File | Bytes |
|---|---|---|
| `/Database` | `HAK-20261129T231734-database.hbak` | 1,891,999 |
| `/Website` | `HAK-20261129T231734-website.hbak` | 201,027,595 |
| `/Configuration` | `HAK-20261129T231734-configuration.hbak` | 61,483 |
| `/Manufacturing Archive` | `HAK-20261129T231734-manufacturing.hbak` | 10,283 |
| `/Backup Logs` | `HAK-20261129T231734-manifest.json` | one manifest for this generation |

The database archive was decrypted, the plaintext SHA-256 matched, and `pg_restore` into a disposable Postgres succeeded. That database was Alembic `d8a4c1e09f32`, with 1 user, 11 permissions, both Dropbox connections, root `/Apps/Hoodoo`, 3 published templates, and 105 template directories. Branding tables were absent because that archive was taken before the branding migration. The plaintext and the disposable database were deleted. No scheduler was started from the restore.

After the migration, generation `HAK-20261129T233729` was written and its Dropbox uploads were verified: database 1,914,372 bytes, website 201,037,835 bytes, configuration 61,483 bytes, and manufacturing archive 10,283 bytes. That is the backup of the current production schema.

`mfg_backup_runs` has a verified `verify` row and a verified `restore` row for this generation. The restarted API reports integrity passed, a last successful backup, and the Configuration archive as succeeded and verified.

Earlier archives were left in place, including `HAK-20261129T222354` in the named folders and `HAK-20261129T224002` under the old `/HAK-…/` path.

Timers remain enabled, America/Anchorage: database 02:00, website and configuration 02:30, manufacturing archive 03:00, integrity 03:20, restore test Sunday 04:00. The hourly sync timer is still not installed.

## 4. Manufacturing interface

`IMPLEMENTED_SECTIONS` enables Dashboard, Branding, Files, Suppliers, Storage locations, and Settings. The recreated API serves that map. Every other navigation button is visible and disabled.

| Section | Database | API | Screen | Tests | Status |
|---|---|---|---|---|---|
| Dashboard | Counts only | Yes | Yes | Indirect | Operational, empty |
| Branding customers | `e4b7a2c19d50` applied, 0 customers | Live | Live | Mocked Dropbox, plus a live template check | Deployed |
| Products | `f6a1c8e34b20` applied, 0 products, 6 categories | Live | Live | Disposable database, plus a live empty list and template preview | Deployed |
| File library | Tables exist, 0 files | Upload, version, search, download, relations | Yes | Yes | Implemented |
| Folder templates | 3 published templates, 105 directories | Branding and product apply routes are live | Previews are live | Branding live. Product preview returned 53 directories. | No product folder has been created |
| Suppliers | Table, 0 rows | Create, edit, delete, CSV, where-used | Yes | No dedicated test | Implemented, unused |
| Storage locations | Table, 0 rows | Create, delete, where-used | Yes | No dedicated test | Implemented, unused |
| Materials, thread, equipment, instructions, inventory, BOM, production | No | No | Disabled | No | Not implemented |

## 5. Branding customer management

Deployed. The administrator can open Manufacturing and use Branding. No customer has been created.

A branding customer can be an individual, a business, an organization, or an internal Hoodoo brand. A website login is optional. One existing user can be linked to one branding customer. Contacts, billing and shipping addresses, notes, a logo, and an audit history are stored on the customer. Customers are archived, not hard-deleted.

Folder choices are create, link, or decide later. Create uses `/Apps/Hoodoo/01 - Branding/{customer code}` and the stored template. A second apply does not duplicate directories. A partial failure keeps the parent folder and can be retried. The Dropbox folder id is stored.

The profile has Overview, Artwork, Embroidery, Screen Printing, Dye Sublimation, CLO3D, Laser & Embossing, Products, Approvals, Orders, Files, Contacts, and Notes. File tabs use the manufacturing file library. Products, approvals, invoicing, inventory, and production orders are marked planned. Embroidery design drafts can be saved without thread colors or stitch counts.

Permission `mfg.branding` is granted to `mfg_admin` and `mfg_librarian` by the migration. `mfg.admin` implies it. Customers do not receive manufacturing routes. Download authorization stays on the file library.

## 6. Manufacturing product management

The product catalog is deployed. The administrator can open Manufacturing and use Products. No manufacturing product has been created, and none of the 17 shop products were imported. Lifecycle, the development checklist, readiness, and the portfolio progress view are in the repository and are not loaded by the running API.

| Action | Can we do it? |
|---|---|
| Create a manufacturing product or product code | Yes, after deployment. A product is not published to the shop. |
| Assign a manufacturing category, size, colorway, or variant | Yes. Six categories are seeded. Options are defined per product. |
| Create the standard product folder tree | Yes. Required directories are created. Optional directories are created on request. |
| Link an existing Dropbox product folder | Yes. The folder is not moved. |
| Associate patterns, cutting files, CLO3D, embroidery, or artwork | Yes, through the existing file library. A variant inherits them until that role is overridden. |
| Record manufacturing instructions | Files can be stored in the instructions folder. A structured instruction system is still planned. |
| Manage product revisions | Yes. Approved revisions are immutable and pin exact file versions. |
| Associate materials and components | Files can be stored. Bills of materials, quantities, and cost are planned. A component-slot table is reserved and unused. |
| Link a manufacturing product to a shop product | Yes. Price, inventory, and publishing are not changed. |

## 7. Existing business systems to reuse

| System | Status | Reuse |
|---|---|---|
| Customer accounts | Register, login, password reset. Zero customer users. `/register` is staff-gated. | Branding can optionally point at one `users` row. |
| Online store | Public page is the work-in-progress site. Catalog API returns 401 anonymously. | Keep the staff gate. |
| Product catalog | 17 products, 3 categories, 15 variants, options, and add-ons. | Manufacturing products can link to these rows after deployment. Nothing is imported automatically. |
| Shopping cart | Implemented and staff-gated. Two carts exist. | Leave it. |
| Checkout | An order can be submitted. The cart page says a payment gateway is next. | Branding can associate an existing order. |
| Payments | Not implemented. | Do not build this inside manufacturing. |
| Order management | Admin can update an order. Production has 0 orders. | Reuse the admin order screen. |
| Shipping | Pickup in Wasilla or a flat shipping quote. No carrier. | Reuse the quote. |
| 3D suit configurator | Staff-gated. `garment_3d_assets` has 0 rows. | Finish garment assets here. |
| Embroidery, screen, and dye-sub quotes | Saved jobs exist. Page edits are still uncommitted. | Branding can associate an existing job. |
| Inventory | Shop counts on variants, choices, and add-ons. | Shop inventory stays there. |
| Quotes and invoicing | No invoice. | Invoicing is a later phase. |

## 8. Master development roadmap

| Phase | Status |
|---|---|
| 1. Infrastructure, Dropbox, and backups | Deployed and verified. Offline recovery-key copies are the remaining owner step. |
| 2. Branding customer management | Deployed. Migration `e4b7a2c19d50` is applied. No customers exist yet. |
| 3. Manufacturing product management and variants | Product catalog deployed at `f6a1c8e34b20`. Development dashboard written in `a1c9e5d83f40` and not applied. |
| 4. Pattern and digital file management | Partially implemented. Products can hold pattern and CLO3D files. A pattern library is the recommended next phase. |
| 5. Material and thread libraries | Not implemented. Design drafts reserve those relationships. |
| 6. Inventory and purchasing | Not implemented. Shop stock counts stay the shop source. |
| 7. Customer management, quotes, and invoicing | Partially implemented. Accounts and quote jobs exist. Invoicing does not. |
| 8. Equipment and manufacturing instructions | Not implemented. |
| 9. Bills of materials and costing | Not implemented. |
| 10. Complete the 3D configurator | Partially implemented. No 3D assets are stored. |
| 11. Complete the online store | Partially implemented. Payment and public launch do not. |
| 12. Production management and quality control | Not implemented. |
| 13. Shipping and fulfillment | Partially implemented. Pickup and a flat quote. |
| 14. Business reporting | Not implemented. |
| 15. Barcode, QR, and mobile | Not implemented. |

Still open:

- The owner has not confirmed that the recovery key is on the encrypted USB drive and in the password manager.
- The hourly sync timer is not installed.
- Embroidery and screen-print page edits remain uncommitted on purpose.
- No branding customer has been created. The first real customer should be created from the Branding screen after the folder preview is read.
- No manufacturing product has been created. Read the folder preview before creating the first product folder.

## 9. Tests and the next phase

Automated tests were run against a disposable Postgres on port 5437. The development dashboard suite passed 16 tests, including the branding and shop regressions. Production is on `f6a1c8e34b20`. Migration `a1c9e5d83f40` was not applied there. Product coverage is in `hoodoo-phase-3-products-report.md`.

### Recommended next phase

Phase 4, pattern and digital file management. Products can already store pattern, CLO3D, and cutting files. The next phase should add pattern records, graded sizes, and the relationship from a CLO3D project to its DXF and machine files as first-class records. Do not build inventory, costing, or invoicing in that phase.

### Owner decisions already made

1. The recovery key is kept offline on an encrypted USB drive, with a second copy in a password manager. The export procedure is `ops/export-backup-recovery-key.sh`. Confirmation that those copies exist is still outstanding.
2. Unassigned uploads use `/Apps/Hoodoo/10 - Incoming Files`.
3. Customer uploads go to that customer's Dropbox folder. Product uploads go to the product folder when one is associated.
4. Backups use the named folders and one manifest per `HAK` generation.
5. New branding customers are created under `/Apps/Hoodoo/01 - Branding`.
6. Existing Dropbox files and directories are not moved, renamed, or deleted automatically.
