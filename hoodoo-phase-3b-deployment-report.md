# Hoodoo Phase 3B deployment report

Recorded 30 November 2026. This report states what production is doing now. The checklist migration was already applied before this closeout. This pass did not downgrade the database and did not recreate `hoodoo_db`.

## Git and remote

Branch `cursor/staff-only-shop-and-configurator`. The previous manufacturing commit on the remote is `be6fbbc` (“Record the development dashboard deployment.”). This closeout is committed on that same branch and pushed there. `origin/main` remains `4e42fe0` and was not changed.

Embroidery, screen-print, and 3D sizing files stayed unstaged. The diff was scanned for tokens, keys, and passwords. None were committed. The backup recovery key was not printed or exported.

## Production database

| Item | Result |
|---|---|
| Alembic revision | `a1c9e5d83f40` |
| Database container | `hoodoo_db`, not recreated |
| API | `hoodoo_api` recreated so the new routes load |
| Shop products | 17 |
| Manufacturing products | 17 |
| Retail associations | 17 |
| Manufacturing variants | 15 |
| Branding customers | 0 |
| Product Dropbox folders | 0 |
| Checklist rows | 969, all `not_started` |
| Templates stored | 1 published default template |

Four Ultimate Paw Cover Pro requirements had been marked complete automatically because the manufacturing record carried the shop description, options, and retail link. There was no requirement audit for those rows. They were returned to `not_started`. Opening the product again does not mark a shop listing complete.

## Deployment checks

| Check | Result |
|---|---|
| Home | 200 |
| Anonymous health | 401 |
| Signed-out manufacturing page | 302 to login |
| Anonymous product dashboard | 401 |
| Staff dashboard | 200, 17 products |
| Administrator | `admin@hoodooak.com` still holds manufacturing administration |
| API errors after restart | none in the restart window |
| Shop variant stock for UPC-PRO | 18, 24, 12, 9, 7, 5 unchanged |
| UPC-PRO retail price shown | `94.00–108.00` from linked shop variants |
| UPC-PRO shop inventory shown | 75, the sum of those six variant counts |
| Manufacturing release | no product is approved for production |

## Automated tests

`python -m pytest -q tests` on disposable Postgres port 5437: 16 passed, 3 warnings, 26.75 seconds. Production port 5435 was not used. The disposable container was removed.

## Product dashboard

Each product opens at `/manufacturing#products/{id}`. The page shows the photograph placeholder, code, name, category, working revision, approved revision, lifecycle, completion percentage, manufacturing and store readiness, outstanding requirements, blockers, next actions, last updated, and Dropbox status.

Pattern pieces, assembly steps, materials, thread colors, embroidery designs, estimated labor, and unit manufacturing cost display “Module not implemented”. Variants and linked files are counts from the database. Retail price and available inventory use linked shop records when those records exist, and “Not configured” when they do not. A missing photograph stays “No photograph”.

## Checklist assignments

The preview is available in the product screen and at `GET /api/mfg/products/checklist-assignments`. It was not applied. Approving a row only marks unused, still-not-started requirements not applicable. It does not mark anything complete and does not approve production.

| Product | Proposed processes | Unused items that would be waived |
|---|---|---|
| UPC-PRO, UPC-TRL, UPC-LTE, UPC-CFG | Cut-and-sew, Dog products | 12 |
| JS-FF, JS-RW, JS-FFJ, JS-JMP | Cut-and-sew, Skydiving suits, Dye-sublimated apparel | 3 |
| JS-CAM, JS-PNT | Cut-and-sew, Skydiving suits | 3 |
| TEE-PRM, TEE-HVY, JRSY-MSH | Screen-printed apparel | 7 |
| TEE-PERF, JRSY-SUB | Dye-sublimated apparel | 7 |
| LAY-HOOD | Embroidered apparel, Screen-printed apparel | 5 |
| LAY-BNIE | Embroidered apparel | 6 |

No current product is proposed as purchased merchandise. That template exists for a later purchased item. Embroidery, CLO3D, screen printing, and dye sublimation are not required for products whose proposed processes do not include them, once the owner approves the assignment.

## Portfolio dashboard

The product list has card and table views, search, lifecycle filter, sort, and a blocked filter. A product click opens that product. Counts on 30 November 2026:

| Count | Value |
|---|---|
| Total | 17 |
| In development | 17 |
| Blocked | 0 |
| Approved for production | 0 |
| Ready for sale | 0 |
| Missing Dropbox folders | 17 |
| Missing checklists | 0 |

## Dropbox folder preview

`GET /api/mfg/products/folders/plan` returned 17 paths. None were created.

- `/Apps/Hoodoo/02 - Products/Apparel/JRSY-MSH - Classic Mesh Jersey`
- `/Apps/Hoodoo/02 - Products/Apparel/JRSY-SUB - Pro Sublimated Jersey`
- `/Apps/Hoodoo/02 - Products/Apparel/LAY-BNIE - Watch Cap Beanie`
- `/Apps/Hoodoo/02 - Products/Apparel/LAY-HOOD - Pullover Hoodie`
- `/Apps/Hoodoo/02 - Products/Apparel/TEE-HVY - Heavyweight Box Tee`
- `/Apps/Hoodoo/02 - Products/Apparel/TEE-PERF - Performance Tri-Blend`
- `/Apps/Hoodoo/02 - Products/Apparel/TEE-PRM - Hoodoo Premium Tee`
- `/Apps/Hoodoo/02 - Products/Dog Products/UPC-CFG - Ultimate Paw Covers`
- `/Apps/Hoodoo/02 - Products/Dog Products/UPC-LTE - Ultimate Paw Cover Lite`
- `/Apps/Hoodoo/02 - Products/Dog Products/UPC-PRO - Ultimate Paw Cover Pro`
- `/Apps/Hoodoo/02 - Products/Dog Products/UPC-TRL - Ultimate Paw Cover Trail`
- `/Apps/Hoodoo/02 - Products/Skydiving Products/JS-CAM - Camera Jacket`
- `/Apps/Hoodoo/02 - Products/Skydiving Products/JS-FF - Freefly jumpsuit`
- `/Apps/Hoodoo/02 - Products/Skydiving Products/JS-FFJ - Freefly Jacket`
- `/Apps/Hoodoo/02 - Products/Skydiving Products/JS-JMP - Jumpsuit`
- `/Apps/Hoodoo/02 - Products/Skydiving Products/JS-PNT - Pants`
- `/Apps/Hoodoo/02 - Products/Skydiving Products/JS-RW - Belly RW jumpsuit`

The product screen can create a selected folder after the owner confirms. Creation uses the existing create-if-missing folder template. It does not move, rename, or delete existing Dropbox files.

## Hourly synchronization

`hoodoo-mfg-sync.timer` is installed and enabled. The next run is 30 November 2026 at 20:00 UTC. It has not fired yet. The service uses the existing sync command, the manufacturing Dropbox root `/Apps/Hoodoo`, and a lock so a second run exits while one is active. A 429 response waits and retries once. A changed file creates a draft and keeps an approved version. Source files are not deleted by sync, and a modified file is not approved automatically.

A disposable folder `/Apps/Hoodoo/_phase3b-sync` was created, synced, renamed, revised, and deleted. The stored Dropbox id matched the uploaded id. Rename was detected. A content change created a draft. Deletion was marked missing. The folder and the two local test rows were then removed. Production linked remote files are 0.

## Backup and restore

New generation `HAK-20261130T101016` succeeded and the verify row is verified. Database, website, configuration, and manufacturing archives are included. The database archive decrypted to the stored checksum, 2,043,099 bytes, and restored into an isolated Postgres instance. That restore is Alembic `a1c9e5d83f40` with 17 shop products, 17 manufacturing products, 17 retail links, 15 variants, 1 checklist template, and 969 requirements. The plaintext dump was deleted. The isolated instance was removed. Production was not restored over.

Earlier generations still recorded: `HAK-20261129T224002`, `HAK-20261129T231734`, `HAK-20261129T233729`, and `HAK-20261130T020006`.

The recovery-key fingerprint remains `1b2154d6bc1182a6`. Offline copies are still unconfirmed.

## Remaining limitations

- Checklist process assignments are a preview until the owner approves them.
- Product Dropbox folders are a preview until the owner creates them.
- The hourly sync timer has not completed its first scheduled run.
- Pattern, material, thread, labor, and manufacturing-cost modules are not built. The dashboard says so instead of showing a number.
- Manufacturing inventory is not a separate stock system. The inventory figure is the linked shop variant count when one exists.
- Offline recovery-key copies are not confirmed.
- Embroidery, screen-print, and 3D working-tree files remain uncommitted.

## Recommended Phase 4

Do not start Phase 4 until the owner approves it. The recommended records, and how they relate to Phase 5, are:

- A pattern library, with a pattern piece record for each piece.
- Pattern revisions, one master pattern, graded sizes, and variant-specific patterns.
- Source files: CLO3D project, DXF, SVG, PDF pattern, and LightBurn cut file, linked to the pattern revision rather than stored only as loose product files.
- Piece attributes: seam allowance, grain direction, cut quantity, and a material association.
- Pattern approval and a cutting layout that references the approved revision.
- Relationships between source and export files, using the existing file-relation table where it already fits.

Phase 5 should attach a material record and a thread record to the pattern piece and to the embroidery design. Phase 4 should store the association keys and leave the material and thread libraries empty. It should not calculate cost, purchase materials, or change shop inventory.
