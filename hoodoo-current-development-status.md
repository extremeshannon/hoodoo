# Hoodoo current development status

Reviewed 29 November 2026, America/Anchorage, against the running production site, the production database, Dropbox, and the working tree. A feature is listed as complete only where the code, the database, and the live environment agree. Older planning notes are not treated as evidence.

This file is the master development roadmap. `manufacturing-architecture.md` and `manufacturing-dropbox-implementation-report.md` are earlier design notes. Where they disagree with this file, this file is the current status.

## Overall status

Phase 1, infrastructure and Dropbox, is deployed and operating, with backups and file handling still incomplete. Phase 2, branding customer management, has a folder template in the database and nothing else. No branding customer can be created, and no customer folder tree is created from the manufacturing screen.

The public shop remains a work-in-progress page. Ordering, the cart, and the 3D configurator stay behind staff login. Quote tools for embroidery, screen printing, and dye sublimation exist and have saved jobs. There is no payment gateway and no invoicing.

## 1. Infrastructure and deployment

| Item | Actual state |
|---|---|
| Git branch | `cursor/staff-only-shop-and-configurator` |
| Git commit | `0c69a92` — screen-print and embroidery quote builders |
| What that commit contains | Shop, cart, configurator, and the three quote builders. It does not contain manufacturing, Dropbox, or backups. |
| Working tree | Manufacturing, Dropbox, backups, health page, and ops scripts are uncommitted. Eighteen other files are also modified, including embroidery and screen-print pages. |
| How production runs | `hoodoo_api` bind-mounts `backend/app` and the secret file. The live process is the working tree, not commit `0c69a92`. |
| Alembic revision | `d8a4c1e09f32` on production. That is the only head. The chain from the initial schema through cart, dye-sub, screen print, embroidery, manufacturing foundation, Dropbox, and folder templates is applied. |
| Pending migrations | None. |
| API process | `hoodoo_api` is up. Postgres `hoodoo_db` is up on localhost only. |
| Public home | `https://www.hoodooak.com/` returns 200. |
| Health | `GET /api/health` without a session returns 401. A browser without a session is redirected to login. An admin session receives the HTML status page. |
| Manufacturing page | `https://www.hoodooak.com/manufacturing` returns 302 to login when signed out. The signed-in admin screen is available and shows both Dropbox connections. |
| Administrator | `admin@hoodooak.com` is an active admin and holds `mfg_admin` and `mfg_backup`. No other user exists. |
| Upload limit | Nginx accepts 2048 MB, which matches the manufacturing video ceiling. |
| Production data preserved | 17 products, 15 variants, 3 categories, 0 orders, 0 customer accounts. |

A rebuild from the git commit alone would not include the manufacturing system. The live copy depends on uncommitted files on this server.

## 2. Dropbox integration

Both applications are connected for shannon Jardine. Listing the live folders succeeded, which means the stored refresh tokens still produce a working access token. No tokens are recorded here.

| Capability | Status |
|---|---|
| Manufacturing app | Connected. Full Dropbox account, restricted by the application to `/Apps/Hoodoo`. A request for `/Manufacturing` is rejected. |
| Backup app | Connected. App folder only. It cannot see the manufacturing tree. |
| OAuth refresh | Working at the time of this review. |
| Manufacturing root | `/Apps/Hoodoo`, and it is the default provider. |
| Master folders | Created. Listed below. They are empty. |
| Folder browsing | API `GET /api/mfg/dropbox/folders` exists. The manufacturing screen has no folder browser. |
| Uploads | Code sends a new file to `/Apps/Hoodoo/inbox/`, then records a draft. Production file count is 0. The browser upload has not been used. |
| Downloads | Code can read a local copy or the linked Dropbox revision. Not used on production data. |
| Linking existing files | API `POST /api/mfg/dropbox/link` exists and is covered by a mocked test. There is no link control on the screen, and 0 files are linked. |
| Synchronization | Settings has a Synchronize button. `last_sync_at` is empty and `mfg_sync_runs` has 0 rows. |
| Revision detection | Implemented in the sync code: a changed Dropbox revision on an approved file archives the approved copy and adds a draft. Not run against production. |
| Approved file preservation | Approved and superseded versions cannot be renamed or unlinked. Covered by the mocked Dropbox test. No approved production file exists. |
| Storage quota | About 356 GB used of 2.0 TB, about 1,694 GB available. The settings page shows the raw byte counts. |

Master directories under `/Apps/Hoodoo`:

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

The folder templates in PostgreSQL match those names, plus a branding-customer tree of 41 directories and a product tree of 53 directories. Nothing in the API applies those templates. Creating a customer or a product does not create Dropbox folders. New uploads would land in `inbox`, not in `10 - Incoming Files`.

Existing Dropbox trees outside `/Apps/Hoodoo` were not moved or renamed.

## 3. Backup system

Encryption is AES-256-GCM. The recovery key file is on this server, mode 600, and is not in git. An offline copy has not been confirmed. The key is not written in this report.

Two backup layouts exist in the Hoodoo Backups app folder.

The earlier generation, `HAK-20261129T222354`, was taken before the manufacturing tables existed. It was uploaded, checked against Dropbox, and restored into a disposable database. That restore matched the shop counts at the time. It is not a row in `mfg_backup_runs`, so the settings page correctly says the last successful backup and the last restore verification are Never.

| Folder | File |
|---|---|
| `/Database` | `HAK-20261129T222354-database.hbak` |
| `/Website` | `HAK-20261129T222354-website.hbak` |
| `/Configuration` | `HAK-20261129T222354-configuration.hbak` |
| `/Manufacturing Archive` | `HAK-20261129T222354-manufacturing.hbak` |
| `/Backup Logs` | `HAK-20261129T222354-manifest.json` |

The scheduled command later wrote a second database archive. It is the only row in `mfg_backup_runs`.

| Job | Result |
|---|---|
| Database | `HAK-20261129T224002`, succeeded, 1,891,800 bytes, not integrity-checked. Files: `/HAK-20261129T224002/database.hbak` and `database.json`. |
| Website | Not run by the scheduler. |
| Manufacturing archive | Not run by the scheduler. |
| Integrity verification | Not run. Verified generations in the scheduler table: 0. |
| Restore test recorded by the scheduler | Never. The earlier restore was the standalone generation above. |

Timers enabled, America/Anchorage:

| Timer | When |
|---|---|
| Database | 02:00 daily |
| Website and configuration | 02:30 daily |
| Manufacturing archive | 03:00 daily |
| Integrity check | 03:20 daily |
| Restore test | Sunday 04:00 |

Retention code keeps 7 daily, 4 Sunday, and 3 monthly verified generations. It will not delete an unverified backup, the newest verified backup, or anything while fewer than two verified generations exist. Nothing has been deleted. The hourly sync timer is written in the repo and is not installed.

## 4. Manufacturing interface

`IMPLEMENTED_SECTIONS` enables Dashboard, Files, Suppliers, Storage locations, and Settings. Every other navigation button is visible and disabled.

| Section | Database | API | Screen | Tests | Status |
|---|---|---|---|---|---|
| Dashboard | Counts only | Yes | Yes | Indirect | Operational, empty |
| Branding customers | Template rows only | No | No | No | Not implemented |
| Products | No manufacturing product table | No | Disabled | No | Not implemented |
| Product categories | Shop categories only | Shop catalog | Disabled | Shop test | Not a manufacturing feature |
| Product variants | Shop variants only | Shop catalog | Disabled | No | Not implemented |
| Product revisions | No | No | No | No | Not implemented |
| Pattern library | Units of measure only | No | Disabled | No | Not implemented |
| CLO3D files | File category, 512 MB | Through the file library | No library | No | Category only |
| File library | Tables exist, 0 files | Upload, version, search, download, relations | Yes | Yes, local and mocked Dropbox | Implemented, not used in production |
| Folder templates | 3 published templates, 105 directories | No apply route | No | No | Stored only |
| Materials | No | No | Disabled | No | Not implemented |
| Thread library | No | No | Disabled | No | Not implemented |
| Suppliers | Table, 0 rows | Create, edit, delete, CSV, where-used | Yes | No dedicated test | Implemented, unused |
| Storage locations | Table, 0 rows | Create, delete, where-used | Yes | No dedicated test | Implemented, unused |
| Equipment | No | No | Disabled | No | Not implemented |
| Manufacturing instructions | No | No | Disabled | No | Not implemented |
| Inventory | Permission code only | No manufacturing inventory | Disabled | No | Not implemented |
| Bills of materials | No | No | Disabled | No | Not implemented |
| Production orders | No | No | Disabled | No | Not implemented |

File categories that do exist, and their limits: CLO3D 512 MB, DXF 64 MB, SVG 32 MB, PDF 128 MB, LightBurn 64 MB, embroidery stitch 32 MB, embroidery design 128 MB, vector 128 MB, raster 64 MB, screen art 128 MB, dye-sub 256 MB, emboss 64 MB, photograph 32 MB, video 2 GB, document 64 MB, 3D model 512 MB. The application ceiling is 2 GB.

## 5. Branding customer management

None of the following can be done from the manufacturing system today.

| Action | Can we do it? |
|---|---|
| Create a branding customer | No |
| Associate one with a shop account | No |
| Create the standard customer folder tree | No. The 41-directory template is stored, and no route applies it. |
| Link an existing Dropbox customer folder | No customer record exists to link. A generic file link API exists and is not on the screen. |
| Browse customer artwork | No |
| Manage embroidery, screen, dye-sub, CLO3D, laser, or embossing files for a customer | No. Those names exist as template directories and as file categories. |
| Record thread colors and placement specifications | No structured records. The template has directories for them. |
| Manage customer approvals | File approval exists for a file version. There is no customer approval. |
| Associate customer orders and projects | No |

## 6. Manufacturing product management

None of the following can be done for a manufacturing product. The 17 shop products are a separate catalog.

| Action | Can we do it? |
|---|---|
| Create a manufacturing product or product code | No |
| Assign a manufacturing category, size, colorway, or variant | No |
| Create the standard product folder tree | No. The 53-directory template is stored and not applied. |
| Link an existing Dropbox product folder | No |
| Associate patterns, cutting files, CLO3D, embroidery, or artwork | File associations exist between files, not between a product and files. |
| Record manufacturing instructions | No |
| Manage product revisions | No. File versions are the only revision system. |
| Associate materials and components | No |
| Link a manufacturing product to a shop product | No |

## 7. Existing business systems to reuse

| System | Status | Reuse |
|---|---|---|
| Customer accounts | Register, login, password reset. Zero customer users. `/register` is staff-gated. | Use `users` when a branding customer needs a login. Do not make a second account table. |
| Online store | Public page is the work-in-progress site. Catalog API returns 401 anonymously. | Keep the staff gate until a public launch is chosen. |
| Product catalog | 17 products, 3 categories, 15 variants, options, and add-ons. | Link manufacturing products to these rows later. Do not copy the catalog. |
| Shopping cart | Implemented and staff-gated. Two carts exist. | Leave it. Manufacturing orders should not invent a second cart. |
| Checkout | An order can be submitted. The cart page says a payment gateway is next. | Reuse `orders` and `order_lines`. |
| Payments | Not implemented. | Do not build this inside manufacturing. |
| Order management | Admin can update an order. Production has 0 orders. | Reuse the admin order screen. |
| Shipping | Pickup in Wasilla or a flat shipping quote. No carrier. | Reuse the quote. Carrier integration is later. |
| 3D suit configurator | Staff-gated, with admin garment settings. `garment_3d_assets` has 0 rows. | Finish garment assets here. Do not rebuild the viewer inside manufacturing. |
| Embroidery configurator | Quote builder, art upload, stitch estimate, saved jobs. 1 job in production. Uncommitted page edits. | Keep the customer quote tool. Manufacturing should reference the job, not replace it. |
| Screen-printing configurator | Same shape. 2 jobs in production. Uncommitted page edits. | Same as embroidery. |
| Dye-sublimation configurator | Jobs, art, quote, and print pack. 2 jobs in production. | Same as embroidery. |
| Inventory | Shop counts on variants, choices, and add-ons, edited in admin. | Shop inventory stays there. Manufacturing inventory does not exist yet. |
| Quotes and invoicing | Decoration estimate and the three quote builders. No invoice. | Quotes stay in the existing jobs. Invoicing is a later phase. |

Shop admin also has a print-pack action and a link to the health page. There is no barcode, QR, or invoice code anywhere in the application.

## 8. Master development roadmap

| Phase | Status |
|---|---|
| 1. Infrastructure, Dropbox, and backups | Partially implemented. Deployed. See the gaps below. |
| 2. Branding customer management | Not implemented. Template only. |
| 3. Manufacturing product management and variants | Not implemented. Template only. Shop catalog is separate and deployed. |
| 4. Pattern and digital file management | Partially implemented. File library and categories exist. Patterns, CLO3D library, and folder browsing do not. |
| 5. Material and thread libraries | Not implemented. |
| 6. Inventory and purchasing | Not implemented. Shop stock counts exist and should stay the shop source. |
| 7. Customer management, quotes, and invoicing | Partially implemented. Accounts and quote jobs exist. Invoicing does not. |
| 8. Equipment and manufacturing instructions | Not implemented. Role seeds exist with no screens. |
| 9. Bills of materials and costing | Not implemented. The product template marks costing as restricted, and no cost data exists. |
| 10. Complete the 3D configurator | Partially implemented. Viewer and admin settings are deployed. No 3D assets are stored. |
| 11. Complete the online store | Partially implemented. Catalog, cart, and order submit work for staff. Payment and public launch do not. |
| 12. Production management and quality control | Not implemented. Quote jobs and a print pack exist. |
| 13. Shipping and fulfillment | Partially implemented. Pickup and a flat quote are stored on carts and orders. |
| 14. Business reporting | Not implemented. |
| 15. Barcode, QR, and mobile | Not implemented. |

Phase 1 gaps that are still open:

- The website and manufacturing backups have not run on the schedule yet. The first night they are due is 30 November 2026 at 02:30 and 03:00.
- Integrity verification has not passed, so the settings page will keep saying the last successful backup is Never until 03:20 finds all three archives.
- The scheduled archive uses `/HAK-…/` folders. The earlier verified archive uses `/Database`, `/Website`, `/Configuration`, `/Manufacturing Archive`, and `/Backup Logs`.
- New manufacturing uploads target `/Apps/Hoodoo/inbox`, while the master tree has `10 - Incoming Files`.
- Folder templates cannot be applied from the API.
- The manufacturing screen cannot browse Dropbox folders.
- No production file has been uploaded, linked, downloaded, or synchronized.
- The recovery key's offline copy is unconfirmed.
- The manufacturing code is not committed.

## 9. Tests, deployment, and the next phase

Automated tests were run against a disposable Postgres on port 5437. Production was not migrated or restarted. Result: 11 passed, 2 failed, about 13 seconds.

Passed coverage includes admin-only health, hidden manufacturing for customers and ungranted staff, shop catalog and order behavior, local upload and download, file type and size limits, approved-record protection, owner role grant, Dropbox path and retention rules, mocked link and sync, approved revision preservation, and backup encrypt, restore, and lock.

The two failures are shared test state, not production failures:

- The upload test expected the first copy of its sample PNG to be new. An earlier test had already stored that same file through the mocked Dropbox link, so duplicate detection correctly returned true.
- The migration test expected an anonymous health response of 401. The shared test client already held a staff session, so the health rule correctly returned 403.

Production deployment of the manufacturing schema is done. `hoodoo_api` and `hoodoo_db` were left running. Alembic remained `d8a4c1e09f32` after the tests. The disposable test database was removed.

### Recommended next phase

Phase 2, branding customer management. Do not start it until the owner decisions below are made. Do not reorganize any existing Dropbox folder as part of that work.

Implementation tasks for that phase:

1. Add a branding customer record: display name, short code, notes, and an optional link to an existing `users` row.
2. Add a staff screen to create and open a customer. Do not add a second login system.
3. On creation, apply only the stored `branding_customer` template under `/Apps/Hoodoo/01 - Branding/{customer code}` using create-if-missing. Never delete or rename an existing folder.
4. Add a folder browser limited to that customer's tree, reusing `GET /api/mfg/dropbox/folders`.
5. Link files that already sit in that tree into the file library. Unlink must not delete the Dropbox file.
6. Send a customer upload to that customer's incoming directory, not to a new `/inbox` path, once the owner chooses the incoming-folder name.
7. Leave embroidery, screen, dye-sub, and CLO quote editors where they are. A later task can point a customer at an existing job.
8. Cover create, second create, folder apply, and outside-root rejection with tests on the disposable database.

### Decisions required from the owner

1. Confirm that a copy of the backup recovery key is stored somewhere other than this server.
2. Choose the incoming upload folder: keep `/Apps/Hoodoo/inbox`, or use `10 - Incoming Files`.
3. Choose the scheduled backup layout: keep one `HAK-…` folder per night, or write into `Database`, `Website`, `Configuration`, `Manufacturing Archive`, and `Backup Logs`.
4. Choose when the uncommitted manufacturing code should be committed. Until then, the live system is only the working tree on this server.
5. Confirm that new branding customers start as empty trees under `01 - Branding`, and that existing Dropbox customer folders elsewhere stay untouched until one is explicitly selected.
6. Confirm that manufacturing products will be new records, linked later to the 17 shop products, rather than a rename of those shop products.
7. Confirm that the public shop stays staff-gated while branding work proceeds.
