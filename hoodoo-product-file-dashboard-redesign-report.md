# Product dashboard and file stage management

Isolated implementation on `cursor/phase-17`. Not deployed. The production API, `hoodoo_db`, retail prices, inventory, storefront, payments, carrier billing, and outbound email were not changed.

## Existing implementation reused

- Product header card: photograph, code, name, working revision, approved revision, category, and lifecycle badge.
- Left navigation. The old row of product-area buttons stays removed.
- Product records, revisions, checklist progress, and Dropbox product folders.
- File categories and the product folder template as the subject list.
- `MfgProductFile` and `MfgVariantFile` associations, so one stored file can be linked to more than one product.
- Existing upload, link, version, and duplicate-path behavior. A same-name upload is refused. A new version is stored under a new name beside the current Dropbox file.
- Approved revision pins (`MfgRevisionFile`) are not rewritten when a stage changes.
- The linked LightBurn role and `05 - Cutting/Cut Files` folder. Nothing in this change moves, renames, or overwrites `Cuffs-Adult-18.lbrn2`.

## What was already in the database

No existing column means Production, In work, or Archive.

These stay independent and were not reused as the new stage:

- Product `status` (`active`, `inactive`, `archived`)
- `manufacturing_status`
- `lifecycle_stage` (concept through discontinued)
- Revision `status` (draft, in review, approved, superseded, archived)

## Database changes

Migration `b1d4e8a73c02` revises `a9c3e1b64d20`. It adds a nullable `organization_stage` to:

- `mfg_products`
- `mfg_product_files`
- `mfg_variant_files`

Allowed values are `production`, `in_work`, and `archive`. Null means not assigned. Existing rows are not backfilled.

Stage history uses the existing `mfg_product_audit` table. A product change is `organization_stage`. A file change is `file_organization_stage`. Each row stores the previous stage, the new stage, the user, the timestamp, and optional notes.

## Assignment preview

Do not treat this as an assignment. On the live database, after this migration is applied, all current manufacturing products and the Ultimate Paw Covers LightBurn association stay unassigned. They show under **Not assigned** / **No stage yet**. They are not placed in Production, and the draft revision is not approved.

The owner sets a stage from the catalog row or the product stage control. Archiving a product sets `organization_stage` only. The product row is not deleted, and shop price, stock, and publishing are not changed.

## API changes

- `GET /api/mfg/products/dashboard?organization=production|in_work|archive|unassigned`
  Returns `stage_counts` and, except on the unassigned filter, `unassigned_products`.
- `PATCH /api/mfg/products/{id}/organization-stage`
- `GET /api/mfg/products/{id}/file-dashboard?stage=production|in_work|archive`
- `PATCH /api/mfg/products/{id}/file-links/{link_id}/stage`
- `POST /api/mfg/products/{id}/file-links/stages` for bulk moves
- `PATCH /api/mfg/products/{id}/file-links/{link_id}/description`
- `DELETE /api/mfg/products/{id}/file-links/{link_id}` removes the association and leaves the stored file
- `POST /api/mfg/products/{id}/files` accepts `organization_stage` and defaults to `in_work`
- `POST /api/mfg/products/{id}/file-links/{link_id}/versions` adds a new draft version without replacing an approved pin

File stage is stored on the association. Moving a shared file for one product does not change its stage on another product.

Archiving an association that is still pinned by an approved revision returns a warning and does not change that release.

## Frontend changes

- Products catalog: Production, In work, and Archive tabs with counts. Production is the default hash `#products/production`. Search, lifecycle, and sort stay.
- Each row shows name, code, category, organizational stage, lifecycle, progress, working revision, approved revision, file count, an overview link, and a stage control.
- Product overview keeps the header, then a separate product-stage control, then file stage tabs. Those tabs only filter files.
- Subjects come from the product folder template. A heading opens `#products/{id}/subject/{role}/{stage}`.
- Subject pages use the same header, an Add files action, the three file tabs, and per-file actions.
- Empty subjects stay on one line. Hide empty categories is optional.
- Product summary metrics sit below the file list and omit values that are not configured.
- Supported previews (image, PDF, SVG) open from an authorized download. LightBurn, CLO3D, and native embroidery files are downloaded rather than rendered.
- Open in Dropbox uses the Dropbox home URL for the stored path. No public share link is created.

## Dropbox behavior

Stage changes are database changes only. Dropbox file ids, paths, and bytes stay where they are. New uploads go to the existing subject folder. A name that is already in that folder is rejected. A new version is uploaded as `name (vN).ext` so the previous file id remains.

No folder reorganization is included. A later physical stage-folder move would be a separate migration.

## Tests

Disposable database `hoodoo_phase_testdb` on `127.0.0.1:5437`. Production `hoodoo_db` was not used.

`tests/test_mfg_file_stages.py`: 2 passed.

- A new product starts with no organizational stage.
- Setting In work, Archive, and Production does not delete the product, does not change lifecycle, and leaves the revision draft.
- The audit row records the previous stage and the user.
- A shared file can be In work on one product and unassigned on another.
- Bulk archive reports the change.
- Removing the association leaves the stored file.

Playwright (Chromium) against an isolated app on `127.0.0.1:8017`, pointed at the disposable database:

- Default Production catalog tab
- Product overview and product stage control
- In work and Archive file tabs
- Cut files subject page
- File action menu
- Upload form, defaulting to In work and showing the destination folder
- Mobile catalog width

Screenshots are in `docs/product-file-dashboard/`. They show disposable test products, not the live catalog. One test product was explicitly set to Production by the automated test. The LightBurn row in those shots has no stored version, so the page correctly marks it missing. The live `Cuffs-Adult-18.lbrn2` association is a real linked file and will not be given a stage by this migration.

## Remaining limitations

- Live products stay unassigned until the owner chooses a stage. The Production tab will be empty of those products until then.
- The live LightBurn file stays unassigned. It appears under "No stage yet" until the owner moves it.
- File details are a status note on the page, not a separate detail route.
- Variant association management is the existing variant file link. The row shows when a file is variant-specific.
- Open in Dropbox depends on the viewer already being signed into Dropbox. It does not create a share.
- Browser preview is limited to images, PDF, and SVG.

## Deployment

Do not deploy until the screenshots have been reviewed and deployment is authorized.

When authorized:

1. Merge `cursor/phase-17` into the production worktree `cursor/staff-only-shop-and-configurator`.
2. Push both branches.
3. Recreate only the API container so the new Python and Alembic revision load. Do not recreate `hoodoo_db`.
4. Confirm Alembic is at `b1d4e8a73c02` and that existing `organization_stage` values are still null.
5. Leave the storefront, live payments, carrier billing, and outbound email disabled.

## Rollback

Before deployment, rollback is discarding this branch. Nothing has been applied to production.

After deployment, roll back by checking out the previous API revision and running Alembic down from `b1d4e8a73c02` to `a9c3e1b64d20`. That drops the three nullable columns. Do not drop the database. Product, file, price, and inventory rows are untouched by the downgrade.
