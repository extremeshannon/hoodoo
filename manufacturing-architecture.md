# Hoodoo manufacturing architecture

Design only. This document does not change application code, Alembic history, dependencies, or data. It builds on `manufacturing-system-discovery.md`.

The shop stays as it is: FastAPI, PostgreSQL, Alembic, JWT plus session auth, retail catalog, configurators, carts, quotes, and customer dye-sub, screen-print, and embroidery jobs. Manufacturing is a staff-only module on the same database and the same users table, with its own tables, permissions, pages, and private file store.

Regulated parachute rigging and maintenance records are out of scope. They are not in this repository. Manufacturing machine service history uses `mfg_machine_service_records` and is equipment upkeep, not a rigging log.

## 1. Proposed architecture

### Decisions adopted

| Decision | Design |
|---|---|
| Backend | Existing FastAPI app. New router package under `/api/mfg`. Shop routers stay mounted as they are. |
| Database | Existing PostgreSQL 16. New tables only, all named `mfg_*`. |
| Migrations | New Alembic revisions after current head `f9b8ce54fd23`. |
| Identity | Existing `users`. Customers receive no manufacturing grants. |
| Permissions | Manufacturing grants separate from `users.role` (`customer`, `staff`, `admin`). |
| Navigation | Dedicated staff manufacturing UI. Customer headers, configurators, and pricing pages stay unchanged. |
| Product master | `mfg_products` is the manufacturing identity. An optional link may point at retail `products.id`. |
| Catalog overlap | Explicit crosswalk rows to CLO manifest ids and decoration JSON garment ids. No automatic merge. |
| Files | Metadata and checksums in PostgreSQL. Bytes in a private directory outside Git and outside `/3d`, `/data`, and `/assets`. |
| Measurements | Every physical quantity is a decimal plus a unit. Imperial and metric are both stored as entered. |
| Revisions | Draft, in review, approved, superseded, archived. Approved rows are immutable. New work creates a new revision. |
| Packets | A released production packet stores a frozen snapshot and a file version. Later edits do not change it. |
| Retail inventory | Shop `inventory` integers remain selling-unit counts. Material and thread stock use `mfg_inventory_*` decimals. |
| Production floor | Tables are specified now and created in a later migration. Screens and workflows wait. |

### Module boundaries

```mermaid
flowchart LR
  subgraph shop [Existing shop unchanged]
    Retail[products and categories]
    Orders[carts and orders]
    Jobs[customer decoration jobs]
    Static["/3d and /data static files"]
  end
  subgraph mfg [Manufacturing module]
    UI[Staff manufacturing pages]
    API["/api/mfg"]
    Tables[mfg_ tables]
    Disk[Private file store]
  end
  UI --> API
  API --> Tables
  API --> Disk
  Tables -->|optional FK| Retail
  Tables -->|string crosswalk only| Static
  Jobs -->|not used as masters| Tables
```

Shop code does not read `mfg_` tables. Manufacturing code may read retail `products` to build a crosswalk. It does not write retail prices, cart lines, or customer artwork.

### First release and later work

**First release** is the library: permissions, private files, products and revisions, crosswalks, subassemblies, patterns and pieces, materials and inventory, thread, decoration designs, equipment and presets, instruction sets, and revision-specific bills of materials. Where-used queries are possible from foreign keys. Global search, QR labels, and the production floor are not in the first UI.

**Later** is production orders, travelers, labor, inspections, rework, released packets as a working screen, QR, search, video transcoding, and automatic DXF import. The production tables are drawn here so the first-release keys have somewhere to point.

## 2. Table inventory

All primary keys are `uuid` unless noted. Timestamps are `timestamptz`. Quantities and measures are `numeric`. Money is `numeric(14,4)` plus a currency code. Text identifiers that can have leading zeros (color numbers, supplier part numbers, serials) are `text`, never integers.

### Shared platform

| Table | Purpose | Release |
|---|---|---|
| `mfg_permissions` | Permission codes | First |
| `mfg_roles` | Named manufacturing roles | First |
| `mfg_role_permissions` | Role to permission | First |
| `mfg_user_roles` | User to manufacturing role | First |
| `mfg_units` | Imperial, metric, and count units | First |
| `mfg_storage_locations` | Bins, racks, pattern drawers | First |
| `mfg_suppliers` | Supplier master | First |

### Files

| Table | Purpose | Release |
|---|---|---|
| `mfg_file_categories` | CLO3D, DXF, SVG, PDF, LightBurn, stitch, raster, vector, photo, video, document | First |
| `mfg_files` | File master identity | First |
| `mfg_file_versions` | One stored blob’s metadata, checksum, status | First |
| `mfg_file_links` | Pins an exact file version to a subject | First |

### Products

| Table | Purpose | Release |
|---|---|---|
| `mfg_product_categories` | Manufacturing taxonomy, optional parent | First |
| `mfg_products` | Product or reusable subassembly master | First |
| `mfg_size_scales` | Size run (letter, jumpsuit, hat, custom) | First |
| `mfg_sizes` | Size codes inside a scale | First |
| `mfg_colorways` | Named colorway of a product | First |
| `mfg_product_variants` | Size and colorway combination, optional SKU | First |
| `mfg_product_revisions` | Immutable-when-approved design revision | First |
| `mfg_retail_links` | Optional link to shop `products.id` | First |
| `mfg_catalog_crosswalks` | CLO and decoration catalog keys | First |
| `mfg_product_revision_patterns` | Product revision to exact pattern revision | First |
| `mfg_product_revision_instructions` | Product revision to exact instruction revision | First |

Subassemblies are `mfg_products` with `product_kind = 'subassembly'`. They have their own revisions, patterns, and BOMs. A parent BOM line points at a subassembly’s product revision, so the parent does not copy the child’s parts.

### Patterns

| Table | Purpose | Release |
|---|---|---|
| `mfg_patterns` | Pattern master | First |
| `mfg_pattern_revisions` | Revision of that pattern | First |
| `mfg_pattern_pieces` | Piece identity, mirror, default grain | First |
| `mfg_pattern_piece_sizes` | Per-size cut qty, dimensions, seam allowance | First |
| `mfg_pattern_locations` | Where the physical pattern is stored | First |

### Materials and inventory

| Table | Purpose | Release |
|---|---|---|
| `mfg_material_categories` | Fabric, webbing, binding, zipper, hardware, consumable, stabilizer | First |
| `mfg_materials` | Material master and default units | First |
| `mfg_material_variants` | Color, width, or other stocked variant | First |
| `mfg_fabric_specs` | Fabric construction for a variant | First |
| `mfg_component_attributes` | Webbing, binding, zipper, hardware, consumable attributes | First |
| `mfg_supplier_parts` | Supplier part number for a material or thread variant | First |
| `mfg_material_unit_conversions` | Purchase unit to consumption unit | First |
| `mfg_material_costs` | Dated unit cost | First |
| `mfg_reorder_rules` | Minimum and reorder quantity | First |
| `mfg_inventory_lots` | On-hand lot at a location | First |
| `mfg_inventory_transactions` | Append-only stock movement | First |

### Thread

| Table | Purpose | Release |
|---|---|---|
| `mfg_thread_manufacturers` | Thread maker | First |
| `mfg_thread_lines` | Product line and sewing vs embroidery use | First |
| `mfg_thread_colors` | Manufacturer color number and name | First |
| `mfg_thread_variants` | Composition, construction, size system, spool | First |
| `mfg_thread_substitutions` | Approved substitute variants | First |

Thread stock uses the same lots, transactions, supplier parts, costs, and locations as materials. A lot references either a material variant or a thread variant.

### Decoration

| Table | Purpose | Release |
|---|---|---|
| `mfg_designs` | Design master and method | First |
| `mfg_design_revisions` | Dimensions, stitch count, status | First |
| `mfg_design_color_steps` | Ordered color sequence | First |
| `mfg_design_placements` | Where a design revision sits on a product revision | First |
| `mfg_hoops` | Hoop library | First |
| `mfg_design_hoops` | Hoop required by a design revision | First |
| `mfg_design_stabilizers` | Stabilizer, backing, topping as materials | First |
| `mfg_needle_assignments` | Machine or preset needle map | First |
| `mfg_embroidery_settings` | Design-specific machine settings | First |

Methods on `mfg_designs.method`: `embroidery`, `screen_print`, `dye_sublimation`, `emboss`, `other`. Screen, dye-sub, and emboss use the same design, revision, placement, and file-link tables. Color steps may point at a thread variant or a material variant (ink, foil, transfer). Stitch count, hoops, needle maps, and embroidery settings apply to embroidery and stay null for other methods.

Original artwork, digitized stitch files, and finished photographs are file versions linked to the design revision. They are not rows in `embroidery_art` or `dyesub_art`.

### Equipment

| Table | Purpose | Release |
|---|---|---|
| `mfg_machine_categories` | Sewing, embroidery, laser, dye-sub, other | First |
| `mfg_machine_manufacturers` | Equipment maker | First |
| `mfg_machines` | A physical machine, model, serial | First |
| `mfg_machine_capabilities` | What that machine can do | First |
| `mfg_attachments` | Hoop brackets, feet, lenses, and similar | First |
| `mfg_machine_attachments` | Attachments on a machine | First |
| `mfg_needles` | Needle system and size | First |
| `mfg_machine_needles` | Needles used with a machine | First |
| `mfg_machine_service_records` | Shop equipment service history | First |
| `mfg_presets` | Reusable preset master | First |
| `mfg_preset_revisions` | Revision-controlled settings payload | First |
| `mfg_preset_machines` | Machines a preset revision is valid for | First |

Manuals are file versions with `mfg_file_links.subject_type = 'machine'`.

### Instructions

| Table | Purpose | Release |
|---|---|---|
| `mfg_instruction_sets` | Instruction master, optional product | First |
| `mfg_instruction_revisions` | Revision of the set | First |
| `mfg_operations` | Ordered operation | First |
| `mfg_operation_dependencies` | Predecessor operations | First |
| `mfg_operation_materials` | Materials required by an operation | First |
| `mfg_operation_pieces` | Pattern pieces required | First |
| `mfg_operation_tools` | Tools, attachments, needles | First |
| `mfg_operation_machines` | Machines required | First |
| `mfg_operation_presets` | Exact preset revision | First |
| `mfg_sewing_specs` | SPI, seam, needle and bobbin thread | First |
| `mfg_embroidery_op_specs` | Design revision and hoop for the operation | First |
| `mfg_laser_specs` | Speed, power, passes, focus | First |
| `mfg_quality_requirements` | Checks for an operation | First |

Photographs and videos are file links on the operation (`photograph`, `video`). Dye-sub output choices (bleed, roll width, art DPI, RIP DPI, PNG or TIFF) live in `mfg_operations` notes only when they are generic. Method-specific numbers live on the matching spec row. Dye-sub uses `mfg_laser_specs`’s sibling shape: add `mfg_dyesub_specs` in the first release because the shop already has a real printer profile and the column set is known.

| Table | Purpose | Release |
|---|---|---|
| `mfg_dyesub_specs` | Bleed, roll, DPI, color space, output format for one operation | First |

### Bills of materials

| Table | Purpose | Release |
|---|---|---|
| `mfg_boms` | One BOM per product revision | First |
| `mfg_bom_lines` | Material, thread, piece, or subassembly quantity, waste, cost snapshot | First |

### Production (designed now, migrated later)

| Table | Purpose | Release |
|---|---|---|
| `mfg_production_orders` | Shop order to build | Later |
| `mfg_production_order_items` | Approved product revision and quantity | Later |
| `mfg_travelers` | One traveler per order item or split | Later |
| `mfg_traveler_steps` | Operation completion | Later |
| `mfg_labor_entries` | Time on a step | Later |
| `mfg_production_issues` | Ties a stock transaction to a traveler | Later |
| `mfg_inspections` | Quality result | Later |
| `mfg_rework` | Rework record | Later |
| `mfg_packets` | Immutable released packet and snapshot | Later |

## 3. Columns, keys, and indexes

Conventions for every revision table (`mfg_product_revisions`, `mfg_pattern_revisions`, `mfg_design_revisions`, `mfg_preset_revisions`, `mfg_instruction_revisions`, `mfg_file_versions`):

| Column | Type | Notes |
|---|---|---|
| `id` | `uuid` PK | `gen_random_uuid()` |
| parent FK | `uuid` NOT NULL | Master row |
| `revision_label` | `text` NOT NULL | `A`, `B`, `3`. Unique with the parent |
| `status` | `text` NOT NULL | `draft`, `in_review`, `approved`, `superseded`, `archived` |
| `supersedes_id` | `uuid` NULL | Self FK to the prior revision |
| `summary` | `text` NULL | |
| `created_by` | `uuid` NULL FK `users.id` | |
| `created_at` | `timestamptz` NOT NULL | |
| `approved_by` | `uuid` NULL FK `users.id` | |
| `approved_at` | `timestamptz` NULL | Required when status becomes `approved` |

`ON DELETE RESTRICT` on revision parents and on file versions. `ON DELETE CASCADE` only for child rows that exist solely to describe a draft revision (pieces under a pattern revision, color steps under a design revision, BOM lines under a BOM). Deleting an approved revision is refused by trigger before any cascade matters.

### Platform

**`mfg_permissions`** — `id smallint` PK, `code text` UNIQUE NOT NULL, `description text` NOT NULL.

Seed codes: `mfg.view`, `mfg.edit`, `mfg.approve`, `mfg.files`, `mfg.inventory`, `mfg.costs`, `mfg.equipment`, `mfg.production`, `mfg.admin`.

**`mfg_roles`** — `id uuid` PK, `code text` UNIQUE, `name text`.

**`mfg_role_permissions`** — PK `(role_id, permission_id)`. FKs to `mfg_roles` and `mfg_permissions`.

**`mfg_user_roles`** — PK `(user_id, role_id)`. `user_id` FK `users.id` ON DELETE CASCADE. `granted_by` FK `users.id` ON DELETE SET NULL. `granted_at timestamptz`.

**`mfg_units`** — `id smallint` PK, `code text` UNIQUE (`in`, `mm`, `cm`, `m`, `yd`, `ea`, `cone`, `spool`, `g`, `oz`, `lb`, `kg`), `name text`, `system text` CHECK (`imperial`, `metric`, `independent`), `dimension text` CHECK (`length`, `area`, `mass`, `count`, `time`), `to_base_factor numeric(18,8)` NOT NULL. Length base is millimetres. Area base is square millimetres. Mass base is grams. Count base is each. Time base is minutes. Display conversion multiplies by factors. Stored values are not rewritten into a single system.

**`mfg_storage_locations`** — `id uuid` PK, `parent_id` self FK NULL, `code text` UNIQUE, `name text`, `kind text` CHECK (`room`, `rack`, `bin`, `shelf`, `other`), `notes text`, `active boolean` default true. Index `(parent_id)`.

**`mfg_suppliers`** — `id uuid` PK, `code text` UNIQUE NULL, `name text` NOT NULL, `contact_name text`, `email text`, `phone text`, `notes text`, `active boolean` default true.

### Files

**`mfg_file_categories`** — `id smallint` PK, `code text` UNIQUE, `name text`.

Seed: `clo3d`, `dxf`, `svg`, `pdf`, `lightburn`, `embroidery_stitch`, `raster`, `vector`, `photograph`, `video`, `document`, `other`.

**`mfg_files`** — `id uuid` PK, `category_id` FK, `title text` NOT NULL, `created_by` FK `users`, `created_at`, `archived_at` NULL. Index `(category_id)`.

**`mfg_file_versions`**

| Column | Type |
|---|---|
| `id` | `uuid` PK |
| `file_id` | `uuid` FK `mfg_files` RESTRICT |
| `version_number` | `integer` NOT NULL |
| `revision_label` | `text` NOT NULL |
| `status` | revision status |
| `file_role` | `text` CHECK `master_source`, `derived_production`, `preview`, `reference` |
| `original_filename` | `text` NOT NULL |
| `storage_key` | `text` NOT NULL UNIQUE |
| `mime_type` | `text` NOT NULL |
| `byte_size` | `bigint` NOT NULL CHECK `byte_size >= 0` |
| `sha256` | `char(64)` NOT NULL |
| `preview_meta` | `jsonb` NULL |
| `preview_version_id` | `uuid` NULL self FK |
| `uploaded_by` | `uuid` FK `users` |
| `uploaded_at` | `timestamptz` NOT NULL |
| `approved_by`, `approved_at` | as revision convention |
| `notes` | `text` |
| `deleted_at` | `timestamptz` NULL |

UNIQUE `(file_id, version_number)`. UNIQUE `(file_id, revision_label)`. Index `(sha256)`. Index `(file_id, status)`.

`preview_meta` may hold `width_px`, `height_px`, `duration_seconds`, `page_count`. Those are hints for the UI, not a second copy of the file.

**`mfg_file_links`** — `id uuid` PK, `file_version_id` FK RESTRICT, `subject_type text` NOT NULL, `subject_id uuid` NOT NULL, `relationship text` NOT NULL, `sort_order integer` default 0, `created_at`.

UNIQUE `(subject_type, subject_id, relationship, file_version_id)`. Index `(subject_type, subject_id)`. Index `(file_version_id)`.

`subject_type` CHECK: `product_revision`, `pattern_revision`, `pattern_piece`, `design_revision`, `instruction_revision`, `operation`, `machine`, `preset_revision`, `packet`.

`relationship` CHECK: `master_source`, `derived_production`, `preview`, `reference`, `manual`, `artwork`, `stitch_file`, `photograph`, `video`, `document`.

`subject_id` is not a database foreign key because the subject table varies. The API validates the subject and refuses the link when the subject revision is approved. A nightly or request-time check can list links whose subject row is gone. This is the integrity trade for one relationship table. Core pins that must be real foreign keys are also stored on the explicit tables below (`mfg_product_revision_patterns`, BOM lines, color steps, needle assignments). File links carry the bytes. Those tables carry the engineering meaning.

### Products

**`mfg_product_categories`** — `id uuid` PK, `parent_id` self FK NULL, `code text` UNIQUE, `name text`, `sort_order integer`. Index `(parent_id)`.

**`mfg_products`** — `id uuid` PK, `category_id` FK NULL, `product_kind text` NOT NULL CHECK (`product`, `subassembly`), `code text` UNIQUE NOT NULL, `name text` NOT NULL, `description text`, `status text` CHECK (`active`, `archived`) default `active`, `created_by`, `created_at`, `updated_at`. Index `(category_id)`, `(product_kind)`.

**`mfg_size_scales`** — `id uuid` PK, `code text` UNIQUE, `name text`.

**`mfg_sizes`** — `id uuid` PK, `scale_id` FK, `code text`, `name text`, `sort_order integer`. UNIQUE `(scale_id, code)`.

**`mfg_colorways`** — `id uuid` PK, `product_id` FK CASCADE, `code text`, `name text`, `notes text`. UNIQUE `(product_id, code)`.

**`mfg_product_variants`** — `id uuid` PK, `product_id` FK, `size_id` FK NULL, `colorway_id` FK NULL, `sku text` UNIQUE NULL, `active boolean` default true. UNIQUE `(product_id, size_id, colorway_id)` with nulls distinct handled by a unique index on `(product_id, COALESCE(size_id, nil_uuid), COALESCE(colorway_id, nil_uuid))` using a fixed nil uuid constant in the index expression. Index `(sku)`.

**`mfg_product_revisions`** — revision columns plus `product_id` FK RESTRICT. UNIQUE `(product_id, revision_label)`. Index `(product_id, status)`.

**`mfg_retail_links`** — `id uuid` PK, `mfg_product_id` FK RESTRICT, `retail_product_id integer` NULL FK `products.id` ON DELETE SET NULL, `notes text`. UNIQUE `(mfg_product_id, retail_product_id)`.

`ON DELETE SET NULL` keeps a shop product delete from failing when a manufacturing link exists, and it leaves the manufacturing product in place. The shop delete behavior stays available.

**`mfg_catalog_crosswalks`** — `id uuid` PK, `source text` CHECK (`clo_manifest`, `dyesub_garment`, `screenprint_garment`, `embroidery_garment`), `external_key text` NOT NULL, `label text`, `mfg_product_id` FK NULL ON DELETE SET NULL, `notes text`. UNIQUE `(source, external_key)`. Index `(mfg_product_id)`.

Known keys to seed as unmatched rows, not as merged products: CLO `freefly-jacket`, `pants`, `camera-jacket`, `jumpsuit`, `ultimate-paw-covers`, `male-jersey-blunt-collar`, `hockey`; dye-sub `male-jacket`; screen-print ids such as `gildan-5000`; embroidery ids such as `richardson-112`. Matching them to `mfg_products` is a staff edit.

**`mfg_product_revision_patterns`** — PK `(product_revision_id, pattern_revision_id)`. Both FKs RESTRICT. `sort_order integer`.

**`mfg_product_revision_instructions`** — PK `(product_revision_id, instruction_revision_id)`. Both FKs RESTRICT.

### Patterns

**`mfg_patterns`** — `id uuid` PK, `code text` UNIQUE, `name text` NOT NULL, `description text`, `created_by`, `created_at`.

**`mfg_pattern_revisions`** — revision columns, `pattern_id` FK RESTRICT, `size_scale_id` FK NULL. UNIQUE `(pattern_id, revision_label)`.

**`mfg_pattern_pieces`** — `id uuid` PK, `pattern_revision_id` FK CASCADE, `piece_code text`, `name text`, `mirror_of_piece_id` self FK NULL, `grain_direction text` CHECK (`lengthwise`, `crosswise`, `bias`, `none`, `either`), `grain_notes text`, `sort_order integer`. UNIQUE `(pattern_revision_id, piece_code)`.

**`mfg_pattern_piece_sizes`** — `id uuid` PK, `piece_id` FK CASCADE, `size_id` FK, `cut_quantity numeric(10,2)` NOT NULL DEFAULT 1 CHECK `cut_quantity > 0`, `is_mirrored_cut boolean` default false, `seam_allowance_value numeric(14,4)` NULL, `seam_allowance_unit_id` FK `mfg_units` NULL, `width_value numeric(14,4)`, `width_unit_id` FK, `height_value numeric(14,4)`, `height_unit_id` FK, `area_value numeric(14,4)`, `area_unit_id` FK, `grain_direction_override text` NULL, `notes text`. UNIQUE `(piece_id, size_id)`.

A measure value and its unit are both null or both set. Enforce with CHECK constraints.

**`mfg_pattern_locations`** — PK `(pattern_revision_id, location_id)`, `quantity numeric(10,2)` default 1, `notes text`.

### Materials

**`mfg_material_categories`** — `id uuid` PK, `parent_id` self FK, `code text` UNIQUE, `name text`.

Seed: `fabric`, `webbing`, `binding`, `zipper`, `hardware`, `consumable`, `stabilizer`.

**`mfg_materials`** — `id uuid` PK, `category_id` FK, `code text` UNIQUE, `name text`, `description text`, `consumption_unit_id` FK `mfg_units`, `purchase_unit_id` FK `mfg_units`, `active boolean`, `created_at`.

**`mfg_material_variants`** — `id uuid` PK, `material_id` FK, `code text`, `name text`, `color_name text`, `swatch_hex text` NULL, `supplier_color_code text` NULL, `active boolean`. UNIQUE `(material_id, code)`. CHECK `swatch_hex` is null or matches `^#[0-9A-Fa-f]{6}$`.

**`mfg_fabric_specs`** — PK `material_variant_id` FK. `composition text`, `weight_value numeric(14,4)`, `weight_unit_id`, `cuttable_width_value numeric(14,4)`, `cuttable_width_unit_id`, `stretch_length_pct numeric(6,2)`, `stretch_width_pct numeric(6,2)`, `finish text`, `notes text`.

**`mfg_component_attributes`** — PK `material_variant_id` FK, `attributes jsonb` NOT NULL default `{}`.

Documented keys, all optional: webbing `width`, `break_strength`; binding `width`, `fold`; zipper `length`, `teeth`, `tape`, `slider`; hardware `size`, `material`, `finish`; consumable `form`. Values that are measures are objects `{ "value", "unit_code" }` so the JSON is not a second untyped number.

**`mfg_supplier_parts`** — `id uuid` PK, `supplier_id` FK, `material_variant_id` FK NULL, `thread_variant_id` FK NULL, `supplier_part_number text` NOT NULL, `purchase_unit_id` FK, `pack_quantity numeric(14,4)` NULL. UNIQUE `(supplier_id, supplier_part_number)`. CHECK exactly one of the two variant FKs is set.

**`mfg_material_unit_conversions`** — `id uuid` PK, `material_id` FK NULL, `material_variant_id` FK NULL, `from_unit_id` FK, `to_unit_id` FK, `factor numeric(18,8)` NOT NULL CHECK `factor > 0`. A variant row overrides a material row. Global conversions use `mfg_units.to_base_factor` and do not need a row here. Unique index on the non-null scope plus the unit pair.

**`mfg_material_costs`** — `id uuid` PK, one of `material_variant_id` or `thread_variant_id`, `supplier_part_id` FK NULL, `cost numeric(14,4)` NOT NULL, `currency char(3)` default `USD`, `per_unit_id` FK, `effective_from date` NOT NULL, `effective_to date` NULL, `created_by`. Index `(material_variant_id, effective_from)`, `(thread_variant_id, effective_from)`.

**`mfg_reorder_rules`** — `id uuid` PK, one variant FK, `location_id` FK NULL, `min_qty numeric(14,4)`, `reorder_qty numeric(14,4)`, `unit_id` FK.

**`mfg_inventory_lots`** — `id uuid` PK, one variant FK, `location_id` FK, `lot_code text` NOT NULL default `''`, `qty_on_hand numeric(14,4)` NOT NULL, `unit_id` FK, `received_at timestamptz`, `supplier_part_id` FK NULL, `unit_cost numeric(14,4)` NULL, `currency char(3)`. Unique index on `(variant kind, variant id, location_id, lot_code)`.

**`mfg_inventory_transactions`** — `id uuid` PK, `lot_id` FK RESTRICT, `qty numeric(14,4)` NOT NULL, `unit_id` FK, `txn_type text` CHECK (`receipt`, `issue`, `adjust`, `scrap`, `transfer`, `return`), `related_lot_id` FK NULL, `reference_type text` NULL, `reference_id uuid` NULL, `notes text`, `created_by`, `created_at`. Index `(lot_id, created_at)`, `(reference_type, reference_id)`. No UPDATE or DELETE grant for the application role. Corrections are new transactions. `qty_on_hand` is updated in the same database transaction as the insert.

### Thread

**`mfg_thread_manufacturers`** — `id uuid` PK, `code text` UNIQUE, `name text` NOT NULL.

**`mfg_thread_lines`** — `id uuid` PK, `manufacturer_id` FK, `name text`, `thread_use text` CHECK (`sewing`, `embroidery`, `both`). UNIQUE `(manufacturer_id, name)`.

**`mfg_thread_colors`** — `id uuid` PK, `line_id` FK, `manufacturer_color_number text` NOT NULL, `color_name text` NOT NULL, `swatch_hex text` NULL. UNIQUE `(line_id, manufacturer_color_number)`. The color number is text so `010` and `10` stay distinct.

**`mfg_thread_variants`** — `id uuid` PK, `color_id` FK, `composition text`, `construction text`, `size_label text` NOT NULL, `size_system text` NOT NULL CHECK (`tex`, `wt`, `denier`, `commercial`, `ticket`, `other`), `spool_quantity numeric(14,4)`, `spool_unit_id` FK, `active boolean`. UNIQUE `(color_id, construction, size_system, size_label)`.

**`mfg_thread_substitutions`** — `id uuid` PK, `variant_id` FK, `substitute_variant_id` FK, `approved boolean` default false, `notes text`, `approved_by` FK `users` NULL, `approved_at`. UNIQUE `(variant_id, substitute_variant_id)`. CHECK the two ids differ.

### Designs

**`mfg_designs`** — `id uuid` PK, `code text` UNIQUE, `name text`, `method text` CHECK (`embroidery`, `screen_print`, `dye_sublimation`, `emboss`, `other`), `created_by`, `created_at`.

**`mfg_design_revisions`** — revision columns, `design_id` FK, `width_value numeric(14,4)`, `width_unit_id`, `height_value numeric(14,4)`, `height_unit_id`, `stitch_count integer` NULL CHECK `stitch_count >= 0`. UNIQUE `(design_id, revision_label)`.

**`mfg_design_color_steps`** — `id uuid` PK, `design_revision_id` FK CASCADE, `sequence integer` NOT NULL CHECK `sequence > 0`, `thread_variant_id` FK NULL, `material_variant_id` FK NULL, `color_name text` NOT NULL, `notes text`. UNIQUE `(design_revision_id, sequence)`. CHECK at most one of the two variant FKs is set. The sequence is the design order. It is not a needle number.

**`mfg_design_placements`** — `id uuid` PK, `product_revision_id` FK RESTRICT, `design_revision_id` FK RESTRICT, `variant_id` FK NULL, `location_name text` NOT NULL, `width_value`, `width_unit_id`, `height_value`, `height_unit_id`, `rotation_deg numeric(8,3)` default 0, `notes text`.

**`mfg_hoops`** — `id uuid` PK, `name text`, `width_value`, `width_unit_id`, `height_value`, `height_unit_id`.

**`mfg_design_hoops`** — PK `(design_revision_id, hoop_id)`, `notes text`.

**`mfg_design_stabilizers`** — `id uuid` PK, `design_revision_id` FK, `material_variant_id` FK, `purpose text` CHECK (`stabilizer`, `backing`, `topping`), `notes text`.

**`mfg_needle_assignments`** — `id uuid` PK, `design_revision_id` FK, `machine_id` FK NULL, `preset_revision_id` FK NULL, `sequence integer` NOT NULL, `needle_index integer` NOT NULL, `thread_variant_id` FK, `notes text`. CHECK at least one of `machine_id` or `preset_revision_id` is set. Unique on `(design_revision_id, machine_id, preset_revision_id, sequence)` using a COALESCE unique index. This table is the machine map. Changing needles does not rewrite `mfg_design_color_steps`.

**`mfg_embroidery_settings`** — `id uuid` PK, `design_revision_id` FK, `machine_id` FK NULL, `preset_revision_id` FK NULL, `settings jsonb` NOT NULL default `{}`, `notes text`. JSON keys are named in the API schema when implemented (`density`, `underlay`, `pull_compensation`). The JSON is allowed because machine firmware fields differ. The color sequence stays relational.

### Equipment

**`mfg_machine_categories`** — `id uuid` PK, `code text` UNIQUE, `name text`. Seed `sewing`, `embroidery`, `laser`, `dyesub`, `other`.

**`mfg_machine_manufacturers`** — `id uuid` PK, `name text` UNIQUE, `notes text`.

**`mfg_machines`** — `id uuid` PK, `category_id` FK, `manufacturer_id` FK, `model text` NOT NULL, `serial_number text` UNIQUE NULL, `name text` NOT NULL, `status text` CHECK (`active`, `out_of_service`, `retired`), `location_id` FK NULL, `acquired_on date`, `notes text`.

**`mfg_machine_capabilities`** — PK `(machine_id, capability text)`.

**`mfg_attachments`** — `id uuid` PK, `name text`, `kind text`, `notes text`.

**`mfg_machine_attachments`** — PK `(machine_id, attachment_id)`, `quantity numeric(10,2)` default 1.

**`mfg_needles`** — `id uuid` PK, `system text`, `size_label text`, `point_type text`, `notes text`. UNIQUE `(system, size_label, point_type)`.

**`mfg_machine_needles`** — PK `(machine_id, needle_id)`.

**`mfg_machine_service_records`** — `id uuid` PK, `machine_id` FK, `serviced_at timestamptz`, `summary text` NOT NULL, `details text`, `serviced_by` FK `users`, `next_due date`. Index `(machine_id, serviced_at)`.

**`mfg_presets`** — `id uuid` PK, `code text` UNIQUE, `name text`, `preset_kind text` CHECK (`sewing`, `embroidery`, `laser`, `dyesub`, `other`).

**`mfg_preset_revisions`** — revision columns, `preset_id` FK, `settings jsonb` NOT NULL default `{}`. UNIQUE `(preset_id, revision_label)`.

**`mfg_preset_machines`** — PK `(preset_revision_id, machine_id)`.

### Instructions

**`mfg_instruction_sets`** — `id uuid` PK, `code text` UNIQUE, `name text`, `product_id` FK `mfg_products` NULL, `created_by`, `created_at`.

**`mfg_instruction_revisions`** — revision columns, `instruction_set_id` FK. UNIQUE `(instruction_set_id, revision_label)`.

**`mfg_operations`** — `id uuid` PK, `instruction_revision_id` FK CASCADE, `sequence integer` NOT NULL, `code text`, `name text` NOT NULL, `estimated_minutes numeric(10,2)` NULL, `notes text`. UNIQUE `(instruction_revision_id, sequence)`.

**`mfg_operation_dependencies`** — PK `(operation_id, predecessor_id)`, both FK `mfg_operations` CASCADE. CHECK `operation_id <> predecessor_id`.

**`mfg_operation_materials`** — `id uuid` PK, `operation_id` FK, `material_variant_id` FK NULL, `thread_variant_id` FK NULL, `qty numeric(14,4)`, `unit_id` FK, `waste_pct numeric(8,4)` default 0. CHECK one variant FK.

**`mfg_operation_pieces`** — `id uuid` PK, `operation_id` FK, `piece_id` FK `mfg_pattern_pieces`, `qty numeric(10,2)`.

**`mfg_operation_tools`** — `id uuid` PK, `operation_id` FK, `name text` NOT NULL, `attachment_id` FK NULL, `needle_id` FK NULL, `notes text`.

**`mfg_operation_machines`** — PK `(operation_id, machine_id)`.

**`mfg_operation_presets`** — PK `(operation_id, preset_revision_id)`.

**`mfg_sewing_specs`** — PK `operation_id` FK. `stitch_type text`, `stitch_density numeric(8,3)`, `density_unit text` CHECK (`per_inch`, `per_cm`), `seam_allowance_value numeric(14,4)`, `seam_allowance_unit_id`, `needle_id` FK NULL, `needle_thread_variant_id` FK NULL, `bobbin_thread_variant_id` FK NULL, `notes text`.

**`mfg_embroidery_op_specs`** — PK `operation_id`. `design_revision_id` FK, `hoop_id` FK NULL, `notes text`.

**`mfg_laser_specs`** — PK `operation_id`. `speed_value numeric(14,4)`, `speed_unit_id`, `power_pct numeric(6,2)`, `passes integer`, `focus_notes text`, `material_variant_id` FK NULL, `notes text`. The LightBurn file is a file link on the operation with category `lightburn` and relationship `master_source` or `derived_production`.

**`mfg_dyesub_specs`** — PK `operation_id`. `bleed_value numeric(14,4)`, `bleed_unit_id`, `seam_allowance_value numeric(14,4)`, `seam_allowance_unit_id`, `roll_width_value numeric(14,4)`, `roll_width_unit_id`, `art_dpi integer`, `rip_dpi integer`, `output_format text` CHECK (`png`, `tiff`), `color_space text`, `notes text`. This is the manufacturing record of the chosen printer setup. It does not change `dyesub_pack.py`.

**`mfg_quality_requirements`** — `id uuid` PK, `operation_id` FK, `sequence integer`, `requirement text` NOT NULL, `required boolean` default true. UNIQUE `(operation_id, sequence)`.

### BOM

**`mfg_boms`** — `id uuid` PK, `product_revision_id` UNIQUE FK RESTRICT, `notes text`, `rolled_up_cost numeric(14,4)` NULL, `currency char(3)` default `USD`, `cost_computed_at timestamptz` NULL. Status is the parent product revision’s status. The BOM row is created with the revision and is not edited after approval.

**`mfg_bom_lines`** — `id uuid` PK, `bom_id` FK CASCADE, `line_number integer` NOT NULL, `line_type text` CHECK (`material`, `thread`, `pattern_piece`, `subassembly`), `material_variant_id` FK NULL, `thread_variant_id` FK NULL, `pattern_piece_size_id` FK NULL, `subassembly_revision_id` FK `mfg_product_revisions` NULL, `qty numeric(14,4)` NOT NULL, `unit_id` FK, `waste_pct numeric(8,4)` NOT NULL default 0, `notes text`, `description_snapshot text` NULL, `unit_cost_snapshot numeric(14,4)` NULL. UNIQUE `(bom_id, line_number)`. CHECK the FK set matches `line_type`.

`waste_pct` is a fraction of extra quantity (`0.05` means five percent). Consumption quantity is `qty * (1 + waste_pct)` after unit conversion into the line’s `unit_id`. Cost rollup sums `consumption qty * unit_cost_snapshot` and, for a subassembly line, the child revision’s `rolled_up_cost` times quantity. The rollup is written when the product revision is approved and then left unchanged. Cycle detection: a subassembly revision cannot contain itself through `subassembly_revision_id`.

### Production tables (later migration)

**`mfg_production_orders`** — `id uuid` PK, `code text` UNIQUE, `status text` CHECK (`draft`, `released`, `in_progress`, `complete`, `cancelled`), `due_on date`, `notes text`, `created_by`, `created_at`.

**`mfg_production_order_items`** — `id uuid` PK, `production_order_id` FK, `product_revision_id` FK, `variant_id` FK NULL, `qty numeric(14,4)`, `unit_id` FK. The API accepts only product revisions in `approved`.

**`mfg_travelers`** — `id uuid` PK, `order_item_id` FK, `code text` UNIQUE, `status text` CHECK (`open`, `in_progress`, `complete`, `cancelled`).

**`mfg_traveler_steps`** — `id uuid` PK, `traveler_id` FK, `operation_id` FK, `status text` CHECK (`pending`, `done`, `skipped`, `rework`), `completed_by`, `completed_at`, `notes text`.

**`mfg_labor_entries`** — `id uuid` PK, `traveler_step_id` FK, `user_id` FK, `minutes numeric(10,2)`, `started_at`, `ended_at`.

**`mfg_production_issues`** — `id uuid` PK, `traveler_id` FK, `inventory_transaction_id` FK UNIQUE, `bom_line_id` FK NULL.

**`mfg_inspections`** — `id uuid` PK, `traveler_id` FK, `quality_requirement_id` FK NULL, `result text` CHECK (`pass`, `fail`), `notes text`, `inspected_by`, `inspected_at`.

**`mfg_rework`** — `id uuid` PK, `traveler_id` FK, `reason text` NOT NULL, `opened_at`, `closed_at` NULL, `opened_by`.

**`mfg_packets`** — `id uuid` PK, `order_item_id` FK NULL, `product_revision_id` FK, `status text` CHECK (`draft`, `released`, `void`), `snapshot jsonb` NOT NULL, `file_version_id` FK NULL, `released_by`, `released_at`. Index `(product_revision_id)`, `(status)`.

## 4. Entity relationships

```mermaid
erDiagram
  mfg_products ||--o{ mfg_product_revisions : revises
  mfg_products ||--o{ mfg_colorways : has
  mfg_products ||--o{ mfg_product_variants : offers
  mfg_products ||--o{ mfg_retail_links : mayMatch
  mfg_products ||--o{ mfg_catalog_crosswalks : mayMatch
  mfg_product_revisions ||--o{ mfg_product_revision_patterns : uses
  mfg_product_revisions ||--o{ mfg_product_revision_instructions : uses
  mfg_product_revisions ||--|| mfg_boms : has
  mfg_product_revisions ||--o{ mfg_design_placements : places
  mfg_pattern_revisions ||--o{ mfg_product_revision_patterns : usedBy
  mfg_instruction_revisions ||--o{ mfg_product_revision_instructions : usedBy
  mfg_boms ||--o{ mfg_bom_lines : contains
  mfg_bom_lines }o--o| mfg_product_revisions : subassembly
```

```mermaid
erDiagram
  mfg_patterns ||--o{ mfg_pattern_revisions : revises
  mfg_pattern_revisions ||--o{ mfg_pattern_pieces : contains
  mfg_pattern_pieces ||--o{ mfg_pattern_piece_sizes : sized
  mfg_pattern_pieces ||--o| mfg_pattern_pieces : mirrors
  mfg_pattern_revisions ||--o{ mfg_pattern_locations : storedAt
  mfg_storage_locations ||--o{ mfg_pattern_locations : holds
  mfg_sizes ||--o{ mfg_pattern_piece_sizes : forSize
```

```mermaid
erDiagram
  mfg_files ||--o{ mfg_file_versions : versions
  mfg_file_versions ||--o{ mfg_file_links : pinnedBy
  mfg_file_categories ||--o{ mfg_files : classifies
  mfg_file_versions ||--o| mfg_file_versions : preview
```

```mermaid
erDiagram
  mfg_material_categories ||--o{ mfg_materials : groups
  mfg_materials ||--o{ mfg_material_variants : variants
  mfg_material_variants ||--o| mfg_fabric_specs : fabric
  mfg_material_variants ||--o| mfg_component_attributes : specs
  mfg_suppliers ||--o{ mfg_supplier_parts : sells
  mfg_material_variants ||--o{ mfg_inventory_lots : stocked
  mfg_inventory_lots ||--o{ mfg_inventory_transactions : moves
  mfg_storage_locations ||--o{ mfg_inventory_lots : holds
  mfg_thread_manufacturers ||--o{ mfg_thread_lines : makes
  mfg_thread_lines ||--o{ mfg_thread_colors : colors
  mfg_thread_colors ||--o{ mfg_thread_variants : sizes
  mfg_thread_variants ||--o{ mfg_inventory_lots : stocked
  mfg_thread_variants ||--o{ mfg_thread_substitutions : mayReplace
```

```mermaid
erDiagram
  mfg_designs ||--o{ mfg_design_revisions : revises
  mfg_design_revisions ||--o{ mfg_design_color_steps : sequence
  mfg_design_revisions ||--o{ mfg_needle_assignments : needles
  mfg_design_color_steps }o--o| mfg_thread_variants : thread
  mfg_needle_assignments }o--|| mfg_thread_variants : threadedWith
  mfg_machines ||--o{ mfg_needle_assignments : mappedOn
  mfg_presets ||--o{ mfg_preset_revisions : revises
  mfg_preset_revisions ||--o{ mfg_needle_assignments : mappedBy
  mfg_instruction_revisions ||--o{ mfg_operations : steps
  mfg_operations ||--o{ mfg_operation_presets : usesPreset
  mfg_operation_presets }o--|| mfg_preset_revisions : pins
```

## 5. Revision control

### Lifecycle

```mermaid
stateDiagram-v2
  [*] --> draft
  draft --> in_review
  in_review --> draft
  in_review --> approved
  approved --> superseded
  draft --> archived
  in_review --> archived
  superseded --> archived
```

| Status | Editable content | Who moves it |
|---|---|---|
| `draft` | Yes | `mfg.edit` |
| `in_review` | No. Return to draft to change content | `mfg.edit` submits. `mfg.approve` returns or approves |
| `approved` | No | `mfg.approve` |
| `superseded` | No | Set by the system when a newer revision of the same master is approved |
| `archived` | No | `mfg.edit` from draft or review. `mfg.admin` from superseded |

Approved, superseded, and archived rows reject updates to content columns. A database trigger allows only the transition `approved` to `superseded` (status and a pointer), plus `superseded` or `archived` bookkeeping columns. The application uses the same rule so the API returns 409 before the trigger.

`in_review` is frozen the same way, except the return to `draft` is allowed. Review comments can be a note column updated only while `in_review` if that is useful. Content tables (pieces, color steps, BOM lines, file links) are writable only while the parent revision is `draft`.

### Creating the next revision

1. Copy the master pointer and revision columns into a new row with a new label and status `draft`.
2. Copy child rows (pieces, piece sizes, operations, color steps, BOM lines, file links) onto the new revision id.
3. File links copy the same `file_version_id`. They do not clone bytes. Replacing a file means uploading a new file version and pointing the draft link at it.
4. The previous approved revision stays `approved` until the new one is approved. Approval then sets the previous row to `superseded`.

Historical relationships remain on the old revision id. Nothing is rewritten in place.

### What an approved product revision pins

An approved `mfg_product_revisions` row is the bundle. It references exact versions, not masters:

| Need | Pin |
|---|---|
| Patterns | `mfg_product_revision_patterns.pattern_revision_id` |
| Instructions | `mfg_product_revision_instructions.instruction_revision_id` |
| Embroidery and other decoration | `mfg_design_placements.design_revision_id` |
| Machine presets | `mfg_operation_presets.preset_revision_id` on operations of the pinned instruction revision |
| Files | `mfg_file_links.file_version_id` on the product revision, pattern revision, design revision, and operations |
| Materials, thread, pieces, subassemblies | `mfg_bom_lines` on the BOM whose `product_revision_id` is this revision |
| Subassembly design | `subassembly_revision_id`, which must itself be `approved` before the parent can be approved |
| Costs | `unit_cost_snapshot` and `rolled_up_cost` written at approval |

Approval checks, and refuses the transition when any pin is missing or not approved:

- Every linked pattern, instruction, design, preset, and file version is `approved`.
- Every subassembly revision is `approved`.
- The BOM has no dangling line types.
- Required master-source files declared by design (for example a stitch file on an embroidery design) are present. The required set is by method: embroidery needs a `stitch_file` link; dye-sub and laser need their production file link when the operation spec exists. The first release can warn. A later setting can make the warning blocking. That strictness is an open decision in section 15.

Material and thread variants are not revisioned documents. Their identity is stable. What the approved product used is the variant id plus the cost and description snapshots on the BOM line. A later cost row with a new `effective_from` does not change an approved rollup.

## 6. File storage

### Layout

Environment variable `MFG_STORAGE_ROOT` points at a directory outside the repository and outside any `StaticFiles` mount. Compose mounts it into the API container at a fixed path such as `/var/lib/hoodoo/mfg`. The directory is not under `/3d`, `/data`, `/assets`, or the Git work tree. It is not served by nginx as a public alias.

Object name:

```text
{sha256[0:2]}/{sha256}
```

`storage_key` must match `^[a-f0-9]{2}/[a-f0-9]{64}$`. The original filename is a column only. It is never joined into the path. The download response sets `Content-Disposition` from a sanitized display name after authorization.

Writes stream to a temp file in the storage root, hash while writing, then rename into the content-addressed path. A second upload of the same bytes reuses the path and still creates a new `mfg_file_versions` row when the version is a new revision. Deduplication is optional and can wait. The unique key is the version row, not the hash.

### Limits and types

Limits are per category in application config, not the shop’s 16 MB artwork cap and not the 50 MB GLB cap.

| Category | Typical extensions | First-release handling |
|---|---|---|
| `clo3d` | `.zprj`, `.glb`, `.gltf` plus sidecar note | Store and checksum. GLB preview can use the existing Three.js viewer through an authorized blob URL later |
| `dxf` | `.dxf` | Store. Optional later parse with `dxf_astm.py` |
| `svg` | `.svg` | Store. SVG is treated as an attachment, not inlined HTML |
| `pdf` | `.pdf` | Store. Preview metadata can record page count later |
| `lightburn` | `.lbrn`, `.lbrn2` | Store |
| `embroidery_stitch` | `.dst`, `.emb`, `.pes`, and the shop’s other stitch types once listed | Store. Stitch count stays a column entered or parsed later |
| `raster` | `.png`, `.jpg`, `.webp`, `.tif` | Store. Pillow can fill `preview_meta` when the file is within a safe decode size |
| `vector` | `.svg`, `.ai`, `.eps` | Store. Do not execute or render untrusted vector content in the first release |
| `photograph` | raster types | Store |
| `video` | `.mp4`, `.mov`, `.webm` | Store. Transcoding is later |
| `document` | `.pdf`, `.txt` | Store |

MIME is taken from a server-side allow-list for the category, checked against a short magic-byte sniff where the format has one. The client `Content-Type` is not trusted.

`file_role` separates master source from derived production files. A CLO project and the DXF exported from it are two file versions, linked with `master_source` and `derived_production`. The derived link does not require byte-level proof of derivation in the first release. The relationship label is the record.

### Authorization and deletion

Every download goes through `GET /api/mfg/files/versions/{version_id}/content`. The handler checks `mfg.view` or `mfg.files`, loads `storage_key` from the row, resolves the path, and requires the resolved path to stay inside `MFG_STORAGE_ROOT`. A key that contains `..` fails the regex and never reaches the filesystem.

There is no public URL, no cookie-only static mount, and no listing of the directory.

Deletion is a soft `deleted_at` on a draft or archived version that has no `mfg_file_links` row. Foreign keys use `ON DELETE RESTRICT`. The API returns 409 when a link exists. Approved and released versions cannot be soft-deleted. Bytes are removed only by an admin maintenance action after the row is unlinked and archived, and that action is out of the first release. Staff delete means “unlink from this draft,” which deletes the link row, not the blob, when any other link remains.

### Backup

The private directory needs the same backup policy as the Postgres volume. Database dumps restore metadata and checksums. They do not restore bytes. Git remains the backup for shop source and the existing committed GLBs. New manufacturing masters do not get committed. Section 15 asks for the actual backup destination.

### Shop dye-sub files

Customer artwork remains in `dyesub_art`, `screenprint_art`, and `embroidery_art`. Promoting a customer image into a manufacturing master is an explicit copy into the private store, with a new checksum and a new file version. The job blob is left as the customer record.

## 7. Permission matrix

A manufacturing request requires both:

1. An active user whose shop `role` is `staff` or `admin` (existing JWT dependency).
2. A manufacturing permission from `mfg_user_roles`.

Shop `admin` does not silently bypass the manufacturing checks. Bootstrap may insert an `mfg_admin` grant for the existing bootstrap staff user so the first operator can assign roles. That grant is a row, and it can be removed.

`mfg.admin` includes every permission below.

| Action | view | edit | approve | files | inventory | costs | equipment | production | admin |
|---|---|---|---|---|---|---|---|---|---|
| Open manufacturing pages and read libraries | yes | | | | | | | | yes |
| Create and edit drafts | | yes | | | | | | | yes |
| Submit and return reviews | | yes | yes | | | | | | yes |
| Approve revisions | | | yes | | | | | | yes |
| Upload, replace, and download files | | | | yes | | | | | yes |
| Adjust stock, lots, receipts | | | | | yes | | | | yes |
| See unit costs and rollups | | | | | | yes | | | yes |
| Edit machines, service records, presets | | | | | | | yes | | yes |
| Release production and packets | | | | | | | | yes | yes |
| Manage roles and storage settings | | | | | | | | | yes |

Download requires `mfg.files` or `mfg.view`. View can download because production staff must open the files they are allowed to see. If view-without-download is required, split `mfg.download` before implementation. That split is open in section 15.

Cost fields are omitted from JSON unless the caller has `mfg.costs` or `mfg.admin`.

Customers, anonymous sessions, and the public site receive 404 on `/api/mfg` and on `/manufacturing` pages. 404 is used instead of 403 so the module is not advertised.

Preset edits require `mfg.equipment` and `mfg.edit`. Inventory movements require `mfg.inventory`. Editing a BOM draft requires `mfg.edit`. Seeing the rolled-up money requires `mfg.costs`.

## 8. Proposed API routes

Prefix `/api/mfg`. JSON. Authentication is the existing bearer token. Responses are 401 when the token is missing and 404 when the user lacks manufacturing access. Writes send the existing session CSRF token when the call is cookie-authenticated from the staff UI. The first implementation can accept bearer-only, matching `require_staff`, and add CSRF for cookie writes the same way `/admin/config` does.

Identifiers are uuids. List routes accept `q`, `status`, `limit`, and `offset`.

### First release

| Method | Path | Permission |
|---|---|---|
| GET | `/api/mfg/me` | any manufacturing grant |
| GET, POST | `/api/mfg/roles` | admin for POST |
| POST, DELETE | `/api/mfg/users/{user_id}/roles/{role_id}` | admin |
| GET | `/api/mfg/units` | view |
| GET, POST, PATCH | `/api/mfg/locations` | view, edit |
| GET, POST, PATCH | `/api/mfg/suppliers` | view, edit |
| GET, POST | `/api/mfg/files` | view, files |
| POST | `/api/mfg/files/{file_id}/versions` | files |
| GET | `/api/mfg/files/versions/{version_id}` | view |
| GET | `/api/mfg/files/versions/{version_id}/content` | view |
| POST | `/api/mfg/files/versions/{version_id}/status` | approve for approval, edit to submit |
| DELETE | `/api/mfg/file-links/{link_id}` | files, draft subject only |
| GET, POST, PATCH | `/api/mfg/product-categories` | view, edit |
| GET, POST, PATCH | `/api/mfg/products` | view, edit |
| GET, POST | `/api/mfg/products/{id}/revisions` | view, edit |
| POST | `/api/mfg/product-revisions/{id}/status` | edit or approve |
| GET, PUT | `/api/mfg/product-revisions/{id}/patterns` | view, edit |
| GET, PUT | `/api/mfg/product-revisions/{id}/instructions` | view, edit |
| GET, POST | `/api/mfg/products/{id}/variants` | view, edit |
| GET, PUT | `/api/mfg/products/{id}/retail-links` | edit |
| GET, POST, PATCH | `/api/mfg/crosswalks` | view, edit |
| GET, POST | `/api/mfg/patterns` and `.../revisions` | view, edit |
| GET, PUT | `/api/mfg/pattern-revisions/{id}/pieces` | view, edit |
| GET, POST, PATCH | `/api/mfg/materials` and variants, fabric specs, supplier parts | view, edit |
| GET | `/api/mfg/materials/{id}/where-used` | view |
| POST | `/api/mfg/inventory/transactions` | inventory |
| GET | `/api/mfg/inventory/lots` | inventory |
| GET, POST | `/api/mfg/costs` | costs for read and write |
| GET, POST | `/api/mfg/thread-manufacturers`, lines, colors, variants, substitutions | view, edit |
| GET, POST | `/api/mfg/designs` and revisions, color steps, placements, needles | view, edit |
| GET, POST | `/api/mfg/machines`, service records, presets and revisions | equipment plus edit |
| GET, POST | `/api/mfg/instruction-sets` and revisions, operations, specs | view, edit |
| GET, PUT | `/api/mfg/product-revisions/{id}/bom` | view, edit. Costs redacted |
| GET | `/api/mfg/threads/{id}/where-used` | view |
| GET | `/api/mfg/patterns/{id}/where-used` | view |

Status routes accept `{ "status": "in_review" }` and enforce the lifecycle. They are the only way to approve.

Where-used reads foreign keys: BOM lines, operation materials, design color steps, needle assignments, and placements. The first release includes these three routes because the schema supports them. A single global search box waits.

### Later

| Method | Path | Permission |
|---|---|---|
| CRUD | `/api/mfg/production-orders` and items | production |
| CRUD | `/api/mfg/travelers` and step completion | production |
| POST | `/api/mfg/travelers/{id}/labor` | production |
| POST | `/api/mfg/inspections` | production |
| POST | `/api/mfg/product-revisions/{id}/packets` | production |
| POST | `/api/mfg/packets/{id}/release` | production |
| GET | `/api/mfg/search?q=` | view |

Packet release writes `snapshot` with the product revision id, pattern revision ids, instruction revision id, design revision ids, preset revision ids, file version ids, BOM lines, and cost snapshot. It then sets status `released`. The trigger blocks further updates except `released` to `void` by `mfg.admin`, and void does not edit the snapshot.

## 9. Frontend navigation

New staff pages, same visual language as `admin.html` (`styles.css`, `HoodooApi`, `staff-gate.js`). Add a Manufacturing item in `js/auth-nav.js` only when `/api/mfg/me` succeeds. Do not add it to customer pages, the suit builder, or the public header.

Page path `/manufacturing` is added to the staff-only prefix list in `staff_pages.py`. The page shell being staff-gated is not the authorization. The API is.

| Nav item | First release | Contents |
|---|---|---|
| Products | yes | Masters, categories, variants, revisions, retail and catalog crosswalks, subassemblies |
| Patterns | yes | Masters, revisions, pieces, sizes, grain, seam allowance, physical location |
| Files | yes | Upload, version list, checksum, download, links |
| Materials | yes | Categories through hardware and consumables, suppliers, lots, reorder |
| Thread | yes | Manufacturer, line, color number, size, substitutions, stock |
| Designs | yes | Embroidery, screen, dye-sub, emboss. Sequence separate from needles |
| Equipment | yes | Machines, manuals, presets, service records |
| Instructions | yes | Operations, dependencies, specs, photos |
| BOM | yes | Lines, waste, rollup when the user may see cost |
| Production | later | Orders, travelers, packets. The nav item stays hidden until that phase |

Revision screens show status and disable inputs when the revision is not `draft`. Approve is a separate button for users with `mfg.approve`.

## 10. Migration sequence

Current head: `f9b8ce54fd23`. Each step is one revision. No step alters shop tables.

| Order | Revision contents | Release |
|---|---|---|
| 0 | Application-only mapping of existing `carts.fulfillment` and `orders.fulfillment`, `shipping_amount`, `total` if the live database already has them. Confirm with a read-only column check first. Add columns only if they are absent, using the same definitions as `d9e5b3c4a1f6`. No workflow change | Prerequisite, separate from manufacturing features |
| 1 | Permissions, roles, grants, units, storage locations, suppliers, file categories | First |
| 2 | `mfg_files`, `mfg_file_versions`, `mfg_file_links`, immutability trigger | First |
| 3 | Product categories, products, sizes, colorways, variants, revisions, retail links, crosswalks | First |
| 4 | Patterns, pieces, piece sizes, pattern locations, product-pattern pins | First |
| 5 | Materials, fabric specs, component attributes, conversions, costs, reorder, lots, transactions | First |
| 6 | Thread manufacturers through substitutions | First |
| 7 | Designs, color steps, placements, hoops, stabilizers, needle assignments, embroidery settings | First |
| 8 | Machines, attachments, needles, service records, presets | First |
| 9 | Instruction sets, operations, dependencies, specs including dye-sub, quality requirements, instruction pins | First |
| 10 | BOMs and lines, approval trigger that writes cost snapshots | First |
| 11 | Production orders through packets | Later |

Triggers land in the revision that creates the table they guard. Seed units, permissions, roles, file categories, material categories, and machine categories in the revision that creates them. Seed crosswalk keys in revision 3 as unmatched rows so staff can attach products without retyping external ids.

`ensure_legacy_schema()` is not the place for `mfg_` tables. Alembic is the only path. That function currently duplicates shop decoration tables and should be left alone in the manufacturing work.

## 11. Implementation phases

**Phase 0, separate.** Map the fulfillment columns on the existing Cart and Order models after a read-only check of the live database. Do this so cart and order code match the database. Do not change pricing, status values, or pack routes.

**Phase 1.** Migrations 1–2, storage root, download authorization, file upload. Empty manufacturing page that only loads `/api/mfg/me`.

**Phase 2.** Migrations 3–4 and the product and pattern screens, including crosswalks.

**Phase 3.** Migrations 5–6 and material, inventory, and thread screens. Decimal quantities end to end.

**Phase 4.** Migrations 7–10 and designs, equipment, instructions, and BOMs. Revision approve path with pin checks.

**Phase 5, later.** Migration 11, production UI, packet snapshot and zip, QR, global search.

**Dropbox connection, current gate.** Finish the connection, root selection, file linking, sync, approved-file archive, and encrypted backup already written for development. That work is not on production. Folder automation does not start until this gate is connected and the owner has approved deployment.

**Folder templates, after that gate.** Section 16. Standardized manufacturing, branding-customer, and product directories. No production deployment and no reorganization of existing Dropbox files until the owner approves a specific tree.

Shop configurators, `data/catalog.json`, `data/materials.json`, decoration JSON, and customer job routes are not edited in phases 1–4. A crosswalk is a manufacturing row that names their ids.

## 12. Existing code to reuse

| Existing piece | Use |
|---|---|
| `require_staff` and JWT in `deps.py` | First gate before manufacturing permissions |
| `users` and password reset | Same accounts |
| `staff_pages.py` and `js/staff-gate.js` | Hide `/manufacturing` from customers |
| `js/api.js` | Bearer calls |
| `admin.html` layout and `styles.css` | Staff page shell |
| Admin configurator CSRF pattern | Cookie writes |
| GLB chunked upload in `admin_config.py` | Streaming write and size cap, pointed at the private root and a larger per-category limit |
| `dxf_astm.py` | Later import of cut and sew geometry into `mfg_pattern_piece_sizes` |
| `data/materials.json` color names | Optional seed for fabric color chips, not a stock ledger |
| Decoration JSON `vendor` and `model` | Optional seed text for suppliers and component names |
| `decoration.py` | Leave on the quote pages. Manufacturing cost is `mfg_material_costs`, not the sell-price matrix |
| `dyesub_pack.py` | Leave for customer jobs. A later packet builder may call the same renderer with manufacturing piece rows |
| Three.js | Authorized preview of GLB versions later |

Do not reuse `product_variants.inventory`, `*_art.data`, or `/3d` static hosting.

## 13. Integration conflicts

| Discovery conflict | Handling | Blocks manufacturing? |
|---|---|---|
| Cart and Order ORM omit fulfillment columns that Alembic and the routers use | Phase 0 maps the columns that already exist. No shop behavior change. Confirm the live database before writing a migration | Blocks healthy cart and order runtime. Does not block creating `mfg_` tables. Do it before relying on the app during manufacturing work |
| Three product catalogs and mismatched ids | `mfg_products` plus `mfg_retail_links` and `mfg_catalog_crosswalks`. Staff match rows. No merge | No |
| Customer artwork stored as `bytea` on jobs | Manufacturing files are a different table and disk. Promotion is an explicit copy | No |
| `/3d` is visible to every logged-in customer | New files never go there. Tightening `/3d` is a shop security change and stays out of this project unless requested | No, as long as the new store is private |
| Retail inventory means units for sale, including placeholder 999 counts | Material stock is `mfg_inventory_lots` only | No |
| Dye-sub packs require admin. Screen and embroidery packs require staff | Existing routes stay. New downloads use the manufacturing matrix | No |
| Nest spec says TIFF. The pack writer emits PNG. Bleed note still questions 0.25 in vs 4 mm | Record the chosen values on `mfg_dyesub_specs`. Leave `dyesub_pack.py` and `data/dye-sub-print.json` unchanged until the shop asks | No |
| Large GLBs committed in Git, including a Hockey file over the 50 MB admin cap | New masters go to `MFG_STORAGE_ROOT` with per-category limits. Existing GLBs stay where they are | No |
| No backup script for Postgres | Manufacturing adds a second store that must be backed up with the database. The procedure itself is an unresolved decision | Operational risk, not a schema blocker |
| Category delete cascades shop products | Retail link uses ON DELETE SET NULL so a shop delete does not destroy the manufacturing product | No |
| Free-text shop order status | Production statuses are a separate CHECK list on `mfg_production_orders` | No |

Nothing in the manufacturing migrations rewrites shop rows.

## 14. Risks

- The live database was not inspected. Phase 0 is a check, not an assumption.
- Polymorphic `mfg_file_links.subject_id` can dangle if a draft subject is deleted without deleting links. Draft delete must remove links in the same transaction. Approved subjects cannot be deleted.
- JSON settings on presets and embroidery machines can become an untyped bucket. Keep color sequence, quantities, and costs in columns. Review new JSON keys before adding them.
- Cost rollup cycles through subassemblies. Approval must reject a cycle.
- Content-addressed storage means a leaked disk is a leaked file even without the database. Disk permissions should allow only the API user.
- Video and CLO project files will be large. The API process must stream them and must not load them into a `bytea` or a single byte string.
- SVG and PDF previews can carry active content. The first release downloads them as attachments and does not render SVG inline.
- Two unit systems on one BOM will be wrong if a conversion factor is missing. Approval should fail a line whose units cannot convert to the cost unit.
- Granting every shop admin `mfg.admin` by default would mix storefront administration with manufacturing approval. The bootstrap grant should be one known user.
- Leaving customer decoration and manufacturing designs side by side will confuse staff unless the UI names them differently: “Customer job” versus “Design master”.

## 15. Unresolved decisions

1. Should the bootstrap shop admin receive `mfg_admin` automatically, or should the first grant be a named person?
2. May `mfg.view` download files, or is download a separate permission?
3. Are missing stitch files and missing dye-sub production files a warning or a failed approval?
4. Which stitch extensions are in the first allow-list beyond DST and EMB?
5. What byte caps are acceptable for CLO projects, video, and LightBurn?
6. Where will `MFG_STORAGE_ROOT` and Postgres be backed up, and how often?
7. Should pattern dimensions imported from the male-jacket DXF stay in millimetres, or be stored in inches because the shop pack uses inches?
8. Is a subassembly always its own `mfg_products` row, including things that are never sold (a collar stand, a bound zipper)?
9. Does one product revision cover every size and colorway, or do size runs need their own revisions?
10. Should QR codes, when added, encode the product revision id, the traveler id, or both?
11. Is production allowed to consume a material that is not on the approved BOM, or only BOM lines?
12. Confirm the dye-sub production standard separately from this schema: 0.25 inch or 4 mm bleed, and PNG or TIFF nests. The manufacturing spec row can store either answer.
13. Are the empty `production/cut-files` and `production/color-files` directories still wanted? The private store replaces them for new files.
14. Should where-used in the first release include file versions, or only materials, thread, and patterns?

Until these are answered, the schema above is the proposal to review. No migration should be generated from it until the open items that change keys are settled: items 8 and 9 change product structure, and item 2 changes the permission seed.

## 16. Dropbox folder roadmap

This section is the folder standard. It is not implemented. The current Dropbox integration (connect, roots, link, sync, approved archive, and the separate backup app) has to be finished and deployed with owner approval before any product or customer folder is created. Do not reorganize files that already exist in Dropbox unless the owner approves that exact change.

Automated backups stay in the Hoodoo Backups app folder. They are not created inside the working manufacturing tree.

### Master directories

These folders sit under the configured manufacturing root:

- `01 - Branding`
- `02 - Products`
- `03 - Material Library`
- `04 - Design Library`
- `05 - Equipment`
- `06 - Production`
- `07 - Business`
- `08 - Marketing`
- `09 - Templates`
- `10 - Incoming Files`
- `99 - Archive`

`07 - Business` holds financial records and is limited to users with `mfg.costs`. Customer-specific branding folders are limited to users allowed to see that customer’s manufacturing files. `99 - Archive` is historical. It is not the protected copy of an approved release.

### Branding customer template

Each branding customer can receive this structure:

- `01 - Artwork`
- `02 - Embroidery`
- `03 - Screen Printing`
- `04 - Dye Sublimation`
- `05 - CLO3D`
- `06 - Laser Cutting & Engraving`
- `07 - Embossing & Patches`
- `08 - Products`
- `09 - Approvals`
- `10 - Orders & Projects`
- `11 - Photography`
- `99 - Archive`

Template version 1 also nests these directories where that work lives. Administrators can change the nesting because the template is stored in PostgreSQL, not in frontend JavaScript.

| Parent | Nested directories |
|---|---|
| `01 - Artwork` | `01 - Original Artwork`, `02 - Native Design Files`, `03 - Approved Artwork`, `99 - Historical Revisions` |
| `02 - Embroidery` | `01 - Machine Production Files`, `02 - Thread Charts`, `03 - Placement Specifications`, `04 - Approved Artwork`, `99 - Historical Revisions` |
| `03 - Screen Printing` | `01 - Machine Production Files`, `02 - Placement Specifications`, `03 - Approved Artwork`, `99 - Historical Revisions` |
| `04 - Dye Sublimation` | `01 - Machine Production Files`, `02 - Placement Specifications`, `03 - Approved Artwork`, `99 - Historical Revisions` |
| `05 - CLO3D` | `01 - Native Design Files`, `02 - Approved Artwork`, `99 - Historical Revisions` |
| `06 - Laser Cutting & Engraving` | `01 - Machine Production Files`, `02 - Placement Specifications`, `99 - Historical Revisions` |
| `07 - Embossing & Patches` | `01 - Machine Production Files`, `02 - Placement Specifications`, `03 - Approved Artwork`, `99 - Historical Revisions` |

### Manufacturing product template

Each manufacturing product can receive this structure:

- `01 - Product Specifications`
- `02 - Artwork & Branding`
- `03 - CLO3D`
- `04 - Patterns`
- `05 - Cutting`
- `06 - Embroidery`
- `07 - Screen Printing`
- `08 - Dye Sublimation`
- `09 - Embossing & Engraving`
- `10 - Materials & Components`
- `11 - Manufacturing Instructions`
- `12 - Variants`
- `13 - Equipment & Settings`
- `14 - Quality Control`
- `15 - Packaging`
- `16 - Photography & Marketing`
- `17 - Costing & Pricing`
- `18 - Research & Development`
- `19 - Approved Releases`
- `99 - Archive`

`17 - Costing & Pricing` requires `mfg.costs`. `19 - Approved Releases` is the protected release archive described below.

Template version 1 nests the same working kinds under the product folders that use them: original artwork, native design files, machine production files, thread charts, placement specifications, approved artwork, and historical revisions. Pattern, cutting, CLO, material, and instruction folders also get one working directory and `99 - Historical Revisions`. A product category may use a customized template that adds or removes optional directories. Required directories stay in the category template unless an administrator edits that template version.

### Template records

Folder names are not hardcoded in JavaScript. PostgreSQL stores versioned templates:

- `mfg_folder_templates` — code, display name, subject (`master`, `branding_customer`, `product`, or `product_category`), version number, draft or published status.
- `mfg_folder_template_dirs` — parent directory, exact name, sort order, required or optional, file category suggested by that path, and whether the directory is cost-restricted or a protected release folder.
- `mfg_folder_bindings` — the product, customer, or variant; the Dropbox folder id and path; the template version applied; directories already confirmed.
- `mfg_folder_runs` — each create attempt, including partial progress and the last error, so a retry continues rather than starting over.

An administrator with `mfg.admin` can create and edit templates, add and remove directory definitions, mark directories required or optional, nest directories, preview the tree, and apply a template to an existing folder. Applying a template creates only directories that are missing. A product category can point at its own published template; otherwise the product uses the default product template.

Preview does not call Dropbox. Creation uses the manufacturing Dropbox app and refuses any path outside a configured root.

### Creating and linking folders

When someone creates a manufacturing product or a branding customer, the form offers two choices: create a new structure from a template, or link an existing Dropbox directory. The chosen template is stored with the Dropbox folder id and path.

Creation is idempotent. A directory that already exists at that path is kept, including its current name and contents, and its Dropbox id is recorded. Nothing is moved, renamed, overwritten, or deleted. A second attempt after a partial failure creates only the directories that were not confirmed. Duplicate directory rows are rejected by the parent id plus the normalized name.

Sync detects files added under a linked folder. The file’s category comes from the template directory that contains it. A person with `mfg.files` can override that category. The override is kept when the file is still the same Dropbox id.

### Variants and shared libraries

A variant inherits the product’s shared specifications and linked files. A variant directory is created only when that variant needs its own files. Those directories live under `12 - Variants` and are named for a size, colorway, configuration, or custom option. Shared masters are not copied into every variant.

Reusable artwork, patterns, material specifications, thread charts, and equipment files live once in `03 - Material Library`, `04 - Design Library`, or `05 - Equipment`. Products and customers link to that authoritative file. A customer-specific change is a new file in the customer folder, not a silent edit of the shared master.

### Releases and existing files

Approving a production release copies the exact approved bytes into `19 - Approved Releases` and into the local checksummed archive. The working Dropbox file can keep changing. The release copy is a separate object, addressed by its checksum and Dropbox rev, and it is not replaced by a later sync. Dropbox revision history is not the only recovery copy.

Existing Dropbox trees are left where they are until the owner approves a link or a template application. Linking records the folder. It does not rename it to match the template and it does not move the files already inside it.
