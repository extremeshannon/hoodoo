# Cursor result: HF-APP-TSH-005 allocation

**Date:** 2026-12-08 (UTC)  
**Request:** `Development Status/Cursor/CLAUDE_TO_CURSOR_ID_ALLOCATION_HF-APP-TSH-005_2026-12-07.md`  
**Owner approval:** Shannon Jardine, 2026-12-07 (per request)  
**Naming standard:** [HOODOO_FORGE_NAMING_STANDARD_R001.md](../HOODOO_FORGE_NAMING_STANDARD_R001.md) (Dropbox: `Development Status/HOODOO_FORGE_NAMING_STANDARD_R001.md`)

## Allocation

| Field | Value |
|-------|--------|
| Permanent ID | **HF-APP-TSH-005** |
| Product UUID | `22a5ea71-c74e-4b21-bc7b-677959090387` |
| Manufacturing code | `HF-APP-TSH-005` |
| Name | Adult Classic Set-In Short Sleeve Crewneck Tee |
| Intake reference (no intake record) | **REGISTERED-APP-TSH-005** |
| Category | Apparel (`e82eafdc-9c45-482a-9f93-c067f5486895`) |
| Classification | APP / TSH, ADT, SET / SS, CRW, lifecycle DEVELOPMENT |
| Allocated at (UTC) | 2026-12-08T04:35:32Z |
| API path | `POST /api/mfg/registry/allocations` (registry.allocate) |
| Running website commit | `26c3433cc223834257c49c1868bd1670f0bd6ab9` |

## Register exports

Updated on Dropbox (production receipts):

- `Development Status/Product Library/ID Allocation/product_id_allocation_production_R001.csv`
- `Development Status/Product Library/ID Allocation/product_id_allocation_production_R001.json`

## R001 alignment

- **New ID:** Short-sleeve set-in crewneck is a separate pattern set from HF-APP-TSH-001 (long sleeve) — satisfies §1 rule 4.
- **Issued via database only** — satisfies §1 rule 1.
- **Master folder (Claude):** `HF-APP-TSH-005 - Adult Classic Set-In Short Sleeve Crewneck Tee` under `Product Masters/APP - Apparel/` — §2.
- **Engineering files:** Rename from `…-PROPOSED…` using §3  
  `<ID>_<D###|R###>_<SIZE>_<DESCRIPTION>.<ext>`  
  e.g. `HF-APP-TSH-005_D001_M_CLO3D-PROJECT-PROPOSED.zprj` while in development; use `R###` only after approval.
- **Reorganisation:** Copy-and-verify (SHA-256); do not move/delete sources — §4.

## Notes

- HF-APP-TSH-001 (`INTAKE-APP-0001`) unchanged.
- Registry alias `HF-APP-TSH-005-PROPOSED` is lookup-only for the pre-allocation CLO3D tree; it is **not** a valid file-ID prefix under R001.
- Product master folder **not** created by Cursor (per request — Claude creates after allocation).