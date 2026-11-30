# Manufacturing system discovery

Read-only review of the Hoodoo / Loft shop application as it exists in this repository. No application code, database tables, configuration, or production data were changed. The live PostgreSQL database was not connected, so this schema is what the SQLAlchemy models and Alembic migrations declare. A deployed database can differ if migrations were stamped, skipped, or altered by hand.

There is no parachute-rigging or maintenance-record module in this repository. Skydiving appears only as apparel (jumpsuit and freefly products). Manufacturing records for patterns, materials, and production can be added beside the shop without sharing tables with a rigging system, because that system is not here.

## 1. Current architecture

### Repository structure

| Path | Role |
|---|---|
| `index.html`, `*.html`, `styles.css`, `main.js` | Static shop pages served by FastAPI |
| `js/` | Page scripts. `js/vendor/three/` is vendored Three.js |
| `backend/app/` | FastAPI application, models, routers |
| `backend/alembic/` | Schema migrations |
| `backend/app/templates/admin/` | Server-rendered admin login and 3D configurator editor |
| `data/` | JSON catalogs: shop products, materials, decoration pricing, dye-sub / screen-print / embroidery blanks |
| `3d/clo/` | CLO exports (GLB, one glTF, one DXF, one pattern PDF) and `manifest.json` |
| `3d/sizing/`, `3d/screenprint/`, `3d/jumpsuits/` | Avatars, a tee mesh, and placeholder jumpsuit GLBs |
| `assets/products/` | Empty product image slots (`.gitkeep` only) |
| `production/cut-files/`, `production/color-files/` | Empty directories |
| `docker/` | API image (Python 3.12) and a legacy nginx static image |
| `docs/` | One iOS configurator prompt. No manufacturing spec |

### Framework and languages

- Backend: Python 3.12, FastAPI, Uvicorn, SQLAlchemy 2, Alembic, Pydantic Settings, Pillow, Passlib/bcrypt, python-jose (JWT).
- Database driver: psycopg 3 against PostgreSQL 16 (`postgres:16-alpine` in Compose).
- Frontend: plain HTML, CSS, and JavaScript. No React, Vue, or build step. Three.js loads GLB/glTF in the browser.
- Local API: `http://localhost:8004`. Health check: `GET /api/health`.

Compose publishes Postgres on loopback port 5435 and the API on loopback port 8004. `docker-compose.prod.yml` removes the database host port and sets restart policy. Credentials live in Compose and environment variables and are not repeated here.

Startup runs Alembic to head, then `ensure_legacy_schema()` (additive `CREATE TABLE IF NOT EXISTS` for dye-sub, screen-print, and embroidery), then seeds the shop catalog if `categories` is empty, then optionally creates one staff user from environment settings.

### Application shape

There is no traditional MVC. Routers are the controllers. `backend/app/models.py` is the ORM. HTML files at the repo root are the views. A few admin pages are Jinja-free templates with `{{csrf}}` string replacement.

Two persistence styles run side by side:

1. PostgreSQL for users, shop catalog, carts, orders, and customer decoration jobs.
2. JSON and files on disk for the 3D suit configurator (`3d/clo/manifest.json`, `data/materials.json`) and for blank-garment catalogs under `data/dyesub`, `data/screenprint`, and `data/embroidery`.

### Authentication and permissions

Three roles, stored as a string on `users.role`: `customer`, `staff`, `admin`. There is no permission table and no manufacturing-specific role.

Two sessions exist at once:

- JWT bearer token (`Authorization: Bearer`), also stored in `localStorage` (`hoodoo_access_token`) or `sessionStorage`. API routes use this. Lifetime default is 7 days. Signing secret comes from `JWT_SECRET`.
- Signed cookie `hoodoo_admin_session` (Starlette `SessionMiddleware`). Page middleware and `/admin/*` use this cookie. `https_only` is false. SameSite is `lax`.

| Area | Who can use it |
|---|---|
| Home, login, forgot/reset password | Public |
| `POST /api/auth/register` | Closed (HTTP 403), even though the function body below the raise still contains customer-create code |
| `/register` page | Staff cookie required (`staff_pages.py`) |
| Dye-sub, screen print, embroidery, account, order pages, `/3d/`, selected `/data/` JSON | Any signed-in cookie |
| Configurator, cart, suit builder, quote, pricing, viewer, `/admin.html`, most of `/data/` | Staff or admin cookie |
| `/admin/configurator` and `/admin/config/*` | Staff or admin session, plus CSRF on writes |
| `/api/admin/inventory` and 3D asset rows | Staff or admin JWT |
| `/api/admin/shop`, order status, print status | Admin JWT |
| Dye-sub print pack download | Admin JWT |
| Screen-print and embroidery pack download | Staff or admin JWT |
| Jumpsuit `POST /api/production/pack` | Staff or admin JWT |

Job APIs check ownership: a customer sees only their jobs; staff and admin can open any job. Artwork bytes are returned only through those job routes, not as public static files.

CORS allows any origin and does not allow credentials. The browser UI is same-origin, so it sends the session cookie via `credentials: "same-origin"`.

### Navigation

Primary links, repeated per page rather than one shared header component:

Home, Configurator, Jumpsuits (`/suit`), Dye-sub, Screen print, Embroidery, Account, Quote. Staff home hides configurator, jumpsuits, pricing, cart, and quote behind `.js-staff-shop` until `js/auth-nav.js` marks the body `is-hoodoo-staff`. Logged-in staff also get an Admin link. `js/staff-gate.js` bounces staff tools to `/login` when `/api/auth/me` is not staff or admin.

Admin (`/admin.html`): Shop (customers, orders, print jobs) and Inventory. Link to `/admin/configurator` for garments, GLB upload, and material colors.

Suit builder is a separate chrome (`suit.html`) and links to the dye-sub builder and the quote page.

### Shared components worth reusing

- `js/api.js` — `HoodooApi` token and JSON fetch.
- `js/auth-nav.js`, `js/staff-gate.js`, `styles.css`.
- `backend/app/deps.py` — `get_current_user`, `require_staff`, `require_admin`.
- `backend/app/security.py` — password hash and JWT.
- `backend/app/decoration.py` plus `data/decoration-pricing.json` — stitch and screen guide pricing.
- `backend/app/dxf_astm.py` — ASTM DXF parser (CLO layer 84 cut, layer 87 sew).
- `backend/app/dyesub_pack.py` and `backend/app/production_pack.py` — zip production packets.
- `backend/app/configurator_store.py` — locked JSON read/write for the 3D manifest and color library.
- Admin shop and inventory tables in `admin.html` / `js/admin.js`.

### API endpoints

All JSON routes are under `/api` except the admin configurator, which is mounted at `/admin`.

| Prefix | Auth | Purpose |
|---|---|---|
| `GET /api/health` | Public | Liveness |
| `/api/auth` | Mixed | Login, logout, me, forgot/reset. Register is closed |
| `/api/catalog` | Staff | Shop catalog JSON built from the database |
| `/api/cart` | Public cookie cart | Cart CRUD and fulfillment quote |
| `/api/orders` | User | List, get, create quote/order snapshots |
| `/api/products/{slug}/3d` | Staff | List `garment_3d_assets` URI rows |
| `/api/pricing/decoration`, `/api/quote/estimate` | Staff | Decoration price tables and estimate |
| `/api/shipping` | Public | Methods and shipping quote |
| `POST /api/production/pack` | Staff | Jumpsuit placeholder print/cut zip |
| `/api/dyesub` | User | Garments, jobs, art, quote, admin pack |
| `/api/screenprint` | User | Same shape as dye-sub |
| `/api/embroidery` | User | Hats, stitch estimate, jobs, art, quote, staff pack |
| `/api/admin` | Staff or admin | Inventory counts, 3D URI rows, admin shop |
| `/api/site-guide` | Public | Retrieval chat over `data/site-guide.json` |
| `/admin/config/*` | Staff session | Manifest, materials, GLB upload |

There is no general REST API for patterns, materials, BOMs, machines, suppliers, or files.

## 2. Existing functionality

What exists today is a retail and decoration shop, plus a staff 3D suit builder. It is not a manufacturing master-data system.

### Shop catalog (database)

Seeded once from `data/catalog.json` when `categories` is empty. Later inventory edits go to Postgres and are not written back to the JSON file.

Categories:

- Apparel — premium tee, heavyweight tee, performance tri-blend, pro sublimated jersey, classic mesh jersey, pullover hoodie, watch cap beanie.
- UPC — Ultimate Paw Covers custom, Pro, Trail, Lite.
- Skydiving jumpsuits — Freefly Jacket, Jumpsuit, Pants, Camera Jacket.

Each product is either `variants` (one price per variant) or `options` (base price, option groups such as size and color, optional add-ons such as screen print or left-chest embroidery). Inventory is an integer on the variant, choice, or add-on. Staff can patch those counts. There is no bin, lot, unit of measure, or reservation.

### 3D suit configurator (files, not the product tables)

`/suit` reads `3d/clo/manifest.json`. Products there are freefly jacket, pants, camera jacket, jumpsuit, Ultimate Paw Covers, male jersey blunt collar, and hockey. Fits are male, female, youth (youth marked coming soon), and unisex. Each product lists mesh parts and a GLB path per fit.

`data/materials.json` is a color chart for Taslan, Spandex, stitch, body, and embroidery. Colors are name plus hex. Spandex and body are locked to black. This is not a fabric library (no supplier, width, weight, cost, or stock).

Staff can edit garments, groups, part maps, and colors at `/admin/configurator`, and upload a `.glb` (50 MB cap) into `3d/clo/{product-id}/`.

Several manifest GLB paths are not on disk (female pants filename in the README vs manifest, youth slots, camera jacket). Files that are on disk include male/female jackets, jumpsuits, pants, UPC, hockey, and the blunt-collar jersey. Hockey GLB is about 56 MB.

### Dye-sub

One ready garment: Male Freefly Jacket, size M. Piece geometry lives in `data/dyesub/male-jacket-pieces.json`, parsed from `3d/clo/male-jacket/MaleJacket.dxf` (about 201 KB) with a pattern PDF (about 52 KB). Pieces carry CLO block names, cut size in inches, and polygons. Printer assumptions are Epson SureColor F6200, 44 inch roll, 300 DPI art, 720 DPI RIP, 0.5 inch seam allowance, 0.25 inch bleed.

Signed-in users place PNG/JPEG/WebP art on pieces, save a job, and request a quote. Admin download builds a zip: 300 DPI print PNGs, CLO-named PNGs, cut SVGs, a 44 inch nest PNG, original art, `job.json`, and the source DXF and PDF when present. `data/dye-sub-print.json` says the nest format is TIFF; the pack writer emits PNG.

### Screen print and embroidery

Blank garments are JSON catalogs, not database products.

- Screen print: 15 wholesale blanks (Gildan, Next Level, Bella+Canvas, Independent, Augusta, Alleson) with vendor, model, price, colors, and print locations. 3D preview uses `3d/screenprint/tee.glb`.
- Embroidery: 9 hat/beanie styles (Richardson, Yupoong, Flexfit, Otto, Sportsman) with vendor, model, price, colors, and hoop locations. Stitch count is estimated from coverage. A “has DST” checkbox waives digitizing in the price math. The file itself is not uploaded.

Both save jobs and artwork the same way as dye-sub, can create an `orders` row on quote, and staff can download a zip pack.

### Orders and production packets

`orders.status` is a free string. Comments name `submitted`, `acknowledged`, `in_production`, `fulfilled`, `cancelled`. Admin can set any string. There is no work order, routing, or shop-floor step.

Two zip builders exist:

- `POST /api/production/pack` builds placeholder panel SVGs and solid-color PNGs from a jumpsuit colorway. Cut files are rectangles. The README inside the zip says to replace them with CLO DXF/SVG later.
- Dye-sub / screen / embroidery pack routes zip the saved job. Dye-sub is the only one that uses real pattern geometry.

`production/cut-files` and `production/color-files` are empty.

### What is only partial

| Capability | What is actually there |
|---|---|
| Products | Retail catalog rows. No manufacturing master, cost, or revision |
| Categories | Three shop categories. Not a reusable taxonomy for patterns or materials |
| Variants | Size/color selling options and a stock integer. Not pattern or material variants |
| Patterns | One DXF plus derived piece JSON for one jacket size. Suit “patterns” are colorway presets |
| Pattern pieces | JSON polygons for that jacket. Not a reusable piece library |
| Materials | Named color chips (Taslan, Spandex, stitch). No fabric specs or stock |
| Colors | Hex chips and garment color lists. No thread manufacturer, line, or color number |
| Embroidery designs | Customer artwork on a quote job. No digitized design library |
| Artwork | Up to 24 raster images stored on the job |
| Files | GLB paths, one DXF, one PDF, job artwork blobs. No general attachment model |
| Inventory | Selling-unit counts on catalog options |
| Production orders | Customer quote orders and job status strings |
| Manufacturing instructions | Text notes and zip READMEs only |
| Machines | One printer described in JSON (F6200). No machine table or settings |

### What is missing

Product master records as manufacturing entities, reusable pattern pieces across products, CLO3D master/project files as managed records, DXF/SVG/PDF/LightBurn libraries, embroidery digitizing files (DST, EMB, and similar), thread sequences, thread manufacturer / product line / color number / size, fabric and component libraries, material and thread inventory, storage locations, bills of materials, subassemblies, step-by-step instructions, instructional photos and video, laser / embroidery / sewing machine settings, supplier records, manufacturing cost rollups, product and file revision control, production packets as stored records (zips are generated on the fly), quality checklists, QR identification, global search, and where-used.

No table, route, or JSON file implements those as reusable libraries. A product cannot currently reference multiple shared patterns, materials, thread colors, designs, machines, and instructions without copying data into a job JSON blob or a catalog row.

## 3. Database schema

PostgreSQL. Primary keys are integers for catalog rows and UUIDs for users, carts, orders, and decoration jobs. JSONB is used for cart/order configuration and job layouts. Artwork is `bytea`.

Alembic head is `f9b8ce54fd23`. Linear history:

1. `72bb3bf2d7cb` initial shop schema
2. `c8f4a1b2d3e4` `password_reset_tokens`
3. `d9e5b3c4a1f6` cart/order fulfillment and order shipping totals
4. `d7e5ub41ea01` `dyesub_jobs`, `dyesub_art`
5. `e8f6ac42fb12` `screenprint_jobs`, `screenprint_art`
6. `f9b8ce54fd23` `embroidery_jobs`, `embroidery_art`

### Tables

**categories** — `id` PK, `slug` unique, `name`, `subtitle`, `description`, `featured`, `sort_order`. One-to-many `products`. Deleting a category cascades products.

**products** — `id` PK, `slug` unique, `category_id` FK → categories ON DELETE CASCADE, `sku` (not unique), `name`, `summary`, `pricing_model` (`variants` or `options`), `base_price` numeric(12,2), `sort_order`.

**product_variants** — `product_id` FK → products CASCADE, `variant_slug`, `label`, `price`, `inventory`, `sort_order`. No unique pair on `(product_id, variant_slug)`.

**product_option_groups** — `product_id` FK, `group_key`, `label`, `required`, `sort_order`.

**product_option_choices** — `option_group_id` FK → groups CASCADE, `choice_key`, `label`, `price_adjust`, `inventory`, `sort_order`.

**product_addons** — `product_id` FK, `addon_key`, `label`, `price`, `inventory`, `sort_order`.

**users** — `id` UUID PK, `email` unique, `username` unique nullable, `hashed_password`, `full_name`, `role`, `is_active`, `created_at`.

**password_reset_tokens** — `id` UUID, `user_id` FK → users CASCADE, `token_sha256` unique, `expires_at`, `created_at`, `used_at`. Raw tokens are not stored.

**carts** — `id` UUID, `created_at`, `updated_at`. Migration also adds `fulfillment` JSONB. The ORM class does not declare `fulfillment` (see conflicts).

**cart_items** — `cart_id` FK → carts CASCADE, `product_id` FK → products CASCADE, `quantity`, `configuration` JSONB.

**orders** — `id` UUID, `user_id` FK → users CASCADE, `status`, `subtotal`, `customer_note`, `created_at`, `updated_at`. Migration also adds `fulfillment` JSONB, `shipping_amount` numeric(12,2), and `total` numeric(12,2). The ORM class declares only the original columns.

**order_lines** — `order_id` FK → orders CASCADE, `product_id` FK → products ON DELETE SET NULL, snapshots of slug, name, and label, `quantity`, `configuration` JSONB, `unit_price`, `line_total`.

**garment_3d_assets** — `product_id` FK → products CASCADE, `kind` (commented values include `glb`, `gltf`, `preview_webp`, `clo_archive_ref`), `uri` (path or object key, max 1024), `label`, `sort_order`. URI only. File bytes are not in this table. Nothing in the suit builder reads this table; the suit reads `manifest.json`.

**dyesub_jobs**, **screenprint_jobs**, **embroidery_jobs** — same shape: `id` UUID, `user_id` FK → users CASCADE, `garment_id` string (not an FK), `name`, `status`, `layout` JSONB, `notes`, timestamps. Index on `user_id`.

**dyesub_art**, **screenprint_art**, **embroidery_art** — `job_id` FK CASCADE, `filename`, `mime`, `byte_size`, `data` bytea, `created_at`. Index on `job_id`. Deleting a job deletes its files. There is no version column.

### Indexes and foreign keys

Unique indexes: category slug, product slug, user email, user username, reset-token hash.

Non-unique indexes: the six job/art user and job foreign keys above.

Foreign keys on products, variants, options, add-ons, carts, orders, order lines, and `garment_3d_assets` are not indexed beyond the primary key. PostgreSQL does not index foreign keys automatically. Where-used queries on those columns will scan until indexes are added.

No check constraints on `role`, `pricing_model`, or `status`. No updated-at trigger except the ORM `onupdate` for a few tables.

### Planned entities with no table

Patterns, pattern pieces, CLO masters, production files, embroidery designs, thread products, thread sequences, fabrics, components, storage locations, bills of materials, subassemblies, instructions, machine settings, suppliers, cost records, revisions, QC checklists, QR identities. Global search would have nothing unified to query. Component where-used does not exist because components are not records.

## 4. Existing file management

| Behavior | Current support |
|---|---|
| Upload | Yes, three cases: decoration artwork, admin GLB, and static files already on disk |
| Multiple files per record | Up to 24 artworks per decoration job. A product can have many `garment_3d_assets` URI rows. A CLO folder can hold many files, but they are not a managed set |
| Preview | Raster art is returned with an image MIME type. GLB/glTF preview uses Three.js. Dye-sub draws piece outlines from JSON. No DXF, PDF, SVG, or embroidery-file preview |
| Download | `GET` artwork bytes; zip packs for staff/admin; static `/3d/...` for a logged-in session |
| Versioning | None. A GLB upload overwrites the same filename. Art is insert-only until deleted. No revision history |
| Size limits | Artwork 16 MB (`MAX_ART_BYTES`). GLB 50 MB (`MAX_GLB_BYTES`). No global Uvicorn or nginx body cap on the API image. The legacy nginx image does not proxy the API |
| Extensions | Art: PNG, JPEG, WebP, checked by magic bytes. GLB: `.glb` only. DXF and PDF are repo files, not uploads |
| Storage | Art is `bytea` in Postgres. GLB/DXF/PDF/glTF live on the repo filesystem and are bind-mounted into the API container. `Garment3dAsset.uri` comments mention object storage; no S3 client exists |
| Security | Job art requires the job owner or staff/admin. `/3d/` requires any logged-in session cookie, not a per-file grant. GLB filenames are sanitized. Art filenames are truncated to 255 characters and stored as given. No malware scan, no signed URLs |
| Permissions | See section 1. Pack download is admin-only for dye-sub and staff-or-admin for the other two |
| Backup | No backup script, dump schedule, or restore doc. Postgres data is the Docker volume `hoodoo_pg`. Large GLBs, the jacket DXF, and the pattern PDF are committed in git (Hockey GLB is about 56 MB). Untracked sizing zips and one jacket PNG also sit in the working tree |

### Limits that block the planned libraries

- 16 MB and raster-only artwork cannot hold CLO project files, large print art, PSD/AI sources, or LightBurn jobs. Many embroidery digitizing files are small enough, but DST/EMB/PES are rejected. The UI checkbox “has DST” never stores the stitch file.
- 50 MB GLB cap is below the Hockey file already in the tree (about 56 MB). Admin upload of that file would be rejected. Larger CLO exports will fail the same way.
- `bytea` loads the whole file into the API process and into the database. A library of CLO, embroidery, and LightBurn files will bloat `pg_dump` backups and memory. `Integer` `byte_size` is fine up to 2 GB; the application caps are far lower.
- Static serving has no range-request policy of its own beyond Starlette, and no separate media store. Putting master files in `/3d` would expose them to every logged-in customer, because that prefix is a customer path.
- Overwrite-by-filename is not version control. Replacing `MaleJacket.glb` drops the previous bytes.
- Generated zip packets are not stored. Downloading again rebuilds from the current layout and current DXF on disk.

## 5. Relevant source file paths

**Schema and app shell**

- `backend/app/models.py`
- `backend/app/database.py`
- `backend/app/main.py`
- `backend/app/config.py`
- `backend/app/deps.py`
- `backend/app/security.py`
- `backend/app/staff_pages.py`
- `backend/alembic/versions/*.py`

**Shop**

- `backend/app/routers/catalog.py`, `cart.py`, `orders.py`, `auth.py`, `shipping.py`, `admin.py`
- `backend/app/seed.py`, `catalog_json.py`, `pricing.py`, `schemas.py`
- `data/catalog.json`
- `configurator.html`, `js/admin.js`, `admin.html`

**3D, pattern, and dye-sub**

- `3d/clo/manifest.json`, `3d/clo/README.md`
- `3d/clo/male-jacket/MaleJacket.dxf`, `MaleJacket.glb`, `MaleJacket-pattern.pdf`, `print-spec.json`
- `data/dyesub/garments.json`, `data/dyesub/male-jacket-pieces.json`
- `data/materials.json`, `data/dye-sub-print.json`
- `backend/app/dxf_astm.py`, `dyesub_catalog.py`, `dyesub_pack.py`, `production_pack.py`
- `backend/app/routers/dyesub.py`, `garment_3d.py`, `production.py`, `admin_config.py`
- `backend/app/configurator_store.py`
- `suit.html`, `dyesub.html`, `js/suit-configurator.js`, `js/dyesub.js`

**Embroidery and screen print**

- `backend/app/routers/embroidery.py`, `screenprint.py`
- `backend/app/embroidery_catalog.py`, `screenprint_catalog.py`, `decoration.py`
- `data/embroidery/garments.json`, `data/screenprint/garments.json`, `data/decoration-pricing.json`
- `embroidery.html`, `screenprint.html`, `js/embroidery.js`, `js/screenprint.js`

**Frontend shell**

- `js/api.js`, `js/auth-nav.js`, `js/staff-gate.js`, `styles.css`

## 6. Missing functionality

Treating the planned list against this codebase:

| Planned capability | Status |
|---|---|
| Product master records | Partial. Retail products only |
| Categories and variants | Partial. Selling options, not manufacturing variants |
| Reusable pattern pieces | Missing. One jacket’s pieces are embedded JSON |
| CLO3D master files | Partial. Display GLB/glTF on disk. No `.zprj` (or similar) record, and no link from a product |
| DXF, SVG, PDF, LightBurn | Partial. One DXF, one PDF, generated SVG in zip output. No LightBurn |
| Embroidery and digitized artwork | Partial. Raster uploads on a customer job. No design library and no stitch-file upload |
| Thread sequences | Missing. Layout JSON can list dropped colors as chips |
| Thread manufacturer, line, color number, size | Missing. Stitch colors are hex names |
| Fabric and component libraries | Missing. Color palettes and blank-garment JSON only |
| Material and thread inventory | Missing. Inventory is finished-goods option counts |
| Physical storage locations | Missing |
| Bills of materials | Missing. No quantity-per structure |
| Reusable subassemblies | Missing |
| Step-by-step instructions | Missing |
| Photos and instructional video | Missing. No video pipeline. Product image folders are empty |
| Machine-specific settings | Missing |
| Laser, embroidery, sewing settings | Missing. Dye-sub printer is a JSON note (F6200 roll, DPI, bleed) |
| Supplier records | Partial only as a `vendor` string on blank garments (Richardson, Gildan, and so on) |
| Manufacturing costs | Partial. Guide sell prices and decoration matrices. No cost rollup, labor, or burden |
| Product revision control | Missing. Order lines snapshot name and configuration at submit time, which is history of the sale, not a product revision |
| File version control | Missing |
| Production packets | Partial. Zip built on demand, not stored or revisioned |
| Quality checklists | Missing |
| QR identification | Missing |
| Global search | Missing. Site-guide chat searches marketing JSON, not manufacturing records |
| Component where-used | Missing |
| Many products sharing one library row | Missing. Catalog, CLO manifest, and three decoration catalogs duplicate garment ideas |
| Separation from parachute rigging records | Already true in this repo, because those records are absent. Keep new tables out of any future rigging schema |

A single product cannot reference multiple shared patterns, materials, thread colors, embroidery designs, machines, and instructions. The closest links are string ids (`garment_id`, manifest product id, catalog slug) with no foreign keys between them.

## 7. Potential conflicts

1. **ORM vs migration.** `carts.fulfillment` and `orders.fulfillment`, `shipping_amount`, and `total` are added in Alembic and used in `cart.py`, `orders.py`, and `orders_format.py`. `models.py` does not map those columns. SQLAlchemy will reject them as unknown constructor or attribute access. Fix the mapping before building on orders.

2. **Three product catalogs.** `products` (Postgres), `3d/clo/manifest.json`, and the decoration JSON files describe overlapping garments (freefly jacket, jumpsuit, pants, paw covers, tees) with different ids (`suit-freefly-jacket` vs `freefly-jacket` vs `male-jacket`). A manufacturing product master should not silently merge these.

3. **Catalog seed vs live inventory.** Seed runs only when `categories` is empty. Admin inventory updates Postgres. `data/catalog.json` can drift. Do not treat the JSON file as the live stock list after the first boot.

4. **`garment_3d_assets` vs manifest.** The database table is a URI list for a “future” configurator. The live suit ignores it and uses `manifest.json`. New file records should not assume this table is the file library.

5. **Customer files vs master files.** Artwork tables are owned by a user and cascade-delete with the user or job. A reusable embroidery design or pattern must not be stored as `embroidery_art` or it disappears with the customer.

6. **`/3d/` is customer-visible.** Any logged-in account can fetch files under that tree. Master patterns, DXF, and CLO files should not be added there if they are shop-only.

7. **Pack permission mismatch.** Dye-sub packs require admin. Screen and embroidery packs require staff. Production pack requires staff.

8. **Free-text status.** Order and job status are unbounded strings. A production workflow needs a fixed set or it will collide with quote statuses (`draft`, `quote_requested`, `submitted`).

9. **Delete cascades.** Category and product deletes remove variants, cart lines, and 3D asset rows. Order lines null the product id and keep snapshots. New BOMs should not cascade-delete a shared material when one product is removed.

10. **Integer inventory means “units we can sell,”** including 999 on decoration add-ons. Reusing that column for yards, cones, or sheets will corrupt the shop configurator.

11. **Large binaries in git.** Hockey and jacket GLBs are tracked. A file library that commits every CLO revision into this repo will not scale. Git is also a poor system of record for controlled production files.

12. **No rigging tables here.** Do not attach manufacturing rows to a future parachute schema through `products` or `orders`. Skydiving jumpsuit SKUs are apparel.

13. **Public registration is closed in the API but the page route is staff-gated,** and the register function still contains unreachable create-user code. Manufacturing users should be provisioned on purpose, not through that path.

14. **Session cookie is not `https_only`.** Fine for local HTTP. A production manufacturing UI that stores files should set this from configuration.

15. **Nest format drift.** `data/dye-sub-print.json` asks for TIFF nests. `dyesub_pack.py` writes PNG. Printer setup comments (4 mm vs 0.25 inch bleed) are still open in the JSON notes.

## 8. Recommended integration points

Add new manufacturing tables in new Alembic revisions. Do not overload `products`, `product_variants.inventory`, or the three `*_art` tables.

Suggested seams, when implementation starts:

- **Identity and ACL.** Reuse `users` and `require_staff` / `require_admin`. Add a finer role or permission only if shop staff and production staff must differ. Keep customer decoration jobs on their current routes.
- **Product link.** Add a nullable FK from a new manufacturing product (or an extension table) to `products.id` for SKUs that are also sold in the configurator. Leave decoration blanks and CLO manifest ids as explicit crosswalks, not implicit name matches.
- **File store.** New attachment table (owner type, owner id, role, filename, MIME, size, storage key, checksum, version). Bytes on disk or object storage, not `bytea`. Staff-only routes, separate from `/3d` static. Reuse the GLB chunked write and size check in `admin_config.py` as the pattern, with higher limits and an allow-list per file role (`.zprj`, `.dxf`, `.svg`, `.pdf`, `.lbrn2`, `.dst`, `.emb`, images, video).
- **Pattern geometry.** Reuse `dxf_astm.py` to import CLO ASTM DXF into piece rows. The male-jacket piece JSON is the shape of a piece record (CLO block name, cut size, polygons, role).
- **Packets.** Keep `dyesub_pack.py` as the dye-sub renderer. Point it at stored piece and file records instead of one hardcoded garment. Store the zip as a file version instead of only streaming it.
- **Colors.** `data/materials.json` can seed a color chip list. Thread manufacturing data (manufacturer, line, number, size) needs its own tables; hex is not enough.
- **Blank vendors.** `vendor` / `model` on embroidery and screen JSON can seed supplier and component rows later. They are not supplier masters now.
- **Orders.** Leave `orders` as customer quote history. Production orders should be a new table that may reference an order id, not a new status crammed into the same row.
- **Admin UI.** `admin.html` tabs and `/admin/configurator` are the natural staff shell. A manufacturing section can sit beside Shop and Inventory.
- **Search.** There is no search index. Start with PostgreSQL `ILIKE` or `tsvector` on the new library tables rather than the site-guide chat.

Keep regulated rigging and maintenance data in its own schema or database. Do not add those columns to `products` or `orders`.

## 9. Existing components that can be reused

- Staff gate, JWT, password reset, and role checks.
- Admin shop tables for “list jobs and change status,” as a UX pattern only.
- Inventory patch API, as a pattern for numeric edits, not as the material-stock model.
- `configurator_store.py` file locking and atomic JSON replace, if a few catalogs stay in JSON during a transition. New libraries should be tables so where-used and reuse work.
- `dxf_astm.py` for CLO DXF cut/sew extraction.
- `dyesub_pack.py` for F6200 print/nest output once pieces are data-driven.
- `production_pack.py` only as a zip layout example (COLOR, ART, CUT, `job.json`). Its rectangles are placeholders.
- `decoration.py` sell-price math for quotes. Costing is separate.
- Three.js loaders already on the site for GLB preview.
- Pillow image sniffing and the 16 MB art pipeline for photographic instruction images under that size. Video needs a different path.
- Order-line snapshots as the idea for “what was built,” implemented as manufacturing revisions rather than JSON copies inside `orders`.

Do not reuse `*_art.data` bytea, `product_*.inventory`, or `/3d` static hosting as the manufacturing file system.

## 10. Questions to answer before implementation

1. Where do regulated parachute rigging and maintenance records live today, and must the manufacturing app be a separate database, a separate Postgres schema, or only separate tables?
2. Is the manufacturing product the same object as the shop `products` row (tee, paw cover, freefly jacket), or a new master that the shop catalog optionally points at?
3. Which file types must the first release accept, and what are the real maximum sizes for CLO project files, GLB, DXF, LightBurn, DST/EMB, and print artwork?
4. Should master files be shop-only, or will customers ever download a production file?
5. Is git an acceptable archive for large CLO binaries, or should new files stay out of the repository and out of the Postgres volume?
6. Who gets access: all current `staff`, only `admin`, or a new production role distinct from the people who edit the public configurator?
7. Are thread records a controlled library (manufacturer, line, color number, size, inventory) or only a sequence stored on each design?
8. Do laser, embroidery, and sewing settings belong to the machine, the operation, the material, or a combination that changes per product revision?
9. Should a production packet be regenerated from current revisions, or frozen as an immutable zip when a job is released?
10. Is QR applied to products, pattern pieces, material bins, job travelers, or all of those?
11. The dye-sub notes still question 0.25 inch versus 4 mm bleed, and the nest file is PNG while the spec says TIFF. Which does the F6200 workflow require?
12. Should the first release include the suit/dye-sub line only, or also screen-print blanks, hat embroidery, and Ultimate Paw Covers?
13. Are the empty `production/cut-files` and `production/color-files` folders a planned drop location that must be preserved?
14. Is there a backup of `hoodoo_pg` today, and should file storage be included in that same backup?
15. Confirm the live database matches Alembic head `f9b8ce54fd23` and that `orders` / `carts` actually have the fulfillment columns the routers expect. This review did not query the database.
