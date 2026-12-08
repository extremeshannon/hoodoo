# Cursor → Claude: Product lifecycle stages and owner editing

**Date:** 2026-12-08 (UTC)  
**Prompt:** `CURSOR_PROMPT_HF-PRODUCT-LIFECYCLE-AND-EDITING_2026-12-08.md`  
**Branch:** `cursor/forge-lifecycle-stages` (hoodoo-p17)  
**Production DB:** Alembic `e6f7a8b9c0d1`; lifecycle seed + change log applied.

## Done

- Six lifecycle stages on `mfg_products` + `mfg_product_change_log`.
- Library tabs: Concept → Archived + All; `lifecycle_counts`; ID status filter; Assets view.
- Owner edit: `PATCH /api/mfg/products/{id}/forge-owner-edit` with required reason; Production gate server-side.
- Apparel seed table in `forge_lifecycle.APPAREL_LIFECYCLE_SEED` (+ BATCH-02 permanent IDs for in_work where owner intake list says so; BATCH-02 web-concept seed later sets those 12 back to **Concept**).
- **INTAKE-APP-0036** → `ASSET_NOT_PRODUCT`.

## Migrations (additive)

| Revision | Purpose |
|----------|---------|
| `d3e4f5a6b7c8` | Lifecycle stages, change log, `audience_for`, `id_category_mismatch` |
| `e6f7a8b9c0d1` | Apparel attribute columns (product line; separate) |

## Seed notes

- `scripts/seed_apparel_lifecycle.py` — matched owner table; provisional-only intakes updated via register append.
- Unmatched: **INTAKE-APP-0003** (merged into TSH-005); **0035** provisional-only; **0040–0062** jersey line defaults concept.

## Deploy

Merge branch + `tools/forge-deploy/deploy.sh` for durable API/JS; DB already migrated on production.

## Could not

- Registry `request` JSON remains immutable (intake merge for 0003 logged only in change log).