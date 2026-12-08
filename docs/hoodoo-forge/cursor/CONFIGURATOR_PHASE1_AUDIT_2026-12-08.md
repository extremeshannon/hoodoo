# Integrated 3D Product Configurator — Phase 1 system audit

**Date:** 2026-12-08 (UTC)  
**Repository:** `hoodoo-p17` / production `hoodoo`  
**Scope:** Spec sections 1–4, 31–33 (inspect before build); acceptance test posture §34.

This audit is the required deliverable #1. It records what already exists, what is partially implemented, and what is not started. **Do not create parallel product or customer databases.**

---

## Executive summary

Hoodoo Forge already has a **shared manufacturing configurator backend** (`mfg_config_*` tables, `/api/mfg/configurator/*`) and a **staff 3D preview** on the product **3D Configurator** tab (`forge/products.js` + `js/mfg-glb-preview.js` / Three.js). Ultimate Paw Covers (UPC) and garment families are supported via GLB model revisions and zone→material mapping.

A **legacy HoodooAK shop configurator** (`configurator.html`, `configurator.js`, `js/suit-configurator.js`) remains separate from the Forge engine. **Public publishing is explicitly blocked** (`publish()` → 409). Customer-facing 3D on the live storefront is **not production-ready**.

Recommended path: **extend** the Forge engine and gradually bridge storefront to published configurator revisions—not rebuild.

---

## Repositories and deployment

| Area | Location | Notes |
|------|----------|--------|
| Forge API + templates | `backend/app/`, `backend/app/templates/forge/` | Deployed via `tools/forge-deploy/deploy.sh` |
| Storefront static | `configurator.html`, `cart.html`, `js/` at repo root | Served by `backend/app/main.py` static routes |
| MFG admin SPA | `backend/app/templates/mfg/` | Alternate manufacturing UI |
| Tests | `backend/tests/test_mfg_configurator.py`, `test_mfg_model_revisions.py`, `test_mfg_phase_chain.py` | GLB revision + design chain |

---

## Database (existing — do not duplicate)

Alembic: `c0a7e4f16b91_configurator_framework.py`, `e981575cfc64_configurator_asset_revisions.py`.

| Table | Purpose |
|-------|---------|
| `mfg_config_products` | One configurator per `mfg_products` row; `mode`, `published`, `base_price` |
| `mfg_config_assets` | GLB/gltf/texture/preview; optional `file_version_id`, `model_contract` JSON (zones, family, artwork_regions) |
| `mfg_config_panels` | Named panels / material slots (zone editor data model started) |
| `mfg_config_options` | Options + `price_delta` |
| `mfg_config_rules` | Incompatible option pairs |
| `mfg_saved_designs` | Customer designs: options, colors, artwork placement, revisions |
| `mfg_measurements` | Customer measurement profiles (JSON payload) |

**Related (not configurator-only):** `mfg_products`, variants, materials/BOM, sales quotes/orders, `mfg_file_versions`, proofs, sizing (`mfg_product_sizing` / Section 14).

---

## Hoodoo Forge product UI (today)

**Path:** `/forge/products/{uuid}?tab=config`  
**Tab label:** **3D Configurator** (among Overview, Variants & Sizing, Materials & Colors, Files & Artwork, Registration).

**Implemented today:**

- Create `options` or `full_3d` config via API (UI defaults to options).
- Register **model revisions** from approved GLB `mfg_file_versions` (UPC: shell/cuff/binding; garment: body).
- **Three.js** viewport: orbit, zoom, named views, per-zone color, artwork placement on UV regions (staff).
- Save / restore **saved designs** linked to customers (server-side pricing; ignores client price).
- Readiness **score** + §5 dashboard section list (2026-12-08 extension).

**Not on product tab yet:** full §5 fifteen-panel admin modules as separate routes; material library pickers; rule editor UI; publish workflow (API refuses publish).

---

## API surface (`/api/mfg/configurator`)

| Capability | Status |
|------------|--------|
| Create config, assets, panels, options, rules | Implemented |
| Model revision upload (GLB via file version) | Implemented + tests |
| GLB content proxy | `GET …/model-revisions/{id}/content` |
| Price quote (server-side) | Implemented; rejects manipulated client price |
| Save / restore designs, approve design | Implemented; TEST models cannot approve |
| Measurements CRUD | Implemented |
| Manufacturing specification export | `specification(design_id)` — partial |
| Publish to storefront | **Blocked** (409) |
| Team orders, share links, cart 3D | Not implemented |

---

## 3D rendering (§8)

| Item | Choice |
|------|--------|
| Engine | **Three.js** (ES module), `GLTFLoader`, `OrbitControls` |
| Format | **GLB** validated at ingest (`mfg/storage.py`) |
| Entry | `js/mfg-glb-preview.js` |
| Compression | Draco/Meshopt/KTX2 — **not wired** (future) |
| Fallback | Error message in viewport; no public WebGL-less SKU preview except proofs/images |

---

## Material / color / pricing (§11–12, §19)

| Item | Status |
|------|--------|
| Material Library | Forge `/forge/materials` — **not bound** to configurator zones in UI |
| Central color library | **Not implemented** as spec §12; zone colors are hex on GLB materials today |
| Live pricing | Server `price_configuration()`; quote-only mode supported |
| Storefront checkout | Staff-only shop; configurator publish disabled |

---

## Artwork designer (§13–14)

| Item | Status |
|------|--------|
| Staff artwork on GLB | Placement sliders + PNG/JPEG/WebP file versions |
| Customer upload designer | **Not implemented** on storefront 3D |
| 2D/3D sync | Partial (staff); customer 2D template editor **not implemented** |
| SVG script safety | Design notes reject `<script`; SVG upload policy **incomplete** |

---

## Sizing (§17)

| Item | Status |
|------|--------|
| Section 14 sizing charts | `mfg_product_sizing` + Forge Variants & Sizing (e.g. HF-APP-TSH-005) |
| CLO3D grading in browser | **Not claimed**; connector/agent path separate |
| Configurator sizing tab | Readiness marks **partial**; link to product sizing where present |

---

## Manufacturing integration (§23–27)

| Item | Status |
|------|--------|
| Forge Command / agents | Exists for assignments; **no** full configurator→CLO job template verified in this audit |
| CLO3D connector | Referenced in docs; **operational AT not verified** here |
| Illustrator connector | Same |
| Job queue states §27 | **Not mapped** to configurator orders end-to-end |

---

## Dropbox (§26)

- Product files and sizing: **Dropbox paths + sha256** (e.g. `mfg/sizing.py`).
- Configurator GLB: **`mfg_file_versions`** (VPS storage + Dropbox sync via existing product file flows).
- **No** live Dropbox fetch per customer page view for GLB (models served from API revision endpoint).

---

## Customer storefront (§7, §21)

| Item | Status |
|------|--------|
| `configurator.html` / legacy JS | Separate from Forge shared definitions |
| Customize Your Product on hoodooak.com | **Not integrated** with `mfg_config_products` publish path |
| Cart configuration snapshots | Partial via sales/quotes/designs; immutable order snapshot **in progress** in sales module |

---

## Initial products (§32)

| Product | Status |
|---------|--------|
| Ultimate Paw Covers | **Primary** GLB family `upc`; zones shell/cuff/binding; tests in `test_mfg_model_revisions.py` |
| Jersey / apparel | `garment` family; body zone; multi-panel jersey **not fully configured** |
| HF-APP-TSH-005 | Sizing preview + library card; **no** full_3d configurator publish |

---

## Acceptance tests (§34) — honest posture

Legend: **Verified** = automated or staged evidence in repo tests; **Partial** = code exists, incomplete UX/integration; **Not implemented**; **Blocked** = external asset or owner gate.

| Test theme | Posture |
|------------|---------|
| Create configurator from product | **Verified** (`test_mfg_phase_chain`, `test_forge_function`) |
| Upload / reject GLB | **Partial** (validation in `storage.py`; reject path needs explicit AT) |
| Zones, colors, materials | **Partial** (zones via model contract; material library link missing) |
| Rules, dependent options | **Verified** (incompatible rule enforcement in API) |
| Artwork upload / unsafe reject | **Partial** |
| 2D/3D sync | **Partial** (staff) |
| Sizing / measurements | **Partial** |
| Live pricing / reject manipulated price | **Verified** (API) |
| Save / resume design | **Verified** (tests) |
| Share / cart / publish / CLO / Illustrator / mfg jobs | **Not implemented** or **Blocked** |
| Mobile 3D | **Partial** (viewport responsive; dedicated customer mobile UX not done) |

---

## Gaps to close (phase order aligned with spec §33)

1. **Phase 2:** Generalize `MODEL_ZONES` beyond upc/garment; zone editor UI; rule/option admin UI; material library binding.
2. **Phase 3:** Complete Forge admin workspace sections (this audit’s §5 list); draft vs published revision rows; readiness gates before publish.
3. **Phase 4:** Customer storefront module consuming **published** config snapshot only.
4. **Phase 5–7:** Artwork designer, cart snapshots, CLO/Illustrator/Command job templates with **real** connector evidence.

---

## Checkpoint (implementation started 2026-12-08)

- Extended `readiness()` with `readiness_score`, `readiness_status`, and §5 `sections[]`.
- Forge product **3D Configurator** tab: three-pane workspace scaffold (nav | viewport | properties).
- Architecture note: `docs/hoodoo-forge/cursor/CONFIGURATOR_ARCHITECTURE.md`.

**Production approved for public configurators:** **NO** (publish API remains 409).