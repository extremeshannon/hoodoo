# Shared 3D configurator architecture (checkpoint)

**Status:** Living document — Phase 1 audit 2026-12-08  
**Authoritative audit:** [CONFIGURATOR_PHASE1_AUDIT_2026-12-08.md](./CONFIGURATOR_PHASE1_AUDIT_2026-12-08.md)

## Single engine, two interfaces

```text
                    mfg_config_products (1:1 mfg_products)
                              |
         +--------------------+--------------------+
         |                    |                    |
   mfg_config_assets    mfg_config_options   mfg_config_panels
   (GLB revisions)      mfg_config_rules     (zone metadata)
         |                    |                    |
         +--------------------+--------------------+
                              |
                    mfg_saved_designs (customer)
                              |
              +---------------+---------------+
              |                               |
   Forge /forge/products?tab=config    Storefront (future)
   Staff Three.js + forms              Published snapshot only
```

## Principles

1. **One config row per product** — no duplicate product catalog.
2. **Server authority** — pricing, rules, publish, file access on API.
3. **Revisioned models** — `mfg_config_assets.revision` + `model_contract` (zones, artwork_regions).
4. **Draft vs published** — `published=false` default; `publish()` remains owner-gated (currently 409).
5. **Manufacturing private** — GLB for customers is web-optimized; CLO/DXF/Illustrator stay in manufacturing file flows.

## Key modules

| Layer | Path |
|-------|------|
| Domain | `backend/app/mfg/configurator.py` |
| Models | `backend/app/mfg/configurator_models.py` |
| API | `backend/app/routers/mfg_configurator.py` |
| Staff UI | `backend/app/templates/forge/products.js` (tab config) |
| 3D client | `js/mfg-glb-preview.js` |
| Legacy shop | `configurator.html`, `configurator.js` (to converge later) |

## Next engineering slices

1. Material library IDs on `MfgConfigPanel` / zone assignments.  
2. `readiness_status` gates before enabling publish API.  
3. Storefront reader: load published config revision JSON + GLB asset id only.  
4. Order line immutable snapshot: config revision id + design revision + price breakdown.