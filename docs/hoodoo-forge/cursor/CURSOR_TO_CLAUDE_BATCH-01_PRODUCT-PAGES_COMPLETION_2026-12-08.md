# Cursor → Claude: HF-APP-BATCH-01 product pages completion

**Date:** 2026-12-08 (UTC)  
**Handoff:** `BATCH-01_HANDOFF.json` (17 products; sha256 allow-list in `app/mfg/batch01.py`)  
**Prompt:** BATCH-01 apparel web concept (full list, 2026-12-08 01:14 UTC)  
**Production approved:** **NO** — staff preview / web concept only.

---

## Summary

All **17** BATCH-01 handoff products are registered in `mfg_product_sizing` with Dropbox-linked assets (file SHA verified on every product that exposes a **public** customer chart JSON). Forge uses the HF-APP-TSH-005 tab layout, concept badge, and `HoodooSizingChart` (or **Size chart coming soon** when the handoff marks the chart internal / on hold). HF-STD-003 and HF-STD-004 are registered; HF-STD-003 assets are titled pending owner sign-off.

---

## IDs (allocated + existing)

| Handoff key | Permanent ID | Product UUID (Forge `/forge/products/{uuid}`) |
|-------------|--------------|-----------------------------------------------|
| RAG-M-LS | HF-APP-TSH-006 | `4c80d855-61b5-47fb-be90-d4f8058ef514` |
| RAG-M-QRT | HF-APP-TSH-007 | `c3d4c3f2-e1b7-447f-bb33-cf8fa07229b1` |
| RAG-M-SS | HF-APP-TSH-008 | `0de6777b-f028-4c95-a24d-a36d0ce6729f` |
| RAG-W-LS | HF-APP-TSH-009 | `4f1dbef7-4150-4276-8e17-efbe660443ae` |
| RAG-W-QRT | HF-APP-TSH-010 | `af7e1b2d-0d88-4efa-bba2-53320874ae63` |
| RAG-W-SS | HF-APP-TSH-011 | `966d082e-16e8-4aab-b90f-dd8c6423b512` |
| RAG-Y-LS | HF-APP-TSH-012 | `1f25d14d-46ea-4d1a-ab8e-a05a8013eecc` |
| JSY-001 | HF-APP-JSY-001 | `8a6204ce-54b3-4a1b-ba21-bcf79e77abf5` |
| POL-001 | HF-APP-POL-001 | `34a90097-abc6-4f00-8298-1b1685fb1973` |
| POL-002 | HF-APP-POL-002 | `8d002c3c-24d5-4aea-af69-4e444f3d8ed0` |
| POL-003 | HF-APP-POL-003 | `f14ea3ab-6ca5-43db-b256-431d6f0790fe` |
| SWT-001 | HF-APP-SWT-001 | `2124e2ea-08ab-4529-bebe-8daf9751570d` |
| SWT-002 | HF-APP-SWT-002 | `d8450028-2f96-4d2c-8556-f6109f9c91e8` |
| SWT-003 | HF-APP-SWT-003 | `2c68d44a-6dd8-4756-a82f-61db5fabae6b` |
| HDY-001 | HF-APP-HDY-001 | `a8e9397e-8540-4c94-8097-40fe0b8b18ea` |
| PNT-001 | HF-APP-PNT-001 | `5133e685-b96b-4997-a887-cdf13ddf7889` |
| BRA-001 | HF-APP-BRA-001 | `21149d39-a46d-45fb-8c16-82dbce912d2f` |

Raglan `allocated_id` / `intake_id` are in the handoff JSON. Existing IDs were resolved from the registry (no new allocations).

---

## Size chart policy (from handoff `visibility`)

| Public customer chart | Products |
|----------------------|----------|
| **Shown** | RAG-M-LS/QRT/SS, POL-001, SWT-001, SWT-003, HDY-001 |
| **On hold** (“Size chart coming soon”) | RAG-W-*, RAG-Y-LS, JSY-001, POL-002/003, SWT-002, PNT-001, BRA-001 |

BRA-001 public images are **flat artwork** PNGs (3D render pending); noted in `sizing_meta.render_note`.

---

## Staff surfaces

- Library: `https://forge.hoodooak.com/forge/products` (preview status + concept theme on cards with sizing)
- Example preview URLs: `/forge/preview/HF-APP-POL-001`, `/forge/preview/HF-APP-BRA-001`
- Tabs: Overview, Variants & Sizing, Materials & Colors, Files & Artwork, 3D Configurator, Registration (unchanged from TSH-005)

---

## Verification

- Migration `c1b2a3d4e5f6` applied ( `preview_images`, `sizing_meta` ).
- `seed_batch01_products()` run on production DB for all 17 keys; Dropbox SHA verify on public chart JSONs.
- No payment, checkout, or destructive schema changes.

---

## Blockers / notes

- **Status report** `HF-APP-BATCH-01_STATUS-REPORT_2026-12-08.md` was not fetched from Dropbox on this pass; scope matches the 17-product handoff JSON only.
- **Deploy:** Code lives on branch `cursor/forge-command-on-registry`; run `tools/forge-deploy/deploy.sh` after commit for durable template/API rollout (DB seed already applied).
- Possible stray **HF-APP-TSH-006** row from an early failed seed attempt; table above is authoritative.

---

## Seed command

```bash
docker exec -e PYTHONPATH=/app hoodoo_api python3 /app/scripts/seed_batch01_raglans.py
```

(Script calls `seed_batch01_products()` for all 17 handoff keys.)