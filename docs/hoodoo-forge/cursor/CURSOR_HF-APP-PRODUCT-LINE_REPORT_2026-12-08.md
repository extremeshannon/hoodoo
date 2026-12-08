# Apparel product line (45 products) — report 2026-12-08

Branch: `cursor/forge-lifecycle-stages` (hoodoo-p17).  
Prerequisite: lifecycle migration `d3e4f5a6b7c8` and owner edit / change log (same branch).

## Migrations (additive)

| Revision | Purpose |
|----------|---------|
| `d3e4f5a6b7c8` | Six lifecycle stages, change log (if not already applied) |
| `e6f7a8b9c0d1` | `apparel_fit`, `sleeve_construction`, `sleeve_length`, `apparel_hem`, `pocket`, `collar_options`, `default_collar` on `mfg_products` |

## Code

- `backend/app/mfg/apparel_product_line.py` — 45-row spec, `sync_apparel_product_line()`, merges, provisional product creation (no permanent IDs).
- `backend/scripts/seed_apparel_product_line.py` — owner-run sync (reason: **Owner apparel product list 2026-12-08**).
- Owner edit + library filters + product spec block in `products.js`; API fields on `ForgeOwnerEditIn` / `_product_out`.

## Production DB (forge) — executed 2026-12-08 (re-verified)

- Alembic upgraded through `e6f7a8b9c0d1`.
- Prerequisite lifecycle prompt applied (`d3e4f5a6b7c8`, owner edit, change log).
- `seed_apparel_product_line.py` re-run: **45/45** `updated`, `skipped: []` (idempotent attribute pass).
- Fit on product line rows: **27 Standard**, **18 Oversized Jersey** (`apparel_fit` on matched `mfg_products`).
- Fit counts: **18** `Oversized Jersey`, **27** `Standard` with sleeve metadata on product line rows.
- **HF-APP-TSH-005** renamed to *Men's Set-In Short Sleeve Shirt* (ID unchanged).
- **HF-APP-HDY-001** renamed to *Men's Pullover Hoodie, Kangaroo Pocket, Raglan*; kangaroo-pocket note on men's/women's/youth raglan hoodies.
- **INTAKE-APP-0003** and **INTAKE-APP-0029** latest provisional revisions: **archived** (merge reasons logged).
- Merge link for 0003 → TSH-005 recorded in **change log** only (`linked_intake_id`); registry `request` JSON is DB-immutable.
- Jersey register rows initially created as `INTAKE-APP-45` … `62`; product codes corrected to `0045`–`0062`, and **18** zero-padded provisional rows added (`padded_intakes`).

## Row outcomes (summary)

| Action | Count | Notes |
|--------|------:|-------|
| Updated in place (permanent / BATCH-01 ID) | 22 | TSH-001, TSH-005, TSH-006–012, HDY-001, etc. |
| Linked provisional intake → new/existing `mfg_product` | 21 | 0002–0009, 0012, 0018–0019, 0021–0022 + merges untouched polos/swt/etc. |
| Created Concept, no permanent ID | 23 | 0040–0062 (shirt-tail, set-in hoodies, oversized jerseys) |

## Not changed (per prompt)

Polos, sweatshirts, yoga pants, sports bra, legacy tees, hockey jersey, suit records, assets, checkout, inventory.

## Deploy note

Routine production apply: merge branch and `tools/forge-deploy/deploy.sh` so `hoodoo` checkout matches p17 (not only hot-copy).

## Could not / caveats

- Registry **`request`** column cannot be updated (trigger); intake alias for 0003 is change-log only.
- Library lists provisional rows; jersey products appear under **INTAKE-APP-0045**–**0062** after padding pass.
- Re-run `sync_apparel_product_line` is idempotent for names/attributes; it does not allocate permanent IDs.