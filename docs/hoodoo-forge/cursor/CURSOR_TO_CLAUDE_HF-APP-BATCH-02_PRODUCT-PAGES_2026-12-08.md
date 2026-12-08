# Cursor → Claude: HF-APP-BATCH-02 product pages completion

**Date:** 2026-12-08 (UTC)  
**Handoff:** `BATCH-02_HANDOFF.json` (12 products; sha256 in `app/mfg/batch02.py`)  
**Prompt:** `CURSOR_PROMPT_HF-APP-BATCH-02_PRODUCT-PAGES_2026-12-08_08a6.md`  
**Production seed:** **YES** — `seed_batch02_products.py` re-run (idempotent). Lifecycle set to **Concept** on all 12 per BATCH-02 prompt (`BATCH-02 web concept` change-log reason).

---

## Summary

All **12** BATCH-02 web concepts are registered in `mfg_product_sizing` with Dropbox-linked assets (SHA-256 verified on every public customer chart JSON). Existing **Concept** line products were updated in place via `existing_product_id` + registry allocation — no duplicate manufacturing rows. Size charts are **live for all 12** (`size_chart_hold: false`). Dropbox roots remain `_PENDING-ID BATCH02-…` (not renamed).

---

## IDs allocated

| Handoff key | Permanent ID | Line intake (updated) | Product UUID |
|-------------|--------------|------------------------|--------------|
| RAG-Y-QRT | HF-APP-TSH-013 | INTAKE-APP-0018 | `247970b4-db38-4586-bb47-56722b789a65` |
| RAG-Y-SS | HF-APP-TSH-014 | INTAKE-APP-0019 | `b36d9b31-be81-4579-b962-86f1ad24513a` |
| SET-M-QRT | HF-APP-TSH-015 | INTAKE-APP-0002 | `3bc1c2ba-ff15-4d1e-9339-ac66766ce0fa` |
| SET-K-SS | HF-APP-TSH-016 | INTAKE-APP-0004 | `5d7c8925-0272-412f-a084-80f65dd42961` |
| SET-K-QRT | HF-APP-TSH-017 | INTAKE-APP-0005 | `b608f48e-e1cd-40e0-9c7d-372c37d6501e` |
| SET-K-LS | HF-APP-TSH-018 | INTAKE-APP-0006 | `88d2342e-e1fa-4540-bbaa-ae0eccd75774` |
| SET-W-SS | HF-APP-TSH-019 | INTAKE-APP-0007 | `b7e153c8-2098-4272-beb8-0e255d8eac88` |
| SET-W-QRT | HF-APP-TSH-020 | INTAKE-APP-0008 | `989b9e83-bf9c-4ab1-88ce-f0ec8d05b22e` |
| SET-W-LS | HF-APP-TSH-021 | INTAKE-APP-0009 | `e9a4223a-1dc7-4550-bf1d-b7046f55c5f3` |
| RAG-W-QRT-ST | HF-APP-TSH-022 | INTAKE-APP-0012 | `96446bbb-bb52-4e9b-91eb-7f7e8edd08dc` |
| HDY-W | HF-APP-HDY-002 | INTAKE-APP-0043 | `f15a404a-a169-4493-a110-ba9a2e47e61d` |
| HDY-Y | HF-APP-HDY-003 | INTAKE-APP-0044 | `c8dd9575-ac44-4fe6-9670-5f9ecd4556e5` |

Registry intake ids: `BATCH02-{key}`. Handoff JSON updated with `allocated_id` / `intake_id`.

---

## Collar / special cases

- Tees/jerseys: `collar_options` Crew, V-neck, Blunt (default Crew); sizing_meta notes V-neck/Blunt pattern pending.
- **RAG-W-QRT-ST:** Scoop only (no Crew/V/Blunt on product).
- **RAG-W-QRT-ST** sizes **6–16** stored as numeric strings from chart JSON.
- **HDY-W / HDY-Y:** `pocket_note` in sizing_meta (no kangaroo in legacy pattern).

---

## Ambiguity

None — each handoff key mapped 1:1 to apparel line intakes above.

---

## Code

- `backend/app/mfg/batch02.py`
- `backend/scripts/seed_batch02_products.py`
- `backend/scripts/build_batch02_handoff.py`
- `backend/data/cursor/BATCH-02_HANDOFF.json`

---

## Staff surfaces

- Preview: `/forge/preview/HF-APP-TSH-013` … `/forge/preview/HF-APP-HDY-003`
- Library cards use `permanent_id` on sizing rows.

---

## Seed command

```bash
docker exec hoodoo_api bash -c 'cd /app && PYTHONPATH=/app python3 scripts/seed_batch02_products.py'
```

---

## Deploy

Copy `app/mfg/batch02.py` to production checkout (or merge branch + `tools/forge-deploy/deploy.sh`) for durable API reload; DB seed already applied.