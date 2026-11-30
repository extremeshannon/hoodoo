# Hoodoo Phase 3 product report

30 November 2026, America/Anchorage. The owner approved a second API restart. `hoodoo_api` was recreated and migration `a1c9e5d83f40` was applied. `hoodoo_db` was not recreated. Production has 17 manufacturing products linked to the 17 shop products, and the default development checklist.

## Implementation summary

Manufacturing products are a separate catalog from the 17 shop products. Creating one does not publish it, change a retail price, change shop inventory, or alter checkout. No production product rows were created. The six starting categories are inserted by the migration and can be edited, reordered, and archived.

A product has its own code, name, category, description, specifications, type, fulfillment, unit, storefront-independent status, and manufacturing status. Variants are optional. Options such as size and colorway are defined on the product rather than hardcoded. A variant inherits the product's files until a file of the same role is attached to that variant. The shared file is not copied.

Approved revisions are immutable. Approving one pins the current shared file versions and keeps a local archive of any Dropbox-backed file. A later edit opens a new draft and leaves the approved snapshot and pins in place. Variant overrides do not change those pins.

## Git commit status

| Item | Result |
|---|---|
| Branch | `cursor/staff-only-shop-and-configurator` |
| Remote | `https://github.com/extremeshannon/hoodoo.git` |
| Deployed production commit | `8625af0` |
| Phase 3 | `ff47be9`, pushed to `origin/cursor/staff-only-shop-and-configurator` |
| Left uncommitted | Embroidery and screen-print page edits, and the 3D sizing archives |
| Production revision | `a1c9e5d83f40` after the second approved restart. 17 linked manufacturing products. |

## Database migrations

| Revision | Where it is |
|---|---|
| `e4b7a2c19d50` | Applied on production. |
| `f6a1c8e34b20` | Applied to production when `hoodoo_api` was recreated. Revises `e4b7a2c19d50`. |

`f6a1c8e34b20` creates categories, products, audit, options, option values, variants, variant option assignments, revisions, product files, variant files, revision file pins, retail product links, retail variant links, branding-customer links, and reserved component slots. It seeds Dog Products, Skydiving Products, Apparel, Bags & Accessories, Custom Manufactured Products, and Research & Development. It adds permission `mfg.products` for `mfg_admin` and `mfg_librarian`. `mfg.admin` implies it. Approval of a revision uses the existing `mfg.approve` permission. Downgrade drops only these tables and that permission. Shop `products` and `product_variants` stay.

## Database relationships

- A category may contain another category. A product requires one category.
- A variant belongs to one product. Its option combination is unique on that product. Its SKU is unique across manufacturing products.
- Product files and variant files point at `mfg_files`. One file can be linked to more than one product or variant. Deleting the file is restricted while a link exists.
- An approved revision pins `mfg_file_versions` rows. Those pins are not updated when a newer file version is uploaded.
- Source and derived files use the existing `mfg_file_relations` table, for example a CLO3D version to a DXF version.
- A retail product can be linked to one manufacturing product. A retail variant can be linked after its retail product is linked.
- A branding customer can be linked to a manufacturing product. Customer artwork stays on the branding customer.
- `mfg_product_component_slots` reserves a later bill of materials. It does not store quantities or costs, and the screen does not use it.

## API endpoints

All of these are under `/api/mfg/products` and require `mfg.products`, except revision approval, which requires `mfg.approve`. The recreated API serves them. An anonymous request returns 401. An administrator request returns the six categories, an empty product list, and a 53-directory template preview. Responses do not include shop prices, inventory counts, Dropbox tokens, or shared links.

| Method | Path | Purpose |
|---|---|---|
| GET | `/summary` | Product, variant, and category counts |
| GET | `/meta` | Allowed types, fulfillment, roles, and planned modules |
| GET | `/units` | Existing units of measure |
| GET | `/template` | Folder preview for a category template |
| GET | `/retail` | Read-only shop product and variant names |
| GET | `/where-used` | Products and variants linked to a file |
| GET, POST | `/categories` | List and create categories |
| PATCH | `/categories/{id}` | Edit, reorder, or archive a category |
| GET, POST | `/` | Search and create products |
| GET, PATCH | `/{id}` | Profile and edit |
| POST | `/{id}/archive` | Archive. No hard delete. |
| POST | `/{id}/options` | Add an option dimension |
| POST | `/{id}/options/{id}/values` | Add a value such as a size or colorway |
| POST | `/{id}/variants` | Create a variant |
| POST | `/{id}/folders` | Create the required template or link an existing folder |
| POST | `/{id}/folders/optional` | Create one optional template directory |
| GET | `/{id}/browse` | List the product folder |
| POST | `/{id}/sync` | Synchronize that folder |
| GET, POST | `/{id}/files` | Search and upload |
| POST | `/{id}/files/link` | Link a file already in the product folder |
| POST | `/{id}/variants/{id}/files` | Variant file override |
| POST | `/{id}/file-relations` | Relate a source version to a derived version |
| POST, PATCH | `/{id}/revisions` | Open or update a draft |
| POST | `/{id}/revisions/{id}/approve` | Approve, pin file versions, and archive remote bytes locally |
| POST | `/{id}/retail` | Link a shop product |
| POST | `/{id}/variants/{id}/retail` | Link a shop variant |
| POST | `/{id}/customers` | Link a branding customer |
| GET | `/manufacturing/products.js` | Staff product screen |

## Product administration

Products is enabled in the manufacturing navigation. Signed-out visitors are sent to the login page. A staff session receives the product screen. The screen has a count summary, search, status filter, category management, a new-product form, and a profile. The new-product form does not create a Dropbox folder.

Profile sections are Overview, Variants, Patterns, CLO3D, Artwork, Embroidery, Screen Printing, Dye Sublimation, Laser & Embossing, Materials, Instructions, Equipment, Bill of Materials, Costing, Inventory, Online Store, Quality Control, Packaging, Revisions, and Files.

File sections upload into the matching template directory through the existing file library. Bill of Materials, Costing, and Inventory are labeled planned and do not submit a cost, quantity, or stock change. Online Store links an existing retail product and states that the shop listing is not changed.

## Variant management

Options and values are created per product. A variant chooses one value from each option it uses. The same combination cannot be saved twice. SKUs cannot be repeated. A product with no variants is valid. Variant files replace the inherited product files for that role only.

## Revision management

A new product starts at draft revision 1. Draft and in-review text can be edited. Approval freezes a snapshot of the product fields and pins the shared file versions that exist at that moment. The local manufacturing archive receives a copy of each pinned Dropbox file. The approved row cannot be edited. Changing the working product opens the next draft. Superseding happens when a newer revision is approved. Variant file changes do not rewrite the pins.

## Dropbox integration

The default path is `/Apps/Hoodoo/02 - Products/{category}/{code} - {name}`. Create makes the category directory if needed, then the product directory, then the required template directories. Optional directories, including `12 - Variants`, wait for a separate request. A second create adds nothing. A failed create keeps the product folder id so the next attempt continues. Link stores the existing folder id and does not create children or move the folder. Paths outside `/Apps/Hoodoo` are rejected. The stored id is the Dropbox folder id. Tests used a mock. No production Dropbox folder was created.

The template still includes Product Specifications, Artwork & Branding, CLO3D, Patterns, Cutting, Embroidery, Screen Printing, Dye Sublimation, Embossing & Engraving, Materials & Components, Manufacturing Instructions, Variants, Equipment & Settings, Quality Control, Packaging, Photography & Marketing, Costing & Pricing, Research & Development, Approved Releases, and Archive, with the existing nested directories. Costing remains marked restricted. Approved Releases remains the protected release directory.

## Retail product integration

The association screen reads the current shop catalog. Linking writes only the crosswalk tables. The test confirmed a linked shop product kept its price, inventory, and slug. Multiple shop listings can point at one manufacturing product. One shop listing is not attached to two manufacturing products. Nothing is imported automatically.

## Branding integration

A manufacturing product can be linked to one or more branding customers. That link does not copy artwork. Customer files and notes remain on the branding customer, and shop customers still cannot open manufacturing routes.

## Automated test results

| Suite | Result |
|---|---|
| `python -m pytest -q tests` on disposable Postgres port 5437 | 15 passed, 2 warnings, 19.20 seconds |
| New coverage | Categories, products with and without variants, duplicate code, duplicate SKU, duplicate option combination, folder preview, partial folder recovery, idempotent create, optional directory, existing-folder link, outside-root rejection, upload into the pattern folder, inheritance, variant override, revision approval, approved-revision immutability, pinned version ids, retail link without price or inventory changes, branding-customer link, archive, and customer-account denial |
| Existing branding and shop tests | Passed in the same run |
| Development dashboard, on a fresh disposable database | 16 passed, 2 warnings, 28.42 seconds. Includes checklist math, not-applicable and optional exclusions, approval, blockers, lifecycle, manufacturing release, revision pins, dashboard filters, file links, and the branding and shop regressions |
| Production records | None created. Production Alembic remained `e4b7a2c19d50`. |

## Product development dashboard

Added after the catalog deploy. It is not on production.

Each product has a lifecycle that is separate from its completion percentage. The stages are Concept, Design and Development, Prototyping, Testing and Validation, Pre-production, Approved for Production, Ready for Sale, Active Production, and Discontinued. A transition records the user, the time, and a note. A high percentage does not approve the product.

The default checklist is stored as template `default` version 1. A category can have its own published template. Applying a newer template adds missing rows and does not change a requirement that is already complete, approved, blocked, in progress, or not applicable. A section or a single requirement can be marked not applicable, and those rows leave the percentage. Optional rows, including configurator assets, also leave the percentage. If every required row is not applicable, the screen says Not configured instead of 100 percent.

Approval rows stay open when a file arrives. The file can move the row to awaiting review. Only an account with `mfg.approve` can mark it approved.

Design, pattern, material, prototype, and manufacturing readiness are calculated from the applicable required rows. Manufacturing release is a separate approval against the current approved revision. The release is refused while any of those five milestones is open or not configured. Online store readiness is independent, so a product can be released to the bench while the shop listing is unfinished. A later draft does not change the approved revision's pinned checklist. Approving a newer revision does not reuse the older release.

Pattern pieces, assembly steps, material counts, thread colors, embroidery design counts, labor, manufacturing cost, and manufacturing inventory display Module not implemented. A linked shop product shows its stored base price. If none is linked, retail price says Not configured. No example figures are stored.

The product list is the portfolio dashboard, in cards or a table, at `/manufacturing#products/{product id}`. Filters cover category, lifecycle, progress, readiness, blocked work, missing requirements, assigned user, and archive state.

Migration `a1c9e5d83f40` revises `f6a1c8e34b20`. It was applied on 30 November 2026 when `hoodoo_api` was recreated. The default checklist has 57 requirements. Existing products start at the Concept lifecycle. Shop prices and inventory were not changed.

## Remaining limitations

- The development dashboard is live. Ultimate Paw Cover Pro reports a calculated progress from the checklist, six variants, and manufacturing cost as not implemented.
- There are 0 manufacturing products. Create the first one from the Products screen after reading the folder preview.
- Bills of materials, costing, inventory, purchasing, invoicing, and production orders are not implemented. The component-slot table is only a reservation.
- Pattern grading, a thread library, and machine presets are not implemented. Files can be stored and related.
- The hourly sync timer is still not installed.
- The offline recovery-key copies are still unconfirmed. Fingerprint `1b2154d6bc1182a6`.
- Embroidery, screen-print, and 3D archive files remain uncommitted on purpose.

## Deployment procedure

Completed on 29 November 2026 after owner approval. The steps below are what was done.

1. Confirm production Alembic is `e4b7a2c19d50` and the shop still has 17 products.
2. Recreate `hoodoo_api` only. Do not recreate `hoodoo_db`. Startup applies `f6a1c8e34b20` and seeds the six categories.
3. Sign in and open Manufacturing. Products should be enabled. The category list should show the six names and no manufacturing products.
4. Read a folder preview before creating a real product folder.
5. Confirm a shop product page and the branding customer list still load.

## Rollback procedure

1. If no manufacturing product must be kept, run `alembic downgrade e4b7a2c19d50`. That drops the Phase 3 tables and the `mfg.products` permission. It does not drop shop products, orders, branding customers, or manufacturing files.
2. Check out `8625af0`, or revert the Phase 3 commit, and recreate `hoodoo_api`.
3. Do not delete Dropbox folders that belong to a real product. This phase did not create any.
4. Do not delete backup generation `HAK-20261129T233729`.
5. If manufacturing products have been created and must be kept, do not downgrade. Fix forward.

## Recommended Phase 4

Pattern and digital file management.

- Add a pattern record with a name, identifier, product, and graded sizes, using the files already stored under `04 - Patterns`.
- Record a CLO3D project and relate its exact file version to the DXF and machine files derived from it.
- Keep one stored file for every product and variant that uses it.
- Leave inventory, costing, invoicing, and production orders for their own phases.
