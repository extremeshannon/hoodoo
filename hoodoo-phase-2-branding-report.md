# Hoodoo Phase 2 branding report

29 November 2026, America/Anchorage. The owner then approved deployment. `hoodoo_api` was recreated and migration `e4b7a2c19d50` was applied. `hoodoo_db` was not recreated.

## Phase 1 closeout

The manufacturing foundation was already deployed at Alembic `d8a4c1e09f32`. This closeout finished the gaps that were still open in that deployment.

- Unassigned uploads now use `/Apps/Hoodoo/10 - Incoming Files`.
- Backups write into `/Database`, `/Website`, `/Configuration`, `/Manufacturing Archive`, and one manifest in `/Backup Logs`, all named with the same `HAK` generation.
- The recovery manifest is overwritten in place so a generation keeps one manifest file.
- Replacing a Dropbox root no longer drops the root when the same path is saved again.
- Shared test data no longer makes the upload or health tests fail. Assertions were not removed.

## Git commit and remote verification

| Item | Result |
|---|---|
| Branch | `cursor/staff-only-shop-and-configurator` |
| Remote | `https://github.com/extremeshannon/hoodoo.git` |
| Foundation | `93a86dd`, already pushed |
| Closeout and branding | `c46289aa5e1b4a97344cac6fdf49c507f62d7a6b` (`c46289a`). Pushed to `origin/cursor/staff-only-shop-and-configurator`. Remote matches that hash. |
| Left uncommitted | Embroidery and screen-print page edits, and the 3D sizing archives |
| Secrets in the commit | None. `ops/manufacturing-configuration.md` names the secret files and does not contain their values. |

A clean checkout of the pushed closeout commit is checked after the push and the result is added below.

## Backup and restore verification

Generation `HAK-20261129T231734`.

| Check | Result |
|---|---|
| PostgreSQL backup | Succeeded. 1,891,999 bytes. `/Database/HAK-20261129T231734-database.hbak` |
| Website source | Succeeded. 201,027,595 bytes. `/Website/HAK-20261129T231734-website.hbak` |
| Deployment configuration | Succeeded. 61,483 bytes. Secret file names are skipped. `/Configuration/HAK-20261129T231734-configuration.hbak` |
| Manufacturing archive | Succeeded. 10,283 bytes. `/Manufacturing Archive/HAK-20261129T231734-manufacturing.hbak` |
| Encryption | AES-256-GCM. Header `HOODOOBAK1`. |
| SHA-256 | The decrypted database archive matched the stored digest. |
| Dropbox upload | All four archives and the manifest are in the backup app folder. |
| Common manifest | `/Backup Logs/HAK-20261129T231734-manifest.json` lists the four archives, their paths, and their digests. |
| Isolated restore | `pg_restore` into a disposable Postgres succeeded with no errors. |
| Restored revision | `d8a4c1e09f32` |
| Restored contents | 1 user, 11 permissions, both Dropbox connections with tokens present, root `/Apps/Hoodoo`, templates `branding_customer`, `master`, and `product`, 105 template directories, `mfg_files` present |
| Branding tables | Absent in that restore. The archive was taken before the branding migration. |
| Schedulers during restore | Not started. The disposable database and the plaintext dump were deleted. |
| Dashboard | Integrity is passed. The Configuration archive is reported as succeeded and verified. |

After deployment, generation `HAK-20261129T233729` was uploaded and verified: database 1,914,372 bytes, website 201,037,835 bytes, configuration 61,483 bytes, and manufacturing archive 10,283 bytes. That generation is the backup of the current schema. Earlier generations were not deleted.

## Offline recovery key

| Item | Status |
|---|---|
| Key on the server | Present, 32 bytes, mode 600, path `/home/ubuntu/hoodoo-secrets/backup.key` |
| Fingerprint | `1b2154d6bc1182a6` (first 16 hex characters of SHA-256) |
| Offline USB copy | Not confirmed |
| Password-manager copy | Not confirmed |

The owner confirms the copies by running this on the server, in their own terminal:

```sh
ops/export-backup-recovery-key.sh
```

The script prints the key and the fingerprint. Copy the key onto the encrypted USB drive and into the password manager, compare the fingerprint with `1b2154d6bc1182a6`, then run `clear`. Do not send the key in chat, email, Dropbox, or git. This report does not contain the key.

## Database migrations

| Revision | Where it is |
|---|---|
| `d8a4c1e09f32` | Applied on production. This is what the verified backup contains. |
| `e4b7a2c19d50` | Applied to production when `hoodoo_api` was recreated. Revises `d8a4c1e09f32`. |

`e4b7a2c19d50` creates `mfg_branding_customers`, `mfg_branding_contacts`, `mfg_branding_addresses`, `mfg_branding_audit`, `mfg_branding_files`, `mfg_branding_designs`, `mfg_branding_design_files`, and `mfg_branding_associations`. Foreign keys point at customers, users, and manufacturing files. Customer codes are unique. A website user can be linked to only one branding customer. The migration adds permission `mfg.branding` and grants it to `mfg_admin` and `mfg_librarian`. Downgrade removes that permission and drops only those branding tables.

## New API endpoints

All of these are under `/api/mfg/branding` and require `mfg.branding`. The recreated API serves them. An anonymous request returns 401. An administrator request returns the 41-directory template and an empty customer list.

| Method | Path | Purpose |
|---|---|---|
| GET | `/template` | Preview the branding folder template |
| GET | `/suggest` | Suggest a file category from a Dropbox path |
| GET | `/customers` | Search and filter customers |
| POST | `/customers` | Create a customer, with or without a website user |
| GET | `/customers/{id}` | Profile, contacts, files, designs, associations, audit |
| PATCH | `/customers/{id}` | Edit customer information |
| POST | `/customers/{id}/archive` | Archive. No hard delete. |
| POST | `/customers/{id}/folders` | Create, link, or leave the folder for later |
| POST | `/customers/{id}/sync` | Synchronize that customer's folder |
| GET | `/customers/{id}/files` | Search that customer's files |
| POST | `/customers/{id}/files` | Upload into a folder under the customer |
| POST | `/customers/{id}/files/link` | Link a file that is already in the customer folder |
| POST | `/customers/{id}/designs` | Create an embroidery design draft |
| POST | `/customers/{id}/designs/{id}/files` | Attach an existing file to a design |
| GET | `/manufacturing/branding.js` | Staff branding screen |

Responses include Dropbox ids and paths for staff. They do not include refresh tokens, recovery keys, or shared links.

## Branding interface

Branding is added to the staff manufacturing navigation. The screen has a searchable customer list, status filters, a new-customer form, a profile, edit, and archive. The profile tabs are Overview, Artwork, Embroidery, Screen Printing, Dye Sublimation, CLO3D, Laser & Embossing, Products, Approvals, Orders, Files, Contacts, and Notes.

File tabs upload and list through the existing file library. Products, approvals, orders, invoicing, inventory, and production orders are labeled as planned. Embroidery drafts save the fields that are known and leave thread colors and stitch counts blank. The screen is served. Signed-out visitors are sent to the login page. A staff session receives the manufacturing page and `branding.js`.

## Dropbox folder automation

Creating a customer can create `/Apps/Hoodoo/01 - Branding/{code}`, link an existing folder under `/Apps/Hoodoo`, or skip the folder. The stored `branding_customer` template supplies the standard directories and their nested children, including required and optional directories. Applying the template twice creates nothing the second time. If a later directory fails, the parent id is kept and the next attempt continues. An existing customer folder is not moved. Paths outside the manufacturing root are rejected.

The disposable production exercise used `/Apps/Hoodoo/_phase1-closeout` and one file in `10 - Incoming Files`. Both were deleted, and the manufacturing file rows created for them were deleted. No owner files were changed.

| Check | Result |
|---|---|
| Folder creation | The folder and a child directory were created. Dropbox returned a folder id. |
| Folder browsing | The child directory was listed. |
| File upload | A PNG was stored in the test folder. |
| File download | The downloaded bytes matched the upload. |
| Linking an existing file | One file uploaded directly to Dropbox was linked. |
| Synchronization | The scoped sync succeeded. |
| Modification | A new draft version was stored. The previous version was archived. |
| Rename | The stored path changed to the new name. |
| Move | The stored path changed to the child directory. |
| Missing file | After deletion, the record was marked missing. |
| Revision preservation | The previous revision still downloaded before the file was removed. |
| Permission | The owner can manage files. View alone cannot. Admin does not imply backup. The owner also holds backup as a separate grant. |
| Outside the root | `/Personal`, `/Apps/Other`, and `/Apps/HoodooOther` were rejected, and the client refused to create `/OutsideHoodoo`. |

## Automated and integration test results

| Suite | Result |
|---|---|
| `python -m pytest -q tests` on disposable Postgres port 5437 | 14 passed, 2 warnings, 16.37 seconds |
| Warnings | Starlette anyio deprecation, passlib crypt deprecation |
| What the suite covers | Health access, manufacturing permissions, shop catalog and order behavior, upload and download, file limits, approved-record protection, Dropbox path rules, mocked link and sync, branding customers, folder apply, partial folder recovery, file category suggestion, design drafts, archive, and cross-customer file isolation |
| Live Dropbox | The disposable exercise above. Production file count returned to 0. |
| Isolated restore | Passed. See the backup section. |
| Production migration | Not run |
| Storefront | The existing shop tests passed in the same suite. The public site was not redeployed. |

The two earlier shared-state failures are fixed. The upload test uses its own sample bytes, each test clears the client session, and a Dropbox test resets the storage provider so an earlier test cannot change the result.

## Remaining issues

- The offline recovery-key copies are not confirmed.
- Branding is live. There are 0 customers. Create the first customer from the Branding screen after reading the folder preview.
- The backup panel reports integrity passed, the last successful backup, and the Configuration archive.
- Product-specific upload folders are Phase 3. Customer folders are implemented.
- The hourly manufacturing sync timer is written and not installed.
- Embroidery and screen-print page edits, and the 3D archives, are still dirty and were not included.

## Deployment procedure

Completed on 29 November 2026 after owner approval. The steps below are what was done.

1. Confirm the server working tree for manufacturing matches the pushed closeout commit, and that the embroidery and 3D files are still uncommitted.
2. Confirm `hoodoo_db` is Alembic `d8a4c1e09f32`.
3. Recreate `hoodoo_api` only. Do not recreate `hoodoo_db`. Startup runs `alembic upgrade head` and applies `e4b7a2c19d50`.
4. Sign in as the administrator and open Manufacturing. Branding should be enabled. Create no real customer until the folder preview has been read.
5. Open Settings and confirm the backup panel shows integrity passed, the last successful backup, and the Configuration archive.
6. Leave the backup timers as they are.

## Rollback procedure

1. If no branding customer has been created, run `alembic downgrade d8a4c1e09f32` against production. That drops the branding tables and the `mfg.branding` permission. It does not drop shop tables or manufacturing files.
2. Check out `93a86dd` for the application code, or revert the closeout commit, then recreate `hoodoo_api`.
3. Do not delete Dropbox folders that belong to a real customer. The disposable test folders are already gone.
4. Do not delete `HAK-20261129T231734` or the earlier archives.
5. If a branding customer was created and must be kept, do not downgrade. Fix forward instead. Downgrade deletes those rows.

## Recommended Phase 3

Manufacturing product management and variants.

- Add a manufacturing product, a product code, and variants for size and colorway.
- Link a product to an existing shop product when one already exists. Do not copy the 17 shop products into a second catalog.
- Apply the stored product template under `/Apps/Hoodoo/02 - Products/{code}` with create-if-missing, and store the Dropbox folder id.
- Send product uploads to that folder. Keep unassigned uploads in `10 - Incoming Files`.
- Reuse the file library for patterns, CLO3D, embroidery, and artwork. Do not add a separate file store.
- Leave invoicing, inventory, costing, and production orders for their own phases.

## Clean checkout

A detached worktree of `c46289a` contains the API, the Alembic chain from the initial schema through `d8a4c1e09f32` and `e4b7a2c19d50`, the branding tests, `docker/Dockerfile.api`, `docker-compose.yml`, and the ops scripts. `python -m compileall` of `app` and `alembic` succeeded. The checkout does not contain `manufacturing.env`, `backup.key`, `mfg-token.key`, or the refresh-token files. Rebuilding the image uses `docker/Dockerfile.api` and the secret files in `ops/manufacturing-configuration.md`, which stay on the server.
