# Forge product lifecycle stages — implementation report (2026-12-08)

Branch: `cursor/forge-lifecycle-stages` in `hoodoo-p17`.

## Step 0 — What existed before migration

| UI / concept | Storage today |
|--------------|----------------|
| Tabs: Web concept, All, Permanent, Provisional, Planned, Assets | `GET /api/mfg/registry/library` sets `kind`: `permanent`, `provisional`, `planned`, `asset` from registry + provisional register |
| Web concept / preview badge | `mfg_product_sizing.preview_status` and `sizing_meta.concept_preview`; not a lifecycle stage |
| Product lifecycle (old) | `mfg_products.lifecycle_stage` with CHECK `ck_mfg_product_lifecycle` (design, prototyping, testing, pre_production, approved_for_production, ready_for_sale, active_production, discontinued, concept, …) |
| Organization “Production / In Work / Archive” | `mfg_products.organization_stage` (unchanged; separate from forge lifecycle) |
| ID permanent vs provisional | `mfg_registry_products.permanent_id` vs provisional-only rows in `mfg_registry_provisional` |
| Assets | `mfg_registry_provisional.record_class = ASSET_NOT_PRODUCT` |
| Owner gate | `User.role == admin` **or** email matches `settings.mfg_owner_email` (`is_forge_owner`, exposed as `forge_owner` on `/api/mfg/me`) |

## Migration (additive only)

**Revision:** `d3e4f5a6b7c8_forge_lifecycle_stages.py` (after `c1b2a3d4e5f6`)

Adds:

- `mfg_products.stage_changed_at`, `stage_changed_by`, `audience_for`, `id_category_mismatch`
- Table `mfg_product_change_log` (id, product_id, field, old_value, new_value, reason, changed_by, changed_at)
- Replaces lifecycle CHECK with six stages: `concept`, `in_work`, `sample`, `production`, `on_hold`, `archived`
- **Data map on upgrade** (SQL `UPDATE`):

| Old `lifecycle_stage` | New |
|----------------------|-----|
| design, prototyping, pre_production | in_work |
| testing | sample |
| approved_for_production, ready_for_sale, active_production | production |
| discontinued | archived |
| concept, in_work, sample, production, on_hold, archived | unchanged |

**Not migrated by SQL:** library tab semantics (Permanent/Provisional/Planned). Those tabs are removed in UI; ID status is derived at read time. Old `kind` is still returned for counts/debug but lifecycle tabs filter on `lifecycle_stage`.

**Production DB status:** As of this report, production container is still at Alembic `c1b2a3d4e5f6` only. Run backup + `alembic upgrade d3e4f5a6b7c8` + `scripts/seed_apparel_lifecycle.py` via approved deploy.

## Seed table (apparel)

Script: `backend/scripts/seed_apparel_lifecycle.py` → `seed_apparel_lifecycle()`.

- Matches permanent ID first, then intake ID on `mfg_registry_products`.
- Provisional-only intakes: append-only revision on `mfg_registry_provisional` with `record.lifecycle_stage`.
- **INTAKE-APP-0036:** reclassified to `ASSET_NOT_PRODUCT` (not seeded as a product).
- Non-APP registry categories: forced to `concept` with change-log reason `Initial lifecycle stage (owner list 2026-12-08)`.
- After running seed on an environment, paste the JSON report (`matched`, `missed_intakes`, `defaulted_concept`, `assets_moved`) into this section.

## API / UI delivered

- **Library:** tabs Concept → Archived + All; counts from `lifecycle_counts`; category filter; ID status filter; “Show archived” on All; Assets link → `?view=assets`.
- **Product detail:** lifecycle + ID chips; change history (`GET .../change-log`); **Edit product** dialog for owner/admin (`PATCH .../forge-owner-edit`) with required reason; Production gate enforced server-side.
- **Category change** with permanent ID: ID unchanged; `id_category_mismatch` set; warning in form; badge on product.

## Tests

- `backend/tests/test_forge_lifecycle.py` — stage normalization, Production gate, mismatch helper.

## Not done / follow-up

1. **Production migration + seed** — needs owner backup and `tools/forge-deploy/deploy.sh` (or equivalent) from merged branch.
2. **Full seed match report** — run seed against DB after migration and fill unmatched rows.
3. **Provisional intakes** without register rows cannot be seeded until intake exists in DB.
4. **Deploy** — lifecycle JS/backend not on `forge.hoodooak.com` until branch is merged and deployed.