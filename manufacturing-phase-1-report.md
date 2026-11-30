# Manufacturing Phase 1 Report

Phase 1 is implemented in the repository and was tested on a disposable database. It has not been migrated or deployed to the live shop. Do not restart `hoodoo_api` until that deployment is explicitly approved. A restart would apply the new migration because the API container bind-mounts `backend/alembic` and runs `alembic upgrade head` on startup.

## 1. Preflight verification

The workspace is the running production deploy. Host nginx for `www.hoodooak.com` proxies to `127.0.0.1:8004` (`hoodoo_api`). PostgreSQL is `hoodoo_db`, published only on `127.0.0.1:5435`. The API restart policy is `no`. The process running now started on 2026-09-21 and was not restarted.

| Check | Result |
| --- | --- |
| Git branch | `cursor/staff-only-shop-and-configurator` at `0c69a92` |
| Existing uncommitted work | Preserved. Embroidery and screen-print edits, 3D sizing archives, and the discovery and architecture reports were left untouched. |
| Alembic head before this work | `f9b8ce54fd23` on the live database. It is still `f9b8ce54fd23`. |
| Live schema vs ORM | Cart and order fulfillment columns exist in PostgreSQL and were missing from the ORM. Confirmed and corrected in the model only. |
| Backups | No Hoodoo `pg_dump`, cron job, or restore procedure was found. Existing backups cannot be treated as operational. |
| Disk | 77 GB volume, about 26 GB free. |
| Private storage | `/home/ubuntu/hoodoo-mfg-store` exists, owned by `ubuntu`, outside the git tree. It is not mounted into the running API container. |
| Owner account | One user: `admin@hoodooak.com`, username `admin`, role `admin`, active, id `a13dcb09-2313-4d38-b8dc-3285a48957a5`. No credential is recorded here. |
| Deploy and restart | Recreating or restarting `hoodoo_api` loads bind-mounted code, runs migrations, then seeds and bootstraps. That was not done. |

After this work, live checks still return HTTP 200 for `/api/health` and `/`. `/suit.html` and `/dyesub.html` still redirect to sign-in, which is the existing staff gate. `/api/mfg/me` and `/manufacturing` on port 8004 return 404 because the running process has not loaded the new routes.

### Fulfillment-column correction

`carts.fulfillment`, `orders.fulfillment`, `orders.shipping_amount`, and `orders.total` already exist from migration `d9e5b3c4a1f6`. `Cart` and `Order` now map those columns. Checkout, pricing, and order creation code were not changed. The mapping is loaded only when the API process restarts, so production behavior is unchanged.

## 2. Architecture changes

The approved architecture is unchanged in direction. This phase adds the foundation that later product revisions will pin to.

- Manufacturing data lives in `mfg_` tables. Shop products, carts, orders, decoration jobs, and parachute rigging are separate.
- The manufacturing product master is not created yet. Retail links stay optional when it is added. Subassemblies will be manufacturing products and will not require a retail listing.
- Pattern geometry will be stored in millimetres. `mfg_units` seeds metric and imperial units with a factor to the millimetre, gram, or each. Display conversion is later.
- File bytes are content-addressed on disk. PostgreSQL stores the key, checksum, original filename, and relationships.
- Viewing and downloading are different permissions. Shop `admin` does not grant manufacturing rights. `mfg.admin` does.
- The first manufacturing administrator is the existing owner named by `MFG_OWNER_EMAIL`. The grant runs at startup and does nothing until that user exists, is an active staff or admin account, and the `mfg_admin` role is present.
- Draft file versions may be incomplete. Approving a version requires stored content. Production approval of a product is a later phase.
- Dye-sublimation bleed and output format stay where they are in the shop packer. A future `mfg_dyesub_specs` record will hold the manufacturing values. `production/cut-files` and `production/color-files` were not removed.
- An approved file version and its associations cannot be rewritten through a library edit or a delete. Details are in section 4.

### Future variant shape

These tables are not in this migration. A later revision should add them so a size or colorway overrides one part of a shared revision instead of copying the instruction set:

- `mfg_variant_piece_overrides`
- `mfg_variant_bom_overrides`
- `mfg_variant_color_overrides`
- `mfg_variant_thread_overrides`
- `mfg_variant_placement_overrides`
- `mfg_variant_operation_overrides`
- `mfg_variant_preset_overrides`

### Thread and material catalogs

Not migrated in this phase. The intended split is a catalog row with no quantity, plus later physical lots (spools, cones, rolls) that point at the catalog row. Supplier CSV import and export is the working pattern. Thread and material CSV should use the same approach.

Proposed thread columns: `manufacturer`, `product_line`, `color_number` (text, so leading zeros survive), `color_name`, `swatch_hex`, `composition`, `size`, `size_system`, `manufacturer_part_number`, `supplier_code`, `substitute_part_numbers`.

Proposed material columns: `code`, `name`, `category`, `composition`, `supplier_code`, `manufacturer_part_number`, `unit_code`, `notes`.

## 3. Files created or modified

Created:

- `backend/alembic/versions/b7c1a9e04d21_mfg_foundation.py`
- `backend/app/mfg/__init__.py`
- `backend/app/mfg/models.py`
- `backend/app/mfg/storage.py`
- `backend/app/mfg/deps.py`
- `backend/app/mfg/bootstrap.py`
- `backend/app/routers/mfg.py`
- `backend/app/templates/mfg/index.html`
- `backend/app/templates/mfg/app.js`
- `backend/tests/conftest.py`
- `backend/tests/test_mfg_phase1.py`
- `manufacturing-phase-1-report.md`

Modified for manufacturing:

- `backend/app/models.py` — fulfillment column mapping only
- `backend/app/config.py` — `MFG_STORAGE_ROOT`, `MFG_OWNER_EMAIL`, upload ceiling
- `backend/app/main.py` — router, no-cache header, owner bootstrap call
- `backend/app/staff_pages.py` — `/manufacturing` requires a staff session
- `backend/alembic/env.py` — imports manufacturing models
- `js/auth-nav.js` — Manufacturing link only after `/api/mfg/me` succeeds
- `docker-compose.yml` — storage root, owner email, and host directory mount (not applied to the running container)
- `.env.example` — commented manufacturing settings
- `.gitignore` — `/mfg-storage/`

`js/auth-nav.js` is bind-mounted, so the live shop already requests `/api/mfg/me` for signed-in staff. A 404 is ignored and no Manufacturing link is shown.

## 4. Database migrations

Revision `b7c1a9e04d21` revises `f9b8ce54fd23`. It creates only `mfg_` tables, seeds reference data, and adds guard triggers. Shop tables are not altered. Downgrade drops the triggers, functions, and `mfg_` tables and leaves shop tables in place. The round trip was executed on the disposable database.

Tables: `mfg_permissions`, `mfg_roles`, `mfg_role_permissions`, `mfg_user_roles`, `mfg_units`, `mfg_storage_locations`, `mfg_suppliers`, `mfg_file_categories`, `mfg_files`, `mfg_file_versions`, `mfg_tags`, `mfg_file_tag_links`, `mfg_file_relations`, `mfg_file_associations`.

### How file relationships stay valid

`mfg_file_relations` uses real foreign keys to file versions and forbids a cycle of one step. `ON DELETE RESTRICT` keeps a version that is still referenced.

`mfg_file_associations` is polymorphic. `subject_type` in this phase is only `supplier` or `storage_location`. A database-wide foreign key cannot point at both tables, so `mfg_guard_file_association` is the constraint:

- Unknown subject types are rejected.
- The supplier or storage location row must exist. A missing id raises `foreign_key_violation`.
- Associations cannot be updated in place.
- An association of an approved or superseded version cannot be deleted.

`mfg_guard_library_delete` rejects deleting a supplier or storage location that still has associations. Deleting or replacing a library row therefore cannot detach an approved file version.

`mfg_guard_file_version` makes storage key, checksum, size, filename, and mime type immutable. Approved and superseded versions cannot be edited except for the allowed status steps: approved may become superseded when a newer version is approved, and superseded may become archived. Draft versions can be deleted. The blob is removed only when no remaining version uses that storage key. Replacing a library file creates a new version; it does not overwrite an approved blob.

When product revisions are added, the same association trigger must learn the new subject types in that migration. Until then, the API also rejects any subject type other than supplier or storage location.

Guard failures use PostgreSQL `check_violation` or `foreign_key_violation`, which the API returns as HTTP 409. The same handler also accepts a raw `RAISE` so a trigger written without an error code still does not become a 500.

## 5. API endpoints

All JSON routes are under `/api/mfg`. Missing permission, including a customer or a staff user with no manufacturing grant, returns 404.

| Method | Path | Permission |
| --- | --- | --- |
| GET | `/api/mfg/me` | `mfg.view` |
| GET | `/api/mfg/summary` | `mfg.view` |
| GET | `/api/mfg/units` | `mfg.view` |
| GET | `/api/mfg/file-categories` | `mfg.view` |
| PATCH | `/api/mfg/file-categories/{id}` | `mfg.admin` |
| GET | `/api/mfg/files` | `mfg.view` |
| POST | `/api/mfg/files` | `mfg.files` |
| GET | `/api/mfg/files/{id}` | `mfg.view` |
| PATCH | `/api/mfg/files/{id}` | `mfg.edit` |
| POST | `/api/mfg/files/categorize` | `mfg.files` |
| POST | `/api/mfg/files/{id}/versions` | `mfg.files` |
| POST | `/api/mfg/file-versions/{id}/status` | `mfg.edit` or `mfg.approve` |
| DELETE | `/api/mfg/file-versions/{id}` | `mfg.files`, draft only |
| GET | `/api/mfg/file-versions/{id}/content` | `mfg.download` |
| POST, DELETE | `/api/mfg/file-relations` | `mfg.files` |
| POST, DELETE | `/api/mfg/file-associations` | `mfg.files` |
| GET | `/api/mfg/files/{id}/where-used` | `mfg.view` |
| GET, POST, PATCH, DELETE | `/api/mfg/suppliers` | view, edit, or admin as appropriate |
| GET | `/api/mfg/suppliers/export.csv` | `mfg.view` |
| POST | `/api/mfg/suppliers/import.csv` | `mfg.admin` |
| GET | `/api/mfg/suppliers/{id}/where-used` | `mfg.view` |
| GET, POST, DELETE | `/api/mfg/locations` | view or edit |
| GET | `/api/mfg/locations/{id}/where-used` | `mfg.view` |
| GET | `/manufacturing` | staff session |
| GET | `/manufacturing/app.js` | staff session |

Uploading a byte-identical new file returns the existing file with `duplicate: true` and does not create a second master. An explicit new version always creates a version row and may share the storage key. SVG and unrecognized types download as `application/octet-stream` with `Content-Disposition: attachment` and `nosniff`. They are not rendered inline.

## 6. Permission definitions

| Code | Meaning |
| --- | --- |
| `mfg.view` | View manufacturing records |
| `mfg.download` | Download manufacturing files |
| `mfg.edit` | Edit manufacturing records |
| `mfg.files` | Upload and manage files |
| `mfg.approve` | Approve revisions |
| `mfg.inventory` | Manage inventory |
| `mfg.costs` | View manufacturing costs |
| `mfg.equipment` | Manage equipment |
| `mfg.production` | Manage production |
| `mfg.admin` | All of the above |

Seeded roles: `mfg_viewer`, `mfg_reader` (view and download), `mfg_editor`, `mfg_librarian`, `mfg_approver`, `mfg_inventory`, `mfg_costing`, `mfg_equipment`, `mfg_production`, and `mfg_admin`.

No existing shop administrator receives these roles automatically. On an approved restart, `MFG_OWNER_EMAIL=admin@hoodooak.com` grants `mfg_admin` to that one account if it is still an active admin.

## 7. Storage configuration

`MFG_STORAGE_ROOT` is empty until configured. Compose, once recreated, sets it to `/var/lib/hoodoo/mfg` and mounts the host directory `/home/ubuntu/hoodoo-mfg-store`.

Uploads stream to `incoming/`, are hashed with SHA-256, sniffed, then moved into place with `os.replace`. The storage key matches `^[a-f0-9]{2}/[a-f0-9]{64}$`. Original filenames are kept as metadata after the path is stripped. A failed upload deletes its temp file and does not leave a database row. A database failure after a new blob deletes that blob only when this request created it.

Category ceilings are seeded from 32 MB for photographs through 512 MB for CLO3D and 3D models and 2 GB for video. The application ceiling is 2 GB. The live nginx limit for `www.hoodooak.com` is 50 MB, which will reject larger uploads before they reach the API. That nginx setting was not changed.

Executable content (MZ, ELF, or a shebang) is rejected. Proprietary formats that cannot be sniffed are stored as non-executable attachments when the extension is allowed for the category. Path traversal in the storage key or the original filename cannot escape the root.

## 8. Frontend functionality

`/manufacturing` uses the existing Hoodoo header, type, and dark palette. The Manufacturing nav item is added only for a signed-in user whose `/api/mfg/me` returns permissions.

Enabled sections: Dashboard, Files, Suppliers, Storage locations.

Disabled, with the title "Not in this phase": Products, Patterns, Materials, Thread, Designs, Equipment, Instructions, BOM, Production.

The dashboard counts files, unassigned files, suppliers, and locations from the database. An empty library shows zeros. No sample products, suppliers, or files are seeded.

The file library supports drag-and-drop, multiple selection, category, description, tags, search, an unassigned filter, bulk categorization, details, version history, and an authorized download that uses a blob so SVG is not placed in an image tag. Suppliers can be added and exported as CSV. Storage locations can be added. Both lists start empty.

## 9. Test results

Tests ran in a disposable container against PostgreSQL 16 on `127.0.0.1:5437`, database name `hoodoo`, started as `hoodoo_mfg_test`. `DATABASE_URL` was set to that port before the app imported. Production port 5435 was not used. Result: 9 passed.

Covered:

- Customer and staff without a manufacturing grant receive 404 for manufacturing routes and downloads.
- A viewer can list files and cannot download them.
- Staff catalog listing still works.
- Creating an order for `tee-premium`, size M, color black, pickup, still returns a submitted order with fulfillment and a total.
- Cart and order fulfillment columns round-trip.
- Upload, SHA-256 download match, duplicate detection, and a second version.
- Rejected `.exe`, an embroidery file whose bytes are an executable, SVG forced to an attachment, oversized upload, and path traversal in the filename and storage key.
- An interrupted upload leaves no temp file.
- A dangling supplier association and a delete of a referenced supplier return 409. An association on an approved version cannot be removed.
- Owner bootstrap grants only the named account, not a second admin.
- Downgrade to `f9b8ce54fd23` drops `mfg_files` and keeps `products` and `orders`. Upgrade restores `mfg_files`.

The manufacturing page was opened in a browser against a second throwaway API on port 18080, using the same disposable database. Sign-in reached the dashboard. Files, Suppliers, and Storage locations were enabled. The other ten sections were disabled. The file library showed the drop zone, category, tags, search, unassigned filter, and bulk categorize controls. The browser then lost its connection to that local port, so the category list did not finish loading in the page. The same upload and download were completed over HTTP against that server: a PNG stored with tags `browser` and `swatch` downloaded byte-for-byte. That server was removed afterward. The test database container was stopped and left in place as `hoodoo_mfg_test`.

Live shop after the tests: `/api/health` 200, `/` 200, Alembic version still `f9b8ce54fd23`.

## 10. Backup recommendations

Nothing currently backs up this database or the future file store. Take both before the first production migration.

1. Dump the live database with `pg_dump` in custom format from `hoodoo_db`. Record the Alembic version in the dump name.
2. Copy `/home/ubuntu/hoodoo-mfg-store` with the directory structure intact. An empty directory is still worth including so the restore path is rehearsed.
3. Checksum the dump and the storage archive.
4. Copy both off this server. A copy on the same disk is not a backup.
5. Restore drill: load the dump into a new PostgreSQL 16 instance and extract the storage archive into an empty directory. Confirm `alembic_version`, a known shop order, the manufacturing file count, and one SHA-256 against a stored file.
6. Repeat on a schedule that matches how often manufacturing files change. Weekly is a reasonable start until production orders exist. Keep more than one generation.

Do not run this against production as part of Phase 1. The destination and schedule are still open.

## 11. Known issues

- The new migration file is already visible to the running container through the Alembic bind mount. Restarting `hoodoo_api` for any reason applies it to production.
- `js/auth-nav.js` is already live and quietly calls `/api/mfg/me`.
- The fulfillment ORM mapping is on disk and inactive until restart.
- Nginx allows 50 MB. CLO3D, video, and some artwork categories allow more. Those uploads will fail at nginx until that limit is raised during an approved deploy.
- No operational backup exists.
- Thread, material, and the other library CSV importers are specified, not built. Supplier CSV is the implementation to copy.
- Variant override tables and product revisions are not created. The association trigger only knows suppliers and storage locations.
- The browser check confirmed navigation and the file-library layout. The in-page category request did not complete after the browser lost the local server. Upload and download integrity for that page's request shape was confirmed over HTTP and by the automated tests.
- The disposable database container `hoodoo_mfg_test` is stopped, not removed.

## 12. Deployment instructions

Do not deploy until this report is approved.

When it is approved:

1. Take the PostgreSQL dump and storage copy in section 10.
2. Confirm `/home/ubuntu/hoodoo-mfg-store` is still owned by the account that will run the container, and is not inside the git checkout or a public static directory.
3. Recreate the API container so the new environment variables and the storage mount are applied. Startup will upgrade to `b7c1a9e04d21` and grant `mfg_admin` to `admin@hoodooak.com`.
4. Raise `client_max_body_size` on the `www.hoodooak.com` server block before anyone uploads files larger than 50 MB, then reload nginx.
5. Confirm `/api/health`, the home page, a staff catalog request, and a manufacturing sign-in. Confirm the Alembic version is `b7c1a9e04d21` and that a second shop admin does not see Manufacturing until a role is granted.

`docker compose up` was not run. The compose edits do not affect the container that is running now.

## 13. Rollback instructions

If the migration has not been applied, restore the previous copies of the manufacturing files and do not restart the API. The live shop keeps running the process that started in September.

If the migration has been applied and the new manufacturing rows can be discarded:

1. From the backend directory, with `DATABASE_URL` pointed at the shop database, run `alembic downgrade f9b8ce54fd23`.
2. That drops `mfg_` tables and guard functions only.
3. Restart the API from the previous code so it does not upgrade again.
4. Archive `/home/ubuntu/hoodoo-mfg-store` before deleting uploaded bytes.

If approved manufacturing files must be kept, restore the dump and the storage archive from section 10 instead of downgrading over them.

Reverting `models.py` only removes the ORM mapping. The fulfillment columns remain in PostgreSQL. Reverting `js/auth-nav.js` removes the extra request; leaving it in place is harmless while the route is absent.

## 14. Remaining decisions

- Where off-server backups go, how often they run, and who performs the restore drill.
- Whether nginx should be raised to the 512 MB CLO3D and 3D limit, the 2 GB video limit, or a lower operational cap.
- Which people, besides `admin@hoodooak.com`, receive which manufacturing roles.
- Whether `production/cut-files` and `production/color-files` are still used.
- The dye-sublimation bleed and output format to store when product specifications are added.
- Final CSV column names for thread and materials before those importers are built.
- Approval to recreate `hoodoo_api` and apply `b7c1a9e04d21`.

## 15. Recommended Phase 2

Build the manufacturing product master and the shared revision, still without production orders, inventory consumption, costing, or production packets.

1. Products, optional retail links, and reusable subassemblies.
2. Revisions with the draft, review, approved, superseded, and archived lifecycle, pinning file versions.
3. Extend `mfg_guard_file_association` in that same migration so an approved product revision cannot lose a pinned file.
4. Patterns in millimetres, with imperial and metric display.
5. Material and thread catalogs, supplier links, and approved substitutions, without requiring on-hand quantities. CSV import and export following the supplier importer.
6. The variant override tables listed in section 2.
7. Designs, equipment, instructions, and BOM where-used.
8. Keep parachute rigging and the shop checkout path unchanged.
