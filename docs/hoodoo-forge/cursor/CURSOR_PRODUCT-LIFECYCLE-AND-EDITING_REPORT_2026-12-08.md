# Product lifecycle stages and owner editing — report (2026-12-08)

Prompt: `CURSOR_PROMPT_HF-PRODUCT-LIFECYCLE-AND-EDITING_2026-12-08_6e50.md`  
Branch: `cursor/forge-lifecycle-stages` (`hoodoo-p17`)

## Step 0 — Before migration (summary)

| UI concept | Storage (pre-change) |
|------------|---------------------|
| Tabs: Web concept, All, Permanent, Provisional, Planned, Assets | `GET /api/mfg/registry/library` → `kind`: permanent / provisional / planned / asset |
| Web concept badge | `mfg_product_sizing.preview_status`, `sizing_meta.concept_preview` (not lifecycle) |
| Old lifecycle values | `mfg_products.lifecycle_stage` with legacy CHECK (design, prototyping, testing, …) |
| Permanent vs provisional ID | `mfg_registry_products` vs `mfg_registry_provisional` |
| Owner gate | `User.role == admin` or `settings.mfg_owner_email` (`is_forge_owner` / `forge_owner` on `/api/mfg/me`) |

## Migration (additive)

- **`d3e4f5a6b7c8_forge_lifecycle_stages.py`** — `stage_changed_at`, `stage_changed_by`, `audience_for`, `id_category_mismatch`, `mfg_product_change_log`, six-stage CHECK, SQL map from legacy stages.
- **`e6f7a8b9c0d1_apparel_line_attributes.py`** — apparel attribute columns (separate; does not drop lifecycle).

**Production Alembic:** `e6f7a8b9c0d1` applied.

### Old → new lifecycle (SQL on upgrade)

| Old | New |
|-----|-----|
| design, prototyping, pre_production | in_work |
| testing | sample |
| approved_for_production, ready_for_sale, active_production | production |
| discontinued | archived |

Library tab kinds are **not** stages; UI filters on `lifecycle_stage`. ID status is **derived** at read time: Permanent / Provisional / Unassigned.

## Delivered

- **Products library:** tabs Concept → Archived + All; per-tab counts (`lifecycle_counts`); category filter; ID status filter; “Show archived” on All; **Assets** via `?view=assets`.
- **Pills:** lifecycle colours + ID status badge; **ID / category mismatch** when permanent ID prefix ≠ registry category.
- **Owner edit:** `PATCH /api/mfg/products/{id}/forge-owner-edit` (reason required); change log `GET .../change-log`; Production only from Sample + owner checkbox; leaving Production → On Hold or Archived only.
- **Seed:** `scripts/seed_apparel_lifecycle.py` → `seed_apparel_lifecycle()` including **INTAKE-APP-0036** → `ASSET_NOT_PRODUCT`.
- **Tests:** `backend/tests/test_forge_lifecycle.py`.

## Seed table match (owner list)

Implemented in `APPAREL_LIFECYCLE_SEED` (`forge_lifecycle.py`). BATCH-01 raglans use permanent IDs TSH-006–012. BATCH-02 allocations (TSH-013–022, HDY-002/003) added to seed with **in_work** where the owner intake rows specify In Work.

| Not matched / notes |
|---------------------|
| **INTAKE-APP-0003** — merged into TSH-005; no separate product row. |
| **INTAKE-APP-0035** — provisional register only (`on_hold` on record); no `mfg_products` row. |
| **INTAKE-APP-0040–0062** — oversized jersey line (not in owner seed table); remain **concept** via default. |
| **INTAKE-APP-0023–0028** — registry intake IDs may differ from product line codes; matched via permanent POL/SWT rows in seed. |

Re-run seed after BATCH-02 allocations to apply in_work stages:

```bash
docker exec hoodoo_api bash -c 'cd /app && PYTHONPATH=/app python3 scripts/seed_apparel_lifecycle.py'
```

## Non-apparel

Registry products with `classification.category <> 'APP'` normalized to **concept** with change-log reason `Initial lifecycle stage (owner list 2026-12-08)`.

## Acceptance checklist

| Requirement | Status |
|-------------|--------|
| Seven lifecycle tabs + counts; ID filter | Done (`products.js`, `mfg_registry.library`) |
| Owner edit + change log | Done |
| Production gate server-side | Done |
| Category change keeps permanent ID + mismatch badge | Done |
| No deletes / no ID renumbering | Done |
| 0036 not a lifecycle product | Done (Assets) |

## Deploy

Merge `cursor/forge-lifecycle-stages` and run `tools/forge-deploy/deploy.sh` so `products.js`, `forge_lifecycle.py`, and routers stay aligned with the DB (hot-copy was used during development).